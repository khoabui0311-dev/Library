"""Oscillatory shear sweeps. See SOURCE.json for VitriFit provenance."""
from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
import math
from numbers import Integral

import numpy as np

from rheo_compatibility import _finite, assess_lvr_compatibility, screen_frequency_points

_MODULUS = {"Pa": 1., "kPa": 1e3, "MPa": 1e6}
_FREQUENCY = {"Hz": 2 * math.pi, "rad/s": 1.}
_AMPLITUDE = {"%": 1., "fraction": 100., **_MODULUS}


def _row_ids(values):
    rows = list(values)
    if (any(isinstance(i, bool) or not isinstance(i, Integral) or i < 1 for i in rows)
            or len(set(rows)) != len(rows)):
        raise ValueError("Source rows must be unique positive integers")
    return [int(i) for i in rows]


def _require_finite(*values):
    if any(not np.all(np.isfinite(v)) for v in values):
        raise ValueError("Nonfinite calculated result. Check magnitudes and units.")


def _require_nonzero(values):
    if np.any(values == 0):
        raise ValueError("Calculated result underflowed to zero. Check magnitudes and units.")


def _scale(values, factor):
    """Apply a unit factor. Powers of ten act on the written decimal value.

    Binary 0.29*100 is 28.999999999999996. The decimal product is 29, so the
    same measurement in % or fraction, or in Pa, kPa or MPa, stays the same.
    """
    if factor in (1e2, 1e3, 1e6):
        places = round(math.log10(factor))
        return np.array([float(Decimal(repr(v)).scaleb(places)) for v in values.tolist()], float)
    return values * factor


def _written(value):
    return Fraction(repr(float(value)))


