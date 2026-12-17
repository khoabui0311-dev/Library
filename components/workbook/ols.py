"""Standalone unweighted OLS with intercept on plain 1-D arrays.
Split out of linear_fit.py so it can be reused without workbook/graph bindings; linear_fit re-exports it.
"""
from math import isfinite
import numpy as np
import scipy
from scipy.stats import linregress


ASSUMPTIONS = 'Unweighted OLS with intercept; SE assumes independent homoscedastic residuals and fixed X; no unit conversion or method-specific inference.'


def _ols(x, y):
    if len(x)<3 or len(np.unique(x))<2 or not (np.isfinite(x).all() and np.isfinite(y).all()):
        raise ValueError('Need three finite observations and two distinct X values')
    constant = bool(np.all(y==y[0]))
    if constant:
        params = dict(slope=0.0, intercept=float(y[0]), slope_se=0.0, intercept_se=0.0)
        r2 = None
    else:
        fit = linregress(x,y)
        params = dict(slope=float(fit.slope), intercept=float(fit.intercept),
                      slope_se=float(fit.stderr), intercept_se=float(fit.intercept_stderr))
        r2 = float(fit.rvalue**2)
    pred = params['intercept'] + params['slope']*x
    residual = y-pred
    rss = float(residual@residual)
    if not all(isfinite(v) for v in [*params.values(),rss]) or not np.isfinite(pred).all():
        raise ValueError('Nonfinite regression result')
    if r2 is not None and not isfinite(r2):
        raise ValueError('Nonfinite R squared')
    warnings = []
    if constant:
        warnings.append('Constant Y: R squared undefined')
    if len(np.unique(x)) != len(x):
        warnings.append('Repeated X: independence of observations not established')
    return dict(parameters=params, r_squared=r2, rss=rss, pred=pred, residual=residual, warnings=warnings)


def fit_xy(x, y):
    """Standalone unweighted OLS with intercept on plain 1-D sequences.

    Same numerical path as run_linear, without workbook/graph/receipt binding.
    Returns parameters (slope, intercept and their SEs), statistics, fitted and
    residual values, warnings and assumptions. Units are the caller's job.
    """
    x = np.asarray(x, dtype=float); y = np.asarray(y, dtype=float)
    if x.ndim != 1 or y.shape != x.shape:
        raise ValueError('x and y must be 1-D sequences of equal length')
    f = _ols(x, y)
    return dict(method='linear_ols_intercept_v1', engine=f'SciPy {scipy.__version__}',
                parameters=f['parameters'],
                statistics=dict(n=len(x), degrees_of_freedom=len(x)-2, r_squared=f['r_squared'], rss=f['rss']),
                fitted_y=f['pred'].tolist(), residual_y=f['residual'].tolist(),
                warnings=f['warnings'], assumptions=ASSUMPTIONS)
