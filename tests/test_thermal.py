"""TGA-CORE-01 and DSC-CORE-01: synthetic known answers and cross-checks against existing Library tools."""
import json
from fractions import Fraction as F

import numpy as np
import pytest

import dsc_tools as dsc
import tga_tools as tga
import thermal_local_quadratic as local
from ols import fit_xy
from peak_measure import measure_window

PCT = dict(temperature_unit="C", mass_unit="percent", reference_mass_mg="10")
MG = dict(PCT, mass_unit="mg")


def n2(x):
    return ["N2"] * len(x)


# ------------------------------------------------------------------ TGA

def test_linear_loss_known_answers():
    t, m = [100, 200], [100, 90]
    r = tga.tga_thresholds(t, m, n2(t), loss_percents=[5, 10, 50], **PCT)
    assert [e["status"] for e in r["events"]] == ["interpolated", "observed_row", "not_reached"]
    assert r["events"][0]["temperature_c"] == 150 and r["events"][1]["row"] == 1
    assert "temperature_c" not in r["events"][2]
    end = tga.tga_residue_at(t, m, n2(t), at_temperature_c=200, **PCT)
    assert end["residue_percent"] == 90 and end["residue_mg"] == 9 and end["status"] == "observed_row"
    mid = tga.tga_residue_at(t, m, n2(t), at_temperature_c="150", **PCT)
    assert mid["residue_percent"] == 95 and mid["status"] == "interpolated" and mid["bracket_rows"] == (0, 1)


def test_excluded_rows_are_never_interpolated():
    t, m = [100, 200, 210], [100, 90, 89]
    e = tga.tga_thresholds(t, m, n2(t), loss_percents=[5, "10.5"], rows=[1, 4, 5], **PCT)["events"]
    assert e[0]["status"] == "masked_bracket" and e[0]["bracket_rows"] == (1, 4) and "temperature_c" not in e[0]
    assert e[1]["status"] == "interpolated" and e[1]["temperature_c"] == 205
    # An observed value exactly on the target cannot rule out an earlier crossing in the excluded rows.
    assert tga.tga_thresholds(t, m, n2(t), loss_percents=[10], rows=[1, 4, 5], **PCT)["events"][0]["status"] == "masked_bracket"
    r = tga.tga_residue_at(t, m, n2(t), at_temperature_c=150, rows=[1, 4, 5], **PCT)
    assert not r["valid"] and r["code"] == "masked_bracket" and "residue_percent" not in r
    assert tga.tga_residue_at(t, m, n2(t), at_temperature_c=200, rows=[1, 4, 5], **PCT)["row"] == 4


def test_threshold_statuses_reference_and_units():
    t = [300, 310, 320, 330]
    up = tga.tga_thresholds(t, [10, 9.4, 9.6, 9], n2(t), loss_percents=[5], **MG)["events"][0]
    assert up["status"] == "ambiguous"
    low = tga.tga_thresholds(t, [9, 8, 7, 6], n2(t), loss_percents=[5, 30], **MG)["events"]
    assert [e["status"] for e in low] == ["at_or_below_at_start", "observed_row"]
    kelvin = [f"{v}.15" for v in (573, 583, 593, 603)]
    a = tga.tga_thresholds(kelvin, [100, 97, 91, 80], n2(t), loss_percents=[5], **dict(PCT, temperature_unit="K"))
    b = tga.tga_thresholds(t, [10, 9.7, 9.1, 8], n2(t), loss_percents=[5], **MG)
    assert a["events"][0]["temperature_c"] == b["events"][0]["temperature_c"] == 310 + F(10, 3)


@pytest.mark.parametrize("change,code", [
    (dict(reference_mass_mg=None), "reference_mass_required"), (dict(reference_mass_mg=0), "invalid_reference_mass"),
    (dict(mass_unit="g"), "mass_unit_required"), (dict(loss_percents=[0]), "invalid_thresholds"),
    (dict(loss_percents=[5, 5.0]), "invalid_thresholds"), (dict(rows=[2, 2]), "invalid_rows")])
