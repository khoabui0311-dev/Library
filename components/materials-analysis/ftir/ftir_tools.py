# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
"""FTIR workflow steps around the CL-17 band and CL-24 ratio: explicit signal conversion, selection by
wavenumber, several bands in one spectrum, reference-band normalization and before/after comparison.

Nothing is smoothed, interpolated, clipped or assigned to a chemical group. Inputs are never modified.
"""
from __future__ import annotations

from fractions import Fraction
import math

from ftir_band import FtirBandError, _exact, _fmt, analyze_arbitrary_band, analyze_band
from ftir_ratio import QUANTITIES, RATIO_METHOD, RATIO_VERSION, FtirRatioError, _overlap, _ratio_of

SELECT_METHOD = "ftir_nearest_observed_row_v1"
NORMALIZE_METHOD = "ftir_reference_band_normalization_v1"
COMPARE_METHOD = "ftir_band_change_v1"
CONVERSIONS = {
    ("transmittance_percent", "absorbance"): "A = -log10(%T / 100)",
    ("transmittance_fraction", "absorbance"): "A = -log10(T)",
    ("absorbance", "transmittance_percent"): "%T = 100 * 10^(-A)",
    ("absorbance", "transmittance_fraction"): "T = 10^(-A)",
}


def ftir_convert_signal(signal, *, from_type: str, to_type: str) -> dict:
    """Convert a declared transmittance or absorbance signal. The input stays unchanged.

    The logarithm is binary64; each value is returned as the exact decimal of its shortest repr. Transmittance
    above full scale gives a small negative absorbance: it is counted, never clipped. Zero or negative
    transmittance has no absorbance and is refused.
    """
    formula = CONVERSIONS.get((from_type, to_type))
    if formula is None:
        raise FtirBandError(f"no conversion from {from_type} to {to_type}; arbitrary intensity cannot be converted")
    y = [_exact(v, f"signal[{i}]") for i, v in enumerate(signal)]
    scale = 100 if "transmittance_percent" in (from_type, to_type) else 1
    out = []
    for i, v in enumerate(y):
        if to_type == "absorbance":
            if v <= 0:
                raise FtirBandError(f"signal[{i}]: absorbance needs a positive transmittance")
            q = -math.log10(v / scale) if v != scale else 0.
        else:
            try:
                q = scale * 10 ** -float(v)
            except OverflowError:
                q = math.inf
            if not math.isfinite(q) or q <= 0:
                raise FtirBandError(f"signal[{i}]: transmittance is outside the numerical range")
        out.append(Fraction(repr(q)))
    over = sum(v > scale for v in y) if to_type == "absorbance" else sum(v < 0 for v in y)
    return {"signal": out, "signal_type": to_type, "formula": formula, "above_full_scale": over}


def _monotone(axis):
    x = [_exact(v, f"axis[{i}]") for i, v in enumerate(axis)]
    if len(x) < 2 or any(v <= 0 for v in x):
        raise FtirBandError("the axis needs at least two positive wavenumbers")
    up = x[1] > x[0]
    if any(b == a or (b > a) != up for a, b in zip(x, x[1:])):
        raise FtirBandError("wavenumber axis must be strictly monotonic (duplicates refused)")
    return x, up


