"""Experimental numeric workbook snapshots and measured graph binding.
No implicit units, sorting, aggregation, interpolation or scientific fitting.
Uses stable caller-supplied IDs; snapshots are content-addressed, not a database.
"""
from copy import deepcopy
import hashlib
import json
from math import isfinite
import re


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False, separators=(',', ':')).encode('utf-8')).hexdigest()


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}', value):
        raise ValueError('Invalid stable ID')
    return value


def _number(value):
    if value is not None and (type(value) not in (int, float) or not isfinite(value)):
        raise ValueError('Numeric cells must be finite numbers or null')
    return value


def snapshot(dataset_id, revision, row_ids, columns, excluded=()):
    """Columns: id, label, quantity, unit, values. All numeric cells explicit.
    Dimensionless unit is '1'. Masks retain original values and row identities.
    """
    _id(dataset_id)
    if type(revision) is not int or revision < 0:
        raise ValueError('Invalid dataset revision')
    rows = [_id(r) for r in row_ids]
    if not rows or len(set(rows)) != len(rows):
        raise ValueError('Duplicate or empty rows')
    mask = [_id(r) for r in excluded]
    if len(set(mask)) != len(mask) or not set(mask) <= set(rows):
        raise ValueError('Invalid mask')
    cols = []
    for c in columns:
        if set(c) != {'id', 'label', 'quantity', 'unit', 'values'}:
            raise ValueError('Invalid column schema')
        _id(c['id'])
        if not all(isinstance(c[k], str) and c[k].strip() for k in ('label', 'quantity', 'unit')):
            raise ValueError('Explicit column metadata required')
        values = [_number(v) for v in c['values']]
        if len(values) != len(rows):
            raise ValueError('Column length mismatch')
        cols.append({**c, 'values': values})
    if not cols or len({c['id'] for c in cols}) != len(cols):
        raise ValueError('Duplicate or empty columns')
    masked = set(mask)
    payload = dict(dataset_id=dataset_id, revision=revision, row_ids=rows,
                   columns=cols, excluded=[r for r in rows if r in masked])
    return dict(payload, sha256=digest(payload))


def verify(book):
    if set(book) != {'dataset_id', 'revision', 'row_ids', 'columns', 'excluded', 'sha256'}:
        raise ValueError('Invalid snapshot schema')
    rebuilt = snapshot(book['dataset_id'], book['revision'], book['row_ids'], book['columns'], book['excluded'])
    if rebuilt != book or rebuilt['sha256'] != book['sha256']:
        raise ValueError('Snapshot integrity failure')
    return rebuilt


def with_mask(book, excluded):
    b = verify(book)
    return snapshot(b['dataset_id'], b['revision'] + 1, b['row_ids'], b['columns'], excluded)


def _series(book, bindings):
    cols = {c['id']: c for c in book['columns']}
    masked = set(book['excluded'])
    seen, units, series, lineage = set(), {}, [], {}
    for b in bindings:
        if set(b) != {'id', 'x_column', 'y_column', 'axis', 'color'}:
            raise ValueError('Invalid XY binding')
        sid = _id(b['id'])
        if sid in seen or b['axis'] not in ('y', 'y2') or not isinstance(b['color'], str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', b['color']):
            raise ValueError('Invalid series identity, axis or color')
        seen.add(sid)
        if b['x_column'] not in cols or b['y_column'] not in cols:
            raise ValueError('Unknown column ID')
        x, y = cols[b['x_column']], cols[b['y_column']]
        for axis, c in [('x', x), (b['axis'], y)]:
            q = (c['quantity'], c['unit'])
            if axis in units and units[axis] != q:
                raise ValueError('Incompatible quantity or unit on shared axis')
            units[axis] = q
        vals = [None if r in masked else v for r, v in zip(book['row_ids'], y['values'])]
        series.append(dict(id=sid, axis=b['axis'], label=y['label'], color=b['color'],
                           x=list(x['values']), y=vals, row_ids=list(book['row_ids'])))
        lineage[sid] = dict(role='measured', transform='identity', x_column=x['id'], y_column=y['id'],
                            x_quantity=x['quantity'], x_unit=x['unit'], y_quantity=y['quantity'], y_unit=y['unit'], axis=b['axis'])
    if not series or 'y' not in units or len(book['row_ids']) < 2:
        raise ValueError('Need at least two rows and a primary Y series')
    return series, lineage, units


def graph_document(book, graph_id, bindings, axes, title=''):
    """Create GI-DOC-DEMO-01 document; domains supplied explicitly by caller.
    The graph owns copies of numbers, and records the exact workbook binding.
    """
    book = verify(book)
    _id(graph_id)
    series, lineage, units = _series(book, bindings)
    if set(axes) != set(units):
        raise ValueError('Axes and binding mismatch')
    for a in axes.values():
        if set(a) != {'label', 'limits', 'scale'} or not isinstance(a['label'], str):
            raise ValueError('Invalid presentation axis')
        lim = a['limits']
        if not isinstance(lim, list) or len(lim) != 2 or any(_number(v) is None for v in lim) or lim[0] == lim[1] or a['scale'] not in ('linear', 'log') or (a['scale'] == 'log' and min(lim) <= 0):
            raise ValueError('Invalid axis domain')
    return dict(id=graph_id, revision=0, title=title, axes=deepcopy(axes), series=series,
                workbook=dict(dataset_id=book['dataset_id'], revision=book['revision'], sha256=book['sha256'],
                              bindings=deepcopy(bindings), lineage=lineage))


def validate_binding(book, graph):
    """Rebuild measured payload to reject stale, substituted or edited arrays.
    Presentation labels/colors/ranges are not scientific metadata.
    """
    b = verify(book)
    ref = graph['workbook']
    if (ref['dataset_id'], ref['revision'], ref['sha256']) != (b['dataset_id'], b['revision'], b['sha256']):
        raise ValueError('Stale workbook binding')
    expected, lineage, units = _series(b, ref['bindings'])
    if ref['lineage'] != lineage or set(graph['axes']) != set(units):
        raise ValueError('Invalid binding metadata')
    keys = ('id', 'axis', 'row_ids', 'x', 'y')
    if digest([{k:s[k] for k in keys} for s in expected]) != digest([{k:s[k] for k in keys} for s in graph['series']]):
        raise ValueError('Graph measurement payload differs from workbook')
    return b, lineage


def point_to_row(book, graph, series_id, row_id):
    b, lineage = validate_binding(book, graph)
    if series_id not in lineage or row_id not in b['row_ids']:
        raise ValueError('Unknown measured point identity')
    i = b['row_ids'].index(row_id)
    s = next(s for s in graph['series'] if s['id'] == series_id)
    if s['x'][i] is None or s['y'][i] is None:
        raise ValueError('Point is missing or masked')
    return dict(dataset_id=b['dataset_id'], dataset_revision=b['revision'], dataset_sha256=b['sha256'],
                row_id=row_id, row_index=i, series_id=series_id, binding=deepcopy(lineage[series_id]),
                x=s['x'][i], y=s['y'][i])


def row_to_points(book, graph, row_id):
    b, _ = validate_binding(book, graph)
    if row_id not in b['row_ids']:
        raise ValueError('Unknown row ID')
    i = b['row_ids'].index(row_id)
    return [dict(series_id=s['id'], row_id=row_id, x=s['x'][i], y=s['y'][i])
            for s in graph['series'] if s['x'][i] is not None and s['y'][i] is not None]