def test_threshold_refusals(change, code):
    r = tga.tga_thresholds([1, 2], [100, 90], ["N2"] * 2, **{**dict(loss_percents=[5]), **PCT, **change})
    assert not r["valid"] and r["code"] == code and "events" not in r


def test_mass_basis_is_the_declared_one():
    r = tga.tga_mass_basis([9.5, 4.75], mass_unit="mg", reference_mass_mg=10)
    assert r["mass_percent"] == [95, F(95, 2)] and r["loss_mg"] == [F(1, 2), F(21, 4)]
    p = tga.tga_mass_basis([95, 47.5], mass_unit="percent", reference_mass_mg=10)
    assert p["mass_mg"] == r["mass_mg"] and p["mass_percent"] == r["mass_percent"]
    json.dumps(tga.to_jsonable(r), allow_nan=False)


def sigmoid():
    t = [200 + 5 * i for i in range(41)]
    z = [min(max(F(v - 250, 100), 0), 1) for v in t]
    return t, [10 - 8 * (3 * u**2 - 2 * u**3) for u in z]


def test_dtg_axes_signs_and_supplied_column():
    t, m = sigmoid()
    clock = [F(v - 200) * 6 for v in t]                     # 10 K/min
    opts = dict(window_rows=(5, 35), temperature_unit="C", tie_relative_tolerance="1e-9")
    by_t = tga.tga_dtg_three_point(t, m, n2(t), mass_unit="mg", **opts)
    by_s = tga.tga_dtg_time(clock, t, m, n2(t), mass_unit="mg", **opts)
    assert by_t["peak_temperature_c"] == by_s["peak_temperature_c"] == 300
    assert by_t["dtg_min"] < 0 < by_s["maximum_loss_rate"] and by_s["dtg_min"] * 6 == by_t["dtg_min"]
    assert (by_t["dtg_unit"], by_s["dtg_unit"]) == ("mg per C", "mg per s")
    full = tga.tga_dtg_three_point(t, m, n2(t), mass_unit="mg", **dict(opts, window_rows=(0, 40)))
    signed = [F(0), *(v for _, v in full["derivatives"]), F(0)]
    a = tga.tga_dtg_supplied(t, signed, n2(t), dtg_unit="mg per C", sign="signed", **opts)
    b = tga.tga_dtg_supplied(t, [-v for v in signed], n2(t), dtg_unit="mg per C", sign="loss_positive", **opts)
    assert a["maximum_loss_rate"] == b["maximum_loss_rate"] == -by_t["dtg_min"]
    assert a["peak_value_as_supplied"] == -b["peak_value_as_supplied"] and a["smoothing"] == "unknown upstream"
    assert tga.tga_dtg_supplied(t, signed, n2(t), dtg_unit="mg per C", sign=None, **opts)["code"] == "dtg_sign_required"
    clock[10] = clock[9]
    assert tga.tga_dtg_time(clock, t, m, n2(t), mass_unit="mg", **opts)["code"] == "time_not_increasing"


def test_onsets_and_steps_known_answers():
    # CL-18 / CX-15 independent reference: 75700/213 C at maximum loss.
    m = [10, 9.99, 9.98, 9.97, 9.96, 9.95, 9.94, 9.93, 9.92, 9.91, 9.90, 9.89, 9.88, 9.60, 8.55, 7.45, 6.50, 6.30,
         6.20, 6.15, 6.14, 6.135, 6.130]
    t = [100 + 20 * i for i in range(len(m))]
    u = dict(temperature_unit="C", mass_unit="mg")
    r = tga.tga_onset_at_max_dtg(t, m, n2(t), baseline_rows=(0, 11), dtg_window_rows=(12, 21),
                                 tie_relative_tolerance="1e-9", onset_bounds=tga.DEFAULT_MAXDTG_POLICY, **u)
    assert r["onset_temperature_c"] == F(75700, 213) and r["algorithm_version"] == "cl18-maxdtg-1"
    two = tga.tga_onset_two_window(t, m, n2(t), baseline_rows=(0, 11), loss_rows=(13, 16),
                                   onset_bounds=tga.DEFAULT_POLICY_FOR_NEW_ANALYSES, **u)
    assert two["valid"] and two["onset_temperature_c"] != r["onset_temperature_c"]
    s = tga.tga_mass_loss_steps(t, m, n2(t), windows=[(0, 12), (12, 22)], reference_mass_mg=10, **u)
    assert s["summary"]["sum_of_window_losses_mg"] == F(387, 100) and s["summary"]["loss_outside_windows_mg"] == 0


