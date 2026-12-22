# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
"""DSC glass transition, thermal events, enthalpy and thermal cycles from explicit user selections.

* Midpoint: ``dsc_midpoint_half_step_height_v1`` (approved, unchanged).
* Onset and endset: ``dsc_tg_two_tangent_onset_endset_v1``. A least-squares line through a USER-SELECTED
  transition window is intersected with the extrapolated pre baseline (onset) and post baseline (endset).
  Onset is the first in scan order, so on cooling it is the higher temperature. Operational definition.
* Onset and endset, second method: ``dsc_tg_inflection_tangent_v1``. Same intersections, with the tangent at the
  steepest point between the baselines. Slopes come from a local quadratic of declared window, always returned
  with a comparison of the 0.5, 1 and 2 C windows. Neither method claims ASTM E1356 or ISO 11357-2 conformity.
* Events: ``dsc_endpoint_baseline_peak_v1``, the unique interior observed extremum above a straight line
  through the two window endpoints, with the signed trapezoid area over |dT|. The user identifies the event.
* Enthalpy: area / scan speed (and / mass for total heat flow). Endothermic is positive.

Temperatures in deg C, heat flow in mW or W/g, scan speed in K/s, mass in mg. Heat flow is never
smoothed except to locate and draw the inflection tangent. No thermal-lag or calibration correction, no automatic
event assignment. DSC Tg is not the DMA alpha-relaxation temperature.
"""
from __future__ import annotations

from fractions import Fraction
import math

import numpy as np

from dsc_midpoint import MIDPOINT_METHOD, analyze_dsc_window
from thermal_linear_peak import linear_peak
from thermal_local_quadratic import (
    COMPARE_WINDOWS_C, MAX_SHIFT_C, POLYNOMIAL_ORDER, SUGGESTED_WINDOW_C, local_quadratic, smoothing_record,
    smoothing_window, window_shift,
)
from thermal_segments import MIN_WINDOW_POINTS, SEGMENTER_VERSION, _fit_line, propose_segments

__all__ = ['ENDOTHERM', 'EVENTS', 'MIDPOINT_METHOD', 'MIN_WINDOW_POINTS', 'SEGMENTER_VERSION', 'SUGGESTED_WINDOW_C',
           'TG_INFLECTION_METHOD', 'TG_TANGENT_METHOD',
           'analyze_dsc_window', 'dsc_apparent_delta_cp', 'dsc_cycles', 'dsc_enthalpy', 'dsc_peak',
           'dsc_specific_heat_flow', 'dsc_tg_inflection_tangent', 'dsc_tg_onset_endset', 'linear_peak',
           'propose_segments', 'specific_divisor']

TG_TANGENT_METHOD = "dsc_tg_two_tangent_onset_endset_v1"
TG_INFLECTION_METHOD = "dsc_tg_inflection_tangent_v1"
PEAK_METHOD = "dsc_endpoint_baseline_peak_v1"
CYCLE_METHOD = "dsc_cycle_order_v1"
ENDOTHERM = {"endo-up": 1, "endo-down": -1}
# Sign of the event in the endothermic-positive convention.
EVENTS = {"melting": 1, "crystallization": -1, "cold_crystallization": -1}
PEAK_TIE = Fraction(1, 10**12)
_ORDINALS = ("First", "Second", "Third", "Fourth", "Fifth", "Sixth")


def _positive_number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be a positive finite number")
    return float(value)


def _finite(value, name):
    """The value as a float. NaN, infinity and values beyond the float range are refused."""
    try:
        number = float(value)
    except OverflowError:
        number = math.inf
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite. Check magnitudes and units.")
    return number


def _orientation(endotherm):
    if not isinstance(endotherm, str) or endotherm not in ENDOTHERM:
        raise ValueError("Declare the endothermic direction as 'endo-up' or 'endo-down'")
    return ENDOTHERM[endotherm]


def specific_divisor(heat_flow_unit, scan_rate_k_s, mass_mg=None):
    """Divide a mW (or W/g) quantity by this to obtain a J/(g K) or J/g quantity.

    Total heat flow needs the sample mass. Mass-normalized heat flow refuses one, so mass is never
    applied twice. mW/mg equals W/g.
    """
    rate = _positive_number(scan_rate_k_s, "Scan rate (K/s)")
    if heat_flow_unit == "mW":
        if mass_mg is None:
            raise ValueError("Total heat flow requires sample mass for a specific result")
        mass = _positive_number(mass_mg, "Sample mass (mg)")
    elif heat_flow_unit in ("W/g", "mW/mg"):
        if mass_mg is not None:
            raise ValueError("Heat flow is already mass-normalized. Do not divide by the mass again.")
        mass = 1.
    else:
        raise ValueError("Heat flow must be in mW, W/g or mW/mg")
    divisor = rate * mass
    if not math.isfinite(divisor) or divisor <= 0:
        raise ValueError("Check scan rate and mass magnitudes")
    return divisor


