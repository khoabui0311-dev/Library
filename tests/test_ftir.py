"""FTIR-CORE-01: synthetic known answers, input-order equivalence and refusals."""
from decimal import Decimal
from fractions import Fraction as F
import math

import pytest

import ftir_tools as ft
from ftir_band import FtirBandError, analyze_arbitrary_band, analyze_band
from ftir_ratio import FtirRatioError, band_ratio, conversion_series
from peak_measure import measure_window

TOL = "1e-9"
UNIT = dict(axis_unit="cm^-1", relative_tolerance=TOL)


def triangle(x, center, half, height):
    return max(F(0), height * (1 - F(abs(x - center), half)))


def spectrum(target=2, reference=1, base=F(1, 10)):
    """Target 1700 cm-1 (100 wide) and reference 1200 cm-1 (100 wide) on a constant baseline, 5 cm-1 steps."""
    x = list(range(1000, 2001, 5))
    return x, [base + triangle(v, 1700, 50, target) + triangle(v, 1200, 50, reference) for v in x]


def windows(x, *centers):
    out = []
    for c in centers:
        rows = [ft.ftir_select_rows(x, c - w, c + w, min_points=3)["rows"] for w in (70, 60)]
        out.append({"anchors": rows[0], "band": rows[1]})
    return out


def measure(x, y, *centers, **kw):
    return ft.ftir_measure(x, y, bands=windows(x, *centers), **{"signal_type": "absorbance", **UNIT, **kw})


def value(cell):
    return F(cell["exact"])


def test_triangle_height_2_width_100_has_area_100():
    x, y = spectrum()
    r = measure(x, y, 1700)["bands"][0]
    assert value(r["peak_wavenumber_cm_inv"]) == 1700 and value(r["peak_height"]) == 2 and value(r["signed_area"]) == 100
    assert value(r["baseline_at_peak"]) == F(1, 10) and r["method"] == "ftir_band_two_point_baseline_v1"
    a, b = r["band"]
    ids = [str(i) for i in range(a, b+1)]
    other = measure_window([float(v) for v in x[a:b+1]], [float(v) for v in y[a:b+1]], ids, polarity="positive", mode="area",
                           baseline={"kind": "anchors", "row_ids": [ids[0], ids[-1]]})
    assert other["area"]["signed_increasing_x"] == pytest.approx(100)


def test_file_order_does_not_change_the_physical_result():
    x, y = spectrum(target=F(7, 5), base=F(1, 3))
    up = measure(x, y, 1700, 1200, reference=1)
    down = measure(x[::-1], y[::-1], 1700, 1200, reference=1)
    for u, d in zip(up["bands"], down["bands"]):
        for key in ("peak_wavenumber_cm_inv", "peak_height", "signed_area", "baseline_at_peak"):
            assert u[key] == d[key]
        assert (u["axis_orientation"], d["axis_orientation"]) == ("ascending", "descending")
    assert [r["ratio"] for r in up["ratios"]] == [r["ratio"] for r in down["ratios"]]
    same = ft.ftir_compare(up, down)
    assert all(b["area"]["change"] == 0 and b["position_cm_inv"]["change"] == 0 for b in same["bands"])


def test_constant_or_linear_background_and_display_offset_do_not_change_metrics():
    x, y = spectrum()
    ref = measure(x, y, 1700)["bands"][0]
    for shifted in ([v + 5 for v in y], [v + F(k, 1000) - 1 for k, v in zip(x, y)]):
        r = measure(x, shifted, 1700)["bands"][0]
        assert (r["peak_height"], r["signed_area"]) == (ref["peak_height"], ref["signed_area"])


def test_ratios_match_the_cl24_function_and_refuse_bad_references():
    x, y = spectrum(target=2, reference=1)
    bands = windows(x, 1700, 1200)
    r = measure(x, y, 1700, 1200, reference=1)
    for item in r["ratios"]:
        direct = band_ratio(x, y, target=bands[0], reference=bands[1], quantity=item["quantity"],
                            signal_type="absorbance", **UNIT)
        assert item["ratio"] == direct["ratio"] and value(item["ratio"]) == 2
    for bad in (2, -1, True, "1"):
        with pytest.raises(FtirRatioError) as exc:
            measure(x, y, 1700, 1200, reference=bad)
        assert exc.value.code == "invalid_reference"
    with pytest.raises(FtirRatioError, match="one other band"):
        measure(x, y, 1700, reference=0)
    with pytest.raises(FtirRatioError, match="share baseline rows"):
        measure(x, y, 1700, 1700, reference=1)
    flat = [F(1, 10) + triangle(v, 1700, 50, 2) for v in x]
    with pytest.raises(FtirBandError, match="band 2"):
        measure(x, flat, 1700, 1200, reference=1)


