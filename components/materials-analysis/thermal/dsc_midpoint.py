# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
"""DSC glass-transition midpoint from two explicit baselines, and the window inspection around it.

``dsc_midpoint_half_step_height_v1`` is the approved VitriFit definition, unchanged.
"""
from __future__ import annotations

import numpy as np

from thermal_segments import MIN_WINDOW_POINTS, _fit_line, _row_int, _threshold, _window_slice

MIDPOINT_METHOD = "dsc_midpoint_half_step_height_v1"


def _midpoint(t, q, rows, midpoint_windows, heat_flow_unit):
    """DSC glass-transition midpoint: temperature at which the measured curve reaches half the
    step between two linearly extrapolated user-selected baselines (half-step-height)."""
    if (not isinstance(midpoint_windows, dict)
            or set(midpoint_windows) != {"pre", "post"}):
        raise ValueError("Midpoint needs explicit 'pre' and 'post' baseline row windows")
    spans, idx = {}, {}
    for name in ("pre", "post"):
        w = midpoint_windows[name]
        if not isinstance(w, dict) or set(w) != {"row_start", "row_end"}:
            raise ValueError(f"Midpoint {name} window needs row_start and row_end")
        s, e = _row_int(w["row_start"], "row_start"), _row_int(w["row_end"], "row_end")
        if not (rows[0] <= s < e <= rows[-1]):
            raise ValueError(f"Midpoint {name} window must lie inside the analysis window")
        lo, hi = int(np.searchsorted(rows, s)), int(np.searchsorted(rows, e, side="right"))
        if hi - lo < MIN_WINDOW_POINTS:
            raise ValueError(f"Midpoint {name} window needs at least {MIN_WINDOW_POINTS} points")
        spans[name], idx[name] = (s, e), (lo, hi)
    if not spans["pre"][1] < spans["post"][0]:
        raise ValueError("The pre-transition baseline must end before the post-transition "
                         "baseline starts (in scan order); the windows must not overlap")
    out = {"method": MIDPOINT_METHOD, "valid": False, "midpoint_temperature_c": None,
           "step_height": None, "step_height_unit": heat_flow_unit, "reason": None,
           "definition": ("Temperature where the measured heat flow equals the mean of the two "
                          "linearly extrapolated baselines (half step height)")}
    fits = {}
    for name in ("pre", "post"):
        lo, hi = idx[name]
        x, y = t[lo:hi], q[lo:hi]
        slope, intercept, r2 = _fit_line(x, y)
        sigma = float(np.sqrt(np.sum((y - (intercept + slope * x)) ** 2) / (len(x) - 2)))
        fits[name] = (slope, intercept, sigma)
        out[name] = {"row_start": spans[name][0], "row_end": spans[name][1], "n_points": hi - lo,
                     "slope_per_c": slope, "intercept": intercept, "residual_sigma": sigma,
                     "r_squared": r2}
    (m1, b1, s1), (m2, b2, s2) = fits["pre"], fits["post"]
    lo_r, hi_r = idx["pre"][1] - 1, idx["post"][0]
    tr, qr = t[lo_r:hi_r + 1], q[lo_r:hi_r + 1]
    f = qr - 0.5 * ((m1 + m2) * tr + (b1 + b2))
    nz = np.flatnonzero(f != 0.0)
    crossings, flat = [], False
    for i, j in zip(nz[:-1], nz[1:]):
        if f[i] * f[j] < 0:
            if j == i + 1:
                crossings.append((int(i), 1, float(tr[i] + (tr[j] - tr[i]) * f[i] / (f[i] - f[j])), False))
            elif j == i + 2:
                crossings.append((int(i), 2, float(tr[i + 1]), True))   # a point sits exactly on the half-step line
            else:
                flat = True
    if flat:
        out["reason"] = "Heat flow sits exactly on the half-step line for several points; ambiguous"
    elif not crossings:
        out["reason"] = ("The measured curve never crosses the half-step-height line between the "
                         "two baselines; no midpoint reported")
    elif len(crossings) > 1:
        out["reason"] = (f"{len(crossings)} crossings of the half-step-height line between the "
                         "baselines (noise or more than one step); narrow the windows; no midpoint reported")
    else:
        k, span, tm, on_row = crossings[0]
        step = float((m2 - m1) * tm + (b2 - b1))
        if step == 0.0 or abs(step) <= 3.0 * max(s1, s2):
            out["reason"] = ("Step height is not above 3x the baseline residual scatter; "
                             "no resolvable step, no midpoint reported")
        else:
            out.update(valid=True, midpoint_temperature_c=tm, step_height=step,
                       crossing_between_rows=[int(rows[lo_r + k]), int(rows[lo_r + k + span])],
                       midpoint_on_observed_row=int(rows[lo_r + k + 1]) if on_row else None,
                       half_step_value=float(0.5 * ((m1 + m2) * tm + (b1 + b2))))
    out["caveat"] = ("Depends on the selected baseline windows, heating/cooling rate and thermal lag. "
                     "Follows the half-step-height midpoint concept of ASTM E1356 (preview text read); "
                     "its full procedure and calibration are not implemented and conformance to "
                     "ASTM E1356 or ISO 11357-2 is not claimed.")
    return out


