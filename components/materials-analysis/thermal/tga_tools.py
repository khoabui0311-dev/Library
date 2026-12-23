# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
"""TGA mass basis, loss thresholds, residue at temperature, dm/dt and supplied DTG.

Uses the exact arithmetic, input rules and refusal mappings of the TGA core. Observations are supplied
in acquisition order with their original row numbers (``rows``). Rows the user excluded are simply
absent, and a bracket that spans an absent row is reported but never interpolated.

* ``tga_loss_threshold_crossing_v1``: temperature at which the mass first falls to (100 - x) % of the
  DECLARED reference mass. Needs one downward crossing without rebound between two adjacent rows.
* ``tga_residue_at_temperature_v1``: mass at a selected temperature, on an observed row or linearly
  interpolated in temperature between two adjacent rows.
* ``tga_dtg_time_three_point_v1``: signed dm/dt by the same three-point formula as dm/dT.
* ``tga_dtg_supplied_extremum_v1``: fastest loss in an instrument DTG column with a declared sign.
* ``tga_dtg_local_quadratic_v1``: optional smoothed dm/dT or dm/dt from a local quadratic of declared window.
  Always returned with a comparison of the 0.5, 1 and 2 C windows.
* ``tga_dtg_neighbourhood_check_v1``: flags an extremum that stands above its neighbours.

Only ``tga_dtg_local_quadratic_v1`` smooths. Nothing is extrapolated or rebased on the first row. No chemical
mechanism is inferred.
"""
from __future__ import annotations

from fractions import Fraction
from typing import Any, Sequence

from tga_exact import (
    DEFAULT_POLICY_FOR_NEW_ANALYSES, DTG_DEFINITION_ID, MIN_DTG_WINDOW_POINTS, ONSET_DEFINITION_ID,
    TWO_WINDOW_BOUNDS, _gases, _mass, _Refusal, _series, _single_heating_pass, _temperatures_c, _window,
    exact_number, three_point_derivative, tga_dtg_three_point, tga_onset_two_window, tie_tolerance,
    to_jsonable, unique_loss_minimum,
)
from tga_maxdtg import DEFAULT_MAXDTG_POLICY, MAXDTG_DEFINITION_ID, ONSET_BOUNDS, tga_onset_at_max_dtg
from thermal_local_quadratic import (
    COMPARE_WINDOWS_C, LOCAL_QUADRATIC_ID, MAX_RATE_RATIO, MAX_SHIFT_C, POLYNOMIAL_ORDER, SUGGESTED_WINDOW_C,
    local_quadratic, smoothing_record, smoothing_window, window_shift,
)
from tga_steps import STEPS_DEFINITION_ID, _reference, tga_mass_loss_steps

__all__ = [
    'DEFAULT_MAXDTG_POLICY', 'DEFAULT_POLICY_FOR_NEW_ANALYSES', 'DTG_DEFINITION_ID', 'MAXDTG_DEFINITION_ID',
    'LOCAL_QUADRATIC_ID', 'ONSET_BOUNDS', 'ONSET_DEFINITION_ID', 'STEPS_DEFINITION_ID', 'SUGGESTED_WINDOW_C',
    'TWO_WINDOW_BOUNDS', 'exact_number', 'tga_dtg_local_quadratic', 'tga_dtg_neighbourhood_check',
    'tga_dtg_supplied', 'tga_dtg_three_point', 'tga_dtg_time', 'tga_mass_basis', 'tga_mass_loss_steps',
    'tga_onset_at_max_dtg', 'tga_onset_two_window', 'tga_residue_at', 'tga_thresholds', 'to_jsonable',
]

