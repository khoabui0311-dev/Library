"""Baseline, peak and signed-area primitives on one reviewed measured interval.
No smoothing, gap bridging, auto branch selection or scientific unit conversion.
"""
from copy import deepcopy
from math import isfinite
import re
import numpy as np
from core import integrate
from workbook import digest, validate_binding
from analysis_bridge import confirm


def _vector(values):
    if any(type(v) not in (int, float) or not isfinite(v) for v in values):
        raise ValueError('Finite numeric samples required')
    return np.asarray(values, dtype=float)


def _peaks(z):
    """Strict interior maxima and exactly flat interior peak plateaus."""
    out = []
    i = 1
    while i < len(z)-1:
        j = i
        while j+1 < len(z) and z[j+1] == z[i]:
            j += 1
        if j < len(z)-1 and z[i] > 0 and z[i-1] < z[i] > z[j+1]:
            out.append((i,j))
        i = j+1
    return out


def _crossing(x,z,start,step,half):
    i = start
    while 0 <= i+step < len(x):
        j = i+step
        if z[j] <= half:
            # First crossing while moving away from the peak. No extrapolation.
            if z[j] == half:
                return float(x[j])
            return float(x[i] + (x[j]-x[i])*(z[i]-half)/(z[i]-z[j]))
        i = j
    return None


def measure_window(x, y, row_ids, *, baseline, polarity, mode, peak_row_id=None):
    """Pure primitive; caller must supply one contiguous acquisition run.

    baseline={'kind':'zero'} or {'kind':'anchors','row_ids':[...]} with
    measured endpoint anchors mandatory. Interior anchors are optional.
    polarity is 'positive' or 'negative'; mode is 'area' or 'peak'.
    """
    x,y = _vector(x),_vector(y)
    ids = list(row_ids)
    if x.ndim != 1 or y.shape != x.shape or len(x) != len(ids) or len(x)<2:
        raise ValueError('Invalid interval shape')
    if any(not isinstance(r,str) or not r for r in ids) or len(set(ids))!=len(ids):
        raise ValueError('Stable unique row IDs required')
    if polarity not in ('positive','negative') or mode not in ('area','peak'):
        raise ValueError('Explicit polarity and measurement mode required')
    if mode=='area' and peak_row_id is not None:
        raise ValueError('Peak row is not an area-only option')
    d = np.diff(x)
    ascending,descending = bool(np.all(d>0)),bool(np.all(d<0))
    if not (ascending or descending) or not np.isfinite(d).all():
        raise ValueError('One strictly monotone acquisition run required')
    order = slice(None) if ascending else slice(None,None,-1)
    xa,ya,ri = x[order],y[order],ids[order]
    if not isinstance(baseline,dict):
        raise ValueError('Explicit baseline required')
    if baseline == {'kind':'zero'}:
        base = np.zeros_like(ya)
    elif set(baseline)=={'kind','row_ids'} and baseline['kind']=='anchors':
        anchors = baseline['row_ids']
        if not isinstance(anchors,list) or any(not isinstance(r,str) for r in anchors) or len(anchors)<2 or len(set(anchors))!=len(anchors) or not set(anchors)<=set(ri) or not {ri[0],ri[-1]}<=set(anchors):
            raise ValueError('Baseline anchors must be unique selected rows including both endpoints')
        idx = [i for i,r in enumerate(ri) if r in set(anchors)]
        base = np.interp(xa,xa[idx],ya[idx])
    else:
        raise ValueError('Unknown baseline specification')
    corrected = ya-base
    sign = 1 if polarity=='positive' else -1
    z = sign*corrected
    if not np.isfinite(z).all():
        raise ValueError('Nonfinite corrected values')
    integ = integrate(xa,corrected)
    if not isfinite(integ.value):
        raise ValueError('Nonfinite area')
    candidates = _peaks(z)
    warnings = []
    def describe(i,j):
        return dict(row_ids=ri[i:j+1][order], x_interval=[float(xa[i]),float(xa[j])],
                    height_magnitude=float(z[i]), unique_position=i==j)
    peak = None
    if mode=='peak':
        if peak_row_id is None:
            if len(candidates)!=1:
                raise ValueError('Expected one interior peak; select a specific peak row or revise range')
            i,j = candidates[0]
        else:
            selected = [(i,j) for i,j in candidates if peak_row_id in ri[i:j+1]]
            if len(selected)!=1:
                raise ValueError('Selected row is not an interior peak of requested polarity')
            i,j = selected[0]
        half = float(z[i])/2
        if half<=0:
            raise ValueError('Unresolvable half-height')
        left,right = _crossing(xa,z,i,-1,half),_crossing(xa,z,j,1,half)
        width = None if left is None or right is None else right-left
        if width is None:
            warnings.append('FWHM undefined: selected window lacks both half-height crossings')
        elif not isfinite(width) or width<=0:
            raise ValueError('Invalid half-height width')
        elif any((a,b)!=(i,j) and left<=xa[a]<=right for a,b in candidates):
            warnings.append('Half-height interval contains another local peak; width is not isolated-peak FWHM')
        if i!=j:
            warnings.append('Flat peak: no unique measured peak position')
        if len(candidates)>1:
            warnings.append('Multiple peaks: area covers the complete selected interval, not one isolated peak')
        peak = dict(describe(i,j),position=float(xa[i]) if i==j else None,
                    signed_height=float(corrected[i]), half_height_magnitude=half,
                    left_half_x=left,right_half_x=right,fwhm=width)
    rows = [dict(source_row_id=r,x=float(a),observed_y=float(v),baseline_y=float(b),corrected_y=float(c))
            for r,a,v,b,c in zip(ids,x,y,base[order],corrected[order])]
    return dict(baseline=deepcopy(baseline),polarity=polarity,mode=mode,
                acquisition_direction='increasing' if ascending else 'decreasing',
                actual_x_bounds=[float(xa[0]),float(xa[-1])],
                area=dict(signed_increasing_x=integ.value,
                          signed_acquisition=integ.value if ascending else -integ.value,
                          polarity_adjusted=sign*integ.value,coverage=integ.coverage),
                peak_candidates=[describe(i,j) for i,j in candidates],peak=peak,
                rows=rows,warnings=warnings)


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
