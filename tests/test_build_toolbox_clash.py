"""Review QA-24-06: tools/build_toolbox.py refuses every module-scope name clash (any statement depth, import
aliases) and places the aliases of intra-Library imports where the import was. Synthetic fixture modules only."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_builder():
    spec = importlib.util.spec_from_file_location('build_toolbox_under_test', ROOT/'tools'/'build_toolbox.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


TOOL = {'id': 'FIX-01', 'status': 'experimental', 'need': 'fixture', 'entry_points': ['main'], 'returns': '-',
        'limits': '-', 'validation': '-', 'example': 'pass', 'license': 'fixture', 'module': 'pkg/main.py'}

CASES = {
    'A: a name bound inside a top-level try': ('try:\n    def helper():\n        return "dep"\nexcept ImportError:\n    pass\n',
                                               'from dep import helper as _h\n\ndef helper():\n    return "main"\n'),
    'B: an import alias shadows a name of the dependency': ('label = "dep"\n\ndef unit():\n    return "mA"\n',
                                                          'from dep import unit as label\n\nX = label()\n'),
    'D: a top-level for target': ('def k():\n    return 1\n', 'from dep import k as dk\nfor k in range(2):\n    pass\n'),
    'E: a with target and an except name': ('def f():\n    return 1\n', 'from dep import f as g\nwith open(__file__) as f:\n    pass\n'),
    # fix round 3, #43 finding 7 (Codex): bindings made while a def or class statement runs, and nested imports
    'F: walrus in a default': ('scale = 2\n\ndef measure():\n    return scale * 3\n', 'from dep import measure\n\ndef f(x=(scale := 9)):\n    pass\n'),
    'G: walrus in an annotation': ('scale = 2\n\ndef measure():\n    return scale * 3\n', 'from dep import measure\n\ndef f(x: (scale := 9) = 1):\n    pass\n'),
    'H: walrus in a class base': ('scale = 2\n\ndef measure():\n    return scale * 3\n', 'from dep import measure\n\nclass K((scale := object)):\n    pass\n'),
    'I: an import nested in a module-scope if': ('scale = 2\n\ndef measure():\n    return scale * 3\n', 'from dep import measure\n\nif True:\n    import math as scale\n'),
}


def make(tmp_path, dep, main):
    d = tmp_path/'pkg'; d.mkdir(exist_ok=True)
    (d/'dep.py').write_text(dep); (d/'main.py').write_text(main)
    return {'dep': d/'dep.py', 'main': d/'main.py'}


@pytest.mark.parametrize('case', sorted(CASES))
def test_generator_refuses_hidden_clashes(tmp_path, monkeypatch, case):
    B = load_builder(); monkeypatch.setattr(B, 'ROOT', tmp_path)
    index = make(tmp_path, *CASES[case])
    with pytest.raises(SystemExit, match='clash'):
        B.bundle(TOOL, index)


def test_alias_used_at_import_time_is_defined_in_place(tmp_path, monkeypatch):
    # case C: DEFAULT = u() runs when the module loads; the alias must come before it
    B = load_builder(); monkeypatch.setattr(B, 'ROOT', tmp_path)
    index = make(tmp_path, 'def unit():\n    return "mA"\n', 'from dep import unit as u\n\nDEFAULT = u()\n')
    out = tmp_path/'bundle.py'; out.write_text(B.bundle(TOOL, index))
    ns = {}
    exec(compile(out.read_text(), str(out), 'exec'), ns)
    assert ns['DEFAULT'] == 'mA'


def test_nested_import_without_clash_still_bundles(tmp_path, monkeypatch):
    # an optional import in a try block that no other module binds stays allowed
    B = load_builder(); monkeypatch.setattr(B, 'ROOT', tmp_path)
    index = make(tmp_path, 'def unit():\n    return "mA"\n', 'from dep import unit\ntry:\n    import json as js\nexcept ImportError:\n    js = None\nX = unit()\n')
    ns = {}
    exec(compile(B.bundle(TOOL, index), 'bundle', 'exec'), ns)
    assert ns['X'] == 'mA' and ns['js'] is not None