TOOLS_ALGORITHM_VERSION = "kpa-tga-tools-1"
BASIS_DEFINITION_ID = "tga_declared_reference_basis_v1"
THRESHOLD_DEFINITION_ID = "tga_loss_threshold_crossing_v1"
RESIDUE_DEFINITION_ID = "tga_residue_at_temperature_v1"
DTG_TIME_DEFINITION_ID = "tga_dtg_time_three_point_v1"
DTG_SUPPLIED_DEFINITION_ID = "tga_dtg_supplied_extremum_v1"
DTG_LOCAL_DEFINITION_ID = "tga_dtg_local_quadratic_v1"
NEIGHBOURHOOD_CHECK_ID = "tga_dtg_neighbourhood_check_v1"
NEIGHBOURHOOD_C, NEIGHBOURHOOD_POINTS = 2, 7
DTG_SIGNS = ("signed", "loss_positive")


def _tools_refused(definition_id: str, exc: _Refusal) -> dict[str, Any]:
    out = {"valid": False, "definition_id": definition_id, "algorithm_version": TOOLS_ALGORITHM_VERSION,
           "code": exc.code, "reason": exc.reason}
    out.update(exc.detail)
    return out


def _rows(rows: Any, size: int) -> list[int]:
    if rows is None:
        return list(range(size))
    if isinstance(rows, (str, bytes)) or not isinstance(rows, Sequence) or len(rows) != size:
        raise _Refusal("invalid_rows", "rows must give one original row number per observation")
    if any(type(r) is not int for r in rows) or any(b <= a for a, b in zip(rows, rows[1:])):
        raise _Refusal("invalid_rows", "original row numbers must be strictly increasing integers")
    return list(rows)


def _trace(temperature, mass, gas, rows, temperature_unit, mass_unit, reference_mass_mg):
    """One heating pass with mass as exact percent of the declared reference."""
    ref = _reference(reference_mass_mg)
    t, _ = _temperatures_c(temperature, temperature_unit)
    y, _ = _mass(mass, mass_unit, ref if mass_unit == "percent" else None)
    if len(t) != len(y) or len(t) < 2:
        raise _Refusal("invalid_input", "temperature and mass need equal lengths of at least two observations")
    ids = _rows(rows, len(t))
    atmosphere = _single_heating_pass(t, _gases(gas, len(t)), 0, len(t) - 1, "selection")
    pct = y if mass_unit == "percent" else [v / ref * 100 for v in y]
    return ref, t, pct, ids, atmosphere


def tga_mass_basis(mass: Sequence[Any], *, mass_unit: str, reference_mass_mg: Any) -> dict[str, Any]:
    """Exact mg and percent of one DECLARED reference mass for every observation, plus mass loss."""
    try:
        ref = _reference(reference_mass_mg)
        y, _ = _mass(mass, mass_unit, ref if mass_unit == "percent" else None)
        mg = [v / 100 * ref for v in y] if mass_unit == "percent" else y
    except _Refusal as exc:
        return _tools_refused(BASIS_DEFINITION_ID, exc)
    pct = [v / ref * 100 for v in mg]
    return {"valid": True, "definition_id": BASIS_DEFINITION_ID, "algorithm_version": TOOLS_ALGORITHM_VERSION,
            "declared_unit": mass_unit, "reference_mass_mg": ref, "mass_mg": mg, "mass_percent": pct,
            "loss_mg": [ref - v for v in mg], "loss_percent": [100 - v for v in pct]}


def _crossing(t, pct, ids, target):
    if pct[0] <= target:
        return {"status": "at_or_below_at_start"}
    below = [v <= target for v in pct]
    down = [i for i in range(len(pct) - 1) if not below[i] and below[i + 1]]
    if not down:
        return {"status": "not_reached"}
    i = down[0]
    if len(down) != 1 or not all(below[i + 1:]):
        return {"status": "ambiguous"}
    j = i + 1
    out = {"bracket_rows": (ids[i], ids[j]), "bracket_temperature_c": (t[i], t[j])}
    if ids[j] != ids[i] + 1:
        # An excluded row could hold the crossing. Give the bracket only.
        return out | {"status": "masked_bracket"}
    if pct[j] == target:
        return out | {"status": "observed_row", "temperature_c": t[j], "row": ids[j]}
    return out | {"status": "interpolated",
                  "temperature_c": t[i] + (pct[i] - target) / (pct[i] - pct[j]) * (t[j] - t[i])}


