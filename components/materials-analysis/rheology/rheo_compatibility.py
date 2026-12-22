"""Conservative matching of oscillatory LVR evidence to measurement conditions.

A compatible amplitude sweep supports an oscillatory measurement only; it
never independently verifies linear step-strain relaxation.
"""
from __future__ import annotations

import math
from numbers import Real


def _finite(value):
    """True for a real number with a finite float value. Booleans never qualify."""
    try:
        return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value)
    except OverflowError:  # an integer beyond the float range
        return False


def assess_lvr_compatibility(lvr_result, *, applied_strain_percent,
                             experiment_mode, temperature_c, frequency_hz,
                             specimen_id, geometry_id, material_state_id,
                             lvr_temperature_c, lvr_frequency_hz,
                             lvr_specimen_id, lvr_geometry_id,
                             lvr_material_state_id, lvr_mode="oscillatory_shear",
                             temperature_tolerance_c=0.0,
                             frequency_relative_tolerance=1e-12):
    """Check conditions and the *measured* conservative LVR amplitude bound.

    IDs must refer to the same physical specimen, geometry and material
    state. No temperature/frequency interpolation or sample-wide inference.
    """
    numbers = (applied_strain_percent, temperature_c, frequency_hz,
               lvr_temperature_c, lvr_frequency_hz, temperature_tolerance_c,
               frequency_relative_tolerance)
    if any(not isinstance(v, (int, float)) or not _finite(v) for v in numbers):
        raise ValueError("Conditions must be finite numeric values")
    if (temperature_c <= -273.15 or lvr_temperature_c <= -273.15
            or applied_strain_percent <= 0 or frequency_hz <= 0 or lvr_frequency_hz <= 0
            or temperature_tolerance_c < 0
            or not 0 <= frequency_relative_tolerance < 1):
        raise ValueError("Invalid strain, frequency or matching tolerance")
    if not isinstance(lvr_result, dict):
        raise ValueError("lvr_result must be a screening report")
    result = {
        "status": "not_directly_verified",
        "reason": None,
        "step_strain_verified": False,
        "supporting_oscillatory_evidence": False,
    }
    if experiment_mode != "oscillatory_shear" or lvr_mode != "oscillatory_shear":
        result["reason"] = "Oscillatory shear LVR does not certify step-strain or tensile linearity"
        return result
    if (not all(isinstance(v, str) and v.strip() for v in (
            specimen_id, geometry_id, material_state_id,
            lvr_specimen_id, lvr_geometry_id, lvr_material_state_id))
            or specimen_id != lvr_specimen_id
            or geometry_id != lvr_geometry_id
            or material_state_id != lvr_material_state_id):
        result["reason"] = "Specimen, geometry or material state differs or is unknown"
        return result
    # Preserve keyword compatibility with older hosts. A caller may tighten
    # matching, but cannot extend evidence to another measured condition.
    if temperature_c != lvr_temperature_c:
        result["reason"] = "Temperature not directly matched; no interpolation allowed"
        return result
    if abs(frequency_hz-lvr_frequency_hz) > (
            min(frequency_relative_tolerance, 1e-12)*lvr_frequency_hz):
        result["reason"] = "Oscillatory frequency not directly matched"
        return result
    if lvr_result.get("x_unit", "%") != "%" or lvr_result.get("quality_flags"):
        result["reason"] = "Need reliable strain-based evidence"
        return result
    if lvr_result.get("status") not in (
            "departure_detected", "no_departure_in_measured_range"):
        result["reason"] = "No reliable low-amplitude plateau"
        return result
    limit = lvr_result.get("highest_measured_in_range_strain_percent")
    if (not isinstance(limit, (int, float)) or not _finite(limit) or limit <= 0):
        result["reason"] = "No valid measured amplitude bound"
        return result
    bounds = lvr_result.get("plateau_strain_range_percent")
    if bounds and applied_strain_percent < bounds[0]:
        result["reason"] = "Strain below the screened reference range"
        return result
    result["supporting_oscillatory_evidence"] = True
    if applied_strain_percent <= limit:
        result["status"] = "verified_oscillatory_lvr"
        result["reason"] = "Amplitude within screened bound under matched conditions"
    elif (lvr_result.get("status") == "departure_detected"
          and applied_strain_percent >=
          lvr_result.get("first_departure_strain_percent", float("inf"))):
        result["status"] = "outside_measured_lvr"
        result["reason"] = "Amplitude at or beyond measured departure"
    else:
        result["reason"] = "Amplitude falls between last in-range and first out-of-range measurements"
    return result


def screen_frequency_points(frequency_result, amplitude_result, *,
                            frequency_conditions, amplitude_conditions):
    """Match measured frequencies one at a time, never an entire sweep."""
    f, a = frequency_conditions, amplitude_conditions
    values = frequency_result["frequency_hz"]
    ids = frequency_result["source_rows"]
    if not values or len(ids) != len(values):
        raise ValueError("Each frequency must have a source identity")
    missing = (any(c.get(k) is None for c, k in (
        (f, "strain_percent"), (f, "temperature_c"), (a, "temperature_c"), (a, "frequency_hz")))
        or amplitude_result.get("x_unit") != "%")
    rows = []
    for row, hz in zip(ids, values):
        if missing:
            status = "not_directly_verified"
            reason = "Need strain-based evidence, temperature, frequency and applied strain."
        else:
            report = assess_lvr_compatibility(
                amplitude_result, applied_strain_percent=f["strain_percent"],
                experiment_mode=f.get("experiment_mode", "oscillatory_shear"),
                lvr_mode=a.get("experiment_mode", "oscillatory_shear"),
                temperature_c=f["temperature_c"], frequency_hz=hz,
                lvr_temperature_c=a["temperature_c"], lvr_frequency_hz=a["frequency_hz"],
                specimen_id=f.get("specimen_id"), lvr_specimen_id=a.get("specimen_id"),
                geometry_id=f.get("geometry_id"), lvr_geometry_id=a.get("geometry_id"),
                material_state_id=f.get("material_state_id"),
                lvr_material_state_id=a.get("material_state_id"))
            status, reason = report["status"], report["reason"]
        rows.append(dict(source_row=row, frequency_hz=hz, status=status, reason=reason))
    return dict(rows=rows, whole_frequency_sweep_verified=False, step_strain_verified=False,
                warning="Only individual oscillatory points are screened. No temperature interpolation.")
