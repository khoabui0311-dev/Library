"""Frozen analysis-result views for the existing graph renderer.
Derived vertex IDs are opaque and must be routed through resolve_result_pick.
No solver invocation, implicit extrapolation or new measured data.
"""
from copy import deepcopy
from math import isfinite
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


def _checked(book, source, result):
    b, _ = validate_binding(book, source)
    payload = {k:v for k,v in result.items() if k != 'result_sha256'}
    if digest(payload) != result.get('result_sha256') or result['dataset_sha256'] != b['sha256'] or result.get('method') not in VIEWS:
        raise ValueError('Invalid or incompatible result record')
    receipt = result['selection']; p = receipt['selection']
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
