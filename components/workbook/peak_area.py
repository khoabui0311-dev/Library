"""Baseline, peak and signed-area primitives on one reviewed measured interval.
No smoothing, gap bridging, auto branch selection or scientific unit conversion.
"""
from copy import deepcopy
import re
from peak_measure import measure_window
from workbook import digest, validate_binding
from analysis_bridge import confirm

__all__ = ['measure_window', 'run_peak_area']


def run_peak_area(book,graph,receipt,*,run_id,baseline,polarity,mode,peak_row_id=None):
    """Explicit execution from a current reviewed workbook selection receipt."""
    if not isinstance(run_id,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',run_id):
        raise ValueError('Explicit valid run ID required')
    b,_ = validate_binding(book,graph)
    p = receipt['selection']
    command = {k:p[k] for k in ('graph_id','base_revision','data_sha256','series_id','bounds','scope_row_ids')}
    command.update(kind='analysis-range',panel_id='panel-1')
    if confirm(b,graph,command,p)!=receipt:
        raise ValueError('Receipt integrity failure')
    if p['warnings'] or p['missing_row_ids'] or p['masked_row_ids'] or p['runs']!=[p['row_ids']]:
        raise ValueError('Peak/area requires one complete contiguous run without selection warnings')
    s = next(s for s in graph['series'] if s['id']==p['series_id'])
    indices = {r:i for i,r in enumerate(s['row_ids'])}
    ids = p['row_ids']; i = [indices[r] for r in ids]
    measurement = measure_window([s['x'][j] for j in i],[s['y'][j] for j in i],ids,
                                 baseline=baseline,polarity=polarity,mode=mode,peak_row_id=peak_row_id)
    binding = p['binding']
    result = dict(run_id=run_id,method='baseline_peak_area_v1',selection=deepcopy(receipt),
                  dataset_sha256=b['sha256'],requested_peak_row_id=peak_row_id,
                  units=dict(position=binding['x_unit'],fwhm=binding['x_unit'],height=binding['y_unit'],
                             area=dict(factors=[binding['y_unit'],binding['x_unit']])),
                  measurement=measurement,
                  assumptions='Measured vertices; piecewise linear baseline and trapezoidal area over actual sampled endpoints; no clipping or extrapolation; no smoothing; FWHM from nearest half-height crossings. No experimental uncertainty estimated.')
    return dict(result,result_sha256=digest(result))
