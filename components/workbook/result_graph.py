"""Frozen analysis-result views for the existing graph renderer.
Derived vertex IDs are opaque and must be routed through resolve_result_pick.
No solver invocation, implicit extrapolation or new measured data.
"""
from copy import deepcopy
from math import isfinite, isclose, fsum, sqrt
import re
import numpy as np
from workbook import digest, validate_binding
from analysis_bridge import confirm
from figure_document import data_hash, overlay_packet


# View names and derived roles are method-specific, not guessed from labels.
VIEWS = {
    'linear_ols_intercept_v1': {'fit': ('fitted_y','Linear fit',True), 'residual': ('residual_y','Fit residuals',False)},
    'baseline_peak_area_v1': {'baseline': ('baseline_y','Measured and baseline',True), 'corrected': ('corrected_y','Baseline-corrected signal',False)},
}


def result_views(result):
    if result.get('method') not in VIEWS:
        raise ValueError('Unsupported result method')
    return tuple(VIEWS[result['method']])


# Comparisons use the native units. No fixed absolute floor (which would
# swallow tiny currents/areas); the optional scale bounds cancellation
# roundoff in the specific identity being checked.
_REL_TOL = 1e-10
_ROUND = 64 * np.finfo(float).eps


def _scalar(value, expected, what, *, scale=0.0):
    if (type(value) not in (int, float) or not isfinite(value)
            or not isfinite(expected) or not isfinite(scale)
            or not isclose(value, expected, rel_tol=_REL_TOL,
                           abs_tol=_ROUND * abs(scale))):
        raise ValueError(f'Inconsistent frozen {what}')


def _optional(value, expected, what):
    if expected is None:
        if value is not None:
            raise ValueError(f'Inconsistent frozen {what}')
    else:
        _scalar(value, expected, what)


def _coordinate(value, expected, what):
    # These are measured coordinates or the deterministic interpolation
    # from stored binary floats. A relative tolerance on an absolute X
    # offset could hide a large fraction of a narrow peak.
    if expected is None:
        _optional(value, None, what)
    elif type(value) not in (int, float) or not isfinite(value) or value != expected:
        raise ValueError(f'Inconsistent frozen {what}')


def _interval(value, expected, what):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f'Invalid frozen {what}')
    for v, e in zip(value, expected):
        _coordinate(v, e, what)


def _candidate_spans(z):
    """Enumerate maximal equal-height interior runs from *stored* corrected rows."""
    start = 0
    while start < len(z):
        end = start + 1
        while end < len(z) and z[end] == z[start]:
            end += 1
        if start and end < len(z) and z[start] > 0 and z[start-1] < z[start] > z[end]:
            yield start, end - 1
        start = end


def _candidate(record, ids, x, z, span, ascending):
    i, j = span
    members = ids[i:j+1]
    if record['row_ids'] != (members if ascending else members[::-1]):
        raise ValueError('Inconsistent frozen peak row identity')
    if record['unique_position'] is not (i == j):
        raise ValueError('Inconsistent frozen peak position identity')
    _interval(record['x_interval'], [x[i], x[j]], 'peak interval')
    _scalar(record['height_magnitude'], z[i], 'peak magnitude')


def _half_crossing(x, z, edge, step, half):
    # Verify the nearest bracketing segment, never extrapolate. This is a
    # row/summary consistency check, not a call to the peak/area method.
    for j in range(edge + step, len(x) if step > 0 else -1, step):
        if z[j] <= half:
            if z[j] == half:
                return x[j]
            i = j - step
            return x[i] + (x[j]-x[i]) * (z[i]-half) / (z[i]-z[j])
    return None