def tga_thresholds(temperature: Sequence[Any], mass: Sequence[Any], gas: Sequence[Any], *,
                   loss_percents: Sequence[Any], temperature_unit: str, mass_unit: str,
                   reference_mass_mg: Any, rows: Sequence[int] | None = None) -> dict[str, Any]:
    """T5, T10, T50... on the declared reference. Each event has its own status.

    ``temperature_c`` exists only for ``observed_row`` and ``interpolated``. The other statuses are
    ``at_or_below_at_start``, ``not_reached``, ``ambiguous`` (several crossings or a rebound) and
    ``masked_bracket`` (the bracket spans excluded rows).
    """
    try:
        ref, t, pct, ids, atmosphere = _trace(temperature, mass, gas, rows, temperature_unit, mass_unit,
                                              reference_mass_mg)
        losses = _series(loss_percents, "loss_percents")
        if not losses or len(set(losses)) != len(losses) or any(not 0 < v < 100 for v in losses):
            raise _Refusal("invalid_thresholds", "give distinct loss thresholds strictly between 0 and 100 percent")
    except _Refusal as exc:
        return _tools_refused(THRESHOLD_DEFINITION_ID, exc)
    events = [{"loss_percent": v, "target_percent": 100 - v, **_crossing(t, pct, ids, 100 - v)} for v in losses]
    return {"valid": True, "definition_id": THRESHOLD_DEFINITION_ID, "algorithm_version": TOOLS_ALGORITHM_VERSION,
            "reference_mass_mg": ref, "gas": atmosphere, "events": events}


def tga_residue_at(temperature: Sequence[Any], mass: Sequence[Any], gas: Sequence[Any], *,
                   at_temperature_c: Any, temperature_unit: str, mass_unit: str,
                   reference_mass_mg: Any, rows: Sequence[int] | None = None) -> dict[str, Any]:
    """Residue at one temperature in deg C, always stated as observed or interpolated. Never extrapolated."""
    try:
        ref, t, pct, ids, atmosphere = _trace(temperature, mass, gas, rows, temperature_unit, mass_unit,
                                              reference_mass_mg)
        at = exact_number(at_temperature_c, "at_temperature_c")
        if not t[0] <= at <= t[-1]:
            raise _Refusal("temperature_outside_selection", f"{float(at):g} C is outside the selected observations")
        j = next(i for i, v in enumerate(t) if v >= at)
        if t[j] == at:
            found = {"status": "observed_row", "row": ids[j]}
            value = pct[j]
        else:
            i = j - 1
            if ids[j] != ids[i] + 1:
                raise _Refusal("masked_bracket", f"{float(at):g} C lies between rows {ids[i]} and {ids[j]}, which "
                               "span excluded observations", bracket_rows=(ids[i], ids[j]))
            found = {"status": "interpolated", "bracket_rows": (ids[i], ids[j])}
            value = pct[i] + (at - t[i]) / (t[j] - t[i]) * (pct[j] - pct[i])
    except _Refusal as exc:
        return _tools_refused(RESIDUE_DEFINITION_ID, exc)
    return {"valid": True, "definition_id": RESIDUE_DEFINITION_ID, "algorithm_version": TOOLS_ALGORITHM_VERSION,
            "temperature_c": at, "residue_percent": value, "residue_mg": value / 100 * ref,
            "reference_mass_mg": ref, "gas": atmosphere, **found}


def _peak_result(definition_id, axis, unit, peak, minimum, derivatives, t, rtol, smoothing, atmosphere, **extra):
    return {"valid": True, "definition_id": definition_id, "algorithm_version": TOOLS_ALGORITHM_VERSION,
            "axis": axis, "peak_row": peak, "peak_temperature_c": t[peak], "dtg_min": minimum, "dtg_unit": unit,
            "maximum_loss_rate": -minimum, "derivatives": derivatives, "tie_relative_tolerance": rtol,
            "smoothing": smoothing, "gas": atmosphere, **extra}


