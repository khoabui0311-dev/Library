"""Reviewed selection -> versioned linear OLS result; never mutates graph/workbook.
Generic identity-coordinate regression, not a complete electrochemical method.
"""
from copy import deepcopy
import re
import numpy as np
import scipy
from ols import ASSUMPTIONS, _ols, fit_xy
from workbook import digest, validate_binding
from analysis_bridge import confirm

__all__ = ['fit_xy', 'run_linear']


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
    f = _ols(x, y)
    params, r2, rss, pred, residual = f['parameters'], f['r_squared'], f['rss'], f['pred'], f['residual']
    warnings = list(p['warnings']) + f['warnings']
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
                  assumptions=ASSUMPTIONS)
    return dict(result, result_sha256=digest(result))