def _check_peak(result, rows):
    m = result['measurement']
    if (len(rows) < 2 or m['polarity'] not in ('positive', 'negative')
            or m['mode'] not in ('peak', 'area')):
        raise ValueError('Invalid frozen peak/area mode or interval')
    x = [r['x'] for r in rows]
    ascending = all(a < b for a, b in zip(x, x[1:]))
    if not ascending and not all(a > b for a, b in zip(x, x[1:])):
        raise ValueError('Invalid frozen peak/area X direction')
    if m['acquisition_direction'] != ('increasing' if ascending else 'decreasing'):
        raise ValueError('Inconsistent frozen acquisition direction')
    ordered = rows if ascending else rows[::-1]
    x = [r['x'] for r in ordered]
    ids = [r['source_row_id'] for r in ordered]
    y = [r['observed_y'] for r in ordered]
    corrected = [r['corrected_y'] for r in ordered]
    _interval(m['actual_x_bounds'], [x[0], x[-1]], 'actual X bounds')
    dx = [b-a for a, b in zip(x, x[1:])]
    if not all(isfinite(d) for d in dx):
        raise ValueError('Invalid frozen X span')

    baseline = m['baseline']
    if baseline == {'kind': 'zero'}:
        for r in ordered:
            _scalar(r['baseline_y'], 0, 'zero baseline')
    elif isinstance(baseline, dict) and set(baseline) == {'kind', 'row_ids'} and baseline['kind'] == 'anchors':
        anchors = baseline['row_ids']
        if (not isinstance(anchors, list) or any(not isinstance(a, str) for a in anchors)
                or len(set(anchors)) != len(anchors) or not set(anchors) <= set(ids)
                or not {ids[0], ids[-1]} <= set(anchors)):
            raise ValueError('Invalid frozen baseline anchors')
        anchor_set = set(anchors)
        indices = [i for i, rid in enumerate(ids) if rid in anchor_set]
        for a, b in zip(indices, indices[1:]):
            for k in range(a, b+1):
                expected = y[a] if k == a else y[b] if k == b else y[a] + (y[b]-y[a])/(x[b]-x[a])*(x[k]-x[a])
                _scalar(ordered[k]['baseline_y'], expected, 'anchored baseline',
                        scale=max(abs(y[a]), abs(y[b])) if a < k < b else 0)
    else:
        raise ValueError('Invalid frozen baseline specification')

    sign = 1 if m['polarity'] == 'positive' else -1
    terms = [d*(a+b)/2 for d, a, b in zip(dx, corrected, corrected[1:])]
    integral = fsum(terms)
    scale = fsum(abs(t) for t in terms)
    area = m['area']
    _scalar(area['signed_increasing_x'], integral, 'increasing-X area', scale=scale)
    _scalar(area['signed_acquisition'], integral if ascending else -integral, 'acquisition area', scale=scale)
    _scalar(area['polarity_adjusted'], sign*integral, 'polarity-adjusted area', scale=scale)
    _coordinate(area['coverage'], 1.0, 'area coverage')

    z = [sign*v for v in corrected]
    spans = list(_candidate_spans(z))
    candidates = m['peak_candidates']
    if not isinstance(candidates, list) or len(candidates) != len(spans):
        raise ValueError('Inconsistent frozen peak candidates')
    for candidate, span in zip(candidates, spans):
        _candidate(candidate, ids, x, z, span, ascending)
    requested = result['requested_peak_row_id']
    peak = m['peak']
    if m['mode'] == 'area':
        if peak is not None or requested is not None or m['warnings'] != []:
            raise ValueError('Invalid frozen area-only summary')
        return
    selected = spans if requested is None else [(i,j) for i,j in spans if requested in ids[i:j+1]]
    if len(selected) != 1 or not isinstance(peak, dict):
        raise ValueError('Inconsistent frozen selected peak')
    i, j = selected[0]
    _candidate(peak, ids, x, z, (i,j), ascending)
    _coordinate(peak['position'], x[i] if i == j else None, 'peak position')
    _scalar(peak['signed_height'], corrected[i], 'signed peak height')
    half = z[i]/2
    if half <= 0:
        raise ValueError('Unresolvable frozen half-height')
    _scalar(peak['half_height_magnitude'], half, 'half-height')
    left = _half_crossing(x, z, i, -1, half)
    right = _half_crossing(x, z, j, 1, half)
    _coordinate(peak['left_half_x'], left, 'left half-height crossing')
    _coordinate(peak['right_half_x'], right, 'right half-height crossing')
    warnings = []
    width = None if left is None or right is None else right-left
    if width is None:
        warnings.append('FWHM undefined: selected window lacks both half-height crossings')
    elif width <= 0 or not isfinite(width):
        raise ValueError('Invalid frozen FWHM')
    elif any((a,b) != (i,j) and left <= x[a] <= right for a,b in spans):
        warnings.append('Half-height interval contains another local peak; width is not isolated-peak FWHM')
    _optional(peak['fwhm'], width, 'FWHM')
    if i != j:
        warnings.append('Flat peak: no unique measured peak position')
    if len(spans) > 1:
        warnings.append('Multiple peaks: area covers the complete selected interval, not one isolated peak')
    if m['warnings'] != warnings:
        raise ValueError('Inconsistent frozen peak warnings')