def wavy(n=400):
    """Unequal, strictly increasing temperatures."""
    return [F(100) + F(i, 10) + F(i * 7 % 5, 100) for i in range(n)]


def test_local_quadratic_is_exact_on_unequal_spacing_and_matches_polyfit():
    t = wavy(200)
    y = [3 - v / 7 + v * v / 1000 for v in t]
    fits = local.local_quadratic(t, t, y, width=F(1))
    assert all(value == y[i] and slope == -F(1, 7) + t[i] / 500 for i, value, slope, _ in fits)
    # Ends without a complete window have no estimate.
    assert t[fits[0][0]] - t[0] >= F(1, 2) > t[fits[0][0] - 1] - t[0]
    rough = [v + F(i * i % 7, 50) for i, v in enumerate(y)]
    for i, value, slope, n in local.local_quadratic(t, t, rough, width=F(2))[::20]:
        near = [k for k in range(200) if abs(t[k] - t[i]) <= 1]
        c = np.polyfit([float(t[k] - t[i]) for k in near], [float(rough[k]) for k in near], 2)
        assert len(near) == n and (float(value), float(slope)) == pytest.approx((c[2], c[1]), abs=1e-9)


def test_local_windows_never_cross_a_gap():
    t = wavy(200)
    y = [F(100) - v / 10 for v in t]
    rows = [i if i < 100 else i + 1 for i in range(200)]             # row 100 was excluded
    fits = {f[0]: f for f in local.local_quadratic(t, t, y, width=F(1), rows=rows)}
    assert all(t[i] <= t[99] - F(1, 2) or t[i] >= t[100] + F(1, 2) for i in fits)
    # Whatever happens beyond the gap has no influence on the other side.
    y[100:] = [v + 50 for v in y[100:]]
    after = {f[0]: f for f in local.local_quadratic(t, t, y, width=F(1), rows=rows)}
    assert all(after[i] == fits[i] for i in fits if i < 100) and set(after) == set(fits)


def loss_curve(noise=0):
    t = wavy(400)                                                      # fastest loss at 120 C, 2 % per C
    m = [F(round(100 - 20 / (1 + float(np.exp(-(float(v) - 120) / 2.5))) + noise * ((i * 37 % 11) - 5), 6)).limit_denominator(10**6)
         for i, v in enumerate(t)]
    return t, m


def smoothed(t, m, axis="temperature", window=1, **more):
    opts = dict(window_rows=(0, len(t) - 1), temperature_unit="C", mass_unit="percent", percent_reference_mg=10,
                tie_relative_tolerance="1e-9") | more
    return tga.tga_dtg_local_quadratic(t, m, n2(t), axis=axis, window_c=window, **opts)


