"""Versioned local line-style templates; single writer, no scientific data."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from format_transfer import VERSION, capture, plan

SCHEMA = 'kpa-template-registry-1'
MAX_BYTES = 2 * 1024 * 1024


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      allow_nan=False, separators=(',', ':')).encode('utf-8')


def _digest(template):
    return hashlib.sha256(_json(template)).hexdigest()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key')
        result[key] = value
    return result


def _name(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', value):
        raise ValueError('Invalid template ID')
    return value


def _template(value):
    if not isinstance(value, dict) or set(value) != {'version', 'series'} or value['version'] != VERSION:
        raise ValueError('Unsupported template')
    styles = value['series']
    if not isinstance(styles, dict) or not 1 <= len(styles) <= 256:
        raise ValueError('Invalid template slots')
    if set(styles) != {f'slot-{i}' for i in range(1, len(styles)+1)}:
        raise ValueError('Use anonymous sequential style slots')
    # Reuse the same validation as the actual paste operation.
    fake = {'series': [{'id': key} for key in styles]}
    checked = plan(fake, value, {key: key for key in styles})
    return {'version': VERSION, 'series': checked}


def capture_slots(doc):
    """Return anonymous template and ephemeral source-ID -> slot map.

    Slot order follows source series order; callers explicitly map destination IDs.
    Source identifiers are not written into the template.
    """
    styles = capture(doc)['series']
    mapping = {key: f'slot-{i}' for i, key in enumerate(styles, 1)}
    template = {'version': VERSION, 'series': {mapping[key]: value for key, value in styles.items()}}
    return _template(template), mapping


class Registry:
    """One local JSON file, single writer. Reload on each operation.

    Expected versions reject stale callers, not simultaneous processes. Writes
    use same-directory temporary file + fsync + replace; no multi-writer lock.
    Malformed or future-version files are rejected and never silently reset.
    """
    def __init__(self, path):
        self.path = Path(path)

    def _read(self):
        if self.path.is_symlink():
            raise ValueError('Registry symlink refused')
        try:
            with self.path.open('rb') as f:
                raw = f.read(MAX_BYTES + 1)
        except FileNotFoundError:
            return {'schema': SCHEMA, 'templates': {}}
        if len(raw) > MAX_BYTES:
            raise ValueError('Registry too large')
        state = json.loads(raw, object_pairs_hook=_unique)
        if not isinstance(state, dict) or set(state) != {'schema', 'templates'} or state['schema'] != SCHEMA:
            raise ValueError('Unsupported registry schema')
        if not isinstance(state['templates'], dict):
            raise ValueError('Invalid registry contents')
        for name, records in state['templates'].items():
            _name(name)
            if not isinstance(records, list) or not records:
                raise ValueError('Invalid template history')
            for i, record in enumerate(records, 1):
                if not isinstance(record, dict) or set(record) != {'revision', 'sha256', 'template'} or type(record['revision']) is not int or record['revision'] != i:
                    raise ValueError('Invalid revision history')
                clean = _template(record['template'])
                if record['sha256'] != _digest(clean):
                    raise ValueError('Template integrity mismatch')
        return state

    def _write(self, state):
        raw = _json(state)
        if len(raw) > MAX_BYTES:
            raise ValueError('Registry too large')
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.path.parent, prefix='.kpa-template-', delete=False) as f:
                temp = Path(f.name)
                f.write(raw)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp, self.path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)

    def save(self, name, template, *, expected_version):
        _name(name)
        if type(expected_version) is not int or expected_version < 0:
            raise ValueError('Expected version must be a nonnegative integer')
        clean = _template(template)
        state = self._read()
        records = state['templates'].setdefault(name, [])
        if len(records) != expected_version:
            raise ValueError('Stale template revision')
        digest = _digest(clean)
        if records and records[-1]['sha256'] == digest:
            return deepcopy(records[-1])
        record = {'revision': len(records)+1, 'sha256': digest, 'template': clean}
        records.append(record)
        self._write(state)
        return deepcopy(record)

    def get(self, name, revision=None):
        records = self._read()['templates'][_name(name)]
        if revision is None:
            return deepcopy(records[-1])
        if type(revision) is not int or not 1 <= revision <= len(records):
            raise ValueError('Unknown template revision')
        return deepcopy(records[revision-1])

    def list(self):
        return [{'id': name, 'revision': len(records), 'sha256': records[-1]['sha256']}
                for name, records in sorted(self._read()['templates'].items())]
