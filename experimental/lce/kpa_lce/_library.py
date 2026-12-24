"""Load accepted Library single-file tools unmodified from toolbox/ and report their exact identity.

Nothing is copied into this package. A tool whose git blob differs from pins.json still loads, but
identity() says so and every saved record carries that fact.
"""
import hashlib
import importlib.util
import json
import os
import sys
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS = json.loads((HERE/'pins.json').read_text(encoding='utf-8'))


def toolbox_dir():
    return Path(os.environ.get('KPA_LIBRARY_TOOLBOX') or HERE.parents[2]/'toolbox')


@lru_cache(maxsize=None)
def tool(name):
    if name not in PINS['tools']:
        raise KeyError(f'{name} is not a pinned Library tool')
    path = toolbox_dir()/f'{name}.py'
    if not path.is_file():
        raise FileNotFoundError(f'{path} not found. Keep experimental/lce inside the Library checkout, or set '
                                'KPA_LIBRARY_TOOLBOX to the folder that holds the kpa_*.py files.')
    alias = f'_kpa_lce_{name}'
    spec = importlib.util.spec_from_file_location(alias, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[alias] = module  # dataclasses resolve their module by name
    spec.loader.exec_module(module)
    return module


def _blob(path):
    # Windows checkouts may convert line endings; git stores LF.
    data = path.read_bytes().replace(b'\r\n', b'\n')
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def identity():
    out = {}
    for name, pinned in PINS['tools'].items():
        path = toolbox_dir()/f'{name}.py'
        actual = _blob(path) if path.is_file() else None
        out[name] = {'git_blob_sha': actual, 'matches_pin': actual == pinned}
    return out


def code_digest():
    """SHA-256 over this package's own sources, so a changed calculation is detectable."""
    h = hashlib.sha256()
    for p in sorted(HERE.glob('*.py')):
        data = p.read_bytes().replace(b'\r\n', b'\n')
        h.update(p.name.encode() + b'\0' + hashlib.sha256(data).digest())
    return h.hexdigest()