def test_smoothed_dtg_known_answer_axes_and_sensitivity():
    t, m = loss_curve()
    r = smoothed(t, m)
    assert r["valid"] and abs(float(r["peak_temperature_c"]) - 120) < .11 and float(r["maximum_loss_rate"]) == pytest.approx(2, rel=.01)
    assert [w["window_c"] for w in r["sensitivity"]["windows"]] == [F(1, 2), 1, 2] and not r["sensitivity"]["noise_sensitive"]
    assert r["smoothing"]["polynomial_order"] == 2 and r["smoothing"]["window_c"] == 1 and r["smoothing"]["method"] == local.LOCAL_QUADRATIC_ID
    by_time = smoothed(t, m, "time", time_s=[(v - 100) * 6 for v in t])
    assert by_time["peak_row"] == r["peak_row"] and by_time["maximum_loss_rate"] * 6 == r["maximum_loss_rate"]
    assert by_time["dtg_unit"] == "percent per s" and by_time["peak_time_s"] == (r["peak_temperature_c"] - 100) * 6
    json.dumps(tga.to_jsonable(r), allow_nan=False)
    # A clock that shows 0.6 s steps repeats values. The fit uses them, the three-point formula cannot.
    coarse = [F(int((v - 100) * 10), 10) * 6 for v in t]
    coarse = [c - c % F(9, 5) for c in coarse]
    rough = smoothed(t, m, "time", time_s=coarse)
    assert rough["repeated_time_rows"] > 100 and float(rough["maximum_loss_rate"]) == pytest.approx(2 / 6, rel=.08)
    assert smoothed(t, m, "time", time_s=[*coarse[:200], 0, *coarse[201:]])["code"] == "time_not_increasing"
    # Uneven time steps are used as recorded.
    clock = [(v - 100) * 6 + (v - 100) ** 2 / 10 for v in t]
    uneven = smoothed(t, m, "time", time_s=clock)
    k = uneven["peak_row"]
    expected = float(dict(r["derivatives"])[k]) / (6 + .2 * float(t[k] - 100))
    assert float(uneven["dtg_min"]) == pytest.approx(expected, rel=.01)


def test_noise_is_flagged_not_hidden():
    t, m = loss_curve(noise=.02)
    r = smoothed(t, m)
    assert r["valid"] and r["sensitivity"]["noise_sensitive"] and r["sensitivity"]["reasons"]
    raw = tga.tga_dtg_three_point(t, m, n2(t), window_rows=(0, 399), temperature_unit="C", mass_unit="percent",
                                  percent_reference_mg=10, tie_relative_tolerance="1e-9")
    assert raw["smoothing"] == "none"
    assert tga.tga_dtg_neighbourhood_check(t, raw["derivatives"], raw["peak_row"])["noise_sensitive"]
    clean = tga.tga_dtg_three_point(*loss_curve(), n2(t), window_rows=(0, 399), temperature_unit="C", mass_unit="percent",
                                    percent_reference_mg=10, tie_relative_tolerance="1e-9")
    assert not tga.tga_dtg_neighbourhood_check(t, clean["derivatives"], clean["peak_row"])["noise_sensitive"]


@pytest.mark.parametrize("change,code", [
    (dict(window=0), "invalid_smoothing"), (dict(window=11), "invalid_smoothing"), (dict(window=True), "invalid_smoothing"),
    (dict(polynomial_order=3), "invalid_smoothing"), (dict(window=.1), "smoothing_window_too_narrow"),
    (dict(axis="time"), "invalid_axis"), (dict(rows=[0, *range(2, 401)]), None),
    (dict(window_rows=(0, 200)), "minimum_not_interior")])
def test_smoothed_dtg_refusals(change, code):
    r = smoothed(*loss_curve(), **change)
    assert r.get("code") == code and ("dtg_min" in r) == (code is None)


def test_separate_peaks_of_similar_rate_are_listed():
    t = wavy(400)
    m = [F(round(100 - sum(h / (1 + float(np.exp(-(float(v) - c)))) for h, c in ((20, 110), (19, 130))), 6)).limit_denominator(10**6)
         for v in t]
    r = smoothed(t, m)
    assert abs(float(r["peak_temperature_c"]) - 110) < .2
    other, = r["competing_peaks"]
    assert abs(float(other["temperature_c"]) - 130) < .2 and other["rate"] < r["maximum_loss_rate"]
    assert smoothed(*loss_curve())["competing_peaks"] == []


