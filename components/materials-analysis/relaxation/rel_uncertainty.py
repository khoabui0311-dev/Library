# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
"""Local covariance for curves normalized by one noisy retained reference.

Every fitted ordinate is g(t)/g(reference), so noise in the reference shifts
all of them together. The usual (JᵀJ)⁻¹ RSS/(n-p) ignores that shared error.
"""
import numpy as np

UNCERTAINTY_METHOD = "reference_noise_sandwich_v1"
UNCERTAINTY_ASSUMPTIONS = (
    "First-order covariance including noise in the retained reference point. Assumes independent, "
    "equal-variance modulus errors that also apply to the reference, and the fitted model. "
    "Too small if noise grows with modulus. Not calibrated for correlated errors, model mismatch or "
    "parameters at a fit bound. Pending independent method approval.")


def _jacobian(prediction, t, params, bounds):
    lower, upper = np.asarray(bounds[0], dtype=float), np.asarray(bounds[1], dtype=float)
    columns = []
    for i, value in enumerate(params):
        step = 1e-5 * max(abs(value), 1e-3 if upper[i] <= 1 else abs(value))
        low, high = np.array(params, dtype=float), np.array(params, dtype=float)
        low[i], high[i] = max(lower[i], value-step), min(upper[i], value+step)
        columns.append((prediction(t, *high) - prediction(t, *low)) / (high[i]-low[i]))
    return np.column_stack(columns)


def reference_covariance(prediction, t, g, params, bounds, sensitivity):
    """Return covariance, plus the effect of relative reference noise on parameters.

    With y_i = f_i + e_i - s_i e_0, least squares gives
    Cov = σ² [(JᵀJ)⁻¹ + b bᵀ], b = (JᵀJ)⁻¹Jᵀs. σ² comes from residuals
    orthogonal to J and s, so it is independent of e_0. The reference row has
    no residual. sensitivity is s: -∂y/∂(relative reference error).
    Rank-deficient directions give infinite entries, never a finite error.
    """
    params = np.asarray(params, dtype=float)
    p = len(params)
    lower, upper = np.asarray(bounds[0], dtype=float), np.asarray(bounds[1], dtype=float)
    info = {"method": UNCERTAINTY_METHOD, "assumptions": UNCERTAINTY_ASSUMPTIONS,
            "status": "available", "noise_sd_normalized": None,
            "parameters_at_bounds": np.flatnonzero((params-lower <= 1e-6*np.maximum(1e-3, abs(lower)))
                                                    | (upper-params <= 1e-6*upper)).tolist()}
    unavailable = np.full((p, p), np.inf)
    J = _jacobian(prediction, t, params, bounds)[1:]
    s = np.asarray(sensitivity, dtype=float)[1:]
    residual = (g - prediction(t, *params))[1:]
    scale = np.linalg.norm(J, axis=0)
    if len(s) <= p+1 or not np.all(np.isfinite(J)) or np.any(scale == 0):
        return unavailable, np.full(p, np.nan), info | {"status": "not_determined"}
    U, singular, Vt = np.linalg.svd(J/scale, full_matrices=False)
    if singular[-1] <= 1e-7*singular[0]:
        return unavailable, np.full(p, np.nan), info | {"status": "not_determined"}
    root = Vt.T/singular/scale[:, None]
    projected = U.T @ s
    effect = root @ projected
    shared = s - U @ projected
    remainder = residual - U @ (U.T @ residual)
    dof = len(s) - p
    if np.linalg.norm(shared) > 1e-7*np.linalg.norm(s):
        remainder = remainder - shared*float(shared @ remainder)/float(shared @ shared)
        dof -= 1
    variance = float(remainder @ remainder) / dof
    info["noise_sd_normalized"] = float(np.sqrt(variance))
    return variance*(root @ root.T + np.outer(effect, effect)), effect, info
