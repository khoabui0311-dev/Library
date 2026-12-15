"""Reviewed selection -> versioned linear OLS result; never mutates graph/workbook.
Generic identity-coordinate regression, not a complete electrochemical method.
"""
from copy import deepcopy
from math import isfinite
import re
import numpy as np
import scipy
from scipy.stats import linregress
from workbook import digest, validate_binding
from analysis_bridge import confirm


def run_linear(book, graph, receipt, *, run_id, acknowledge_warnings=False):
    if not isinstance(run_id, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}', run_id):
        raise ValueError('Explicit valid run ID required')
    if type(acknowledge_warnings) is not bool:
        raise ValueError('Warning acknowledgement must be explicit boolean')
    b, _ = validate_binding(book, graph)
    p = receipt['selection']
    command = {k:p[k] for k in ('graph_id','base_revision','data_sha256','series_id','bounds','scope_row_ids')}
    command.update(kind='analysis-range', panel_id='panel-1')
    if confirm(b, graph, command, p) != receipt:
        raise ValueError('Receipt integrity failure')
    if p['warnings'] and not acknowledge_warnings:
        raise ValueError('Review selection warnings before fitting')
    s = next(s for s in graph['series'] if s['id']==p['series_id'])
    indices = {r:i for i,r in enumerate(s['row_ids'])}
    ids = p['row_ids']
    i = [indices[r] for r in ids]
    x, y = np.array([s['x'][j] for j in i], dtype=float), np.array([s['y'][j] for j in i], dtype=float)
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
    warnings = list(p['warnings'])
    if constant:
        warnings.append('Constant Y: R squared undefined')
    if len(np.unique(x)) != len(x):
        warnings.append('Repeated X: independence of observations not established')
    binding = p['binding']
    rows = [dict(source_row_id=r, x=float(a), observed_y=float(v), fitted_y=float(f), residual_y=float(e))
            for r,a,v,f,e in zip(ids,x,y,pred,residual)]
    result = dict(run_id=run_id, method='linear_ols_intercept_v1', engine=f'SciPy {scipy.__version__}',
                  selection=deepcopy(receipt), dataset_sha256=b['sha256'], parameters=params,
                  units=dict(slope=dict(numerator=binding['y_unit'], denominator=binding['x_unit']),
                             intercept=binding['y_unit'], residual=binding['y_unit']),
                  statistics=dict(n=len(x), degrees_of_freedom=len(x)-2, r_squared=r2, rss=rss),
                  rows=rows, roles=dict(fitted_y='fit_at_measured_x', residual_y='residual'),
                  warnings=warnings, acknowledged_selection_warnings=acknowledge_warnings,
                  assumptions='Unweighted OLS with intercept; SE assumes independent homoscedastic residuals and fixed X; no unit conversion or method-specific inference.')
    return dict(result, result_sha256=digest(result))