def dsc_specific_heat_flow(heat_flow_mw, mass_mg):
    """Total heat flow in mW divided once by the sample mass in mg. Gives W/g."""
    q = np.asarray(heat_flow_mw, dtype=float)
    if q.ndim != 1 or not np.all(np.isfinite(q)):
        raise ValueError("Finite heat-flow observations required")
    mass = _positive_number(mass_mg, "Sample mass (mg)")
    with np.errstate(over="ignore"):                                  # refused below for every caller setting
        specific = q / mass
    if not np.all(np.isfinite(specific)):
        raise ValueError("Specific heat flow must be finite. Check magnitudes and units.")
    return specific


def dsc_apparent_delta_cp(step_height, *, heat_flow_unit, scan_rate_k_s, endotherm, mass_mg=None):
    """Apparent heat-capacity step in J/(g K) from the post-minus-pre step in acquisition order."""
    # On cooling, both the signed ramp and post-minus-pre reverse.
    step = _orientation(endotherm) * _finite(step_height, "Step height")
    return _finite(step / specific_divisor(heat_flow_unit, scan_rate_k_s, mass_mg), "Apparent delta Cp")


def _tg_scan(temperature_c, heat_flow, direction):
    t, q = np.asarray(temperature_c, dtype=float), np.asarray(heat_flow, dtype=float)
    if t.ndim != 1 or t.shape != q.shape or not np.all(np.isfinite(t)) or not np.all(np.isfinite(q)):
        raise ValueError("Paired finite temperature and heat-flow observations required")
    if direction not in ("heating", "cooling"):
        raise ValueError("Window direction must be 'heating' or 'cooling'")
    s = 1. if direction == "heating" else -1.
    if not np.all(np.diff(t) * s > 0):
        raise ValueError("Temperature must advance strictly in the scan direction")
    return t, q, s


def _tg_intersections(t, s, midpoint, slope, intercept):
    """Reason for refusal, or the onset and endset of one tangent against both baselines."""
    pre, post = midpoint["pre"], midpoint["post"]
    rise = s * (1. if midpoint["step_height"] > 0 else -1.)
    if not (rise * (slope - pre["slope_per_c"]) > 0 and rise * (slope - post["slope_per_c"]) > 0):
        return "The transition line is not steeper than both baselines along the step", None
    onset, endset = (float((intercept - line["intercept"]) / (line["slope_per_c"] - slope)) for line in (pre, post))
    path = [s * v for v in (t[pre["row_end"]], onset, midpoint["midpoint_temperature_c"], endset, t[post["row_start"]])]
    if not all(math.isfinite(v) for v in path) or not all(u < v for u, v in zip(path, path[1:])):
        return (f"Constructed onset {onset:.6g} °C and endset {endset:.6g} °C do not follow pre baseline, onset, "
                "midpoint, endset, post baseline in scan order. Adjust the windows."), None
    return None, dict(onset_temperature_c=onset, endset_temperature_c=endset,
                      onset_value=float(pre["slope_per_c"] * onset + pre["intercept"]),
                      endset_value=float(post["slope_per_c"] * endset + post["intercept"]))


