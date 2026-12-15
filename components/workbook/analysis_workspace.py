"""One shared Workspace for measured plots and immutable-in-RAM analysis runs.
Serialized caller only; no durable store, instrument conversion or automatic fit.
"""
from copy import deepcopy
from math import isfinite
from workspace import Workspace
from figure_document import overlay_packet
from table_import import csv_snapshot, xlsx_snapshot
from workbook import graph_document, validate_binding
from analysis_bridge import propose, confirm, resolve_pick, project_row
from linear_fit import run_linear
from peak_area import run_peak_area
from result_graph import build_result_graph, render_result, resolve_result_pick, project_result_row, result_views, VIEWS


def _axis(label, values):
    vals = [v for v in values if v is not None]
    if not vals:
        raise ValueError('No values for display axis')
    lo, hi = min(vals), max(vals)
    pad = (hi-lo)*.05 if hi != lo else max(abs(lo)*.05, 1e-12)
    limits = [lo-pad, hi+pad]
    if not all(isfinite(v) for v in limits) or limits[0] >= limits[1]:
        raise ValueError('Invalid automatic display limits')
    return dict(label=label, limits=limits, scale='linear')


def _result_axes(source, result, view):
    p = result['selection']['selection']
    s = next(s for s in source['series'] if s['id'] == p['series_id'])
    b = p['binding']
    x = _axis(f"{b['x_quantity']} ({b['x_unit']})", s['x'])
    y_label = f"{b['y_quantity']} ({b['y_unit']})"
    key, _, observed = VIEWS[result['method']][view]
    rows = result['measurement']['rows'] if result['method']=='baseline_peak_area_v1' else result['rows']
    values = [r[key] for r in rows]
    if observed:
        y = _axis(y_label, s['y']+values)
    else:
        y = _axis(('Residual ' if view=='residual' else 'Corrected ')+y_label, [0]+values)
    return dict(x=x,y=y)