def ftir_select_rows(axis, low, high, *, min_points: int) -> dict:
    """Zero-based [first, last] rows nearest to two wavenumbers, by the CL-43 rules.

    The bounds may come in either order. An exact midpoint takes the row inside the range. A bound beyond the
    axis is refused unless it lies within half of the end step.
    """
    if type(min_points) is not int or min_points < 1:
        raise FtirBandError("min_points must be a positive integer")
    x, up = _monotone(axis)
    lo, hi = sorted((_exact(low, "wavenumber"), _exact(high, "wavenumber")))
    if lo == hi:
        raise FtirBandError("the two wavenumbers are equal; enter a range")
    n = len(x)
    order = range(n) if up else range(n - 1, -1, -1)
    ends = {"low": order[0], "high": order[-1]}
    inner = {"low": order[1], "high": order[-2]}

    def locate(w, side):
        for end in ("low", "high"):
            edge = x[ends[end]]
            if (w < edge) if end == "low" else (w > edge):
                if 2 * abs(w - edge) <= abs(x[inner[end]] - edge):
                    return ends[end], "end_half_step"
                raise FtirBandError(f"{float(w):g} cm^-1 is outside the measured range "
                                    f"{float(x[ends['low']]):g} to {float(x[ends['high']]):g} cm^-1")
        gap = min(abs(w - v) for v in x)
        hits = [i for i in range(n) if abs(w - x[i]) == gap]
        if len(hits) == 2:
            return (max if side == "low" else min)(hits, key=lambda i: x[i]), "tie_inward"
        return hits[0], "nearest" if gap else "exact"

    a, how_a = locate(lo, "low")
    b, how_b = locate(hi, "high")
    points = sum(x[a] <= v <= x[b] for v in x)
    if points < min_points:
        raise FtirBandError(f"the range {float(lo):g} to {float(hi):g} cm^-1 holds {points} observation(s); "
                            f"at least {min_points} are needed")
    return {"method": SELECT_METHOD, "rows": [min(a, b), max(a, b)], "points": points,
            "low": {"row": a, "how": how_a}, "high": {"row": b, "how": how_b}}


def _finite(q: Fraction, label: str) -> float:
    try:
        v = float(q)
    except OverflowError:
        v = math.inf
    if not math.isfinite(v) or (q and not v):
        raise FtirBandError(f"{label}: the result is outside the numerical range")
    return v


def ftir_measure(axis, signal, *, bands, signal_type: str, relative_tolerance, axis_unit: str,
                 reference: int | None = None, polarity: str | None = None, row_labels=None) -> dict:
    """Measure 1 to 12 bands ``{"anchors", "band"}`` (zero-based rows) in one spectrum.

    With ``reference`` (a band index), height and area ratios to that band follow CL-24: absorbance only,
    anchor ranges apart, positive reference. ``signal_type="arbitrary"`` needs a declared ``polarity``.
    A result that is not finite is refused.
    """
    if not isinstance(bands, (list, tuple)) or not 1 <= len(bands) <= 12:
        raise FtirBandError("select one to twelve bands")
    if reference is not None:
        if type(reference) is not int or not 0 <= reference < len(bands) or len(bands) < 2:
            raise FtirRatioError("invalid_reference", "choose one reference band and at least one other band")
        if signal_type != "absorbance":
            raise FtirRatioError("absorbance_required", "band ratios need absorbance; convert transmittance "
                                                        "explicitly first. Arbitrary intensity is refused")
    if (polarity is not None) != (signal_type == "arbitrary"):
        raise FtirBandError("declare a polarity (peak or dip) for arbitrary intensity only")
    x, y = [_exact(v, "axis") for v in axis], [_exact(v, "signal") for v in signal]
    common = dict(axis_unit=axis_unit, relative_tolerance=relative_tolerance, row_labels=row_labels)
    found, warnings = [], []
    for i, spec in enumerate(bands, 1):
        if not isinstance(spec, dict) or set(spec) != {"anchors", "band"}:
            raise FtirBandError(f"band {i} needs exactly anchors and band")
        try:
            if signal_type == "arbitrary":
                r = analyze_arbitrary_band(x, y, polarity=polarity, **spec, **common)
            else:
                r = analyze_band(x, y, signal_type=signal_type, **spec, **common)
            for key in ("peak_height", "signed_area", "baseline_slope"):
                _finite(Fraction(r[key]["exact"]), key.replace("_", " "))
        except FtirBandError as exc:
            raise FtirBandError(f"band {i}: {exc}") from exc
        r["limits_cm_inv"] = {k: [_fmt(x[j], k, warnings) for j in r[k]] for k in ("anchors", "band")}
        p = r["peak_row"]
        a = r["anchors"][0]
        r["baseline_at_peak"] = _fmt(y[a] + Fraction(r["baseline_slope"]["exact"]) * (x[p] - x[a]),
                                     "baseline_at_peak", warnings)
        if r["has_negative_residual"]:
            warnings.append(f"band {i} crosses its baseline; opposite excursions count with their sign")
        warnings.extend(f"band {i}: {w}" for w in r["warnings"])
        found.append(r)
    ratios = []
    if reference is not None:
        ref = found[reference]
        for i, r in enumerate(found):
            if i == reference:
                continue
            if _overlap(r["anchors"], ref["anchors"]):
                raise FtirRatioError("overlapping_bands", f"band {i+1} and the reference band share baseline rows")
            for quantity in QUANTITIES:
                q = _ratio_of(r, ref, quantity, [])
                _finite(q, f"band {i+1} {quantity} ratio")
                ratios.append({"target": i, "reference": reference, "quantity": quantity,
                               "ratio": _fmt(q, "ratio", warnings), "method": RATIO_METHOD,
                               "algorithm_version": RATIO_VERSION})
    return {"signal_type": signal_type, "polarity": polarity, "reference": reference, "bands": found,
            "ratios": ratios, "warnings": warnings}


