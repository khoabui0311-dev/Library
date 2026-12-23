# VitriFit © 2025 Vo Khoa Bui. Academic and Research License. See LICENSE and SOURCE.json.
"""Deterministic multi-start least squares for two-component fits."""
import numpy as np
from scipy.optimize import curve_fit


def prony_starts(t, guess, bounds):
    """Include the historical guess, then span fractions and observable time scales."""
    span = float(t[-1] - t[0])
    lo, hi = np.asarray(bounds[0]), np.asarray(bounds[1])
    starts = [np.asarray(guess, dtype=float)]
    for fraction in (.2, .5, .8):
        for fast, slow in ((.001, .1), (.01, 1.), (.1, 10.), (.3, .7)):
            seed = np.array(guess, dtype=float)
            seed[:3] = [fraction, span * fast, span * slow]
            starts.append(np.clip(seed, lo + 1e-10, hi - 1e-10))
    # A second plateau guess tests competition between slow decay and a plateau.
    if len(guess) == 4:
        starts += [np.r_[seed[:3], .001] for seed in starts[1:]]
    return starts


def dual_kww_starts(t, g, guess, bounds):
    """Historical guess, then twelve seeds scaled by the observed 1/e level.

    Row positions depend on sampling: a linear grid puts both historical seeds
    in the tail. The level is only a seed and never a reported relaxation time.
    """
    lo, hi = np.asarray(bounds[0]), np.asarray(bounds[1])
    level = max(t[t > 0][0], t[np.argmin(np.abs(g - np.exp(-1)))])
    starts = [np.asarray(guess, dtype=float)]
    for fraction in (.3, .7):
        for fast, slow in ((.02, 1.5), (.1, 2.), (.3, 5.)):
            for beta in (.6, .9):
                seed = np.array([fraction, level*fast, beta, level*slow, beta])
                starts.append(np.clip(seed, lo + 1e-10, hi - 1e-10))
    return starts