def dsc_tg_onset_endset(temperature_c, heat_flow, *, direction, midpoint, transition):
    """Extrapolated onset and endset around an existing valid midpoint result.

    ``midpoint`` is the ``dsc_midpoint`` mapping of analyze_dsc_window for the same arrays: its pre and post
    lines are used as they are. ``transition`` = {'row_start', 'row_end'} (inclusive, zero-based positions)
    selects the points of the step. Reported only if, in scan order,
    pre end < onset < midpoint < endset < post start and the tangent runs along the step.
    """
    t, q, s = _tg_scan(temperature_c, heat_flow, direction)
    if not isinstance(transition, dict) or set(transition) != {"row_start", "row_end"}:
        raise ValueError("Transition window needs row_start and row_end")
    a, b = transition["row_start"], transition["row_end"]
    if type(a) is not int or type(b) is not int or not 0 <= a < b < len(t):
        raise ValueError("Transition window must lie inside the analysis window")
    if b - a + 1 < MIN_WINDOW_POINTS:
        raise ValueError(f"Transition window needs at least {MIN_WINDOW_POINTS} points")
    out = {"method": TG_TANGENT_METHOD, "valid": False, "onset_temperature_c": None, "endset_temperature_c": None,
           "reason": None,
           "definition": ("Intersections of the least-squares line through the selected transition window with the "
                          "extrapolated pre baseline (onset) and post baseline (endset), in scan order"),
           "caveat": "Operational. Depends on all three windows. Not an ASTM E1356 or ISO 11357-2 result."}
    if not isinstance(midpoint, dict) or not midpoint.get("valid"):
        out["reason"] = "Onset and endset need a valid midpoint between the same baselines"
        return out
    pre, post = midpoint["pre"], midpoint["post"]
    if not pre["row_end"] < a or not b < post["row_start"]:
        raise ValueError("The transition window must lie between the pre and post baselines without overlap")
    slope, intercept, r2 = _fit_line(t[a:b + 1], q[a:b + 1])
    out["transition"] = {"row_start": a, "row_end": b, "n_points": b - a + 1, "slope_per_c": slope,
                         "intercept": intercept, "r_squared": r2}
    reason, found = _tg_intersections(t, s, midpoint, slope, intercept)
    if reason:
        out["reason"] = reason
        return out
    out.update(valid=True, **found)
    return out


def _inflection(t, q, s, midpoint, exact, width):
    """Steepest local slope along the step strictly between the baselines, with its tangent intersections."""
    axis, x, y = exact
    a, b = midpoint["pre"]["row_end"] + 1, midpoint["post"]["row_start"] - 1
    fits = local_quadratic(axis, x, y, width=width, targets=(a, b))
    if len(fits) < 3:
        return "Too few observations with a complete smoothing window between the baselines", None, fits
    # Along the scan, heat flow moves by the step height. Orient dq/dT accordingly.
    rise = 1 if s * midpoint["step_height"] > 0 else -1
    best = max(rise * f[2] for f in fits)
    tied = [k for k, f in enumerate(fits) if best - rise * f[2] <= PEAK_TIE * abs(best)]
    if best <= 0:
        return "Heat flow does not move along the step between the baselines", None, fits
    if len(tied) != 1:
        return (f"No single steepest point: {len(tied)} rows share the steepest slope. Coarse heat-flow resolution or a "
                "straight step does this. A wider window may separate them."), None, fits
    k = tied[0]
    if k in (0, len(fits) - 1):
        return "The steepest slope lies at the edge of the searched interval. Adjust the baseline windows.", None, fits
    i, value, slope, n = fits[k]
    slope, value = float(slope), float(value)
    intercept = value - slope * float(t[i])
    reason, found = _tg_intersections(t, s, midpoint, slope, intercept)
    if reason:
        return reason, None, fits
    return None, {**found, "inflection_temperature_c": float(t[i]),
                  "inflection": {"row": i, "temperature_c": float(t[i]), "smoothed_value": value,
                                 "observed_value": float(q[i]), "slope_per_c": slope, "intercept": intercept,
                                 "n_points": n}}, fits


def dsc_tg_inflection_tangent(temperature_c, heat_flow, *, direction, midpoint, window_c,
                              polynomial_order=POLYNOMIAL_ORDER, compare_windows_c=COMPARE_WINDOWS_C):
    """Onset and endset from the tangent at the inflection point of the step, around a valid midpoint.

    The inflection is the observed row with the steepest local-quadratic slope along the step, strictly between the
    pre and post baselines. The tangent uses that local value and slope. The baselines and the midpoint are used as
    they are. ``sensitivity`` repeats the result for ``compare_windows_c`` and sets ``noise_sensitive`` when a window
    with enough rows gives none, fewer than two windows can be compared or a temperature moves by more than MAX_SHIFT_C. It is a flag, not an uncertainty.
    """
    width = smoothing_window(window_c, polynomial_order)
    widths = sorted({width, *(smoothing_window(w) for w in compare_windows_c)})
    t, q, s = _tg_scan(temperature_c, heat_flow, direction)
    out = {"method": TG_INFLECTION_METHOD, "valid": False, "onset_temperature_c": None, "endset_temperature_c": None,
           "reason": None,
           "definition": ("Intersections of the tangent at the steepest point of the step with the extrapolated pre "
                          "baseline (onset) and post baseline (endset), in scan order"),
           "caveat": ("Operational. Depends on both baselines and the smoothing window. Not an ASTM E1356 or "
                      "ISO 11357-2 result.")}
    if not isinstance(midpoint, dict) or not midpoint.get("valid"):
        out["reason"] = "Onset and endset need a valid midpoint between the same baselines"
        return out
    x = [Fraction(repr(float(v))) for v in t]
    exact = (x if s > 0 else [-v for v in x]), x, [Fraction(repr(float(v))) for v in q]
    compared = []
    for w in widths:
        reason, found, fits = _inflection(t, q, s, midpoint, exact, w)
        if w == width:
            if fits:
                out["smoothing"] = {**smoothing_record(width, fits), "window_c": float(width)}
            out["reason"] = reason
            out.update(found or {}, valid=reason is None)
        compared.append({"window_c": float(w), "valid": reason is None, **(
            {"reason": reason, "too_few_rows": len(fits) < 3} if reason else
            {k: found[k] for k in ("inflection_temperature_c", "onset_temperature_c", "endset_temperature_c")})})
    if out["valid"]:
        shift, reasons = window_shift(compared, ("inflection_temperature_c", "onset_temperature_c", "endset_temperature_c"))
        out["sensitivity"] = {"windows": compared, "shift_c": shift, "limits": {"shift_c": MAX_SHIFT_C},
                              "noise_sensitive": bool(reasons), "reasons": reasons}
    return out


