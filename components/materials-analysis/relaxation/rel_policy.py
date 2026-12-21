# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
"""Versioned v2 Arrhenius regression policy; v1 engine remains unchanged."""

import math
from collections import defaultdict

import numpy as np
from scipy.stats import linregress

from rel_kinetics import KineticsEngine, R_GAS, physical_pairs

MEAN_POLICY = "equal_temperature_mean_ln_tau_v1"
LEGACY_POLICY = "legacy_all_observations_v0"
LIMITATIONS = ("Conditional on fitted tau; tau-fit uncertainty is not propagated. "
               "Equal temperature weights ignore unequal replicate counts and heteroscedasticity. "
               "Grouping uses exact stored temperatures; no rounding or tolerance.")


def validate_policy(policy):
    if policy not in (MEAN_POLICY, LEGACY_POLICY):
        raise ValueError("Unknown Arrhenius regression policy")
    return policy


def policy_settings(settings, *, historical=False):
    """Pin a policy without mutating saved settings or non-Arrhenius models."""
    settings = dict(settings or {})
    if settings.get("kinetic_model", "Arrhenius") == "Arrhenius":
        settings.setdefault("arrhenius_policy", LEGACY_POLICY if historical else MEAN_POLICY)
        validate_policy(settings["arrhenius_policy"])
    return settings


def temperature_means(temps, taus):
    """Exact measured-temperature groups; no interpolation or rounding."""
    temps, taus = physical_pairs(temps, taus)
    groups = defaultdict(list)
    for temp, tau in zip(temps, taus):
        groups[float(temp)].append(math.log(float(tau)))
    return [{"temperature_c": temp, "mean_ln_tau": math.fsum(logs) / len(logs),
             "n_replicates": len(logs)}
            for temp, logs in sorted(groups.items())]


def fit_arrhenius(temps, taus, policy=MEAN_POLICY, *, ols=None):
    """Fit equal-weight mean log-tau per temperature, or reproduce legacy fit."""
    validate_policy(policy)
    if policy == LEGACY_POLICY:
        return KineticsEngine().fit_arrhenius(*physical_pairs(temps, taus))
    means = temperature_means(temps, taus)
    if len(means) < 2:
        return None
    x = 1.0 / (np.array([m["temperature_c"] for m in means]) + 273.15)
    y = np.array([m["mean_ln_tau"] for m in means])
    # ANA-OLS-01 uses the same SciPy regression on this domain. Preserve
    # linregress for two temperatures and constant responses (different R²).
    if ols is not None and len(x) >= 3 and not np.all(y == y[0]) and np.unique(x).size >= 2:
        fit = ols(x, y)
        slope = fit["parameters"]["slope"]
        intercept = fit["parameters"]["intercept"]
        stderr = fit["parameters"]["slope_se"]
        r2 = fit["statistics"]["r_squared"]
    else:
        regression = linregress(x, y)
        slope, intercept, stderr = regression.slope, regression.intercept, regression.stderr
        r2 = regression.rvalue**2
    return {
        "Ea": slope * R_GAS / 1000,
        "Ea_std": stderr * R_GAS / 1000 if len(means) > 2 else np.nan,
        "R2": r2,
        "Params": {"slope": slope, "intercept": intercept},
        "Warning": None,
        "Plot": {"x": x, "y": y, "y_pred": slope*x + intercept},
    }

def r2_diagnostics(fit, temps, taus, policy):
    """Distinguish regression R² from scatter about that same fitted line.

    The observation diagnostic is 1 - SSE/SST on the individual log-times,
    not a second fitted model. It can be negative. For <=2 distinct
    temperatures, neither diagnostic is reported.
    """
    temps, taus = physical_pairs(temps, taus)
    basis = "temperature_means" if policy == MEAN_POLICY else "individual_observations"
    result = {"r2_basis": basis, "r2_regression": None, "r2_observations": None}
    if fit is None or len(set(temps)) <= 2:
        return result
    y = np.log(np.asarray(taus, dtype=float))
    x = 1.0 / (np.asarray(temps, dtype=float) + 273.15)
    prediction = fit["Params"]["slope"] * x + fit["Params"]["intercept"]
    sst = float(np.sum((y - np.mean(y))**2))
    sse = float(np.sum((y - prediction)**2))
    score = 1.0 - sse/sst if sst > 0 else None
    result["r2_regression"] = float(fit["R2"]) if math.isfinite(float(fit["R2"])) else None
    result["r2_observations"] = score if score is not None and math.isfinite(score) else None
    return result
