# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
"""FTIR absorbance band ratio and band-ratio conversion over spectra on one axis (CL-24).

R = Q_target / Q_reference, where Q is the CL-17 height or signed area of two bands whose anchor ranges do not
overlap. Every band is recomputed from the spectrum. Absorbance only: transmittance is refused, not converted.
Conversion: consumption 1 - R_i / R_ref, formation (R_i - R_start) / (R_end - R_start). Values outside 0..1 are
reported unchanged and flagged.
"""
from __future__ import annotations

from fractions import Fraction

from ftir_band import FtirBandError, _exact, _fmt, analyze_band

RATIO_METHOD = "ftir_band_ratio_v1"
SERIES_METHOD = "ftir_band_ratio_conversion_v1"
RATIO_VERSION = "cl24-ratio-1"
QUANTITIES = {"height": "peak_height", "area": "signed_area"}
DIRECTIONS = ("consumption", "formation")
TIME_UNITS = ("s", "min", "h")
MAX_SPECTRA = 500


class FtirRatioError(FtirBandError):
    """Refusal with an explicit reason and a stable ``code``; no number is produced."""

    def __init__(self, code: str, reason: str) -> None:
        super().__init__(reason)
        self.code = code


def _band_spec(spec, label: str) -> tuple[list, list]:
    if not isinstance(spec, dict) or set(spec) != {"anchors", "band"}:
        raise FtirRatioError("invalid_band_spec", f"{label} must be exactly {{'anchors', 'band'}}")
    return spec["anchors"], spec["band"]


def _overlap(t_anchors, r_anchors) -> bool:
    (a, b), (c, d) = t_anchors, r_anchors
    return not (b < c or d < a)


def _quantity(result: dict, quantity: str) -> Fraction:
    text = result[QUANTITIES[quantity]]["exact"]
    return Fraction(text)


def _analyze(axis, signal, spec, label, common):
    anchors, band = _band_spec(spec, label)
    try:
        return analyze_band(axis, signal, anchors=anchors, band=band, **common)
    except FtirRatioError:
        raise
    except FtirBandError as exc:
        raise FtirRatioError("band_refused", f"{label}: {exc}") from exc


def _check_common(signal_type, quantity):
    if signal_type != "absorbance":
        raise FtirRatioError(
            "absorbance_required",
            "band ratios need absorbance (proportional to concentration); transmittance is refused, "
            "not converted")
    if not isinstance(quantity, str) or quantity not in QUANTITIES:
        raise FtirRatioError("invalid_quantity", "quantity must be 'height' or 'area' (explicit, no default)")


def _ratio_core(axis, signal, target, reference, quantity, common, warnings, label=""):
    t_anchors, _ = _band_spec(target, f"{label}target")
    r_anchors, _ = _band_spec(reference, f"{label}reference")
    # Anchor ranges contain the bands (CL-17 rule), so non-overlap of the anchor
    # ranges guarantees the two baselines and bands share no row.
    if (isinstance(t_anchors, (list, tuple)) and isinstance(r_anchors, (list, tuple))
            and len(t_anchors) == 2 and len(r_anchors) == 2
            and all(type(v) is int for v in (*t_anchors, *r_anchors))
            and _overlap(t_anchors, r_anchors)):
        raise FtirRatioError("overlapping_bands", "target and reference anchor ranges overlap")
    t = _analyze(axis, signal, target, f"{label}target", common)
    r = _analyze(axis, signal, reference, f"{label}reference", common)
    return _ratio_of(t, r, quantity, warnings, label), t, r


def _ratio_of(t, r, quantity, warnings, label=""):
    qt, qr = _quantity(t, quantity), _quantity(r, quantity)
    if qr <= 0:
        raise FtirRatioError("nonpositive_reference", f"{label}reference {quantity} is not positive")
    if qt < 0:
        warnings.append(f"{label}target {quantity} is negative (baseline above the band); reported, not clipped")
    if t["has_negative_residual"] or r["has_negative_residual"]:
        warnings.append(f"{label}a band has negative baseline-corrected residuals (see CL-17)")
    return qt / qr


def band_ratio(axis, signal, *, target, reference, signal_type: str, axis_unit: str,
               relative_tolerance, quantity: str) -> dict:
    """``Q_target / Q_reference`` for one absorbance spectrum; raises :class:`FtirRatioError`."""
    _check_common(signal_type, quantity)
    common = dict(signal_type=signal_type, axis_unit=axis_unit, relative_tolerance=relative_tolerance)
    warnings: list = []
    ratio, t, r = _ratio_core(axis, signal, target, reference, quantity, common, warnings)
    return {
        "method": RATIO_METHOD,
        "algorithm_version": RATIO_VERSION,
        "quantity": quantity,
        "ratio": _fmt(ratio, "ratio", warnings),
        "target": t,
        "reference": r,
        "warnings": warnings,
        "caveats": [
            "Ratio of two operational CL-17 band quantities; no chemical assignment is made.",
            "Absorbance only; proportionality to concentration assumes Beer-Lambert behaviour.",
        ],
    }


