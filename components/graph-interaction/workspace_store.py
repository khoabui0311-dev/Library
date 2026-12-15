"""Explicit versioned workspace checkpoints; local, single writer, no pickle."""
import hashlib
import json
import os
from pathlib import Path
import tempfile

from workspace import Workspace

SCHEMA = 'kpa-workspace-1'
MAX_BYTES = 64 * 1024 * 1024


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      allow_nan=False, separators=(',', ':')).encode('utf-8')


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key')
        result[key] = value
    return result


def validate(record):
    if not isinstance(record, dict) or set(record) != {'schema', 'generation', 'documents', 'sha256'} or record['schema'] != SCHEMA:
        raise ValueError('Unsupported checkpoint schema')
    if type(record['generation']) is not int or record['generation'] < 1:
        raise ValueError('Invalid checkpoint generation')
    docs = record['documents']
    if not isinstance(docs, list) or not docs or len(docs) > 256:
        raise ValueError('Invalid checkpoint documents')
    if record['sha256'] != digest({k: v for k, v in record.items() if k != 'sha256'}):
        raise ValueError('Checkpoint integrity mismatch')
    return record


def validated_workspace(docs, registry=None, renderer=None):
    w = Workspace(registry) if renderer is None else Workspace(registry, renderer)
    for doc in docs:
        gid = w.add(doc)
        p = w.open(gid)
        w.close(dict(graph_id=gid, view_id=p['view_id'], base_revision=p['revision']))
    return w


class Store:
    """Atomic explicit checkpoints. Caller serializes access; no multi-writer lock.

    Graph revisions persist, view IDs and undo/redo do not. The caller owns
    the local file path; checkpoint may include confidential scientific data.
    """
    def __init__(self, path):
        self.path = Path(path)

    def read(self):
        if self.path.is_symlink():
            raise ValueError('Checkpoint symlink refused')
        with self.path.open('rb') as f:
            raw = f.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError('Checkpoint too large')
        return validate(json.loads(raw, object_pairs_hook=unique))

    def save(self, workspace, *, expected_generation):
        if type(expected_generation) is not int or expected_generation < 0:
            raise ValueError('Invalid expected generation')
        try:
            old = self.read()
        except FileNotFoundError:
            old = None
        generation = 0 if old is None else old['generation']
        if generation != expected_generation:
            raise ValueError('Stale checkpoint generation')
        docs = workspace.snapshot_documents()
        if old is not None and docs == old['documents']:
            return old
        body = dict(schema=SCHEMA, generation=generation+1, documents=docs)
        record = dict(body, sha256=digest(body))
        validate(record)
        raw = canonical(record)
        if len(raw) > MAX_BYTES:
            raise ValueError('Checkpoint too large')
        # Do not replace a good checkpoint with documents that cannot be reopened.
        validated_workspace(docs)
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.path.parent, prefix='.kpa-workspace-', delete=False) as f:
                temp = Path(f.name)
                f.write(raw); f.flush(); os.fsync(f.fileno())
            os.replace(temp, self.path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
        return record

    def restore(self, registry=None, renderer=None):
        """Validate/render every document before returning a fresh workspace.

        Never partially replace the caller's live workspace on a failed restore.
        Restored graphs are closed, with empty undo/redo histories.
        """
        record = self.read()
        return validated_workspace(record['documents'], registry, renderer), record['generation']