def _check_ols(result, p, rows):
    binding = p['binding']
    units = dict(slope=dict(numerator=binding['y_unit'], denominator=binding['x_unit']),
                 intercept=binding['y_unit'], residual=binding['y_unit'])
    if result['units'] != units or result['roles'] != dict(fitted_y='fit_at_measured_x', residual_y='residual'):
        raise ValueError('Frozen OLS unit or role mismatch')
    acknowledged = result['acknowledged_selection_warnings']
    if type(acknowledged) is not bool or (p['warnings'] and not acknowledged):
        raise ValueError('Invalid frozen OLS warning acknowledgement')
    x, y = (np.array([r[k] for r in rows], dtype=float) for k in ('x', 'observed_y'))
    n = len(rows)
    if n < 3 or len(set(x)) < 2:
        raise ValueError('Invalid frozen OLS sample count or X span')
    params, stats = result['parameters'], result['statistics']
    for k in ('slope','intercept','slope_se','intercept_se'):
        _scalar(params[k], params[k], f'OLS {k}')
    slope, intercept = params['slope'], params['intercept']
    if params['slope_se'] < 0 or params['intercept_se'] < 0:
        raise ValueError('Invalid frozen OLS standard error')
    if (type(stats['n']) is not int or stats['n'] != n or
            type(stats['degrees_of_freedom']) is not int or stats['degrees_of_freedom'] != n-2):
        raise ValueError('Inconsistent frozen OLS sample statistics')
    for r in rows:
        _scalar(r['fitted_y'], intercept + slope*r['x'], 'OLS fitted row')
        _scalar(r['residual_y'], r['observed_y']-r['fitted_y'], 'OLS residual row')
    residual = np.array([r['residual_y'] for r in rows], dtype=float)
    _scalar(stats['rss'], float(residual@residual), 'OLS RSS')
    if stats['rss'] < 0:
        raise ValueError('Invalid frozen OLS RSS')

    warnings = list(p['warnings'])
    constant = bool(np.all(y == y[0]))
    if constant:
        _scalar(slope, 0, 'constant-Y slope')
        _scalar(intercept, float(y[0]), 'constant-Y intercept')
        for k in ('slope_se','intercept_se'):
            _scalar(params[k], 0, f'constant-Y {k}')
        _optional(stats['r_squared'], None, 'constant-Y R squared')
        warnings.append('Constant Y: R squared undefined')
    else:
        # The two OLS normal equations certify the stored coefficients
        # without solving for them. Normalize to avoid unit-dependent floors.
        with np.errstate(over='ignore', invalid='ignore', divide='ignore'):
            xm, ym = float(x.mean()), float(y.mean())
            dx, dy = x-xm, y-ym
            xs, ys = float(np.max(np.abs(dx))), float(np.max(np.abs(dy)))
            if not (isfinite(xs) and isfinite(ys) and xs > 0 and ys > 0):
                raise ValueError('Ill-conditioned frozen OLS centered coordinates')
            u, v = dx/xs, dy/ys
            # Scale includes the large terms involved when subtracting an
            # intercept or centering high-offset coordinates.
            scale = max(float(np.max(np.abs(y))), abs(intercept), abs(slope)*float(np.max(np.abs(x))), ys)
            if not isfinite(scale) or scale == 0:
                raise ValueError('Nonfinite frozen OLS scale')
            # Check the intercept equation and centered slope equation
            # directly. Centering avoids letting a large X offset hide a
            # grossly wrong slope; no coefficients are solved or replaced.
            _scalar(intercept + slope*xm, ym, 'OLS mean prediction', scale=scale)
            uu, vv, uv = float(u@u), float(v@v), float(u@v)
            coefficient = slope*(xs/ys)
            _scalar(coefficient*uu, uv, 'OLS centered normal equation',
                    scale=sqrt(uu*vv))
            r2 = min(1., (uv/sqrt(uu)/sqrt(vv))**2)
            recorded_r2 = stats['r_squared']
            if (type(recorded_r2) not in (int,float) or not 0 <= recorded_r2 <= 1
                    or not isclose(recorded_r2, r2, rel_tol=0, abs_tol=_ROUND)):
                raise ValueError('Invalid frozen OLS R squared')
            # The existing SciPy contract uses 1-r^2, not RSS, for SE.
            # Use stored (validated) r^2 to preserve near-perfect-fit
            # rounding; variance ratio is derived from measured rows.
            slope_se = (ys/xs)*sqrt((1-recorded_r2)*vv/(uu*(n-2)))
            intercept_se = slope_se * np.hypot(xs*sqrt(uu/n), xm)
            _scalar(params['slope_se'], slope_se, 'OLS slope SE')
            _scalar(params['intercept_se'], intercept_se, 'OLS intercept SE')
    if len(set(x)) != n:
        warnings.append('Repeated X: independence of observations not established')
    if result['warnings'] != warnings:
        raise ValueError('Inconsistent frozen OLS warnings')


