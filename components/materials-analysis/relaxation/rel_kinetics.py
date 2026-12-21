# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
import numpy as np
from scipy.stats import linregress, t as student_t
from scipy.optimize import curve_fit

R_GAS = 8.314462  # J/mol*K


def physical_pairs(temps_C, values):
    """Validate before grouping, pairing or converting to Kelvin."""
    try:
        temperatures = np.asarray(temps_C, dtype=float)
        values = np.asarray(values, dtype=float)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Expected numeric temperature and relaxation time vectors") from exc
    if (temperatures.ndim != 1 or values.ndim != 1
            or temperatures.shape != values.shape):
        raise ValueError("Temperature and relaxation time must be matching vectors")
    if not np.all(np.isfinite(temperatures)) or np.any(temperatures <= -273.15):
        raise ValueError("Temperatures must be finite and above absolute zero")
    if not np.all(np.isfinite(values)) or np.any(values <= 0):
        raise ValueError("Relaxation times must be finite and positive")
    return temperatures, values


def _validated_inputs(temps_C, values, minimum):
    """Keep the original engine's None result on invalid or insufficient data."""
    try:
        temperatures, values = physical_pairs(temps_C, values)
    except ValueError:
        return None
    if np.unique(temperatures).size < minimum:
        return None
    return temperatures + 273.15, values


def _vft_t0_bound(t0, lower, upper, tolerance_k=1e-3):
    if abs(t0 - lower) <= tolerance_k:
        return "lower"
    if abs(t0 - upper) <= tolerance_k:
        return "upper"
    return None


class KineticsEngine:
    def __init__(self):
        pass

    def fit_arrhenius(self, temps_C, taus):
        """
        Fits ln(tau) = ln(tau0) + Ea / (R * T)
        Returns: Ea (kJ/mol), R2, and fit curve.
        """
        inputs = _validated_inputs(temps_C, taus, 2)
        if inputs is None:
            return None
        T_K, taus = inputs
        inv_T = 1000.0 / T_K
        ln_tau = np.log(np.array(taus))

        # Linear regression: ln(tau) = slope * (1000/T) + intercept
        # Let's redo with standard 1/T for clarity
        inv_T_standard = 1.0 / T_K
        slope_std, intercept_std, r_std, p_val, stderr_std = linregress(inv_T_standard, ln_tau)

        Ea_J = slope_std * R_GAS
        Ea_kJ = Ea_J / 1000.0
        Ea_std_kJ = (stderr_std * R_GAS) / 1000.0 if len(taus) > 2 else np.nan
        warnings = []
        interval = None
        if len(taus) == 2:
            warnings.append('Two observations: uncertainty cannot be estimated.')
        else:
            half_width = float(student_t.ppf(.975, len(taus)-2) * Ea_std_kJ)
            interval = [float(Ea_kJ-half_width), float(Ea_kJ+half_width)]
            if interval[0] <= 0 <= interval[1]:
                warnings.append('The 95% regression interval includes zero; a nonzero Arrhenius slope is not resolved by this regression.')
        if Ea_kJ <= 0:
            warnings.append('Nonpositive apparent Ea: the extracted times do not show the positive slope expected for relaxation slowing on cooling. Review data, mode assignment and model suitability.')

        return {
            "Type": "Arrhenius",
            "Warning": ' '.join(warnings) or None,
            "Ea_CI95": interval,
            "Ea": Ea_kJ,
            "Ea_std": Ea_std_kJ,
            "R2": r_std**2,
            "Params": {"slope": slope_std, "intercept": intercept_std},
            "Plot": {"x": inv_T_standard, "y": ln_tau, "y_pred": slope_std*inv_T_standard + intercept_std}
        }

    def fit_vft(self, temps_C, taus):
        """
        Fits ln(tau) = A + B / (T - T0)
        """
        inputs = _validated_inputs(temps_C, taus, 4)
        if inputs is None:
            return None
        T_K, taus = inputs
        ln_tau = np.log(taus)

        def vft_func(T, A, B, T0):
            return A + B / (T - T0)

        # Bounds: T0 must be below min(T_K)
        try:
            p0 = [-10, 1000, T_K.min() - 50]
            bounds = ([-np.inf, 0, 0], [np.inf, np.inf, T_K.min() - 1])
            popt, _ = curve_fit(vft_func, T_K, ln_tau, p0=p0, bounds=bounds, maxfev=5000)

            # Calc R2
            pred = vft_func(T_K, *popt)
            if not np.all(np.isfinite(popt)) or not np.all(np.isfinite(pred)):
                return None
            ss_res = np.sum((ln_tau - pred)**2)
            ss_tot = np.sum((ln_tau - np.mean(ln_tau))**2)
            r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 0.0

            result = {
                "Type": "VFT",
                "R2": r2,
                "Params": {"A": popt[0], "B": popt[1], "T0": popt[2]},
                "Plot": {"x": 1.0/T_K, "y": ln_tau, "y_pred": pred} # Plotted vs 1/T for comparison
            }
            # Disclosure only: a T0 pinned on a bound is a constrained boundary solution
            # (e.g. Arrhenius-like data give T0 = 0 K); parameters are not changed.
            bound = _vft_t0_bound(popt[2], bounds[0][2], bounds[1][2])
            result["T0_at_bound"] = bound
            if bound:
                result["Warning"] = (f"VFT T0 is at its {bound} fit bound ({popt[2]:.3g} K); boundary "
                                     "solution, T0 is not determined by the data.")
            return result
        except (RuntimeError, ValueError, FloatingPointError):
            return None