def tga_dtg_time(time_s: Sequence[Any], temperature: Sequence[Any], mass: Sequence[Any], gas: Sequence[Any], *,
                 window_rows: tuple[int, int], temperature_unit: str, mass_unit: str,
                 tie_relative_tolerance: Any, percent_reference_mg: Any = None) -> dict[str, Any]:
    """Signed dm/dt per second over one heating window. ``maximum_loss_rate`` is the positive magnitude."""
    try:
        t, _ = _temperatures_c(temperature, temperature_unit)
        y, _ = _mass(mass, mass_unit, percent_reference_mg)
        clock = _series(time_s, "time_s")
        if not len(t) == len(y) == len(clock):
            raise _Refusal("invalid_input", "time, temperature and mass have different lengths")
        rtol = tie_tolerance(tie_relative_tolerance)
        c, d = _window(window_rows, len(t), MIN_DTG_WINDOW_POINTS, "DTG window")
        atmosphere = _single_heating_pass(t, _gases(gas, len(t)), c, d, "DTG window")
        for j in range(c, d):
            if clock[j] < 0 or not clock[j + 1] > clock[j]:
                raise _Refusal("time_not_increasing", "elapsed time must be nonnegative and strictly increasing",
                               row=j + 1)
        derivatives = [(i, three_point_derivative(clock, y, i)) for i in range(c + 1, d)]
        peak, minimum = unique_loss_minimum(derivatives, rtol)
    except _Refusal as exc:
        return _tools_refused(DTG_TIME_DEFINITION_ID, exc)
    return _peak_result(DTG_TIME_DEFINITION_ID, "time", f"{mass_unit} per s", peak, minimum, derivatives, t, rtol,
                        "none", atmosphere, window_rows=(c, d), peak_time_s=clock[peak])


def tga_dtg_supplied(temperature: Sequence[Any], dtg: Sequence[Any], gas: Sequence[Any], *,
                     window_rows: tuple[int, int], temperature_unit: str, dtg_unit: str, sign: str,
                     tie_relative_tolerance: Any) -> dict[str, Any]:
    """Fastest loss in a supplied DTG column. ``sign`` states whether loss is recorded negative
    (``signed``) or positive (``loss_positive``). Values are kept; upstream smoothing is unknown."""
    try:
        if not isinstance(sign, str) or sign not in DTG_SIGNS:
            raise _Refusal("dtg_sign_required", f"declare the supplied DTG sign as one of {DTG_SIGNS}")
        if not isinstance(dtg_unit, str) or not dtg_unit.strip():
            raise _Refusal("dtg_unit_required", "declare the supplied DTG unit")
        t, _ = _temperatures_c(temperature, temperature_unit)
        raw = _series(dtg, "dtg")
        if len(t) != len(raw):
            raise _Refusal("invalid_input", "temperature and DTG have different lengths")
        rtol = tie_tolerance(tie_relative_tolerance)
        c, d = _window(window_rows, len(t), MIN_DTG_WINDOW_POINTS, "DTG window")
        atmosphere = _single_heating_pass(t, _gases(gas, len(t)), c, d, "DTG window")
        derivatives = [(i, raw[i] if sign == "signed" else -raw[i]) for i in range(c, d + 1)]
        peak, minimum = unique_loss_minimum(derivatives, rtol)
    except _Refusal as exc:
        return _tools_refused(DTG_SUPPLIED_DEFINITION_ID, exc)
    return _peak_result(DTG_SUPPLIED_DEFINITION_ID, "as supplied", dtg_unit, peak, minimum, derivatives, t, rtol,
                        "unknown upstream", atmosphere, window_rows=(c, d), sign=sign,
                        peak_value_as_supplied=raw[peak])