def _times(times, n: int) -> list[Fraction]:
    if isinstance(times, (str, bytes)) or not isinstance(times, (list, tuple)) or len(times) != n:
        raise FtirRatioError("invalid_times", "times must be a list with one value per spectrum")
    try:
        out = [_exact(v, f"times[{i}]") for i, v in enumerate(times)]
    except FtirBandError as exc:
        raise FtirRatioError("invalid_times", str(exc)) from exc
    if any(b <= a for a, b in zip(out, out[1:])):
        raise FtirRatioError("invalid_times", "times must be strictly increasing")
    return out


def _index(value, n: int, label: str) -> int:
    if type(value) is not int or not 0 <= value < n:
        raise FtirRatioError("invalid_index", f"{label} must be an integer spectrum index in 0..{n - 1}")
    return value


def conversion_series(axis, signals, *, times, time_unit: str, target, reference, signal_type: str,
                      axis_unit: str, relative_tolerance, quantity: str, direction: str,
                      reference_index, end_index=None) -> dict:
    """Band-ratio conversion over spectra sharing one axis; raises :class:`FtirRatioError`.

    ``direction='consumption'`` uses ``reference_index`` (R_ref) and refuses
    ``end_index``; ``'formation'`` uses ``reference_index`` as the start and
    requires ``end_index``.
    """
    _check_common(signal_type, quantity)
    if not isinstance(direction, str) or direction not in DIRECTIONS:
        raise FtirRatioError("invalid_direction", "direction must be 'consumption' or 'formation'")
    if not isinstance(time_unit, str) or time_unit not in TIME_UNITS:
        raise FtirRatioError("invalid_time_unit", f"time_unit must be one of {TIME_UNITS} (explicit)")
    if isinstance(signals, (str, bytes)) or not isinstance(signals, (list, tuple)) or not 2 <= len(signals) <= MAX_SPECTRA:
        raise FtirRatioError("invalid_series", f"signals must be a list of 2..{MAX_SPECTRA} spectra")
    n = len(signals)
    ts = _times(times, n)
    ref = _index(reference_index, n, "reference_index")
    if direction == "consumption":
        if end_index is not None:
            raise FtirRatioError("unexpected_end_index", "end_index is only used for direction='formation'")
        end = None
    else:
        end = _index(end_index, n, "end_index")
        if end == ref:
            raise FtirRatioError("invalid_index", "end_index must differ from reference_index")

    common = dict(signal_type=signal_type, axis_unit=axis_unit, relative_tolerance=relative_tolerance)
    warnings: list = []
    ratios, rows = [], []
    for i, sig in enumerate(signals):
        # One axis object for every spectrum: identical grid by construction.
        rt, t, r = _ratio_core(axis, sig, target, reference, quantity, common, warnings, f"spectrum[{i}] ")
        ratios.append(rt)
        rows.append({"peak_wavenumber_target": t["peak_wavenumber_cm_inv"],
                     "peak_wavenumber_reference": r["peak_wavenumber_cm_inv"]})

    if direction == "consumption":
        denom = ratios[ref]
        if denom == 0:
            raise FtirRatioError("zero_reference_ratio", "reference ratio is zero; conversion undefined")
        alphas = [1 - q / denom for q in ratios]
    else:
        denom = ratios[end] - ratios[ref]
        if denom == 0:
            raise FtirRatioError("zero_ratio_change", "end and start ratios are equal; conversion undefined")
        alphas = [(q - ratios[ref]) / denom for q in ratios]

    out_rows = []
    outside = []
    for i, (tm, q, a, extra) in enumerate(zip(ts, ratios, alphas, rows)):
        if not 0 <= a <= 1:
            outside.append(i)
        out_rows.append({
            "index": i,
            "time": _fmt(tm, f"time[{i}]", warnings),
            "ratio": _fmt(q, f"ratio[{i}]", warnings),
            "conversion": _fmt(a, f"conversion[{i}]", warnings),
            **extra,
        })
    if outside:
        warnings.append(f"conversion outside [0, 1] at indices {outside}; reported unchanged, not clipped")
    return {
        "method": SERIES_METHOD,
        "algorithm_version": RATIO_VERSION,
        "quantity": quantity,
        "direction": direction,
        "time_unit": time_unit,
        "reference_index": ref,
        "end_index": end,
        "definition": ("alpha = 1 - R_i / R_ref" if direction == "consumption"
                       else "alpha = (R_i - R_start) / (R_end - R_start)"),
        "rows": out_rows,
        "indices_outside_unit_interval": outside,
        "warnings": warnings,
        "caveats": [
            "Operational band-ratio conversion; no chemical assignment, kinetic model or rate constant.",
            "All spectra share one wavenumber axis; no resampling or interpolation is done.",
            "Absorbance only; Beer-Lambert proportionality and a stable reference band are assumptions.",
        ],
    }
