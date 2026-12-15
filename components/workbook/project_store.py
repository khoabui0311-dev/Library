"""Lineage-aware checkpoints for the current AnalysisWorkspace; no solver replay."""
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import tempfile

from analysis_workspace import AnalysisWorkspace
from figure_document import data_hash
from workbook import verify, validate_binding
from workspace import Workspace
from result_graph import result_views
from workspace_store import canonical, digest, unique, MAX_BYTES

SCHEMA = 'kpa-scientific-project-1'


def snapshot_project(w):
    """Version-specific adapter; intentionally bypasses the graph-only guard."""
    if type(w) is not AnalysisWorkspace:
        raise ValueError('Expected AnalysisWorkspace')
    return dict(documents=Workspace.snapshot_documents(w), books=deepcopy(w._books),
                runs=deepcopy(w._runs), views=deepcopy(w._views))


def _mapping(obj, keys):
    if not isinstance(obj, dict) or set(obj) != set(keys):
        raise ValueError('Invalid project record schema')


def _check_import(book, record):
    verify(book)
    if not isinstance(record, dict) or record.get('format') not in ('csv','xlsx'):
        raise ValueError('Invalid import record')
    payload = {k:v for k,v in record.items() if k != 'import_sha256'}
    if record.get('import_sha256') != digest(payload) or record.get('dataset_sha256') != book['sha256'] or record.get('row_ids') != book['row_ids']:
        raise ValueError('Import lineage mismatch')
    if not isinstance(record.get('source_sha256'), str) or not re.fullmatch(r'[0-9a-f]{64}', record['source_sha256']):
        raise ValueError('Invalid source fingerprint')
    keys = ('id','label','quantity','unit')
    if [{k:m[k] for k in keys} for m in record['mapping']] != [{k:c[k] for k in keys} for c in book['columns']]:
        raise ValueError('Import column mapping mismatch')


def restore_project(project, registry=None):
    """Construct an isolated candidate; check all lineage and render every graph.

    This is not a scientific recalculation or proof of original-file authenticity.
    Caller must archive the raw source separately, as required by the importer.
    """
    _mapping(project, ('documents','books','runs','views'))
    p = deepcopy(project)
    docs, books, runs, views = (p[k] for k in ('documents','books','runs','views'))
    if not isinstance(docs,list) or not 1 <= len(docs) <= 256 or not all(isinstance(x,dict) for x in (books,runs,views)):
        raise ValueError('Invalid project collections')
    w = AnalysisWorkspace(registry)
    w.add_many(docs)
    by_id = {d['id']:d for d in docs}
    if set(books) != {gid for gid,d in by_id.items() if 'workbook' in d} or set(views) != {gid for gid,d in by_id.items() if 'result_binding' in d} or set(books) & set(views):
        raise ValueError('Missing or orphan graph lineage')
    for gid, entry in books.items():
        _mapping(entry, ('book','imported'))
        _check_import(entry['book'], entry['imported'])
        validate_binding(entry['book'], by_id[gid])
    expected_views = {}
    for rid, entry in runs.items():
        _mapping(entry, ('book','source','result'))
        book, source, result = (entry[k] for k in ('book','source','result'))
        gid = source['id']
        if gid not in books or book != books[gid]['book'] or result['run_id'] != rid:
            raise ValueError('Run source ownership mismatch')
        current = by_id[gid]
        if source['workbook'] != current['workbook'] or data_hash(source) != data_hash(current) or type(source['revision']) is not int or not 0 <= source['revision'] <= current['revision'] or result['selection']['selection']['base_revision'] != source['revision']:
            raise ValueError('Frozen source does not match current binding')
        validate_binding(book, source)
        for kind in result_views(result):
            vid = f'{gid}.{rid}.{kind}'
            if vid in expected_views or vid not in by_id or by_id[vid].get('result_binding',{}).get('view') != kind:
                raise ValueError('Missing or conflicting result view')
            expected_views[vid] = rid
    if views != expected_views:
        raise ValueError('Result view ownership mismatch')
    # Install only into the isolated candidate. Existing bound renderer checks
    # frozen receipt, result digest, measured rows and derived graph payload.
    w._books, w._runs, w._views = books, runs, views
    for gid in by_id:
        packet = w.open(gid)
        w.close(dict(graph_id=gid,view_id=packet['view_id'],base_revision=packet['revision']))
    return w


class ProjectStore:
    """Single-writer explicit JSON checkpoint; no raw archive or persistent undo."""
    def __init__(self, path):
        self.path = Path(path)

    def read(self):
        if self.path.is_symlink():
            raise ValueError('Project symlink refused')
        with self.path.open('rb') as f:
            raw = f.read(MAX_BYTES+1)
        if len(raw) > MAX_BYTES:
            raise ValueError('Project too large')
        record = json.loads(raw, object_pairs_hook=unique)
        _mapping(record, ('schema','generation','project','sha256'))
        if record['schema'] != SCHEMA or type(record['generation']) is not int or record['generation'] < 1:
            raise ValueError('Unsupported project schema or generation')
        if record['sha256'] != digest({k:v for k,v in record.items() if k!='sha256'}):
            raise ValueError('Project integrity mismatch')
        return record

    def restore(self, registry=None):
        record = self.read()
        return restore_project(record['project'], registry), record['generation']

    def save(self, workspace, *, expected_generation):
        if type(expected_generation) is not int or expected_generation < 0:
            raise ValueError('Invalid expected generation')
        try:
            old = self.read()
        except FileNotFoundError:
            old = None
        generation = 0 if old is None else old['generation']
        if expected_generation != generation:
            raise ValueError('Stale project generation')
        project = snapshot_project(workspace)
        body = dict(schema=SCHEMA,generation=generation+1,project=project)
        record = dict(body,sha256=digest(body))
        raw = canonical(record)
        if len(raw) > MAX_BYTES:
            raise ValueError('Project too large')
        restore_project(project)
        if old is not None and digest(project)==digest(old['project']):
            return old
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.path.parent,prefix='.kpa-project-',delete=False) as f:
                temp = Path(f.name)
                f.write(raw); f.flush(); os.fsync(f.fileno())
            os.replace(temp,self.path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        return record