def test_coarse_rows_are_one_peak_and_not_noise():
    t = [100 + 20 * i for i in range(9)]                             # neighbours of one peak, 20 C apart
    flat = [(i, -v) for i, v in enumerate([0, 1, 5, 9, 10, 9.5, 4, 1, 0])]
    assert tga.tga_dtg_neighbourhood_check(t, flat, 4)["competing_peaks"] == []
    t, m = (v[::2] for v in loss_curve())                            # 0.2 C per row: 0.5 C holds too few rows
    r = smoothed(t, m)["sensitivity"]
    assert [w["valid"] for w in r["windows"]] == [False, True, True] and r["windows"][0]["too_few_rows"]
    assert not r["noise_sensitive"] and r["reasons"] == []
    lone = smoothed(t, m, window=2, compare_windows_c=[2])
    assert lone["sensitivity"]["noise_sensitive"] and "fewer than two" in lone["sensitivity"]["reasons"][0]


def test_a_peak_beside_an_excluded_row_is_refused():
    t, m = loss_curve()
    k = smoothed(t, m)["peak_row"]
    r = smoothed(t, m, rows=[i if i <= k + 4 else i + 1 for i in range(400)])
    assert not r["valid"] and r["code"] == "minimum_not_interior"


# ------------------------------------------------------------------ DSC

def triangle(cooling=False, sign=1):
    t = np.arange(100., 111.)
    q = sign * (2 - np.abs(t - 105) * .4) + .5 + .01 * t
    return (t[::-1], q[::-1]) if cooling else (t, q)


def test_enthalpy_known_answer_sign_and_mass():
    t, q = triangle()
    p = dsc.dsc_peak(t, q, event="melting", endotherm="endo-up", direction="heating")
    assert t[p["index"]] == 105 and float(p["height"]) == pytest.approx(2)
    assert dsc.dsc_enthalpy(p["signed_area"], heat_flow_unit="W/g", scan_rate_k_s=1.) == pytest.approx(10)
    assert dsc.dsc_enthalpy(p["signed_area"], heat_flow_unit="mW", scan_rate_k_s=.5, mass_mg=4) == pytest.approx(5)
    down = dsc.dsc_peak(*triangle(sign=-1), event="melting", endotherm="endo-down", direction="heating")
    assert float(down["signed_area"]) == pytest.approx(10)
    for event, args, direction in (("crystallization", triangle(True, -1), "cooling"),
                                   ("cold_crystallization", triangle(sign=-1), "heating")):
        exo = dsc.dsc_peak(*args, event=event, endotherm="endo-up", direction=direction)
        assert float(exo["signed_area"]) == pytest.approx(-10) and exo["height"] > 0
    with pytest.raises(ValueError, match="heating"):
        dsc.dsc_peak(*triangle(True, -1), event="cold_crystallization", endotherm="endo-up", direction="cooling")
    with pytest.raises(ValueError, match="unique|no positive"):
        dsc.dsc_peak(*triangle(), event="crystallization", endotherm="endo-up", direction="heating")


def test_mass_is_applied_once():
    with pytest.raises(ValueError, match="already"):
        dsc.specific_divisor("W/g", 1., 5.)
    with pytest.raises(ValueError, match="requires sample mass"):
        dsc.specific_divisor("mW", 1.)
    q = dsc.dsc_specific_heat_flow([10., 20.], 5.)
    assert q.tolist() == [2, 4]


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), F(10)**400])
def test_nonfinite_dsc_inputs_are_refused(bad):
    scale = dict(heat_flow_unit="W/g", scan_rate_k_s=1)
    with pytest.raises(ValueError, match="finite"):
        dsc.dsc_enthalpy(bad, **scale)
    with pytest.raises(ValueError, match="finite"):
        dsc.dsc_apparent_delta_cp(bad, endotherm="endo-up", **scale)


@pytest.mark.parametrize("scale", [dict(heat_flow_unit="W/g", scan_rate_k_s=.1), dict(heat_flow_unit="mW/mg", scan_rate_k_s=.1),
                                   dict(heat_flow_unit="mW", scan_rate_k_s=.5, mass_mg=.1)])