def _checked(book, source, result):
    try:
        return _checked_record(book, source, result)
    except (KeyError, TypeError, OverflowError, ZeroDivisionError, StopIteration) as exc:
        raise ValueError('Malformed frozen scientific record') from exc


def _checked_record(book, source, result):
    b, _ = validate_binding(book, source)
    payload = {k:v for k,v in result.items() if k != 'result_sha256'}
    if digest(payload) != result.get('result_sha256') or result['dataset_sha256'] != b['sha256'] or result.get('method') not in VIEWS:
        raise ValueError('Invalid or incompatible result record')
    if not isinstance(result['run_id'], str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}', result['run_id']):
        raise ValueError('Invalid frozen run identity')
    receipt = result['selection']; p = receipt['selection']
    if type(p['base_revision']) is not int or not 0 <= p['base_revision'] <= source['revision']:
        raise ValueError('Invalid frozen source revision')
    # Cosmetic revisions may change after a completed run. Revalidate the
    # original selection against the same immutable measured binding, not view limits.
    original = deepcopy(source); original['revision'] = p['base_revision']
    cmd = {k:p[k] for k in ('graph_id','base_revision','data_sha256','series_id','bounds','scope_row_ids')}
    cmd.update(kind='analysis-range', panel_id='panel-1')
    if confirm(b, original, cmd, p) != receipt:
        raise ValueError('Result selection does not match source')
    s = next(s for s in source['series'] if s['id'] == p['series_id'])
    peak_area = result['method']=='baseline_peak_area_v1'
    rows = result['measurement']['rows'] if peak_area else result['rows']
    fields = ('baseline_y','corrected_y') if peak_area else ('fitted_y','residual_y')
    if peak_area:
        if p['warnings'] or p['missing_row_ids'] or p['masked_row_ids'] or p['runs']!=[p['row_ids']]:
            raise ValueError('Invalid peak/area selection lineage')
        units = dict(position=p['binding']['x_unit'],fwhm=p['binding']['x_unit'],height=p['binding']['y_unit'],area=dict(factors=[p['binding']['y_unit'],p['binding']['x_unit']]))
        if result['units'] != units:
            raise ValueError('Peak/area unit mismatch')
    if [r['source_row_id'] for r in rows] != p['row_ids']:
        raise ValueError('Result row identity mismatch')
    indices = {r:i for i,r in enumerate(s['row_ids'])}
    for r in rows:
        i = indices[r['source_row_id']]
        if r['x'] != s['x'][i] or r['observed_y'] != s['y'][i] or not all(type(r[k]) in (int,float) and isfinite(r[k]) for k in ('x','observed_y',*fields)):
            raise ValueError('Result coordinates do not match measured rows')
        if peak_area and r['observed_y']-r['baseline_y']!=r['corrected_y']:
            raise ValueError('Corrected row does not match stored baseline')
    if peak_area:
        _check_peak(result, rows)
    else:
        _check_ols(result, p, rows)
    return s, p, rows


