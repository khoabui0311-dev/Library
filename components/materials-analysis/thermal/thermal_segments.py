# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
"""Temperature-programme segments, confirmed windows and the least-squares line used by the thermal methods.

``turning_point_hysteresis_v1``: heating and cooling proposals from the temperature column only. The user
confirms the window. Indices are zero-based positions in acquisition order.
"""
from __future__ import annotations

import numpy as np

SEGMENTER_VERSION = "turning_point_hysteresis_v1"
MIN_WINDOW_POINTS = 4
_DIRECTIONS = ("heating", "cooling")


def _threshold(value) -> float:
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not np.isfinite(value) or value <= 0):
        raise ValueError("Reversal threshold (°C) must be a positive finite number")
    return float(value)


def _row_int(value, name) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer row index")
    return value


def propose_segments(temperature_c, *, reversal_threshold_c):
    """Propose heating/cooling segments from the temperature column only.

    A reversal is declared when temperature retreats from the running extreme
    by at least ``reversal_threshold_c``.  The turning point belongs to the
    segment it ends.  Leading points before any movement of at least the
    threshold belong to the first segment, whose direction stays
    ``undetermined`` if the trace never moves that far.  This is a proposal:
    an analysis is only ever made on windows the user confirms.
    """
    thr = _threshold(reversal_threshold_c)
    t = np.asarray(temperature_c, dtype=float)
    if t.ndim != 1 or len(t) < 2 or not np.all(np.isfinite(t)):
        raise ValueError("At least two finite temperature observations required")
    n = len(t)
    spans, start, direction, extreme = [], 0, None, 0
    for i in range(1, n):
        if direction is None:
            if t[i] - t[0] >= thr:
                direction, extreme = "heating", i
            elif t[0] - t[i] >= thr:
                direction, extreme = "cooling", i
        elif direction == "heating":
            if t[i] > t[extreme]:
                extreme = i
            elif t[extreme] - t[i] >= thr:
                spans.append((start, extreme, "heating"))
                start, direction, extreme = extreme + 1, "cooling", i
        else:
            if t[i] < t[extreme]:
                extreme = i
            elif t[i] - t[extreme] >= thr:
                spans.append((start, extreme, "cooling"))
                start, direction, extreme = extreme + 1, "heating", i
    spans.append((start, n - 1, direction or "undetermined"))
    out = []
    for k, (a, b, d) in enumerate(spans):
        part = t[a:b + 1]
        out.append({"segment_index": k, "direction": d, "row_start": a, "row_end": b,
                    "n_points": b - a + 1,
                    "temperature_start_c": float(t[a]), "temperature_end_c": float(t[b]),
                    "temperature_min_c": float(part.min()),
                    "temperature_max_c": float(part.max())})
    return out


def _window_slice(t, row_start, row_end, direction, thr, *, min_points=MIN_WINDOW_POINTS,
                  label="Window"):
    """Validate a user-selected window and return the (start, stop) slice."""
    a, b = _row_int(row_start, "row_start"), _row_int(row_end, "row_end")
    if direction not in _DIRECTIONS:
        raise ValueError("Window direction must be 'heating' or 'cooling'")
    if not (0 <= a < b < len(t)):
        raise ValueError(f"{label} rows must satisfy 0 <= start < end < {len(t)}")
    if b - a + 1 < min_points:
        raise ValueError(f"{label} needs at least {min_points} points")
    part = t[a:b + 1]
    sign = 1.0 if direction == "heating" else -1.0
    path = sign * part
    if path[-1] - path[0] < thr:
        raise ValueError(f"{label} does not move at least {thr:g} °C in the {direction} direction")
    retreat = np.maximum.accumulate(path) - path
    if retreat.max() >= thr:
        row = a + int(np.argmax(retreat >= thr))
        raise ValueError(f"{label} reverses by at least {thr:g} °C at row {row}; split cycles into separate windows")
    return a, b + 1


def _fit_line(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    xm = x.mean()
    sxx = float(np.sum((x - xm) ** 2))
    if sxx <= 0:
        raise ValueError("Baseline/tangent window has no temperature spread")
    slope = float(np.sum((x - xm) * (y - y.mean())) / sxx)
    intercept = float(y.mean() - slope * xm)
    resid = y - (intercept + slope * x)
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = None if ss_tot == 0 else float(1.0 - np.sum(resid ** 2) / ss_tot)
    return slope, intercept, r2
