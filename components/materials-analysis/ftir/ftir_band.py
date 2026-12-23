# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
"""FTIR band height, position and signed area above a two-anchor linear baseline (CL-17).

Two anchor rows bracket the band. The straight line through them is the baseline. Absorbance peaks use
signal minus baseline, transmittance dips baseline minus signal. The extremum is the unique interior observed
row, within a stated relative tie tolerance. The signed area is a trapezoid sum over absolute wavenumber
intervals, so both file orders give the same area. Opposite excursions are reported, never clipped.

Arithmetic is exact. Floats are refused as input: pass decimal text, int, Decimal or Fraction. A result that
has no finite nonzero binary64 value keeps its exact value and carries a warning.
"""
from __future__ import annotations

import re
from decimal import Decimal
from fractions import Fraction

from thermal_linear_peak import linear_peak

BAND_METHOD = "ftir_band_two_point_baseline_v1"
BAND_VERSION = "cl17-band-2"
ARBITRARY_METHOD = "ftir_arbitrary_band_two_point_baseline_v1"
ARBITRARY_VERSION = "ftir-arbitrary-1"
AXIS_UNIT = "cm^-1"
_AXIS_ALIASES = {"cm^-1": AXIS_UNIT, "cm-1": AXIS_UNIT}  # "cm-1" is CL-15's spelling
SIGNAL_SIGN = {"absorbance": 1, "transmittance_fraction": -1, "transmittance_percent": -1}
POLARITY = {"peak": 1, "dip": -1}
_RANGE = {"transmittance_fraction": (0, 1), "transmittance_percent": (0, 100)}
BAND_MAX_POINTS = 200_000
BAND_MAX_TEXT = 64
BAND_MAX_EXPONENT = 30
BAND_MAX_DIGITS = 64          # significant decimal digits (Decimal / text)
MAX_RATIONAL_BITS = 512  # numerator / denominator size for int and Fraction
_LOW = Fraction(1, 10 ** BAND_MAX_EXPONENT)
_HIGH = Fraction(10 ** (BAND_MAX_EXPONENT + 1))
# ASCII digits only: ``\d`` would accept e.g. Arabic-Indic digits.
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", re.ASCII)


class FtirBandError(ValueError):
    """Refusal with an explicit reason; no number is produced."""


def _bounded(q: Fraction, label: str) -> Fraction:
    """One magnitude bound for every input type: 0 or 1e-30 <= |q| < 1e31."""
    if q and not _LOW <= abs(q) < _HIGH:
        raise FtirBandError(f"{label}: magnitude out of range (allowed: 0 or 1e-{BAND_MAX_EXPONENT}"
                            f" <= |value| < 1e{BAND_MAX_EXPONENT + 1})")
    return q


def _exact(value, label: str) -> Fraction:
    """Exact rational from int / decimal text / Decimal / Fraction; never float."""
    if isinstance(value, bool) or isinstance(value, float):
        raise FtirBandError(f"{label}: floats and booleans are refused; pass decimal text")
    if isinstance(value, (int, Fraction)):
        q = Fraction(value)
        if (q.numerator.bit_length() > MAX_RATIONAL_BITS
                or q.denominator.bit_length() > MAX_RATIONAL_BITS):
            raise FtirBandError(f"{label}: magnitude out of range (number too large)")
        return _bounded(q, label)
    if isinstance(value, str):
        text = value.strip()
        if not text or len(text) > BAND_MAX_TEXT or not _NUMBER.fullmatch(text):
            raise FtirBandError(f"{label}: not a finite decimal number (ASCII digits only)")
        value = Decimal(text)
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise FtirBandError(f"{label}: non-finite value")
        if len(value.as_tuple().digits) > BAND_MAX_DIGITS:
            raise FtirBandError(f"{label}: more than {BAND_MAX_DIGITS} significant digits")
        if value and abs(value.adjusted()) > BAND_MAX_EXPONENT:
            raise FtirBandError(f"{label}: magnitude out of range (exponent beyond +/-{BAND_MAX_EXPONENT})")
        return _bounded(Fraction(value), label)
    raise FtirBandError(f"{label}: unsupported type {type(value).__name__}")


