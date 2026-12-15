"""Experimental multi-graph controller. Serialized calls; no scientific processing."""
from copy import deepcopy
import json
from uuid import uuid4

from analysis_selection import preview_selection
from figure_document import data_hash, overlay_packet
from template_registry import capture_slots
from transactions import History


class Workspace:
    """One independent History per graph; close/reopen preserves RAM state.

    Caller must serialize all calls, including renderer callbacks. Preview jobs
    are read-only and resolve only the exact current revision. Durable edits
    never go through a coalescing preview scheduler.
    """
    def __init__(self, registry=None, renderer=overlay_packet):
        self._graphs = {}
        self._registry = registry
        self._renderer = renderer

    def add(self, doc):
        return self.add_many([doc])[0]

    def add_many(self, docs):
        """Register a group atomically in RAM; no render or persistence here."""
        pending = {}
        for doc in docs:
            history = History(doc)
            gid = history.document()['id']
            if gid in self._graphs or gid in pending:
                raise ValueError('Graph already registered')
            pending[gid] = dict(history=history, view=None, packet=None)
        if not pending:
            raise ValueError('Empty graph batch')
        self._graphs.update(pending)
        return list(pending)

    def document(self, cmd):
        """Guarded defensive snapshot of an open graph, for analysis adapters."""
        _, doc = self._guard(cmd)
        return doc

    def _render(self, doc, dpi, view, expected_data):
        if type(dpi) is not int or not 50 <= dpi <= 300:
            raise ValueError('Invalid DPI')
        identity = (doc['id'], doc['revision'], dpi, expected_data)
        if data_hash(doc) != expected_data:
            raise ValueError('Scientific data changed')
        p = self._renderer(doc, dpi=dpi)
        if (p['graph_id'], p['revision'], p['dpi'], p['data_sha256']) != identity or data_hash(doc) != expected_data:
            raise ValueError('Mismatched renderer packet')
        result = {**p, 'view_id': view}
        # Validate serializability before History commits a candidate.
        json.dumps(result, allow_nan=False)
        return deepcopy(result)

    def open(self, gid, dpi=120):
        g = self._graphs[gid]
        if g['view'] is not None:
            raise ValueError('Graph already open')
        doc = g['history'].document()
        view = uuid4().hex
        p = self._render(doc, dpi, view, data_hash(doc))
        g.update(view=view, packet=p)
        return deepcopy(p)

    def _guard(self, cmd):
        g = self._graphs[cmd['graph_id']]
        if g['view'] is None or cmd.get('view_id') != g['view']:
            raise ValueError('Closed or stale graph view')
        doc = g['history'].document()
        if type(cmd.get('base_revision')) is not int or cmd['base_revision'] != doc['revision']:
            raise ValueError('Stale graph revision')
        return g, doc

    def close(self, cmd):
        g, _ = self._guard(cmd)
        g.update(view=None, packet=None)

    def list(self):
        return [{'id': gid, 'revision': g['history'].document()['revision'],
                 'open': g['view'] is not None} for gid, g in self._graphs.items()]

    def preview(self, cmd, dpi=120):
        g, doc = self._guard(cmd)
        return self._render(doc, dpi, g['view'], data_hash(doc))

    def edit(self, cmd):
        g, doc = self._guard(cmd)
        history = g['history']
        kind = cmd['kind']
        if kind == 'paste-template':
            if self._registry is None:
                raise ValueError('Template registry unavailable')
            v = cmd['value']
            if not isinstance(v, dict) or set(v) != {'name','revision','sha256','mapping'} or type(v['revision']) is not int:
                raise ValueError('Pinned template reference required')
            record = self._registry.get(v['name'], v['revision'])
            if record['sha256'] != v['sha256']:
                raise ValueError('Template digest mismatch')
            cmd = {**cmd, 'kind':'style-template', 'object_id':'graph',
                   'value':{'template':record['template'], 'mapping':v['mapping']}}
        operation = history.undo if kind == 'undo' else history.redo if kind == 'redo' else history.apply
        digest = data_hash(doc)
        p = operation(cmd, lambda d: self._render(d, g['packet']['dpi'], g['view'], digest))
        if p is not None:
            g['packet'] = p
        return deepcopy(g['packet'])

    def save_template(self, cmd, name, expected_version):
        _, doc = self._guard(cmd)
        if self._registry is None:
            raise ValueError('Template registry unavailable')
        template, mapping = capture_slots(doc)
        return self._registry.save(name, template, expected_version=expected_version), mapping

    def select(self, cmd):
        g, doc = self._guard(cmd)
        return {**preview_selection(doc, cmd), 'view_id':g['view']}

    def snapshot_documents(self):
        """Detached graph documents only; views, PNG cache and undo history are transient."""
        return [g['history'].document() for g in self._graphs.values()]