def _exceeds(values, reference, fraction):
    """|value - median(reference)| > fraction*median, exact for the written decimals.

    Floats decide everything outside a narrow band around the threshold.
    """
    deviation = np.abs(values/np.median(reference) - 1)
    result = deviation > fraction
    ordered, n = np.sort(reference), len(reference)
    median = (_written(ordered[(n-1)//2]) + _written(ordered[n//2])) / 2
    for i in np.flatnonzero(np.abs(deviation - fraction) < 1e-9):
        result[i] = abs(_written(values[i]) - median) > median*_written(fraction)
    return result


def _prepare(axis, storage, loss, source_rows, excluded_rows, minimum):
    """Sort copies for analysis, retaining source IDs and excluded intervals."""
    columns = [list(axis), list(storage)]
    if loss is not None:
        columns.append(list(loss))
    n = len(columns[0])
    rows = list(range(1, n+1)) if source_rows is None else _row_ids(source_rows)
    if len(rows) != n or any(len(c) != n for c in columns):
        raise ValueError("All vectors and source rows must have the same length")
    excluded = set(_row_ids(excluded_rows))
    if not excluded.issubset(rows):
        raise ValueError("Excluded rows must belong to this sweep")
    keep = [i for i, row in enumerate(rows) if row not in excluded]
    if len(keep) < minimum:
        raise ValueError(f"Need at least {minimum} included observations")
    if any(not _finite(c[i]) for i in keep for c in columns):
        raise ValueError("Every included observation must be finite numeric data")
    x, gp, *other = (np.array([c[i] for i in keep], float) for c in columns)
    if (np.any(x <= 0) or len(np.unique(x)) != len(x)
            or np.any(gp <= 0) or (other and np.any(other[0] < 0))):
        raise ValueError("Require unique positive coordinates, G′ > 0 and G″ >= 0")
    order = np.argsort(x)
    ids = [rows[keep[i]] for i in order]
    x = x[order]
    # Block a bracket if it spans a source gap OR an omitted coordinate.
    # This second guard matters for a sweep acquired out of order.
    ranks = {r: i for i, r in enumerate(sorted(ids))}
    blocked = {i for i, (a, b) in enumerate(zip(ids, ids[1:]))
               if abs(a - b) != abs(ranks[a] - ranks[b])}
    for i, row in enumerate(rows):
        if row not in excluded:
            continue
        if _finite(columns[0][i]):
            j = int(np.searchsorted(x, columns[0][i]))
            if 0 < j < len(x):
                blocked.add(j-1)
    return x, gp[order], other[0][order] if other else None, ids, blocked


def _signals(x, gp, gpp, ids, blocked, x_unit, modulus_unit, scale):
    if modulus_unit not in _MODULUS:
        raise ValueError("modulus_unit must be Pa, kPa or MPa")
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        x = _scale(x, scale)
        gp = _scale(gp, _MODULUS[modulus_unit])
        if gpp is None:
            _require_finite(x, gp)
            return x, gp, None, {"source_rows": ids, "x": x.tolist(), "x_unit": x_unit,
                                 "masked_brackets": [ids[i:i+2] for i in sorted(blocked)],
                                 "storage_modulus_pa": gp.tolist()}
        gpp = _scale(gpp, _MODULUS[modulus_unit])
        magnitude = np.hypot(gp, gpp)
        tan = gpp/gp
    _require_finite(x, gp, gpp, magnitude, tan)
    _require_nonzero(tan[gpp > 0])
    if np.any(np.diff(x) <= 0):
        raise ValueError("Distinct coordinates required after conversion")
    return x, gp, gpp, {
        "source_rows": ids, "x": x.tolist(), "x_unit": x_unit,
        "masked_brackets": [ids[i:i+2] for i in sorted(blocked)],
        "storage_modulus_pa": gp.tolist(), "loss_modulus_pa": gpp.tolist(),
        "tan_delta": tan.tolist(), "complex_modulus_pa": magnitude.tolist(),
    }


def analyze_frequency_sweep(frequency, storage_modulus, loss_modulus, *,
                            frequency_unit="Hz", modulus_unit="Pa",
                            source_rows=None, excluded_rows=()):
    """Interpolate G′−G″ linearly in log(ω) only inside observed brackets."""
    if loss_modulus is None:
        raise ValueError("Loss modulus is required")
    if frequency_unit not in _FREQUENCY:
        raise ValueError("frequency_unit must be Hz or rad/s")
    data = _prepare(frequency, storage_modulus, loss_modulus, source_rows, excluded_rows, 2)
    _, _, _, ids, blocked = data
    omega, gp, gpp, result = _signals(*data, "rad/s", modulus_unit, _FREQUENCY[frequency_unit])
    hz = omega / (2 * math.pi)
    with np.errstate(over="ignore"):
        eta = np.asarray(result["complex_modulus_pa"]) / omega
    _require_finite(hz, eta)
    _require_nonzero(eta)
    if np.any(hz <= 0):
        raise ValueError("Frequency in Hz underflowed")
    difference = gp - gpp
    log_omega = np.log(omega)
    crossings = []
    for i, delta in enumerate(difference):
        if delta == 0:
            value = float(omega[i])
            kind, rows = "observed", [ids[i]]
        elif (i + 1 < len(ids) and i not in blocked and
              (delta < 0 < difference[i+1] or delta > 0 > difference[i+1])):
            magnitude = max(abs(delta), abs(difference[i+1]))
            left = abs(delta) / magnitude
            right = abs(difference[i+1]) / magnitude
            fraction = left / (left + right)
            value = float(np.exp(log_omega[i] + fraction*(log_omega[i+1]-log_omega[i])))
            _require_finite(value)
            value = min(float(omega[i+1]), max(float(omega[i]), value))
            kind, rows = "interpolated", ids[i:i+2]
        else:
            continue
        crossings.append(dict(kind=kind, source_rows=rows, angular_frequency_rad_s=value,
                              frequency_hz=value/(2 * math.pi)))
    return {
        **result, "frequency_hz": hz.tolist(), "angular_frequency_rad_s": omega.tolist(),
        "complex_viscosity_pa_s": eta.tolist(), "crossovers": crossings,
        "crossover_angular_frequency_rad_s": [c["angular_frequency_rad_s"] for c in crossings],
        "crossover_frequency_hz": [c["frequency_hz"] for c in crossings],
        "warning": "Only measured equalities and bracketed crossings are reported. "
                   "Check oscillatory linearity, instrument limits and specimen state.",
    }


def analyze_amplitude_sweep(amplitude, storage_modulus, loss_modulus=None, *,
                            amplitude_unit="%", modulus_unit="Pa", source_rows=None,
                            excluded_rows=(), plateau_start_row=None, plateau_end_row=None,
                            plateau_points=5, departure_fraction=0.05, max_plateau_cv=0.03,
                            quality_flags=()):
    """Screen the selected G′ reference against larger measured amplitudes.

    Select an inclusive interval by original row IDs, or the lowest
    plateau_points by amplitude. A stress amplitude never implies a strain.
    """
    if amplitude_unit not in _AMPLITUDE:
        raise ValueError("Choose strain (% or fraction) or stress (Pa, kPa or MPa)")
    if any(not _finite(v) or not 0 < v < 1 for v in (departure_fraction, max_plateau_cv)):
        raise ValueError("departure_fraction and max_plateau_cv must be in (0,1)")
    if not isinstance(plateau_points, Integral) or isinstance(plateau_points, bool) or plateau_points < 3:
        raise ValueError("plateau_points must be an integer >=3")
    if isinstance(quality_flags, str) or any(not isinstance(s, str) or not s.strip() for s in quality_flags):
        raise ValueError("Use a list of nonempty quality flags")
    unit = "Pa" if amplitude_unit in _MODULUS else "%"
    data = _prepare(amplitude, storage_modulus, loss_modulus, source_rows, excluded_rows, 1)
    _, _, _, ids, blocked = data
    x, g, _, signals = _signals(*data, unit, modulus_unit, _AMPLITUDE[amplitude_unit])
    if plateau_start_row is None and plateau_end_row is None:
        indices = list(range(min(plateau_points, len(x))))
    else:
        if (plateau_start_row is None or plateau_end_row is None
                or any(not isinstance(r, Integral) or isinstance(r, bool) or r < 1
                       for r in (plateau_start_row, plateau_end_row))
                or plateau_start_row > plateau_end_row):
            raise ValueError("Choose both reference bounds in source row order")
        indices = [i for i, row in enumerate(ids) if plateau_start_row <= row <= plateau_end_row]
    result = {
        **signals, "status": "indeterminate", "plateau_modulus_pa": None, "plateau_cv": None,
        "plateau_source_rows": [ids[i] for i in indices], "quality_flags": list(quality_flags),
        "departure_fraction": float(departure_fraction), "max_plateau_cv": float(max_plateau_cv),
        "first_departure_amplitude": None, "highest_measured_in_range_amplitude": None,
        "warning": "Oscillatory LVR screening depends on frequency, temperature, geometry "
                   "and specimen state. It cannot certify step-strain linearity.",
    }
    if unit == "%":
        result.update(plateau_strain_range_percent=None, first_departure_strain_percent=None,
                      highest_measured_in_range_strain_percent=None)

    def indeterminate(message):
        result["warning"] = message + " " + result["warning"]
        return result

    if len(indices) < 3 or indices[-1] == len(x)-1:
        return indeterminate("Select at least three reference points and leave higher test amplitudes.")
    start, end = indices[0], indices[-1]
    if (len(indices) != end-start+1 or
            (plateau_start_row is not None and
             (plateau_start_row not in ids or plateau_end_row not in ids))):
        return indeterminate("Reference is incomplete or discontinuous.")
    reference = g[start:end+1]
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        baseline = float(np.median(reference))
        cv = float(np.std(reference, ddof=1) / baseline)
        _require_finite(baseline, cv, g[start:] / baseline)
        departed = _exceeds(g[start:], reference, departure_fraction)
    result.update(plateau_modulus_pa=baseline, plateau_cv=cv,
                  plateau_amplitude_range=[float(x[start]), float(x[end])])
    if unit == "%":
        result["plateau_strain_range_percent"] = result["plateau_amplitude_range"]
    # With explicit acquisition identities we can detect a reversal.
    # Preserve the legacy unordered two-vector API for unlabelled pairs.
    if source_rows is not None and ids != sorted(ids) and ids != sorted(ids, reverse=True):
        return indeterminate("Acquisition direction changed. Select a single monotone sweep.")
    if quality_flags:
        return indeterminate("Resolve flagged evidence before screening: " + ", ".join(quality_flags) + ".")
    if cv > max_plateau_cv or np.any(departed[:len(indices)]):
        return indeterminate("Unstable reference. Check noise, drift and plateau selection.")
    departure = np.flatnonzero(departed[len(indices):])
    first = int(departure[0] + end + 1) if len(departure) else None
    last = first-1 if first is not None else len(x)-1
    if any(start <= i < (first if first is not None else last) for i in blocked):
        return indeterminate("A gap interrupts the reference or departure search.")
    result["status"] = "departure_detected" if first is not None else "no_departure_in_measured_range"
    result["first_departure_amplitude"] = float(x[first]) if first is not None else None
    result["highest_measured_in_range_amplitude"] = float(x[last])
    if unit == "%":
        result["first_departure_strain_percent"] = result["first_departure_amplitude"]
        result["highest_measured_in_range_strain_percent"] = float(x[last])
    return result


def assess_oscillatory_lvr(strain_percent, storage_modulus_pa, *,
                           plateau_points=5, departure_fraction=0.05, max_plateau_cv=0.03):
    """Preserve the original two-vector strain-screening API."""
    if len(strain_percent) < 4 or (isinstance(plateau_points, Integral)
                                  and plateau_points >= len(strain_percent)):
        raise ValueError("Need >=4 pairs and a reference leaving test points")
    return analyze_amplitude_sweep(strain_percent, storage_modulus_pa, plateau_points=plateau_points,
                                   departure_fraction=departure_fraction, max_plateau_cv=max_plateau_cv)
