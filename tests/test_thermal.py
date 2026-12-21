"""TGA-CORE-01 and DSC-CORE-01: synthetic known answers and cross-checks against existing Library tools."""
import json
from fractions import Fraction as F

import numpy as np
import pytest

import dsc_tools as dsc
import tga_tools as tga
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


def test_cycles_are_numbered_and_short_holds_are_not():
    t = np.r_[np.arange(20., 151, 5), [149.5, 150.2, 149.8], np.arange(145., 14, -5), np.arange(20., 151, 5)]
    named = [c["label"] for c in dsc.dsc_cycles(t, reversal_threshold_c=.1, min_span_c=5) if c["label"]]
    assert named == ["First heating", "First cooling", "Second heating"]
    assert any(c["label"] is None for c in dsc.dsc_cycles(t, reversal_threshold_c=.1, min_span_c=5))