def _competing(t, derivatives, peak):
    """[(position, rate)] of separate loss maxima whose rate is within MAX_RATE_RATIO of the peak.

    Rows above that level form one maximum unless observed rows between them, over more than NEIGHBOURHOOD_C, stay below.
    """
    limit = -dict(derivatives)[peak] / MAX_RATE_RATIO
    groups, below = [], False
    for i, v in derivatives:
        if -v < limit:
            below = True
            continue
        joined, below = not below, False
        if groups and (joined or t[i] - t[groups[-1][-1][0]] <= NEIGHBOURHOOD_C):
            groups[-1].append((i, -v))
        else:
            groups.append([(i, -v)])
    return [max(g, key=lambda e: e[1]) for g in groups if all(i != peak for i, _ in g)]


def _smoothed_peak(t, x, y, ids, width, rtol):
    fits = local_quadratic(t, x, y, width=width, rows=ids)
    if not fits:
        raise _Refusal("smoothing_window_too_narrow", f"no row has a complete {float(width):g} C window with at least "
                       "two observations on each side. Widen the window or the interval")
    derivatives = [(i, slope) for i, _, slope, _ in fits]
    peak, minimum = unique_loss_minimum(derivatives, rtol)
    present = {i for i, _ in derivatives}
    if not all(j in present and ids[j] - ids[peak] == j - peak for j in (peak - 1, peak + 1)):
        raise _Refusal("minimum_not_interior", f"the fastest loss at row {ids[peak]} lies beside excluded rows or a gap, so it "
                       "is not bracketed by estimates")
    return fits, derivatives, peak, minimum


