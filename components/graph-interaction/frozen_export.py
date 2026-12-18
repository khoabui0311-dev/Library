"""Frozen single-graph PNG/SVG export through the canonical artist builder.
No solver, new renderer, project schema or browser integration.
"""
from copy import deepcopy
import hashlib
import json
from math import isfinite
import os
from pathlib import Path
import tempfile

from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from figure_document import _build_artists, data_hash
from publication import publication_style, size_inches, save_exact


def snapshot_identity(doc):
    """Pin the complete committed document, including presentation and binding."""
    if not isinstance(doc['id'], str) or not doc['id'] or type(doc['revision']) is not int or doc['revision'] < 0:
        raise ValueError('Invalid graph identity')
    encoded = json.dumps(doc, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
    return dict(graph_id=doc['id'], revision=doc['revision'], data_sha256=data_hash(doc),
                snapshot_sha256=hashlib.sha256(encoded).hexdigest())


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


def _validate_document(doc):
    required = {'id', 'revision', 'axes', 'series'}
    if not required <= set(doc) or set(doc)-required-{'title', 'legend_anchor', 'workbook', 'result_binding'}:
        raise ValueError('Unsupported single-graph document')
    if 'title' in doc and not isinstance(doc['title'], str):
        raise ValueError('Invalid title')
    axes = doc['axes']
    if not isinstance(axes, dict) or set(axes) not in ({'x', 'y'}, {'x', 'y', 'y2'}):
        raise ValueError('Explicit X/Y and optional Y2 axes required')
    for spec in axes.values():
        if set(spec) != {'label', 'limits', 'scale'} or not isinstance(spec['label'], str):
            raise ValueError('Unsupported axis specification')
        lim = spec['limits']
        if not isinstance(lim, list) or len(lim) != 2 or not all(map(_finite, lim)) or lim[0] == lim[1] or spec['scale'] not in ('linear', 'log') or (spec['scale'] == 'log' and min(lim) <= 0):
            raise ValueError('Invalid axis domain')
    if 'legend_anchor' in doc and doc['legend_anchor'] is not None:
        anchor = doc['legend_anchor']
        if not isinstance(anchor, (list, tuple)) or len(anchor) != 2 or not all(map(_finite, anchor)):
            raise ValueError('Invalid legend anchor')
    if not isinstance(doc['series'], list) or not doc['series']:
        raise ValueError('Explicit line series required')
    ids = set()
    for s in doc['series']:
        keys = {'id', 'axis', 'label', 'color', 'x', 'y', 'row_ids'}
        if not keys <= set(s) or set(s)-keys-{'linewidth', 'linestyle'}:
            raise ValueError('Unsupported line series')
        if not all(isinstance(s[k], str) for k in ('id', 'label', 'color')) or not s['id'] or s['id'] in ids or s['axis'] not in ('y', 'y2') or s['axis'] not in axes:
            raise ValueError('Invalid line identity or axis')
        ids.add(s['id'])
        if not all(isinstance(s[k], list) for k in ('x', 'y', 'row_ids')) or len(s['x']) < 2 or len(s['x']) != len(s['y']) or len(s['x']) != len(s['row_ids']):
            raise ValueError('Invalid row lengths')
        if not all(type(r) is int or (isinstance(r, str) and r) for r in s['row_ids']) or len(set(s['row_ids'])) != len(s['row_ids']):
            raise ValueError('Invalid row identity')
        if any(v is not None and not _finite(v) for k in ('x', 'y') for v in s[k]):
            raise ValueError('Nonfinite or nonnumeric data')
        if 'linewidth' in s and (not _finite(s['linewidth']) or s['linewidth'] <= 0):
            raise ValueError('Invalid linewidth')
        if 'linestyle' in s and s['linestyle'] not in ('-', '--', '-.', ':'):
            raise ValueError('Unsupported linestyle')


def _validate_lineage(doc, kind, book, source, result):
    bindings = {k for k in ('workbook', 'result_binding') if k in doc}
    if kind == 'reference' and not bindings and book is None and source is None and result is None:
        return None
    if kind == 'workbook' and bindings == {'workbook'} and book is not None and source is None and result is None:
        from workbook import validate_binding
        validate_binding(book, doc)
        return deepcopy(doc['workbook'])
    if kind == 'result' and bindings == {'result_binding'} and all(v is not None for v in (book, source, result)):
        # Reuse the pinned existing result-view integrity contract; it rebuilds
        # expected view data from frozen rows, not from a scientific solver.
        from result_graph import _verify_view
        _verify_view(book, source, result, doc)
        return deepcopy(doc['result_binding'])
    raise ValueError('Explicit graph kind and matching lineage inputs required')


def export_graph(doc, path, *, expected, kind, width_mm, height_mm, font_pt, dpi,
                 book=None, source=None, result=None):
    """Export one pinned snapshot. Return identity, lineage and artifact digest.

    Callers supply a trusted committed snapshot and matching expected identity.
    Serialize access (Matplotlib rcParams are process global). A reference graph
    has no verified scientific lineage. Workbook/result validation is limited
    to the existing contracts, not authentication or independent method audit.
    """
    doc, book, source, result = deepcopy((doc, book, source, result))
    _validate_document(doc)
    identity = snapshot_identity(doc)
    if expected != identity or type(expected.get('revision')) is not int:
        raise ValueError('Stale or mismatched frozen graph snapshot')
    lineage = _validate_lineage(doc, kind, book, source, result)
    if not all(_finite(v) and v > 0 for v in (width_mm, height_mm, font_pt)) or type(dpi) is not int or not 50 <= dpi <= 1200:
        raise ValueError('Explicit positive dimensions/font and integer DPI 50–1200 required')
    inches = size_inches(width_mm, height_mm)
    pixels = tuple(v*dpi for v in inches)
    if min(pixels) < 1 or max(pixels) > 32768 or pixels[0]*pixels[1] > 40_000_000:
        raise ValueError('Canvas outside export resource limits')
    path = Path(path)
    if path.suffix.lower() not in ('.png', '.svg') or not path.parent.is_dir() or path.is_symlink():
        raise ValueError('Existing parent and PNG/SVG destination required')
    # Use the same artist builder; explicit publication font/size are display
    # choices, never changes to data, graph domains or analysis parameters.
    with publication_style(font_pt):
        fig = Figure(figsize=inches, dpi=dpi, layout='constrained')
        FigureCanvasAgg(fig)
        tmp = None
        try:
            _build_artists(fig.subplots(), doc, 'panel-1')
            with tempfile.NamedTemporaryFile(dir=path.parent, suffix=path.suffix, delete=False) as f:
                tmp = Path(f.name)
            save_exact(fig, tmp, width_mm, height_mm, dpi=dpi)
            with tmp.open('rb') as f:
                artifact_sha256 = hashlib.file_digest(f, 'sha256').hexdigest()
            if snapshot_identity(doc) != identity:
                raise ValueError('Artist builder changed frozen snapshot')
            os.replace(tmp, path)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
            fig.clear()
    return dict(identity=identity, kind=kind, lineage=lineage, path=str(path),
                width_mm=width_mm, height_mm=height_mm, font_pt=font_pt, dpi=dpi,
                artifact_sha256=artifact_sha256)
