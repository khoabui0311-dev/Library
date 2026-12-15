"""Read-only analytical selection preview. Explicit graph/series/row identity.
A selection is NOT a fit, nor a presentation edit. No scientific inference.
"""
from math import isfinite
from figure_document import data_hash


def preview_selection(doc, command):
    if command.get('kind') != 'analysis-range' or command.get('graph_id') != doc['id'] or type(command.get('base_revision')) is not int or command['base_revision'] != doc['revision'] or command.get('data_sha256') != data_hash(doc):
        raise ValueError('Stale or incompatible selection')
    if command.get('panel_id') != 'panel-1':
        raise ValueError('Only single-panel document supported')
    s = next((s for s in doc['series'] if s['id'] == command.get('series_id')), None)
    if s is None:
        raise ValueError('Unknown series identity')
    bounds = command.get('bounds')
    if not isinstance(bounds, list) or len(bounds) != 2 or not all(type(v) in (float,int) and isfinite(v) for v in bounds) or bounds[0] >= bounds[1]:
        raise ValueError('Invalid bounds')
    lo, hi = bounds
    ids = s['row_ids']
    if len(ids) != len(s['x']) or len(ids) != len(s['y']) or len(set(ids)) != len(ids):
        raise ValueError('Invalid row identity')
    scope = command.get('scope_row_ids')
    if scope is not None and (not isinstance(scope,list) or len(set(scope)) != len(scope) or not set(scope) <= set(ids)):
        raise ValueError('Invalid explicit row scope')
    allowed = set(ids if scope is None else scope)
    runs, selected, missing = [], [], []
    previous = -2
    for i, (row,x,y) in enumerate(zip(ids,s['x'],s['y'])):
        if row not in allowed or x is None or not isfinite(x) or not lo <= x <= hi:
            continue
        if y is None or not isfinite(y):
            missing.append(row)
            continue
        if i != previous+1:
            runs.append([])
        runs[-1].append(row)
        selected.append(row)
        previous=i
    # Multiple acquisition runs and reversals can represent different CV sweeps,
    # even with the same x value. Never silently choose or average a branch.
    selected_set = set(selected)
    xs = [x for row,x in zip(ids,s['x']) if row in selected_set]
    deltas = [b-a for a,b in zip(xs,xs[1:]) if b!=a]
    nonmonotone = any(v>0 for v in deltas) and any(v<0 for v in deltas)
    warnings=[]
    if len(runs)>1: warnings.append('Disconnected acquisition ranges; review branch/row scope')
    if nonmonotone: warnings.append('Nonmonotonic X; review sweep/branch scope')
    if missing: warnings.append('Missing Y values inside range')
    if not selected: warnings.append('No finite measured points selected')
    return dict(graph_id=doc['id'],base_revision=doc['revision'],data_sha256=data_hash(doc),series_id=s['id'],axis=s['axis'],bounds=list(bounds),scope_row_ids=scope,row_ids=selected,runs=runs,missing_row_ids=missing,warnings=warnings,requires_review=True,fit_executed=False)