def dual_kww_scan_starts(t, g, bounds, *, times=24, betas=(.4, .55, .7, .85, 1.), strata=8):
    """Seeds from a coarse scan of every pair of modes, including weak ones.

    With each mode divided by its value at the reference, the measured ratio is
    a*y1 + (1-a)*y2, linear in a. The best a then has a closed form, so all
    pairs of times and exponents can be compared without a nonlinear fit. The
    best pair for each range of fast and of slow times is kept, so a mode that
    contributes little still gets a start. These are seeds, not estimates.
    """
    lo, hi = np.asarray(bounds[0]), np.asarray(bounds[1])
    tau, beta = (v.ravel() for v in np.meshgrid(np.geomspace(t[t > 0][0], t[-1], times), betas, indexing='ij'))
    offset = (t[0]/tau)**beta
    modes = np.exp(offset[:, None] - (t[None, :]/tau[:, None])**beta[:, None]) - g
    first, second = np.triu_indices(len(tau), 1)
    distinct = tau[first] < tau[second]
    first, second = first[distinct], second[distinct]
    gram = modes @ modes.T
    aa, bb, ab = gram[first, first], gram[second, second], gram[first, second]
    curvature = aa + bb - 2*ab
    share = np.clip((bb-ab)/np.where(curvature > 0, curvature, 1.), 1e-4, 1-1e-4)
    rss = share**2*aa + (1-share)**2*bb + 2*share*(1-share)*ab
    starts, seen = [], set()
    for members in np.array_split(np.arange(times), strata):
        for mode in (first, second):
            rows = np.flatnonzero(np.isin(mode//len(betas), members))
            if not len(rows):
                continue
            k = rows[np.argmin(rss[rows])]
            if k in seen:
                continue
            seen.add(k)
            i, j = first[k], second[k]
            # Convert the share at the reference to the loading amplitude A.
            logit = np.log(share[k]/(1-share[k])) + offset[i] - offset[j]
            amplitude = 1/(1+np.exp(-np.clip(logit, -700, 700)))
            starts.append(np.clip([amplitude, tau[i], beta[i], tau[j], beta[j]], lo + 1e-10, hi - 1e-10))
    return starts


def _fit_multistart(prediction, t, g, starts, bounds, ordered_params, tau_indices, label, solver, *, scan_starts=()):
    """Choose minimum RSS; near-best spread is a heuristic, never a confidence interval."""
    candidates, trials = [], []
    seeds = [(seed, 'grid', 15000) for seed in starts] + [(seed, 'scan', 400) for seed in scan_starts]
    for index, (seed, origin, limit) in enumerate(seeds):
        trial = {'start': index + 1, 'origin': origin, 'initial_parameters': seed.tolist()}
        try:
            params, covariance = solver(prediction, t, g, p0=seed, bounds=bounds,
                                        maxfev=limit, x_scale='jac')
            residual = g - prediction(t, *params)
            rss = float(residual @ residual)
            if not np.isfinite(rss) or not np.all(np.isfinite(params)):
                raise ValueError('Nonfinite fit parameters or residuals')
            ordered = ordered_params(params)
            trial.update(success=True, rss=rss, parameters=ordered.tolist())
            candidates.append((rss, index + 1, params, covariance, ordered))
        except (RuntimeError, ValueError, FloatingPointError) as exc:
            trial.update(success=False, error=str(exc))
        trials.append(trial)
    if not candidates:
        raise RuntimeError(f'All {len(seeds)} {label} starting guesses failed.')
    best = min(candidates, key=lambda candidate: candidate[0])
    tolerance = max(best[0] * .001, 1e-12)
    near = [candidate for candidate in candidates if candidate[0] <= best[0] + tolerance]
    times = np.array([candidate[4][list(tau_indices)] for candidate in near])
    spread = (times.max(axis=0) - times.min(axis=0)) / best[4][list(tau_indices)] * 100
    diagnostics = {
        'method': 'deterministic multi-start bounded least squares',
        'attempted_starts': len(seeds), 'converged_starts': len(candidates),
        'best_start': best[1], 'best_rss': best[0], 'near_best_starts': len(near),
        'near_best_rss_tolerance': tolerance,
        'near_best_tau_min_s': times.min(axis=0).tolist(),
        'near_best_tau_max_s': times.max(axis=0).tolist(),
        'near_best_tau_spread_percent': spread.tolist(),
        'trials': trials,
    }
    return best[2], best[3], diagnostics


def _ordered_prony(params):
    ordered = params.copy()
    if ordered[1] > ordered[2]:
        ordered[:3] = [1 - ordered[0], ordered[2], ordered[1]]
    return ordered


def _ordered_dual(params):
    A, tau1, beta1, tau2, beta2 = params
    return params.copy() if tau1 <= tau2 else np.array([1-A, tau2, beta2, tau1, beta1])


def fit_prony_multistart(prediction, t, g, guess, bounds, *, _solver=curve_fit):
    return _fit_multistart(prediction, t, g, prony_starts(t, guess, bounds), bounds,
                           _ordered_prony, (1, 2), 'two-Maxwell', _solver)


def fit_dual_kww_multistart(prediction, t, g, guess, bounds, *, _solver=curve_fit):
    return _fit_multistart(prediction, t, g, dual_kww_starts(t, g, guess, bounds), bounds,
                           _ordered_dual, (1, 3), 'dual-KWW', _solver,
                           scan_starts=dual_kww_scan_starts(t, g, bounds))


def single_kww_supported(prediction, t, g, guesses, bounds, rss, parameters, *, _solver=curve_fit):
    """True if one KWW with a free reference offset has a BIC at least as low.

    The offset lets noise in the reference be explained without a second mode.
    This screens the second mode on these data. It is not proof of one process.
    """
    best = np.inf
    offset_bounds = (list(bounds[0]) + [0.], list(bounds[1]) + [2.])
    for guess in guesses:
        try:
            params, _ = _solver(lambda x, tau, beta, offset: offset*prediction(np.r_[t[0], x], tau, beta)[1:],
                                t[1:], g[1:], p0=[*np.clip(guess, *bounds), 1.], bounds=offset_bounds,
                                maxfev=15000, x_scale='jac')
            residual = g[1:] - params[2]*prediction(t, *params[:2])[1:]
            best = min(best, float(residual @ residual))
        except (RuntimeError, ValueError, FloatingPointError):
            continue
    if not np.isfinite(best):
        return None
    n = len(t) - 1
    bic = lambda error, count: n*np.log(max(error, 1e-15)/n) + count*np.log(n)
    return bool(bic(best, 3) <= bic(rss, parameters))


def residual_diagnostics(residuals):
    """Descriptive adjacent-observation correlation; no significance test is implied."""
    residuals = np.asarray(residuals, dtype=float)
    rmse = float(np.sqrt(np.mean(residuals ** 2)))
    left, right = residuals[:-1], residuals[1:]
    correlation = None
    if len(left) >= 3 and rmse > 1e-8 and min(np.std(left), np.std(right)) > 1e-12:
        correlation = float(np.corrcoef(left, right)[0, 1])
    return {'rmse_normalized': rmse, 'lag1_correlation': correlation,
            'structured_residuals': correlation is not None and abs(correlation) >= .5}
