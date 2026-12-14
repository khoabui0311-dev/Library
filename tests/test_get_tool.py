"""CLI resolution tested against archived real module bytes and manifest."""
import importlib.util
from pathlib import Path
import pytest
spec = importlib.util.spec_from_file_location('get_tool', Path(__file__).resolve().parents[1] / 'tools/get_tool.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_dependency_closure(tmp_path):
    plan = mod.resolve('EIS-03', verify=True)
    assert [m['module'] for m in plan['reference_modules']] == ['Instr', 'Memb']
    assert plan['production_ready'] is False
    out = tmp_path / 'eis'
    mod.bundle(plan, out)
    assert {p.name for p in out.iterdir()} == {'Memb.mjs', 'Instr.mjs', 'README.md', 'TOOL.json'}
    with pytest.raises(FileExistsError): mod.bundle(plan, out)


def test_unknown_id():
    with pytest.raises(ValueError): mod.resolve('DOES-NOT-EXIST')


def test_original_path_and_hash():
    plan = mod.resolve('CV-03', verify=True)
    assert [m['module'] for m in plan['reference_modules']] == ['Dunn']