def tga_dtg_local_quadratic(temperature: Sequence[Any], mass: Sequence[Any], gas: Sequence[Any], *, axis: str,
                            window_c: Any, window_rows: tuple[int, int], temperature_unit: str, mass_unit: str,
                            tie_relative_tolerance: Any, time_s: Sequence[Any] | None = None,
                            rows: Sequence[int] | None = None, percent_reference_mg: Any = None,
                            polynomial_order: int = POLYNOMIAL_ORDER,
                            compare_windows_c: Sequence[Any] = COMPARE_WINDOWS_C) -> dict[str, Any]:
    """Smoothed signed derivative from a local quadratic, by ``axis`` = temperature or time.

    Recorded time may repeat (limited clock resolution) but not fall. Repeats are used as recorded and counted.
    ``window_c`` is the full window in deg C for both axes. Only observations inside ``window_rows`` are used and
    no window crosses a gap in ``rows``. ``sensitivity`` repeats the peak for ``compare_windows_c`` and sets
    ``noise_sensitive`` when a window with enough rows gives no peak, fewer than two windows can be compared, the peak moves by more than MAX_SHIFT_C or the rates differ by
    more than MAX_RATE_RATIO. It is a flag, not an uncertainty.
    """
    try:
        try:
            width = smoothing_window(window_c, polynomial_order)
            widths = sorted({width, *(smoothing_window(w) for w in compare_windows_c)})
        except ValueError as exc:
            raise _Refusal("invalid_smoothing", str(exc)) from None
        if axis not in ("temperature", "time") or (axis == "time") != (time_s is not None):
            raise _Refusal("invalid_axis", "choose temperature, or time with elapsed time in seconds")
        t, _ = _temperatures_c(temperature, temperature_unit)
        y, _ = _mass(mass, mass_unit, percent_reference_mg)
        x = t if time_s is None else _series(time_s, "time_s")
        if not len(t) == len(y) == len(x):
            raise _Refusal("invalid_input", "time, temperature and mass have different lengths")
        ids = _rows(rows, len(t))
        rtol = tie_tolerance(tie_relative_tolerance)
        c, d = _window(window_rows, len(t), MIN_DTG_WINDOW_POINTS, "DTG window")
        atmosphere = _single_heating_pass(t, _gases(gas, len(t)), c, d, "DTG window")
        for j in range(c, d) if axis == "time" else ():
            if x[j] < 0 or x[j + 1] < x[j]:
                raise _Refusal("time_not_increasing", "elapsed time must be nonnegative and must not fall",
                               row=j + 1)
        part = [v[c:d + 1] for v in (t, x, y, ids)]
        compared, chosen = [], None
        for w in widths:
            try:
                found = _smoothed_peak(*part, w, rtol)
            except _Refusal as exc:
                if w == width:
                    raise
                compared.append({"window_c": w, "valid": False, "code": exc.code, "reason": exc.reason,
                                 "too_few_rows": exc.code == "smoothing_window_too_narrow"})
                continue
            if w == width:
                chosen = found
            compared.append({"window_c": w, "valid": True, "peak_row": c + found[2],
                             "peak_temperature_c": t[c + found[2]], "maximum_loss_rate": -found[3]})
    except _Refusal as exc:
        return _tools_refused(DTG_LOCAL_DEFINITION_ID, exc)
    fits, derivatives, peak, minimum = chosen
    shift, reasons = window_shift(compared, ("peak_temperature_c",))
    rates = [r["maximum_loss_rate"] for r in compared if r["valid"]]
    ratio = max(rates) / min(rates)
    if ratio > MAX_RATE_RATIO:
        reasons.append(f"maximum loss rate differs by a factor of {float(ratio):.3g} between windows")
    rms = (sum(float(v - y[c + i]) ** 2 for i, v, _, _ in fits) / len(fits)) ** .5
    result = _peak_result(DTG_LOCAL_DEFINITION_ID, axis, f"{mass_unit} per {'s' if axis == 'time' else 'C'}", c + peak,
                          minimum, [(c + i, v) for i, v in derivatives], t, rtol, smoothing_record(width, fits),
                          atmosphere, window_rows=(c, d), smoothed_mass_at_peak=next(v for i, v, _, _ in fits if i == peak),
                          rms_mass_residual=rms,
                          competing_peaks=[{"row": c + i, "temperature_c": t[c + i], "rate": v}
                                           for i, v in _competing(part[0], derivatives, peak)],
                          sensitivity={"windows": compared, "peak_shift_c": shift, "rate_ratio": ratio,
                                       "limits": {"peak_shift_c": MAX_SHIFT_C, "rate_ratio": MAX_RATE_RATIO},
                                       "noise_sensitive": bool(reasons), "reasons": reasons})
    if axis == "time":
        result["peak_time_s"] = x[c + peak]
        result["repeated_time_rows"] = sum(x[j] == x[j + 1] for j in range(c, d))
    return result


def tga_dtg_neighbourhood_check(temperature_c: Sequence[Any], derivatives: Sequence[tuple[int, Any]],
                                peak_row: int) -> dict[str, Any]:
    """Flag a loss peak whose rate exceeds the median rate within 2 C by more than 15 %.

    For derivatives without a known smoothing window. Noise does this, but so can a very sharp real peak.
    ``competing_peaks`` lists separate maxima whose rate is within the same 15 %. There the choice of peak is fragile.
    ``derivatives`` = [(position, signed derivative)]. Values are not altered.
    """
    rate = -dict(derivatives)[peak_row]
    near = sorted(-v for i, v in derivatives if abs(temperature_c[i] - temperature_c[peak_row]) <= NEIGHBOURHOOD_C)
    typical = near[len(near) // 2]
    return {"check": NEIGHBOURHOOD_CHECK_ID, "span_c": NEIGHBOURHOOD_C, "rate_ratio_limit": MAX_RATE_RATIO,
            "competing_peaks": [{"row": i, "temperature_c": temperature_c[i], "rate": v}
                                for i, v in _competing(temperature_c, derivatives, peak_row)],
            "points": len(near), "median_rate": typical, "peak_rate": rate,
            "noise_sensitive": len(near) >= NEIGHBOURHOOD_POINTS and rate > MAX_RATE_RATIO * typical}
