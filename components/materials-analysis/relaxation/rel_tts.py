# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
# -*- coding: utf-8 -*-
"""
Created on Thu Dec  4 15:33:24 2025

@author: khoab
"""

import numpy as np
from rel_ids import TAU_INDICES
from rel_decay import conditional_relaxation

class TTSEngine:
    def __init__(self):
        pass

    def generate_mastercurve(self, results, ref_temp=None, ref_curve_id=None,
                             normalization='observed', component='slow'):
        """
        Shifts curves horizontally to create a Mastercurve.
        Shift Factor a_T = tau(T) / tau(T_ref)
        Average all replicates at ref_temp unless ref_curve_id explicitly selects one.
        """
        if not results: return None
        if normalization not in ('observed', 'model_initial', 'absolute'):
            raise ValueError('Unknown mastercurve normalization')
        if component not in ('fast', 'slow'):
            raise ValueError('Component must be fast or slow')
        for res in results:
            fit = res.get('Fits', {}).get(res.get('Best_Model'), {})
            if not res.get('Valid', False) or not fit.get('success', False):
                raise ValueError('Mastercurve requires successful fits for every selected curve')
            if not np.all(np.isfinite(fit['popt'])):
                raise ValueError('Mastercurve requires finite parameters')

        # 1. Sort results by Temperature
        sorted_res = sorted(results, key=lambda x: x['Temp'])

        # 2. Pick Reference Temperature (middle temp usually best, or user defined)
        if ref_temp is None and ref_curve_id is None:
            # Default to the one in the middle
            mid_idx = len(sorted_res) // 2
            ref_temp = sorted_res[mid_idx]['Temp']

        T_ref = ref_temp

        # Get Ref Tau (from the Best Model fit)
        # We need a robust Tau. Let's extract Tau from the fit parameters.
        def get_tau(res):
            best = res['Best_Model']
            popt = res['Fits'][best]['popt']
            if best not in TAU_INDICES:
                raise ValueError('Unknown relaxation model')
            return popt[TAU_INDICES[best][-1 if component == 'slow' else 0]]

        if ref_curve_id is not None:
            ref_results = [r for r in sorted_res if r.get('Curve_ID') == ref_curve_id]
            if len(ref_results) != 1:
                raise ValueError('Reference curve ID must identify exactly one selected curve')
            if ref_temp is not None and ref_results[0]['Temp'] != ref_temp:
                raise ValueError('Reference curve does not match the reference temperature')
            T_ref = ref_results[0]['Temp']
        else:
            ref_results = [r for r in sorted_res if r['Temp'] == T_ref]
        if not ref_results:
            raise ValueError(f'Reference temperature {T_ref} not found in results')

        tau_refs = [get_tau(r) for r in ref_results]
        if any(tau <= 0 or not np.isfinite(tau) for tau in tau_refs):
            raise ValueError('Every reference relaxation time must be finite and positive')
        tau_ref = float(np.mean(tau_refs))

        if tau_ref <= 0 or not np.isfinite(tau_ref):
            raise ValueError('Reference relaxation time must be finite and positive')

        master_t = []
        master_g = []
        shift_factors = {}
        vertical_factors = {}

        for res in sorted_res:
            T = res['Temp']
            tau = get_tau(res)
            if tau <= 0 or not np.isfinite(tau):
                raise ValueError('Relaxation times must be finite and positive')

            # Calculate Shift Factor a_T
            aT = tau / tau_ref
            curve_id = res.get('Curve_ID', str(T))
            if curve_id in shift_factors:
                raise ValueError('Each replicate must have a unique curve identifier')
            shift_factors[curve_id] = aT

            # Shift Time: t_master = t / aT
            # Logarithmic shift: log(t) - log(aT)
            t_shifted = res['Raw']['t'] / aT
            g_raw = res['Raw']['g']
            factor = 1.0
            if normalization == 'absolute':
                factor = float(res['Raw']['G0'])
            elif normalization == 'model_initial':
                fit = res['Fits'][res['Best_Model']]
                q = fit.get('G_inf', 0.) / res['Raw']['G0']
                with np.errstate(over='ignore', invalid='ignore'):
                    initial_ratio = q + (1-q)*conditional_relaxation(
                        res['Best_Model'], 0., fit['popt'], res['Raw']['t'][0])
                if not np.isfinite(initial_ratio) or initial_ratio <= 0:
                    raise ValueError('Zero-time modulus extrapolation is not numerically resolved.')
                factor = float(1/initial_ratio)
            vertical_factors[curve_id] = factor

            master_t.append(t_shifted)
            master_g.append(g_raw * factor)

        # Concatenate
        full_t = np.concatenate(master_t)
        full_g = np.concatenate(master_g)

        # Sort for plotting
        sort_idx = np.argsort(full_t)

        return {
            "T_ref": T_ref,
            "Tau_ref": tau_ref,
            "Reference_mode": 'curve' if ref_curve_id is not None else 'arithmetic_mean',
            "Reference_curve_ids": [r.get('Curve_ID', str(r['Temp'])) for r in ref_results],
            "Master_t": full_t[sort_idx],
            "Master_g": full_g[sort_idx],
            "Shifts": shift_factors,
            "Vertical_factors": vertical_factors,
            "Normalization": normalization, "Component": component,
            "Warning": 'Shifted curves are not a validated mastercurve. Check overlap, shape changes and normalization; zero-time normalization is model extrapolation.'
        }


def _supported_interpolation(log_grid, t, g, indices):
    """Interpolate in log time only inside contiguous retained raw segments."""
    values = np.full(log_grid.shape, np.nan)
    positive = t > 0
    t, g, indices = t[positive], g[positive], indices[positive]
    for segment in np.split(np.arange(len(t)), np.flatnonzero(np.diff(indices) != 1)+1):
        if len(segment) < 2:
            continue
        x = np.log10(t[segment])
        covered = (log_grid >= x[0]) & (log_grid <= x[-1])
        values[covered] = np.interp(log_grid[covered], x, g[segment])
    return values


def overlap(a, b):
    t1, y1, i1 = a
    t2, y2, i2 = b
    low = max(np.log10(t1[t1 > 0].min()), np.log10(t2[t2 > 0].min()))
    high = min(np.log10(t1.max()), np.log10(t2.max()))
    span = max(0., high-low)
    result = {"overlap_decades": span, "grid_points": 0,
              "supported_fraction": 0., "rmse": None, "relative_rmse": None}
    if span <= 0:
        return result
    grid = np.linspace(low, high, 128)
    ya = _supported_interpolation(grid, t1, y1, i1)
    yb = _supported_interpolation(grid, t2, y2, i2)
    valid = np.isfinite(ya) & np.isfinite(yb)
    count = int(valid.sum())
    result.update(grid_points=count, supported_fraction=count/len(grid))
    if count >= 2:
        scale = max(float(np.max(np.abs(ya[valid]))), float(np.max(np.abs(yb[valid]))))
        relative = float(np.sqrt(np.mean((ya[valid]/scale-yb[valid]/scale)**2)))
        result.update(rmse=relative*scale, relative_rmse=relative)
    return result