def dsc_peak(temperature_c, heat_flow, *, event, endotherm, direction):
    """Baseline-corrected peak of one operator-identified event over the whole supplied window.

    ``signed_area`` is endothermic positive, in heat-flow unit x K. ``corrected`` and ``height`` are oriented
    along the event.
    """
    if event not in EVENTS:
        raise ValueError("Choose melting, crystallization or cold_crystallization")
    if direction not in ("heating", "cooling"):
        raise ValueError("Window direction must be 'heating' or 'cooling'")
    if event == "cold_crystallization" and direction != "heating":
        raise ValueError("Cold crystallization is an exothermic event on heating. Select a heating scan.")
    # Shortest decimal text of each observation, as in the VitriFit CL-17 and TH-01 calculations.
    x = [Fraction(repr(float(v))) for v in temperature_c]
    y = [Fraction(repr(float(v))) for v in heat_flow]
    if len(x) != len(y) or len(x) < MIN_WINDOW_POINTS:
        raise ValueError(f"Paired observations with at least {MIN_WINDOW_POINTS} points required")
    s = 1 if direction == "heating" else -1
    if any((v - u) * s <= 0 for u, v in zip(x, x[1:])):
        raise ValueError("Temperature must advance strictly in the scan direction")
    sign, last = EVENTS[event], len(x) - 1
    slope, corrected, height, index, area = linear_peak(x, y, 0, last, 0, last, _orientation(endotherm) * sign, PEAK_TIE)
    return {"method": PEAK_METHOD, "event": event, "index": index, "slope_per_c": slope, "height": height,
            "corrected": corrected, "area": area, "signed_area": sign * area,
            "crosses_baseline": any(v < 0 for v in corrected), "tie_relative_tolerance": float(PEAK_TIE)}


def dsc_enthalpy(signed_area, *, heat_flow_unit, scan_rate_k_s, mass_mg=None):
    """J/g from an area in heat-flow unit x K at constant scan speed. The sign of the area is kept."""
    area = _finite(signed_area, "Signed area")
    return _finite(area / specific_divisor(heat_flow_unit, scan_rate_k_s, mass_mg), "Enthalpy")


def dsc_cycles(temperature_c, *, reversal_threshold_c, min_span_c):
    """Proposed passes numbered per direction in acquisition order: First heating, First cooling, Second heating.

    Passes that move less than ``min_span_c`` (holds, start-up drift) keep label None and are not counted.
    A proposal from the temperature column only. The user confirms each cycle.
    """
    span = _positive_number(min_span_c, "Minimum pass span (°C)")
    seen, out = {"heating": 0, "cooling": 0}, []
    for seg in propose_segments(temperature_c, reversal_threshold_c=reversal_threshold_c):
        name = None
        if seg["direction"] in seen and abs(seg["temperature_end_c"] - seg["temperature_start_c"]) >= span:
            n = seen[seg["direction"]]
            seen[seg["direction"]] = n + 1
            name = f"{_ORDINALS[n]} {seg['direction']}" if n < len(_ORDINALS) else f"{seg['direction'].capitalize()} {n + 1}"
        out.append({**seg, "label": name, "method": CYCLE_METHOD})
    return out
