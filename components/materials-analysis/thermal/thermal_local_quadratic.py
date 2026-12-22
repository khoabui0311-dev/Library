# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
"""Local quadratic least squares on the recorded coordinates, for smoothing and first derivatives.

``local_quadratic_uniform_v1``: at an observed row, an unweighted polynomial of order 2 is fitted to the
observations whose temperature lies within half the window on either side. Its value and slope at that row
are the smoothed value and derivative. Spacing may be unequal: no resampling and no equal-step assumption.

* A window never crosses a gap in the original row numbers.
* A row gets no estimate unless its whole window lies inside one run of adjacent rows and holds at least
  MIN_SIDE observations on each side. Ends are left out, never extrapolated or fitted one-sided.
* Arithmetic is exact, so results do not depend on platform, coordinate origin or unit.
"""
from __future__ import annotations

from fractions import Fraction
import math

LOCAL_QUADRATIC_ID = "local_quadratic_uniform_v1"
POLYNOMIAL_ORDER = 2
MIN_SIDE = 2
SUGGESTED_WINDOW_C = 1
COMPARE_WINDOWS_C = (Fraction(1, 2), Fraction(1), Fraction(2))
MAX_WINDOW_C = 10
# Declared limits for a noise-sensitive result across the compared windows. Heuristics, not uncertainties.
MAX_SHIFT_C = 1
MAX_RATE_RATIO = Fraction(115, 100)


def _integers(values):
    scale = math.lcm(*(v.denominator for v in values))
    return [v.numerator * (scale // v.denominator) for v in values], scale


def local_quadratic(axis, x, y, *, width, rows=None, targets=None):
    """[(position, value, slope, n_points)] for the target positions that have a complete window.

    ``axis`` is strictly increasing and defines the window. ``x`` is the fit coordinate (the axis itself, or time).
    It may repeat, as a clock of limited resolution does. Fewer than three distinct values give no estimate.
    All are Fractions. ``rows`` gives original row numbers. ``targets`` = (first, last) limits where estimates are
    made. Windows may still use supplied observations outside it.
    """
    n = len(axis)
    if not n or len(x) != n or len(y) != n or rows is not None and len(rows) != n:
        raise ValueError("Local fit needs equally long observations")
    if any(b <= a for a, b in zip(axis, axis[1:])):
        raise ValueError("Local fit needs strictly increasing positions")
    ids = range(n) if rows is None else rows
    first, last = (0, n - 1) if targets is None else targets
    scaled, _ = _integers([*axis, Fraction(width) / 2])
    p, half = scaled[:-1], scaled[-1]
    if half <= 0:
        raise ValueError("The smoothing window must be positive")
    X, dx = _integers(x)
    Y, dy = _integers(y)
    out, start = [], 0
    while start < n:
        stop = start
        while stop + 1 < n and ids[stop + 1] == ids[stop] + 1:
            stop += 1
        lo = hi = start
        for i in range(start, stop + 1):
            while p[i] - p[lo] > half:
                lo += 1
            while hi < stop and p[hi + 1] - p[i] <= half:
                hi += 1
            if (not first <= i <= last or p[i] - p[start] < half or p[stop] - p[i] < half
                    or i - lo < MIN_SIDE or hi - i < MIN_SIDE):
                continue
            s1 = s2 = s3 = s4 = t0 = t1 = t2 = 0
            for u, v in zip(X[lo:hi + 1], Y[lo:hi + 1]):
                u -= X[i]
                uu = u * u
                s1 += u
                s2 += uu
                s3 += uu * u
                s4 += uu * uu
                t0 += v
                t1 += u * v
                t2 += uu * v
            s0 = hi - lo + 1
            a, b, c = s2 * s4 - s3 * s3, s1 * s4 - s2 * s3, s1 * s3 - s2 * s2
            det = s0 * a - s1 * b + s2 * c
            if not det:
                continue
            value = t0 * a - s1 * (t1 * s4 - s3 * t2) + s2 * (t1 * s3 - s2 * t2)
            slope = s0 * (t1 * s4 - s3 * t2) - t0 * b + s2 * (s1 * t2 - t1 * s2)
            out.append((i, Fraction(value, det * dy), Fraction(slope * dx, det * dy), s0))
        start = stop + 1
    return out


def smoothing_window(value, order=POLYNOMIAL_ORDER):
    """Checked window width in deg C as an exact number."""
    if type(order) is not int or order != POLYNOMIAL_ORDER:
        raise ValueError(f"Only polynomial order {POLYNOMIAL_ORDER} is available")
    if isinstance(value, bool) or not isinstance(value, (int, float, Fraction)) or not math.isfinite(value):
        raise ValueError("Give the smoothing window in °C as a number")
    width = value if isinstance(value, Fraction) else Fraction(repr(value))
    if not 0 < width <= MAX_WINDOW_C:
        raise ValueError(f"The smoothing window must be above 0 and at most {MAX_WINDOW_C} °C")
    return width


def smoothing_record(width, estimates):
    """Every parameter needed to repeat the smoothing."""
    counts = [e[3] for e in estimates]
    return {"method": LOCAL_QUADRATIC_ID, "polynomial_order": POLYNOMIAL_ORDER, "window_c": width,
            "window_meaning": "full width in temperature, centred on the row", "weights": "uniform",
            "ends_and_gaps": "no estimate without a complete window of adjacent rows",
            "minimum_points_each_side": MIN_SIDE, "points_per_window": (min(counts), max(counts)),
            "rows_with_estimate": len(counts)}


def window_shift(results, keys):
    """Compare temperatures named by ``keys`` over windows. Returns (largest shift or None, reasons).

    A window too narrow for the row spacing says nothing about noise and is left out.
    """
    reasons = [f"no result with a {float(r['window_c']):g} °C window" for r in results
               if not r["valid"] and not r.get("too_few_rows")]
    good = [r for r in results if r["valid"]]
    if len(good) < 2:
        return None, reasons or ["fewer than two windows could be compared"]
    shift = max(max(r[k] for r in good) - min(r[k] for r in good) for k in keys)
    if shift > MAX_SHIFT_C:
        reasons.append(f"temperature moves by {float(shift):.3g} °C between windows")
    return shift, reasons