@pytest.mark.parametrize("value", [1e308, -1e308, np.float64(1e308)])
def test_dsc_normalization_overflow_is_refused(scale, value):
    # A caller that ignores or raises NumPy overflow must see the same refusal.
    for overflow in ("ignore", "raise"):
        with np.errstate(over=overflow):
            with pytest.raises(ValueError, match="finite"):
                dsc.dsc_enthalpy(value, **scale)
            for endotherm in dsc.ENDOTHERM:
                with pytest.raises(ValueError, match="finite"):
                    dsc.dsc_apparent_delta_cp(value, endotherm=endotherm, **scale)
            with pytest.raises(ValueError, match="finite"):
                dsc.dsc_specific_heat_flow([1., value], .1)


def test_dsc_reference_values_stay_exact():
    # 24 mW K, 2 mg and 0.5 K/s, then the same event normalized once to 12 W K/g.
    assert dsc.dsc_enthalpy(24, heat_flow_unit="mW", scan_rate_k_s=.5, mass_mg=2) == 24
    assert dsc.dsc_enthalpy(12, heat_flow_unit="W/g", scan_rate_k_s=.5) == 24
    assert dsc.dsc_enthalpy(-12, heat_flow_unit="mW/mg", scan_rate_k_s=.5) == -24
    with pytest.raises(ValueError, match="already"):
        dsc.dsc_enthalpy(12, heat_flow_unit="W/g", scan_rate_k_s=.5, mass_mg=2)
    assert dsc.dsc_apparent_delta_cp(.6, heat_flow_unit="W/g", scan_rate_k_s=.5, endotherm="endo-down") == -1.2
    assert dsc.dsc_enthalpy(1e307, heat_flow_unit="W/g", scan_rate_k_s=.1) == 1e307 / .1


def test_peak_agrees_with_ana_peak_area_01():
    t, q = triangle()
    p = dsc.dsc_peak(t, q, event="melting", endotherm="endo-up", direction="heating")
    ids = [str(i) for i in range(len(t))]
    m = measure_window(t.tolist(), q.tolist(), ids, baseline={"kind": "anchors", "row_ids": ["0", "10"]},
                       polarity="positive", mode="area")
    assert m["area"]["polarity_adjusted"] == pytest.approx(float(p["area"]), rel=1e-12)


def step(cooling=False):
    """Pre 1 + 0.001T, ramp 0.1 per C from 95 to 105, post 2 + 0.001T: onset 95, midpoint 100, endset 105."""
    t = np.arange(60., 141.)
    q = 1 + .001 * t + np.clip((t - 95) * .1, 0, 1)
    return (t[::-1], q[::-1]) if cooling else (t, q)


def tg(t, q, direction, transition):
    n = len(t)
    windows = {"pre": dict(row_start=0, row_end=25), "post": dict(row_start=n - 26, row_end=n - 1)}
    mid = dsc.analyze_dsc_window(t, q, heat_flow_unit="W/g", row_start=0, row_end=n - 1, direction=direction,
                                 reversal_threshold_c=.001, midpoint_windows=windows)["dsc_midpoint"]
    return mid, dsc.dsc_tg_onset_endset(t, q, direction=direction, midpoint=mid,
                                        transition=dict(row_start=transition[0], row_end=transition[1]))


@pytest.mark.parametrize("cooling", [False, True])
def test_onset_midpoint_endset_follow_scan_order(cooling):
    t, q = step(cooling)
    mid, r = tg(t, q, "cooling" if cooling else "heating", (36, 44))
    assert mid["valid"] and mid["midpoint_temperature_c"] == pytest.approx(100) and r["valid"], r
    expected = (105, 95) if cooling else (95, 105)
    assert (r["onset_temperature_c"], r["endset_temperature_c"]) == pytest.approx(expected)
    line = fit_xy(t[36:45].tolist(), q[36:45].tolist())
    assert line["parameters"]["slope"] == pytest.approx(r["transition"]["slope_per_c"], rel=1e-9)
    # Endothermic step on heating and the mirrored one on cooling both give a positive heat-capacity step.
    dcp = dsc.dsc_apparent_delta_cp(mid["step_height"], heat_flow_unit="W/g", scan_rate_k_s=.5,
                                    endotherm="endo-down" if cooling else "endo-up")
    assert dcp == pytest.approx(2)


