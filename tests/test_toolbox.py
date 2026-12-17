"""Copy-paste toolbox contract: each toolbox/ file is current, self-contained and runs alone."""
import importlib.util, json, os, shutil, subprocess, sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = json.loads((ROOT/'TOOLS.json').read_text())['tools']
USABLE = [t for t in TOOLS if t['status'] == 'usable']
CLEAN = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
CLEAN['PYTHONDONTWRITEBYTECODE'] = '1'
LIBRARY_MODULES = {p.stem for top in ('components', 'examples') for p in (ROOT/top).rglob('*.py')}


def load(path):
    spec = importlib.util.spec_from_file_location('bundle_' + Path(path).stem, ROOT/path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def run(code, cwd):
    return subprocess.run([sys.executable, '-c', code], cwd=cwd, env=CLEAN, capture_output=True, text=True)


def test_index_entries_are_complete():
    keys = {'id', 'file', 'status', 'need', 'module', 'entry_points', 'returns', 'third_party', 'limits', 'validation', 'example'}
    assert len({t['id'] for t in TOOLS}) == len(TOOLS) and len({t['file'] for t in TOOLS}) == len(TOOLS)
    for t in TOOLS:
        assert keys <= set(t) and t['status'] in ('usable', 'experimental'), t['id']
        assert (ROOT/t['module']).is_file() and (ROOT/t['file']).is_file() and t['file'].startswith('toolbox/'), t['id']


def test_toolbox_files_are_up_to_date():
    r = subprocess.run([sys.executable, str(ROOT/'tools'/'build_toolbox.py'), '--check'], env=CLEAN, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize('tool', USABLE, ids=[t['id'] for t in USABLE])
def test_single_file_runs_alone(tmp_path, tool):
    shutil.copy(ROOT/tool['file'], tmp_path)
    assert [p.name for p in tmp_path.iterdir()] == [Path(tool['file']).name]
    r = run(tool['example'], tmp_path)
    assert r.returncode == 0 and r.stdout.startswith('ok'), r.stdout + r.stderr
    name = Path(tool['file']).stem
    r = run(f"import sys, {name}\nassert 'matplotlib' not in sys.modules and 'openpyxl' not in sys.modules\nprint('ok')", tmp_path)
    assert r.stdout.startswith('ok'), r.stderr


@pytest.mark.parametrize('tool', TOOLS, ids=[t['id'] for t in TOOLS])
def test_no_library_imports_left(tool):
    import ast
    tree = ast.parse((ROOT/tool['file']).read_text())
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom):
            assert n.level == 0 and n.module.split('.')[0] not in LIBRARY_MODULES, (tool['id'], n.module)
        elif isinstance(n, ast.Import):
            assert not {a.name.split('.')[0] for a in n.names} & LIBRARY_MODULES, tool['id']


def test_bundles_match_components():
    import core, ols, peak_measure, table_import
    b_ols, b_peak = load('toolbox/kpa_ols.py'), load('toolbox/kpa_peak_area.py')
    b_imp, b_num = load('toolbox/kpa_table_import.py'), load('toolbox/kpa_numeric.py')
    for x, y in (([0, 1, 2, 3, 4], [2, 2, 5, 8, 8]), ([0, 1, 1, 2], [1, 3, 3.5, 5]), ([0, 1, 2, 3], [2, 2, 2, 2])):
        assert b_ols.fit_xy(x, y) == ols.fit_xy(x, y)
    ids = ['a', 'b', 'c', 'd', 'e']
    for x, y, base, pol, mode in (([0, 1, 2, 3, 4], [1, 3, 5, 3, 1], {'kind': 'anchors', 'row_ids': ['a', 'e']}, 'positive', 'peak'),
                                  ([4, 3, 2, 1, 0], [0, 2, 0, -3, 0], {'kind': 'zero'}, 'negative', 'area')):
        kw = dict(baseline=base, polarity=pol, mode=mode)
        assert b_peak.measure_window(x, y, ids, **kw) == peak_measure.measure_window(x, y, ids, **kw)
    raw = b'E;I\n0;1,5\n1;3\n2;4,5\n'
    mapping = [dict(index=0, id='x', label='E', quantity='potential', unit='V'), dict(index=1, id='y', label='I', quantity='current', unit='mA')]
    kw = dict(encoding='utf-8', delimiter=';', header_rows=1, decimal=',', mapping=mapping)
    assert b_imp.csv_snapshot(raw, 'd', **kw) == table_import.csv_snapshot(raw, 'd', **kw)
    assert b_num.conductivity(250.0, geometry='in-plane', thickness_um=20.0, gap_cm=0.5, width_cm=1.0) == \
        core.conductivity(250.0, geometry='in-plane', thickness_um=20.0, gap_cm=0.5, width_cm=1.0)
    assert b_num.arrhenius([300, 320, 340], [1e-4, 2e-4, 3.5e-4]) == core.arrhenius([300, 320, 340], [1e-4, 2e-4, 3.5e-4])
    with pytest.raises(ValueError):
        b_num.parse_number('1.5', decimal=',')


def test_split_modules_keep_existing_api_and_numbers():
    import linear_fit, ols, peak_area, peak_measure
    from test_import_fit import csvbook, graph, receipt
    assert peak_area.measure_window is peak_measure.measure_window and linear_fit.fit_xy is ols.fit_xy
    b, _ = csvbook(b'E;I\n0;2\n1;2\n2;5\n3;8\n4;8\n'); g = graph(b)
    full = linear_fit.run_linear(b, g, receipt(b, g), run_id='parity')
    plain = ols.fit_xy([r['x'] for r in full['rows']], [r['observed_y'] for r in full['rows']])
    assert plain['parameters'] == full['parameters'] and plain['statistics'] == full['statistics']
    assert plain['residual_y'] == [r['residual_y'] for r in full['rows']] and plain['assumptions'] == full['assumptions']
    c = ols.fit_xy([0, 1, 2, 3], [2, 2, 2, 2])
    assert c['statistics']['r_squared'] is None and c['warnings'] == ['Constant Y: R squared undefined']
    for bad in (([0, 1], [1, 2]), ([1, 1, 1], [1, 2, 3]), ([0, 1, float('nan')], [1, 2, 3]), ([[0, 1, 2]], [[1, 2, 3]])):
        with pytest.raises(ValueError):
            ols.fit_xy(*bad)


def test_tools_md_lists_every_tool():
    text = (ROOT/'TOOLS.md').read_text()
    for t in TOOLS:
        assert f"| {t['id']} | {t['status']} | [`{t['file']}`]({t['file']}) |" in text, t['id']