def build_result_graph(book, source, result, *, graph_id, view, axes):
    """One independent method-specific graph. Caller declares display domains.
    Keep the complete source acquisition sequence; unselected derived vertices
    are null, so lines cannot bridge gaps or imply extrapolation.
    """
    s, p, rows = _checked(book, source, result)
    if not isinstance(graph_id,str) or not graph_id or graph_id == source['id'] or view not in result_views(result) or set(axes) != {'x','y'}:
        raise ValueError('Independent graph identity and X/Y axes required')
    lookup = {r['source_row_id']:r for r in rows}
    key, title, observed = VIEWS[result['method']][view]
    label = {'fit':'Linear fit','residual':'Residual','baseline':'Baseline','corrected':'Corrected signal'}[view]
    ids = [f'{result["run_id"]}:{view}:{i}' for i in range(len(s['row_ids']))]
    derived = dict(id='derived', axis='y', label=label,color='#b85c32',linewidth=1.5,linestyle='-',
                   x=list(s['x']),y=[lookup[r][key] if r in lookup else None for r in s['row_ids']],row_ids=ids)
    series = [derived]
    roles = {'derived':key}
    if observed:
        measured = {k:deepcopy(s[k]) for k in ('x','y','row_ids','label','color')}
        measured.update(id='observed',axis='y',linewidth=1.5,linestyle='-')
        series.insert(0,measured); roles['observed']='measured'
    return dict(id=graph_id,revision=0,title=title,axes=deepcopy(axes),series=series,
                result_binding=dict(result_sha256=result['result_sha256'],run_id=result['run_id'],dataset_sha256=book['sha256'],
                                    source_graph_id=source['id'],view=view,roles=roles,source_row_ids=list(s['row_ids']),binding=deepcopy(p['binding'])))


def _verify_view(book, source, result, graph):
    expected = build_result_graph(book,source,result,graph_id=graph['id'],view=graph['result_binding']['view'],axes=graph['axes'])
    if expected['result_binding'] != graph['result_binding'] or data_hash(expected) != data_hash(graph) or any(s['axis']!='y' for s in graph['series']):
        raise ValueError('Result view payload mismatch')


def render_result(book, source, result, graph, dpi=120):
    _verify_view(book,source,result,graph)
    packet = overlay_packet(graph,dpi)
    packet['result_binding'] = deepcopy(graph['result_binding'])
    for s in packet['series']:
        s['role'] = graph['result_binding']['roles'][s['id']]
    return packet


def resolve_result_pick(book, source, result, graph, packet, pick):
    """Only a visible vertex resolves. Segment interiors are not samples.
    A derived vertex references a source row but is never a measured value.
    """
    _verify_view(book,source,result,graph)
    if (packet.get('graph_id'),packet.get('revision'),packet.get('data_sha256'),packet.get('result_binding')) != (graph['id'],graph['revision'],data_hash(graph),graph['result_binding']):
        raise ValueError('Stale result view packet')
    if pick.get('kind') != 'point' or type(pick.get('index')) is not int:
        raise ValueError('Expected vertex pick')
    s = next((s for s in graph['series'] if s['id']==pick.get('seriesId')),None)
    i = pick['index']
    if s is None or not 0 <= i < len(s['row_ids']) or s['row_ids'][i] != pick.get('rowId') or s['y'][i] is None or s['x'][i] is None:
        raise ValueError('Unknown or missing vertex')
    q = next(q for q in packet['series'] if q['id']==s['id'])['points'][i]
    if q is None or q['rowId'] != s['row_ids'][i]:
        raise ValueError('Vertex not visible')
    role = graph['result_binding']['roles'][s['id']]
    return dict(role=role, measured=role=='measured', run_id=result['run_id'],result_sha256=result['result_sha256'],
                dataset_sha256=book['sha256'],source_row_id=graph['result_binding']['source_row_ids'][i],
                x=s['x'][i],y=s['y'][i])


def project_result_row(book, source, result, graph, packet, row_id):
    """Return visible vertices linked to a workbook row, retaining their roles."""
    _verify_view(book,source,result,graph)
    if (packet.get('graph_id'),packet.get('revision'),packet.get('data_sha256'),packet.get('result_binding')) != (graph['id'],graph['revision'],data_hash(graph),graph['result_binding']):
        raise ValueError('Stale result view packet')
    ids = graph['result_binding']['source_row_ids']
    if row_id not in ids:
        raise ValueError('Unknown source row')
    i = ids.index(row_id)
    hits = []
    for s in graph['series']:
        q = next(q for q in packet['series'] if q['id']==s['id'])['points'][i]
        if q is None:
            continue
        picked = resolve_result_pick(book,source,result,graph,packet,dict(kind='point',seriesId=s['id'],index=i,rowId=q['rowId']))
        hits.append(dict(picked,series_id=s['id'],screen=dict(x=q['x'],y=q['y'])))
    return hits
