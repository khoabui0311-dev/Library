# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
import math
from numbers import Real

import numpy as np
from scipy.optimize import brentq
from rel_decay import conditional_relaxation


THRESHOLDS = {"one_over_e": (1/math.e, "1/e"),
              "two_over_e": (2/math.e, "2/e"),
              "half": (.5, "1/2"),
              "ten_percent": (.1, "1/10")}


def _blank(status, reason=None):
    return {"status": status, "reason": reason, "elapsed_interval_s": None,
            "crossing_time_s": None, "bracket_raw_indices": None,
            "bracket_time_s": None, "bracket_modulus_mpa": None}


def _finite(v):
    try:
        return type(v) in (float, int) and math.isfinite(v)
    except OverflowError:
        return False


def retained(revision):
    time, modulus, mask = (revision[k] for k in ("time_s", "modulus_mpa", "mask"))
    if not (len(time) == len(modulus) == len(mask)):
        raise ValueError("Pinned observation lengths disagree")
    indices = [i for i, keep in enumerate(mask) if keep]
    if len(indices) < 2:
        raise ValueError("At least two retained observations are required")
    t, g = [time[i] for i in indices], [modulus[i] for i in indices]
    if (not all(_finite(v) and v >= 0 for v in t)
            or not all(_finite(v) and v > 0 for v in g)
            or any(b <= a for a,b in zip(t,t[1:]))):
        raise ValueError("Retained time must be finite, nonnegative and increasing; modulus finite and positive")
    # Compressed imports may have removed excluded workbook rows already.
    if "raw_indices" in revision:
        validate_indices(revision["raw_indices"], len(time))
        indices = [int(revision["raw_indices"][i]) for i in indices]
    return indices, t, g


def validate_indices(indices, count):
    if (len(indices) != count or count < 2
            or any(isinstance(i, bool) or not isinstance(i, (int, np.integer)) or i < 0 for i in indices)
            or any(b <= a for a, b in zip(indices, indices[1:]))):
        raise ValueError("Expected matching, strictly increasing original row indices")


def _real_numbers(values):
    """Text, bytes, booleans, decimals, dates and durations are not measurements, even if float() accepts them."""
    kind = getattr(getattr(values, "dtype", None), "kind", None)
    if isinstance(values, np.ndarray) and kind in "iuf":
        return True
    # Conversion to object turns nanosecond dates and durations into integers,
    # and NumPy registers its timedelta64 scalar as an integer.
    return kind not in ("M", "m") and all(
        isinstance(v, Real) and not isinstance(v, (bool, np.timedelta64)) for v in np.asarray(values, dtype=object).ravel())


def _observations(t, g=None):
    """Why a standalone series has no defined interval, or None."""
    try:
        if not _real_numbers(t) or (g is not None and not _real_numbers(g)):
            return "Time and modulus must be numeric"
        times = np.asarray(t, dtype=float)
        moduli = times if g is None else np.asarray(g, dtype=float)
    except (TypeError, ValueError, OverflowError):
        return "Time and modulus must be numeric"
    if times.ndim != 1 or moduli.shape != times.shape:
        return "Time and modulus must be matching vectors"
    if not np.all(np.isfinite(times)) or np.any(times < 0):
        return "Time must be finite and nonnegative"
    if np.any(np.diff(times) <= 0):
        return "Time must be strictly increasing without repeated values"
    if g is not None and (not np.all(np.isfinite(moduli)) or np.any(moduli <= 0)):
        return "Modulus must be finite and positive"
    return None