def analyze_dsc_window(temperature_c, heat_flow, *, heat_flow_unit, row_start, row_end,
                       direction, reversal_threshold_c, scan_rate_c_min=None, csv_lines=None,
                       midpoint_windows=None):
    """Inspect one DSC window. Tg midpoint only from explicit user baselines; no enthalpy."""
    if heat_flow_unit not in {"mW", "W", "W/g", "mW/mg"}:
        raise ValueError("Explicit supported heat-flow unit required")
    if scan_rate_c_min is not None and (
            isinstance(scan_rate_c_min, bool) or not isinstance(scan_rate_c_min, (int, float))
            or not np.isfinite(scan_rate_c_min) or scan_rate_c_min <= 0):
        raise ValueError("Scan rate must be positive")
    thr = _threshold(reversal_threshold_c)
    t, q = np.asarray(temperature_c, dtype=float), np.asarray(heat_flow, dtype=float)
    if t.ndim != 1 or t.shape != q.shape or not np.all(np.isfinite(t + q)):
        raise ValueError("Paired finite temperature and heat-flow observations required")
    lines_all = np.arange(2, len(t) + 2) if csv_lines is None else np.asarray(csv_lines, dtype=int)
    a, stop = _window_slice(t, row_start, row_end, direction, thr)
    tw, qw = t[a:stop], q[a:stop]
    step = np.diff(tw) * (1.0 if direction == "heating" else -1.0)
    if np.any(step <= 0):
        row = row_start + 1 + int(np.argmax(step <= 0))
        raise ValueError(
            f"DSC windows need temperature strictly advancing in the {direction} direction; "
            f"repeat or reversal at row {row}. Narrow the window (no smoothing or row removal is applied)")
    slope = np.gradient(qw, tw)
    if not np.all(np.isfinite(slope)):
        raise ValueError("DSC heat-flow slope overflow; check units and temperature spacing")
    rows = np.arange(a, stop)
    k = int(np.argmax(np.abs(slope)))
    result = {"schema": "thermal-dsc-window-1",
            "window": {"row_start": int(row_start), "row_end": int(row_end), "direction": direction,
                       "n_points": int(stop - a), "csv_line_first": int(lines_all[a]),
                       "csv_line_last": int(lines_all[stop - 1])},
            "row_index": rows.tolist(), "csv_line": lines_all[a:stop].tolist(),
            "temperature_c": tw.tolist(), "heat_flow": qw.tolist(), "heat_flow_unit": heat_flow_unit,
            "scan_rate_c_min": scan_rate_c_min,
            "max_abs_heat_flow_slope": {"temperature_c": float(tw[k]), "row_index": int(rows[k])},
            "t_g_onset_c": None, "enthalpy_j_g": None,
            "heat_flow_sign_convention": "unknown",
            "warning": ("Maximum heat-flow slope is not a validated Tg onset. Tg and enthalpy "
                        "need an explicit baseline, sign convention, sample mass and validated "
                        "transition window; none is assigned automatically.")}
    if midpoint_windows is not None:
        result["schema"] = "thermal-dsc-window-2"
        result["dsc_midpoint"] = _midpoint(tw, qw, rows, midpoint_windows, heat_flow_unit)
        result["warning"] = ("Maximum heat-flow slope is not a validated Tg onset. The midpoint above "
                             "comes only from the two baseline windows you selected; enthalpy and "
                             "onset are not computed and the heat-flow sign convention is unknown.")
    return result