def test_reference_with_zero_signed_area_is_refused():
    # A peak and equal opposite excursions inside the integration limits: height 2, signed area 0.
    x = list(range(100, 260, 10))
    y = [0, 0, -1, 2, -1, 0, 0, 0, 0, 0, 0, 1, 2, 1, 0, 0]
    with pytest.raises(FtirRatioError) as exc:
        ft.ftir_measure(x, y, bands=[{"anchors": [9, 15], "band": [10, 14]}, {"anchors": [0, 6], "band": [1, 5]}],
                        signal_type="absorbance", reference=1, **UNIT)
    assert exc.value.code == "nonpositive_reference"
    zero = [[0, 1, 2, 1, 0, 0, 0, 1, 2, 1, 0], [0, 1, 2, 1, 0, 0, 0, 1, 2, 1, 0]]
    with pytest.raises(FtirRatioError, match="undefined"):
        conversion_series(range(1, 12), zero, times=[0, 1], time_unit="h", target={"anchors": [0, 4], "band": [0, 4]},
                          reference={"anchors": [6, 10], "band": [6, 10]}, signal_type="absorbance", quantity="area",
                          direction="formation", reference_index=0, end_index=1, **UNIT)


def test_signal_types_stay_apart():
    x, y = spectrum()
    pct = ft.ftir_convert_signal(y, from_type="absorbance", to_type="transmittance_percent")
    dip = measure(x, pct["signal"], 1700, signal_type="transmittance_percent")["bands"][0]
    assert dip["feature"] == "dip" and value(dip["peak_height"]) > 0
    back = ft.ftir_convert_signal(pct["signal"], from_type="transmittance_percent", to_type="absorbance")
    assert max(abs(a - b) for a, b in zip(back["signal"], y)) < F(1, 10**14)
    assert float(value(measure(x, back["signal"], 1700)["bands"][0]["signed_area"])) == pytest.approx(100, abs=1e-10)
    with pytest.raises(FtirRatioError, match="absorbance"):
        measure(x, pct["signal"], 1700, 1200, signal_type="transmittance_percent", reference=1)
    with pytest.raises(FtirRatioError, match="Arbitrary"):
        measure(x, y, 1700, 1200, signal_type="arbitrary", polarity="peak", reference=1)
    counts = [1000 * v for v in y]
    r = measure(x, counts, 1700, signal_type="arbitrary", polarity="peak")["bands"][0]
    assert value(r["signed_area"]) == 100_000 and r["method"] == "ftir_arbitrary_band_two_point_baseline_v1"
    down = measure(x, [-v for v in counts], 1700, signal_type="arbitrary", polarity="dip")["bands"][0]
    assert down["peak_height"] == r["peak_height"] and down["feature"] == "dip"
    for kw in ({"signal_type": "arbitrary"}, {"polarity": "peak"}):
        with pytest.raises(FtirBandError, match="polarity"):
            measure(x, counts, 1700, **kw)


def test_conversion_edges():
    over = ft.ftir_convert_signal(["100", "10", "104", "1"], from_type="transmittance_percent", to_type="absorbance")
    assert [float(v) for v in over["signal"]] == pytest.approx([0, 1, -math.log10(1.04), 2])
    assert over["signal"][0] == 0 and over["above_full_scale"] == 1
    for bad in ("0", "-0.1"):
        with pytest.raises(FtirBandError, match="positive transmittance"):
            ft.ftir_convert_signal(["50", bad], from_type="transmittance_percent", to_type="absorbance")
    for value_ in ("400", "-400"):
        with pytest.raises(FtirBandError, match="numerical range"):
            ft.ftir_convert_signal([value_], from_type="absorbance", to_type="transmittance_fraction")
    with pytest.raises(FtirBandError, match="cannot be converted"):
        ft.ftir_convert_signal([1], from_type="arbitrary", to_type="absorbance")
    x = list(range(10))
    with pytest.raises(FtirBandError, match="outside 0..100"):
        analyze_band([v+1 for v in x], [101, 100, 90, 80, 70, 80, 90, 100, 100, 100], anchors=[1, 7], band=[1, 7],
                     signal_type="transmittance_percent", **UNIT)


def test_row_selection_by_wavenumber():
    up = ["1690", "1700.5", "1710", "1720", "1730.25", "1740", "1750"]
    r = ft.ftir_select_rows(up, "1739", "1701", min_points=3)
    assert r["rows"] == [1, 5] and r["points"] == 5 and r["low"]["how"] == "nearest"
    assert ft.ftir_select_rows(up[::-1], 1701, 1739, min_points=3)["rows"] == [1, 5]
    assert ft.ftir_select_rows(up, "1715", "1735.125", min_points=2)["rows"] == [3, 4]  # ties go inward
    assert ft.ftir_select_rows(up, "1685", "1755", min_points=2)["low"]["how"] == "end_half_step"
    for low, high, words in ((1600, 1700, "outside"), (1700, 1700, "equal"), (1709, 1721, "at least 3")):
        with pytest.raises(FtirBandError, match=words):
            ft.ftir_select_rows(up, low, high, min_points=3)
    with pytest.raises(FtirBandError, match="monotonic"):
        ft.ftir_select_rows([1, 2, 2, 3], 1, 3, min_points=2)