def ftir_normalize(signal, measured: dict, *, quantity: str) -> dict:
    """Divide every observation by the height or area of the reference band in ``measured`` (ftir_measure).

    One positive factor per spectrum. The recorded baseline is not subtracted, and ratios do not change.
    """
    if not isinstance(quantity, str) or quantity not in QUANTITIES:
        raise FtirRatioError("invalid_quantity", "quantity must be 'height' or 'area' (explicit, no default)")
    if measured["signal_type"] != "absorbance" or measured["reference"] is None:
        raise FtirRatioError("invalid_reference", "normalization needs an absorbance spectrum with a reference band")
    ref = Fraction(measured["bands"][measured["reference"]][QUANTITIES[quantity]]["exact"])
    if ref <= 0:
        raise FtirRatioError("nonpositive_reference", f"reference {quantity} is not positive")
    out = [_exact(v, f"signal[{i}]") / ref for i, v in enumerate(signal)]
    for i, q in enumerate(out):
        _finite(q, f"normalized signal[{i}]")
    return {"method": NORMALIZE_METHOD, "signal": out, "quantity": quantity, "divisor": ref,
            "unit": "1" if quantity == "height" else "cm"}


def ftir_compare(before: dict, after: dict) -> dict:
    """Changes of band position, height, area and ratio between two ``ftir_measure`` results.

    Both must use the same signal type, reference and band limits; limits may differ by the sampling step.
    ``percent`` is relative to a positive ``before`` value and otherwise null. Heights and areas compare
    amounts only if path length and contact are equal. The ratio removes that factor.
    """
    if (any(before[k] != after[k] for k in ("signal_type", "polarity", "reference"))
            or len(before["bands"]) != len(after["bands"])):
        raise FtirBandError("compare spectra with the same signal type, reference band and number of bands")

    def value(cell):
        return Fraction(cell["exact"])

    def change(u, v, label, percent=True):
        return {"before": _finite(u, label), "after": _finite(v, label), "change": _finite(v - u, label),
                **({"percent": _finite(100 * (v - u) / u, label) if u > 0 else None} if percent else {})}

    bands = []
    for i, (u, v) in enumerate(zip(before["bands"], after["bands"]), 1):
        step = max(value(c) for r in (u, v) for c in r["local_axis_spacing_cm_inv"])
        for key in ("anchors", "band"):
            ends = [sorted(value(c) for c in r["limits_cm_inv"][key]) for r in (u, v)]
            if any(abs(p - q) > step for p, q in zip(*ends)):
                raise FtirBandError(f"band {i} uses different {key} limits in the two spectra")
        position = change(value(u["peak_wavenumber_cm_inv"]), value(v["peak_wavenumber_cm_inv"]), "position", False)
        bands.append({"position_cm_inv": {**position, "sampling_step": float(step),
                                          "within_sampling": abs(position["change"]) <= step},
                      "height": change(value(u["peak_height"]), value(v["peak_height"]), "height"),
                      "area": change(value(u["signed_area"]), value(v["signed_area"]), "area")})
    ratios = [{"target": u["target"], "reference": u["reference"], "quantity": u["quantity"],
               **change(value(u["ratio"]), value(v["ratio"]), "ratio")}
              for u, v in zip(before["ratios"], after["ratios"])]
    return {"method": COMPARE_METHOD, "bands": bands, "ratios": ratios}
