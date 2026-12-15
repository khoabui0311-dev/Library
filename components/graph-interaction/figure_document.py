"""KPA experimental graph document adapter, no scientific calculations.
Concept: SciPlotStudio renderer + hitboxes (MIT, Le Hoai Phong).
Uses GI-RENDER-01; full-canvas PNG only, one panel, optional right axis.
"""
import copy
import hashlib
import json
import math
from matplotlib.figure import Figure
from render_bridge import preview


def data_hash(doc):
    fields = [{k: s[k] for k in ('id', 'x', 'y', 'row_ids')} for s in doc['series']]
    return hashlib.sha256(json.dumps(fields, allow_nan=False, sort_keys=True).encode()).hexdigest()


def _build_artists(ax, doc, panel_id):
    """Build the existing line artists on a fresh caller-owned rectilinear Axes.

    Return twin, axis map, ordered lines and panel-qualified hit registrations.
    No draw, scientific processing or mutation of the document. Caller owns
    figure lifetime; discard the figure on failure. Single-graph use only here.
    """
    if not isinstance(panel_id, str) or not panel_id or ':' in panel_id or ax.name != 'rectilinear' or ax.has_data():
        raise ValueError('Fresh rectilinear axes and stable panel ID required')
    if not doc['series'] or len({s['id'] for s in doc['series']}) != len(doc['series']):
        raise ValueError('Series IDs must be unique')
    right = ax.twinx() if 'y2' in doc['axes'] else None
    axes = {'x': ax.xaxis, 'y': ax.yaxis}
    if right is not None:
        axes['y2'] = right.yaxis
    for key, axis in axes.items():
        spec = doc['axes'][key]
        lo, hi = spec['limits']
        scale = spec['scale']
        if scale not in ('linear', 'log') or not all(math.isfinite(v) for v in (lo, hi)) or lo == hi or (scale == 'log' and min(lo, hi) <= 0):
            raise ValueError('Invalid axis domain')
        host = axis.axes
        if key == 'x':
            host.set_xscale(scale, **({'nonpositive':'mask'} if scale=='log' else {})); host.set_xlim(lo, hi); host.set_xlabel(spec['label'])
        else:
            host.set_yscale(scale, **({'nonpositive':'mask'} if scale=='log' else {})); host.set_ylim(lo, hi); host.set_ylabel(spec['label'])
    ax.set_title(doc.get('title', ''))
    lines = []
    for s in doc['series']:
        if s['axis'] not in ('y', 'y2') or (s['axis'] == 'y2' and right is None):
            raise ValueError('Unknown series axis')
        if len(s['x']) != len(s['y']) or len(s['x']) != len(s['row_ids']) or len(s['x']) < 2 or len(set(s['row_ids'])) != len(s['x']):
            raise ValueError('Invalid series or row identity')
        host = right if s['axis'] == 'y2' else ax
        line, = host.plot(s['x'], s['y'], label=s['label'], color=s['color'], **{k:s[k] for k in ('linewidth','linestyle') if k in s})
        lines.append(line)
    anchor = doc.get('legend_anchor')
    legend_opts = {} if anchor is None else dict(bbox_to_anchor=anchor, bbox_transform=ax.transAxes, borderaxespad=0)
    legend = ax.legend(lines, [s['label'] for s in doc['series']], loc='upper left', frameon=False, **legend_opts)
    objects = [(panel_id+':legend',panel_id,'legend',legend,5)]
    objects += [(panel_id+':series:'+s['id'],panel_id,'series-label',label,40) for s,label in zip(doc['series'],legend.get_texts())]
    return right, axes, lines, objects


def render(doc, dpi=120):
    """Return image and geometry from the SAME draw, in top-left image pixels."""
    if not isinstance(dpi, int) or not 50 <= dpi <= 300:
        raise ValueError('DPI outside preview range')
    digest = data_hash(doc)
    fig = Figure(figsize=(6, 4), dpi=dpi, layout='constrained')
    ax = fig.subplots()
    right, axes, lines, objects = _build_artists(ax, doc, 'panel-1')
    # Preserve the legacy unqualified object hit IDs for existing consumers.
    objects = [(key.split(':',1)[1], pid, kind, artist, priority)
               for key,pid,kind,artist,priority in objects]
    packet = preview(fig, doc['id'], doc['revision'], [('panel-1',ax,right)], objects)
    meta = {k:dict(packet['axes'][0][k], label=doc['axes'][k]['label']) for k in axes}
    w,h = packet['width'],packet['height']
    plot_box = packet['axes'][0]['box']
    hits = []
    for old in packet['hits']:
        hit = dict(old)
        if old['id'].startswith('panel-1:'):
            key = old['id'].split(':')[1]
            if old['id'].endswith(':label'):
                hit.update(id=key+'-label',kind='axis-label',object_id=key,text=meta[key]['label'])
            elif key=='title':
                hit.update(id='title',object_id='title',text=doc.get('title',''))
            else:
                hit.update(object_id=key)
        elif old['kind']=='series-label':
            key = old['id'].split(':',1)[1]
            hit.update(object_id=key,text=next(s['label'] for s in doc['series'] if s['id']==key))
        else:
            hit.update(object_id=old['id'])
        hits.append(hit)
    projected = []
    for s, line in zip(doc['series'], lines):
        points = []
        for row, x, y in zip(s['row_ids'], s['x'], s['y']):
            if x is None or y is None or (meta['x']['scale']=='log' and x<=0) or (meta[s['axis']]['scale']=='log' and y<=0):
                points.append(None); continue
            px, py = line.axes.transData.transform((x,y)); py = h-py
            inside = plot_box[0]<=px<=plot_box[2] and plot_box[1]<=py<=plot_box[3]
            points.append(dict(x=float(px), y=float(py), rowId=row) if inside and math.isfinite(px) and math.isfinite(py) else None)
        projected.append(dict(id=s['id'], axis=s['axis'], points=points))
    return dict(graph_id=doc['id'], revision=doc['revision'], data_sha256=digest, width=w, height=h, dpi=dpi,
                image='data:image/png;base64,'+packet['png'], plot_box=plot_box,
                axes=meta, hits=hits, series=projected, crop='full-canvas')


def edit(doc, command):
    """Presentation-only transaction. Reject stale revisions or unknown edit types."""
    if command['graph_id'] != doc['id'] or command['base_revision'] != doc['revision']:
        raise ValueError('Stale or wrong graph revision')
    value = command['value']
    if not isinstance(value, str) or not value.strip() or len(value) > 160:
        raise ValueError('Invalid label')
    updated = copy.deepcopy(doc)
    kind, key = command['kind'], command['object_id']
    if kind == 'axis-label' and key in updated['axes']:
        updated['axes'][key]['label'] = value
    elif kind == 'title' and key == 'title':
        updated['title'] = value
    elif kind == 'series-label':
        series = next((s for s in updated['series'] if s['id'] == key), None)
        if series is None:
            raise ValueError('Unknown series ID')
        series['label'] = value
    else:
        raise ValueError('Unsupported presentation command')
    updated['revision'] += 1
    assert data_hash(updated) == data_hash(doc)
    return updated


def overlay_packet(doc, dpi=120):
    """Convert the existing document packet to GI-DOM-01's direct packet shape."""
    p = render(doc, dpi)
    return {**p, 'png':p['image'].split(',',1)[1], 'axes':[dict(id='panel-1',box=p['plot_box'],**p['axes'])]}