def _rows(window, size: int, minimum: int, label: str):
    if (not isinstance(window, (tuple, list)) or len(window) != 2
            or any(type(v) is not int for v in window)):
        raise FtirBandError(f"{label}: needs two integer row indices [first, last]")
    lo, hi = window
    if not 0 <= lo <= hi < size or hi - lo + 1 < minimum:
        raise FtirBandError(f"{label}: invalid row range (needs >= {minimum} rows inside 0..{size - 1})")
    return lo, hi


def _tolerance(value) -> Fraction:
    if value is None:
        raise FtirBandError("relative_tolerance is required (no default)")
    tol = _exact(value, "relative_tolerance")
    if not 0 <= tol < 1:
        raise FtirBandError("relative_tolerance must satisfy 0 <= tol < 1")
    return tol


def _fmt(q: Fraction, name: str, warnings: list) -> dict:
    """Exact string plus a faithful binary64 projection, or ``None`` + warning."""
    exact = f"{q.numerator}/{q.denominator}" if q.denominator != 1 else str(q.numerator)
    try:
        f = float(q)
    except OverflowError:
        f = None
    if f is not None and (f != f or f in (float("inf"), float("-inf")) or (q and f == 0.0)):
        f = None
    if f is None:
        warnings.append(f"{name}: exact value has no finite nonzero binary64 projection; "
                        "float is null, use the exact value")
    return {"exact": exact, "float": f}


def _labels(row_labels, n: int):
    """Physical line numbers: strictly increasing positive ints (JSON-safe)."""
    if isinstance(row_labels, (str, bytes)) or not hasattr(row_labels, "__len__"):
        raise FtirBandError("row_labels must be a sequence of physical line numbers")
    if len(row_labels) != n:
        raise FtirBandError("row_labels must match the number of points")
    labels = list(row_labels)
    if any(type(v) is not int or v < 1 for v in labels):
        raise FtirBandError("row_labels must be positive integer physical line numbers")
    if any(b <= a for a, b in zip(labels, labels[1:])):
        raise FtirBandError("row_labels must be strictly increasing (file order)")
    return labels


def analyze_band(axis, signal, *, anchors, band, signal_type: str, axis_unit: str,
                 relative_tolerance, row_labels=None) -> dict:
    """Return the band result or raise :class:`FtirBandError`.

    ``row_labels`` (optional, same length) are physical line numbers (strictly
    increasing positive ints) echoed for the peak and anchors; they never
    enter the math.
    """
    if not isinstance(axis_unit, str) or axis_unit not in _AXIS_ALIASES:
        raise FtirBandError("explicit wavenumber unit required: cm^-1 (no implicit um conversion)")
    if not isinstance(signal_type, str) or signal_type not in SIGNAL_SIGN:
        raise FtirBandError("explicit signal type required: absorbance, transmittance_fraction "
                            "or transmittance_percent")
    return _measure_band(axis, signal, anchors, band, signal_type, SIGNAL_SIGN[signal_type], relative_tolerance,
                         row_labels, BAND_METHOD, BAND_VERSION)


def analyze_arbitrary_band(axis, signal, *, anchors, band, polarity: str, axis_unit: str,
                           relative_tolerance, row_labels=None) -> dict:
    """The same construction for a signal without a photometric scale. ``polarity`` ("peak" or "dip") is declared."""
    if not isinstance(axis_unit, str) or axis_unit not in _AXIS_ALIASES:
        raise FtirBandError("explicit wavenumber unit required: cm^-1 (no implicit um conversion)")
    if not isinstance(polarity, str) or polarity not in POLARITY:
        raise FtirBandError("arbitrary intensity needs a declared polarity: peak or dip")
    return _measure_band(axis, signal, anchors, band, "arbitrary", POLARITY[polarity], relative_tolerance,
                         row_labels, ARBITRARY_METHOD, ARBITRARY_VERSION)