def test_normalization_and_before_after():
    x, y = spectrum(target=2, reference=1)
    before = measure(x, y, 1700, 1200, reference=1)
    for quantity, divisor, unit in (("height", 1, "1"), ("area", 50, "cm")):
        n = ft.ftir_normalize([2*v for v in y], measure(x, [2*v for v in y], 1700, 1200, reference=1), quantity=quantity)
        assert n["divisor"] == 2*divisor and n["unit"] == unit and n["signal"] == [v/divisor for v in y]
    with pytest.raises(FtirRatioError, match="reference band"):
        ft.ftir_normalize(y, measure(x, y, 1700), quantity="height")
    # After treatment: target halved, thicker film (x1.5), another grid offset by 0.01 cm-1 and descending.
    x2, y2 = spectrum(target=F(3, 2), reference=F(3, 2))
    x2, y2 = [F(v)+F(1, 100) for v in x2][::-1], y2[::-1]
    c = ft.ftir_compare(before, measure(x2, y2, 1700, 1200, reference=1))
    assert c["bands"][0]["height"]["percent"] == -25 and c["bands"][1]["area"]["percent"] == 50
    assert c["bands"][0]["position_cm_inv"]["within_sampling"] and c["bands"][0]["position_cm_inv"]["change"] == .01
    assert [r["percent"] for r in c["ratios"]] == [-50, -50]
    with pytest.raises(FtirBandError, match="same signal type"):
        ft.ftir_compare(before, measure(x, y, 1700, 1200))
    with pytest.raises(FtirBandError, match="different anchors"):
        ft.ftir_compare(measure(x, y, 1700), measure(x, y, 1720))


def test_nonfinite_and_invalid_inputs_are_refused():
    x, y = spectrum()
    for bad in (float("nan"), float("inf"), "nan", "1e400", None, 1.5):
        with pytest.raises(FtirBandError):
            measure(x, [bad, *y[1:]], 1700)
    # 1e30 high over 1e-30 wide steps stays exact; a ratio beyond binary64 is refused, not returned as inf or 0.
    q = [0, 1, 0, 0, 0, F(1, 10**30), 0]
    r = ft.ftir_measure(range(1, 8), q, bands=[{"anchors": [0, 2], "band": [0, 2]}, {"anchors": [4, 6], "band": [4, 6]}],
                        signal_type="absorbance", reference=1, **UNIT)
    assert r["ratios"][0]["ratio"]["float"] == 1e30
    with pytest.raises(FtirBandError, match="numerical range"):
        ft._finite(F(10)**400, "x")
    with pytest.raises(FtirBandError, match="cm\\^-1"):
        analyze_arbitrary_band(x, y, anchors=[0, 9], band=[0, 9], polarity="peak", axis_unit="um", relative_tolerance=TOL)


@pytest.mark.parametrize("descending", [False, True])
@pytest.mark.parametrize("step", ["0.1", "0.2", "0.25", "1.9284"])
def test_peak_shift_is_compared_exactly_with_the_sampling_step(step, descending):
    def compare(first, second, axis):
        order = slice(None, None, -1) if descending else slice(None)
        a, b = (ft.ftir_measure(axis[order], y[order], bands=[dict(anchors=[0, 4], band=[0, 4])], signal_type="absorbance",
                             relative_tolerance=0, axis_unit="cm^-1") for y in (first, second))
        return ft.ftir_compare(a, b)["bands"][0]["position_cm_inv"]
    axis = [str(Decimal(1000) + i * Decimal(step)) for i in range(5)]
    left, right, far = [0, 2, 1, 0, 0], [0, 1, 2, 0, 0], [0, 1, 0, 2, 0]
    for u, v, sign in ((left, right, 1), (right, left, -1)):
        r = compare(u, v, axis)
        assert r["within_sampling"] is True
        assert r["change"] == sign * float(step) and r["sampling_step"] == float(step)      # values as displayed before
    assert compare(left, left, axis)["within_sampling"] is True
    assert compare(left, far, axis)["within_sampling"] is False and compare(far, left, axis)["within_sampling"] is False


@pytest.mark.parametrize("step", ["0.1", "0.3"])          # as floats, just above and just below the decimal
@pytest.mark.parametrize("excess,within", [("-1e-18", True), ("0", True), ("1e-18", False)])
def test_a_shift_just_over_the_sampling_step_is_not_accepted(step, excess, within):
    def result(y, offset="0"):
        axis = [str(Decimal(1000) + i * Decimal(step) + Decimal(offset)) for i in range(5)]
        return ft.ftir_measure(axis, y, bands=[dict(anchors=[0, 4], band=[0, 4])], signal_type="absorbance",
                               relative_tolerance=0, axis_unit="cm^-1")
    # Equal spacing in both spectra. The displaced axis moves the peak one step plus the excess.
    one, two = result([0, 2, 1, 1, 0]), result([0, 1, 2, 1, 0], excess)
    for u, v in ((one, two), (two, one)):
        r = ft.ftir_compare(u, v)["bands"][0]["position_cm_inv"]
        assert r["sampling_step"] == float(step) and r["within_sampling"] is within