def test_onset_refusals():
    t, q = step()
    mid, r = tg(t, q, "heating", (27, 33))                 # still on the pre baseline
    assert not r["valid"] and r["onset_temperature_c"] is None and r["reason"]
    with pytest.raises(ValueError, match="between"):
        tg(t, q, "heating", (20, 44))
    with pytest.raises(ValueError, match="at least 4"):
        tg(t, q, "heating", (38, 40))
    assert "valid midpoint" in dsc.dsc_tg_onset_endset(t, q, direction="heating", midpoint=dict(mid, valid=False),
                                                       transition=dict(row_start=36, row_end=44))["reason"]


def logistic(cooling=False, noise=0.):
    """Step 0.5 at 100 C with scale 2 C: slope 1/16, so the inflection tangent meets the flat baselines at 96 and 104."""
    t = np.round(np.arange(60., 140.05, .1) + .03 * (np.arange(801) % 3), 4)
    q = np.round(1 + .5 / (1 + np.exp(-(t - 100) / 2)) + noise * np.random.default_rng(1).normal(size=801), 9)
    return (t[::-1], q[::-1]) if cooling else (t, q)


def inflection(t, q, direction, window=1.):
    n = len(t)
    windows = {"pre": dict(row_start=0, row_end=200), "post": dict(row_start=n - 201, row_end=n - 1)}
    mid = dsc.analyze_dsc_window(t, q, heat_flow_unit="W/g", row_start=0, row_end=n - 1, direction=direction,
                                 reversal_threshold_c=.001, midpoint_windows=windows)["dsc_midpoint"]
    return mid, dsc.dsc_tg_inflection_tangent(t, q, direction=direction, midpoint=mid, window_c=window)


@pytest.mark.parametrize("cooling", [False, True])
def test_inflection_tangent_known_answer(cooling):
    mid, r = inflection(*logistic(cooling), "cooling" if cooling else "heating")
    assert r["valid"] and mid["midpoint_temperature_c"] == pytest.approx(100, abs=1e-3)
    assert (r["onset_temperature_c"], r["endset_temperature_c"]) == pytest.approx((104, 96) if cooling else (96, 104), abs=.1)
    assert r["inflection"]["temperature_c"] == pytest.approx(100, abs=.11) and r["method"] == "dsc_tg_inflection_tangent_v1"
    assert r["smoothing"]["window_c"] == 1 and [w["window_c"] for w in r["sensitivity"]["windows"]] == [.5, 1, 2]
    assert not r["sensitivity"]["noise_sensitive"]
    json.dumps(r, allow_nan=False)


def test_inflection_tangent_flags_noise_and_refuses_ambiguity():
    _, r = inflection(*logistic(noise=.02), "heating")
    assert not r["valid"] or r["sensitivity"]["noise_sensitive"]
    t, q = step()                                                      # straight ramp: every slope is the same
    mid, _ = tg(t, q, "heating", (36, 44))
    flat = dsc.dsc_tg_inflection_tangent(t, q, direction="heating", midpoint=mid, window_c=6.)
    assert not flat["valid"] and "No single" in flat["reason"] and flat["onset_temperature_c"] is None
    assert "valid midpoint" in dsc.dsc_tg_inflection_tangent(t, q, direction="heating", midpoint=None, window_c=1.)["reason"]
    for bad in (dict(window_c=0), dict(window_c=1., polynomial_order=1)):
        with pytest.raises(ValueError):
            dsc.dsc_tg_inflection_tangent(t, q, direction="heating", midpoint=mid, **bad)


def test_cycles_are_numbered_and_short_holds_are_not():
    t = np.r_[np.arange(20., 151, 5), [149.5, 150.2, 149.8], np.arange(145., 14, -5), np.arange(20., 151, 5)]
    named = [c["label"] for c in dsc.dsc_cycles(t, reversal_threshold_c=.1, min_span_c=5) if c["label"]]
    assert named == ["First heating", "First cooling", "Second heating"]
    assert any(c["label"] is None for c in dsc.dsc_cycles(t, reversal_threshold_c=.1, min_span_c=5))