def _measure_band(axis, signal, anchors, band, signal_type, sign, relative_tolerance, row_labels, method, version):
    tol = _tolerance(relative_tolerance)
    if (isinstance(axis, (str, bytes)) or isinstance(signal, (str, bytes))
            or not hasattr(axis, "__len__") or not hasattr(signal, "__len__")):
        raise FtirBandError("axis and signal must be sequences")
    if len(axis) != len(signal) or len(axis) < 3:
        raise FtirBandError("axis and signal need the same length (>= 3)")
    if len(axis) > BAND_MAX_POINTS:
        raise FtirBandError(f"more than {BAND_MAX_POINTS} points")
    labels = None if row_labels is None else _labels(row_labels, len(axis))
    x = [_exact(v, f"axis[{i}]") for i, v in enumerate(axis)]
    y = [_exact(v, f"signal[{i}]") for i, v in enumerate(signal)]
    if any(v <= 0 for v in x):
        raise FtirBandError("wavenumbers must be positive")
    if signal_type in _RANGE:
        # Conservative: checked over the WHOLE supplied spectrum, not only the
        # anchor/band rows (documented; a scoped warning needs contract approval).
        lo, hi = _RANGE[signal_type]
        if any(not lo <= v <= hi for v in y):
            raise FtirBandError(f"{signal_type} value outside {lo}..{hi} (not clipped, not rescaled)")
    ascending = all(b > a for a, b in zip(x, x[1:]))
    if not (ascending or all(b < a for a, b in zip(x, x[1:]))):
        raise FtirBandError("wavenumber axis must be strictly monotonic (duplicates refused)")
    a, b = _rows(anchors, len(x), 2, "anchors")
    c, d = _rows(band, len(x), 3, "band")
    if not a <= c < d <= b:
        raise FtirBandError("anchors must bracket the entire band")

    try:
        slope, corrected, best, k, area = linear_peak(x, y, a, b, c, d, sign, tol)
    except ValueError as exc:
        raise FtirBandError(str(exc)) from exc
    p = c + k
    warnings: list = []
    out = {
        "method": method,
        "algorithm_version": version,
        "signal_type": signal_type,
        "feature": "peak" if sign == 1 else "dip",
        "axis_unit": AXIS_UNIT,
        "axis_orientation": "ascending" if ascending else "descending",
        "anchors": [a, b],
        "band": [c, d],
        "peak_row": p,
        "peak_wavenumber_cm_inv": _fmt(x[p], "peak_wavenumber_cm_inv", warnings),
        "peak_height": _fmt(best, "peak_height", warnings),
        "signed_area": _fmt(area, "signed_area", warnings),
        "has_negative_residual": any(v < 0 for v in corrected),
        "baseline_slope": _fmt(slope, "baseline_slope", warnings),
        "baseline_intercept_at_anchor_start": _fmt(y[a], "baseline_intercept_at_anchor_start", warnings),
        "tie_relative_tolerance": _fmt(tol, "tie_relative_tolerance", warnings),
        "local_axis_spacing_cm_inv": [
            _fmt(abs(x[p] - x[p - 1]), "local_axis_spacing_cm_inv[0]", warnings),
            _fmt(abs(x[p + 1] - x[p]), "local_axis_spacing_cm_inv[1]", warnings)],
        "caveats": [
            "Observed-row position only: no interpolation; resolution is the local axis spacing.",
            "Operational definition (two-point linear baseline, trapezoid area), not a standard.",
            "Signal types are never converted; no smoothing, clipping or rescaling; no assignment.",
        ],
    }
    out["warnings"] = warnings
    if labels is not None:
        out["row_labels"] = {"peak": labels[p], "anchors": [labels[a], labels[b]]}
    return out