def observed_crossing(indices, t, g, fraction):
    validate_indices(indices, len(t))
    if len(g) != len(t):
        raise ValueError("Time and modulus must be matching vectors")
    # Withhold rather than drop or reorder rows, as for the other statuses.
    invalid = _observations(t, g)
    if invalid:
        return _blank("invalid_observations", invalid)
    target = g[0]*fraction
    if not math.isfinite(target) or not 0 < target < g[0]:
        return _blank("invalid_observations", "Threshold outside numeric range")
    below = [v <= target for v in g]
    crossings = [i for i in range(len(g)-1) if not below[i] and below[i+1]]
    if not crossings:
        return _blank("not_reached", "No retained observation reaches threshold")
    i = crossings[0]
    if len(crossings) != 1 or not all(below[i+1:]):
        return _blank("ambiguous", "Multiple crossings or a rebound above threshold")
    bracket = {"bracket_raw_indices":[indices[i],indices[i+1]],
               "bracket_time_s":[t[i],t[i+1]],"bracket_modulus_mpa":[g[i],g[i+1]]}
    if indices[i+1] != indices[i]+1:
        return _blank("masked_bracket", "Crossing bracket spans excluded original rows") | bracket
    # Positive differences avoid a product of large modulus and time.
    weight = (g[i]-target)/(g[i]-g[i+1])
    cross = t[i]+weight*(t[i+1]-t[i])
    # Use the measured bracket offset directly instead of subtracting a
    # potentially large reference from a rounded absolute crossing time.
    interval = (t[i]-t[0])+weight*(t[i+1]-t[i])
    if not math.isfinite(cross) or not math.isfinite(interval) or interval <= 0:
        return _blank("invalid_observations", "Crossing interval outside numeric range") | bracket
    return _blank("observed_interpolation") | bracket | {
        "elapsed_interval_s":interval,"crossing_time_s":cross}


def model_crossing(model, params, t, fraction, indices, plateau, intrinsic):
    """Bounded whole-model root after the caller verifies fit and reference.

    t and indices are the retained times and original indices. plateau is
    G_inf / G_ref. Return the diagnostic, selected intrinsic tau and plateau.
    """
    validate_indices(indices, len(t))
    invalid = _observations(t)
    if invalid:
        return _blank("invalid_observations", invalid), intrinsic, plateau
    ref_t = t[0]
    if plateau >= fraction:
        return _blank("plateau_at_or_above_threshold", "Verified model has no finite threshold crossing"),intrinsic,plateau
    duration=t[-1]-ref_t
    def eval_at_offset(offset):
        with np.errstate(over="ignore", under="ignore", invalid="ignore", divide="ignore"):
            y=float(conditional_relaxation(model, np.array([ref_t+offset]), params, ref_t)[0])
        value=plateau+(1-plateau)*y-fraction
        if not math.isfinite(value):
            raise ValueError("Nonfinite normalized model evaluation")
        return value
    try:
        start,end=eval_at_offset(0),eval_at_offset(duration)
        if start <= 0:
            raise ValueError("Model reference must exceed threshold")
        if end > 0:
            return _blank("not_reached_in_retained_span", "Model threshold is outside retained time span"),intrinsic,plateau
        interval=duration if end==0 else float(brentq(eval_at_offset,0,duration,
                             xtol=np.nextafter(0.,1.),rtol=4*np.finfo(float).eps,maxiter=200))
        cross=ref_t+interval
        if not (math.isfinite(cross) and 0 < interval <= duration and t[0] <= cross <= t[-1]):
            raise ValueError("Model root outside retained span")
        # With a large elapsed-time origin, the evaluated time can jump at
        # floating-point resolution. Do not report an unresolved root.
        if abs(eval_at_offset(interval)) > 1e-8:
            raise ValueError("Model root is not numerically resolved")
        j=int(np.searchsorted(t,cross))
        gap=0 < j < len(t) and t[j]!=cross and indices[j]!=indices[j-1]+1
        return _blank("model_in_masked_gap" if gap else "model_within_retained_span",
                      "Model root lies between nonconsecutive retained rows" if gap else None) | {
                    "elapsed_interval_s":interval,"crossing_time_s":cross},intrinsic,plateau
    except (ValueError,RuntimeError,OverflowError,FloatingPointError) as exc:
        return _blank("model_numeric_unavailable",str(exc)[:250]),intrinsic,plateau