class AnalysisWorkspace(Workspace):
    """Reuse Workspace lifecycle/history/rendering; add workbook and run lineage.
    Raw bytes are hashed at import but must be archived externally. All state
    is local RAM. Callers must serialize commands (e.g. single HTTPServer).
    """
    def __init__(self, registry=None):
        self._books, self._runs, self._views = {}, {}, {}
        super().__init__(registry, self._render_bound)

    def _render_bound(self, doc, dpi):
        gid = doc['id']
        if gid in self._views:
            record = self._runs[self._views[gid]]
            packet = render_result(record['book'], record['source'], record['result'], doc, dpi)
            packet['context'] = 'result'
        else:
            if gid in self._books:
                validate_binding(self._books[gid]['book'], doc)
            packet = overlay_packet(doc,dpi)
            packet['context'] = 'workbook' if gid in self._books else 'reference'
        packet.pop('image',None)
        packet['presentation'] = dict(title=doc['title'], axes=deepcopy(doc['axes']), series=[
            {k:s[k] for k in ('id','axis','label','color','linewidth','linestyle') if k in s} for s in doc['series']])
        return packet

    def import_plot(self, raw, *, format, dataset_id, graph_id, options, bindings, axes=None, title='Workbook plot'):
        """Import and register one numeric workbook graph; all units caller declared.
        axes=None selects linear presentation limits only, never scientific ranges.
        """
        importer = {'csv':csv_snapshot,'xlsx':xlsx_snapshot}.get(format)
        if importer is None:
            raise ValueError('Unsupported import format')
        if any(g['id'] == graph_id for g in self.list()):
            raise ValueError('Graph already registered')
        book, record = importer(raw, dataset_id, **options)
        if axes is None:
            cols = {c['id']:c for c in book['columns']}
            values, labels = {}, {}
            for b in bindings:
                for axis,col in [('x',b['x_column']),(b['axis'],b['y_column'])]:
                    c = cols[col]
                    values.setdefault(axis,[]).extend(c['values'])
                    labels[axis] = f"{c['quantity']} ({c['unit']})"
            axes = {a:_axis(labels[a],v) for a,v in values.items()}
        doc = graph_document(book, graph_id, bindings, axes, title)
        # Fail before registering on invalid rendering; no orphan graph/record.
        overlay_packet(doc)
        self.add(doc)
        self._books[graph_id] = dict(book=deepcopy(book), imported=deepcopy(record))
        return dict(graph_id=graph_id, dataset_sha256=book['sha256'], imported=deepcopy(record))

    def workbook(self, cmd):
        doc = self.document(cmd)
        gid = doc['id']
        if gid in self._views:
            gid = self._runs[self._views[gid]]['source']['id']
        return deepcopy(self._books[gid])

    def select(self, cmd):
        doc = self.document(cmd)
        gid = doc['id']
        if gid in self._views:
            raise ValueError('Select fitting range on a measured source graph, not a result view')
        if gid not in self._books:
            return super().select(cmd)
        return dict(propose(self._books[gid]['book'],doc,cmd), view_id=cmd['view_id'])

    def fit(self, cmd, reviewed, *, run_id, acknowledge_warnings=False):
        doc = self.document(cmd)
        gid = doc['id']
        if gid not in self._books:
            raise ValueError('Workbook-backed measured graph required')
        if not isinstance(run_id,str) or run_id in self._runs:
            raise ValueError('Unique run ID required')
        current = self.select(cmd)
        if current != reviewed or reviewed.get('view_id') != cmd['view_id']:
            raise ValueError('Selection or view changed since review')
        book = self._books[gid]['book']
        receipt = confirm(book,doc,cmd,{k:v for k,v in current.items() if k!='view_id'})
        result = run_linear(book,doc,receipt,run_id=run_id,acknowledge_warnings=acknowledge_warnings)
        return self._register_result(book,doc,result)

    def measure_peak(self, cmd, reviewed, *, run_id, baseline, polarity, mode, peak_row_id=None):
        doc = self.document(cmd)
        gid = doc['id']
        if gid not in self._books:
            raise ValueError('Workbook-backed measured graph required')
        if not isinstance(run_id,str) or run_id in self._runs:
            raise ValueError('Unique run ID required')
        current = self.select(cmd)
        if current != reviewed or reviewed.get('view_id') != cmd['view_id']:
            raise ValueError('Selection or view changed since review')
        book = self._books[gid]['book']
        receipt = confirm(book,doc,cmd,{k:v for k,v in current.items() if k!='view_id'})
        result = run_peak_area(book,doc,receipt,run_id=run_id,baseline=baseline,polarity=polarity,mode=mode,peak_row_id=peak_row_id)
        return self._register_result(book,doc,result)

    def _register_result(self, book, doc, result):
        gid, run_id = doc['id'], result['run_id']
        views = result_views(result)
        docs = [build_result_graph(book,doc,result,graph_id=f'{gid}.{run_id}.{view}',view=view,
                                  axes=_result_axes(doc,result,view)) for view in views]
        # Preflight both views before the single atomic registration. No solver
        # retry, no graph mutation on a rendering or duplicate-ID error.
        for d in docs:
            render_result(book,doc,result,d)
        record = dict(book=deepcopy(book),source=deepcopy(doc),result=deepcopy(result))
        ids = self.add_many(docs)
        self._runs[run_id] = record
        self._views.update({key:run_id for key in ids})
        return dict(result=deepcopy(result), graphs=dict(zip(views,ids)))

    def result(self, run_id):
        return deepcopy(self._runs[run_id]['result'])

    def _point_context(self, cmd):
        doc = self.document(cmd)
        packet = self.preview(cmd,cmd['dpi'])
        if packet['data_sha256'] != cmd.get('data_sha256'):
            raise ValueError('Stale point-selection data')
        return doc,packet

    def pick(self, cmd, pick):
        doc,p = self._point_context(cmd)
        if doc['id'] in self._views:
            r = self._runs[self._views[doc['id']]]
            return resolve_result_pick(r['book'],r['source'],r['result'],doc,p,pick)
        r = resolve_pick(self._books[doc['id']]['book'],doc,p,pick)
        return dict(r,role='measured',measured=True,source_row_id=r['row_id'])

    def row(self, cmd, row_id):
        doc,p = self._point_context(cmd)
        if doc['id'] in self._views:
            r = self._runs[self._views[doc['id']]]
            return project_result_row(r['book'],r['source'],r['result'],doc,p,row_id)
        return [dict(r,role='measured',measured=True,source_row_id=r['row_id'])
                for r in project_row(self._books[doc['id']]['book'],doc,p,row_id)]

    def snapshot_documents(self):
        # The graph-only Store would silently lose workbook/run ownership.
        if self._books or self._runs:
            raise ValueError('Analysis workspace requires a lineage-aware checkpoint')
        return super().snapshot_documents()
