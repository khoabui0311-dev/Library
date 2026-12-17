"""TOOLS.json contract: every usable tool vendors into a clean directory and its example runs there."""
import json, os, subprocess, sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = json.loads((ROOT/'TOOLS.json').read_text())['tools']
USABLE = [t['id'] for t in TOOLS if t['status'] == 'usable']
CLEAN = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
CLEAN['PYTHONDONTWRITEBYTECODE'] = '1'


def vendor(*args, cwd=ROOT):
    return subprocess.run([sys.executable, str(ROOT/'tools'/'vendor.py'), *args], cwd=cwd, env=CLEAN,
                          capture_output=True, text=True)


def run(code, cwd):
    return subprocess.run([sys.executable, '-c', code], cwd=cwd, env=CLEAN, capture_output=True, text=True)


@pytest.fixture(scope='module')
def app(tmp_path_factory):
    d = tmp_path_factory.mktemp('consumer')
    r = vendor(*USABLE, '--into', str(d))
    assert r.returncode == 0, r.stderr
    return d


def test_index_entries_are_complete():
    keys = {'id', 'status', 'need', 'module', 'entry_points', 'returns', 'third_party', 'limits', 'validation', 'example'}
    assert len({t['id'] for t in TOOLS}) == len(TOOLS)
    for t in TOOLS:
        assert keys <= set(t) and t['status'] in ('usable', 'experimental') and (ROOT/t['module']).is_file(), t['id']


@pytest.mark.parametrize('tool', USABLE)
def test_example_runs_in_clean_consumer(app, tool):
    example = next(t['example'] for t in TOOLS if t['id'] == tool)
    r = run(example, app)
    assert r.returncode == 0 and r.stdout.startswith('ok'), r.stdout + r.stderr


def test_vendored_package_is_self_contained(app):
    pkg = app/'kpa_lib'
    meta = json.loads((pkg/'VENDORED.json').read_text())
    assert set(meta['tools']) == set(USABLE)
    assert set(meta['third_party']) == {'numpy', 'scipy', 'openpyxl'}
    local = {p.stem for p in pkg.glob('*.py')} - {'__init__'}
    assert set(meta['files']) == {n + '.py' for n in local}
    for p in pkg.glob('*.py'):
        for line in p.read_text().splitlines():
            s = line.strip()
            for name in local:
                assert not s.startswith((f'from {name} import', f'import {name}')), (p.name, line)
    assert sorted(f.name for f in (pkg/'provenance').iterdir())
    r = run("import sys, kpa_lib.ols, kpa_lib.peak_measure, kpa_lib.table_import, kpa_lib.core\n"
            "assert 'matplotlib' not in sys.modules and 'openpyxl' not in sys.modules\nprint('ok')", app)
    assert r.stdout.startswith('ok'), r.stderr


def test_revendor_is_idempotent_and_conflicts_are_refused(tmp_path):
    assert vendor('ANA-OLS-01', '--into', str(tmp_path)).returncode == 0
    assert vendor('ANA-OLS-01', '--into', str(tmp_path)).returncode == 0
    (tmp_path/'kpa_lib'/'ols.py').write_text('# local edit\n')
    r = vendor('ANA-OLS-01', '--into', str(tmp_path))
    assert r.returncode != 0 and '--upgrade' in r.stderr
    assert (tmp_path/'kpa_lib'/'ols.py').read_text() == '# local edit\n'
    assert vendor('ANA-OLS-01', '--into', str(tmp_path), '--upgrade').returncode == 0
    assert 'def fit_xy' in (tmp_path/'kpa_lib'/'ols.py').read_text()
    assert vendor('NOPE-01', '--into', str(tmp_path)).returncode != 0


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
        assert f"| {t['id']} | {t['status']} |" in text, t['id']
