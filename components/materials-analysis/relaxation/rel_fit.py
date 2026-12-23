# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
import numpy as np
from rel_ids import PRONY, TAU_INDICES
from rel_analyzer import CurveAnalyzer
from rel_processing import SelectionProcessor
from rel_observations import relaxation_crossing


def analyze_selected(t, g, temperature_c, model="Single_KWW", plateau_mode="Zero", fixed_plateau_mpa=0,
                 component="characteristic", *, analyzer_type=CurveAnalyzer,
                     crossing=relaxation_crossing):
    """Fit explicitly retained seconds and MPa at temperature_c, without auto trim.

    Return the tau definition, intrinsic tau in seconds, first-reference 1/e
    measurement and detailed CurveAnalyzer record. No reordering of rows.
    """
    if model not in ("Maxwell", "Single_KWW", "Dual_KWW", PRONY):
        raise ValueError("Unknown model")
    if component not in ("characteristic", "fast", "slow"):
        raise ValueError("Unknown relaxation-time component")
    if model in ("Maxwell", "Single_KWW") and component != "characteristic":
        raise ValueError("Single-mode models have only characteristic tau")
    if model in ("Dual_KWW", PRONY) and component == "characteristic":
        raise ValueError("Select the fast or slow component for multi-mode models")
    t = np.asarray(t, dtype=float)
    g = np.asarray(g, dtype=float)
    if t.ndim != 1 or g.shape != t.shape:
        raise ValueError("Selected time and modulus must be matching vectors")
    if len(t) < 8:
        raise ValueError("At least eight measured points are required for fitting")
    if not np.all(np.isfinite(t)) or not np.all(np.isfinite(g)):
        raise ValueError("Selected data includes non-finite time or modulus values")
    if np.any(g <= 0):
        raise ValueError("Selected data includes non-positive modulus; exclude artifacts explicitly")
    # Fitter must receive strictly increasing time. Do not reindex source data:
    # mask indices always refer to immutable instrument row positions.
    if np.any(np.diff(t) <= 0):
        raise ValueError("Selected raw time is not strictly increasing; inspect and exclude duplicates")
    if np.any(t < 0):
        raise ValueError("Selected data includes negative elapsed time")
    # A host retaining row identities can supply REL-CROSS-01 here.
    raw_crossing = crossing(t, g)
    fitter = analyzer_type()
    fitter.processor = SelectionProcessor()
    raw = {'Time': t, 'Modulus': g}
    analyzed = fitter.fit_one_temp(temperature_c, raw, fit_model=model,
                                   plateau_mode=plateau_mode,
                                   fixed_plateau=float(fixed_plateau_mpa))
    if not analyzed.get("Valid") or not analyzed.get("Fits", {}).get(model, {}).get("success"):
        raise ValueError(str(analyzed.get("Reason", "Nonlinear fit failed")))
    fit = analyzed["Fits"][model]
    params = np.asarray(fit["popt"], dtype=float)
    indices = TAU_INDICES[model]
    if len(indices) == 1:
        tau = float(params[indices[0]])
    else:
        tau = float(params[indices[0 if component == "fast" else -1]])
    if not all(np.isfinite(params[i]) and params[i] > 0 for i in indices):
        raise ValueError("Fitted relaxation times must be finite and positive")
    definition = f"fit:{model}:{component}"
    analyzed["Preprocessing"].update(automatic_preprocessing=False, selection="explicit_revision_mask")
    return definition, tau, raw_crossing, analyzed
