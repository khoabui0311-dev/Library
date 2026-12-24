import csv
import io
import json
import math
import shutil
import subprocess
import sys

import pytest

from kpa_lce import pipeline, record
from kpa_lce.cli import comparison_record, main
from kpa_lce.compare import compare
from kpa_lce.quantities import LCEError, walk
from conftest import ROOT


@pytest.fixture(scope='module')
def demo(tmp_path_factory):
    d = tmp_path_factory.mktemp('demo')/'d'
    assert main(['demo', str(d), '--run']) == 0
    return d


def copy(demo, tmp_path):
    return shutil.copytree(demo, tmp_path/'copy')


def table(path):
    return list(csv.DictReader(io.StringIO(path.read_text(encoding='utf-8-sig'))))


def test_step_by_step_commands(tmp_path, capsys):
    d = tmp_path/'d'
    assert main(['demo', str(d)]) == 0
    cfg = str(d/'cycles20.config.json')
    assert main(['inspect', str(d/'cycles20.csv')]) == 0 and 'sha256' in capsys.readouterr().out
    assert main(['propose', cfg, '--cold', '30.5', '--hot', '100', '--hot-row', 'peak', '--cold-end-row', 'first-return', '--out', str(d/'cycles20.cycles.json')]) == 0
    assert main(['analyze', cfg, '--out', str(d/'r')]) == 2 and 'only a proposal' in capsys.readouterr().err
    assert main(['confirm', str(d/'cycles20.cycles.json'), '--by', 'KB', '--exclude', '1=conditioning', '--exclude', '11=touched']) == 0
    assert main(['analyze', cfg, '--out', str(d/'r')]) == 0
    rows = table(d/'r'/'cycles.csv')
    assert [int(r['cycle']) for r in rows] == list(range(1, 21)) and rows[10]['reason'] == 'touched' and rows[10]['included'] == 'False'
    assert main(['analyze', cfg, '--out', str(d/'r')]) == 2                      # no silent overwrite
    assert main(['analyze', cfg, '--out', str(d/'r'), '--replace']) == 0
    assert main(['analyze', cfg, '--out', str(d)]) == 2                          # a folder with other files is not used
    assert main(['check', str(d/'r'), '--data', str(d), '--config', cfg]) == 0


def test_round_trip_is_identical_and_deterministic(demo):
    cfg = pipeline.load_json(demo/'joule.config.json')
    rec, figs = pipeline.analyze(cfg, demo)
    assert record.reopen(demo/'results'/'joule') == rec
    a, b = record.files(rec, figs), record.files(*pipeline.analyze(cfg, demo))
    assert a == b and all((demo/'results'/'joule'/k).read_bytes() == v for k, v in a.items())


def test_no_nonfinite_anywhere(demo):
    def bad(x):
        raise AssertionError(x)
    for p in demo.rglob('*.json'):
        json.loads(p.read_text(encoding='utf-8'), parse_constant=bad)
    for p in (demo/'results').glob('*/result.json'):
        for path, q in walk(json.loads(p.read_text(encoding='utf-8'))['results']):
            assert (q['value'] is None) == (q['state'] == 'unavailable') and (q['value'] is not None or q['reason']), path


def test_manifest_content(demo):
    m = record.reopen(demo/'results'/'cycles20')['manifest']
    import hashlib
    s = m['sources'][0]
    assert s['sha256'] == hashlib.sha256((demo/'cycles20.csv').read_bytes()).hexdigest() and s['rows'] == 1201
    assert s['columns'][1] == {'number': 2, 'header': 'Temperature (degC)', 'channel': 'temperature', 'unit': 'degC', 'unit_from': 'header', 'origin': 'measured', 'empty_cells': 0}
    assert m['cycle_selection']['items'][10]['number'] == 11 and m['config_sha256'] and m['limitations'] and m['tool']['code_sha256']
    assert set(q['definition'] for _, q in walk(record.reopen(demo/'results'/'cycles20')['results'])) == set(m['definitions'])
    assert len(table(demo/'results'/'cycles20'/'series'/'strain_temperature.csv')) == 1201 + 20 + 19      # each turn and shared cold row in both legs


def test_stale_and_damaged(demo, tmp_path):
    d = copy(demo, tmp_path)
    r, cfg = d/'results'/'cycles20', d/'cycles20.config.json'
    assert record.check(r, d, cfg)['status'] == 'current'
    sel = pipeline.load_json(d/'cycles20.cycles.json')
    sel['items'][4].update(included=False, reason='later doubt')
    (d/'cycles20.cycles.json').write_text(json.dumps(sel), encoding='utf-8')
    got = record.check(r, d, cfg)
    assert got['status'] == 'stale' and got['reasons'] == ['The cycle selection has changed'] and got['not_checked'] == []
    assert record.check(r, d)['status'] == 'current' and 'config' in record.check(r, d)['not_checked'][0]
    raw = (d/'cycles20.csv').read_text()
    (d/'cycles20.csv').write_text(raw.replace('30.000000', '30.100000', 1))
    assert 'cycles20.csv has changed' in record.check(r, d)['reasons'][0]
    with pytest.raises(LCEError, match='different data'):
        pipeline.analyze(pipeline.load_json(cfg), d)
    (d/'cycles20.csv').unlink()
    assert record.check(r, d)['status'] == 'source_missing'
    (r/'cycles.csv').write_text('x')
    assert record.check(r, d)['status'] == 'damaged'
    body = json.loads((r/'result.json').read_text(encoding='utf-8'))
    body['results']['repeatability']['amplitude']['mean']['value'] = 99
    (r/'result.json').write_text(json.dumps(body), encoding='utf-8')
    with pytest.raises(LCEError, match='changed after'):
        record.reopen(r)


def test_changed_code_is_stale(demo, monkeypatch):
    monkeypatch.setattr(record, 'code_digest', lambda: 'other')
    assert record.check(demo/'results'/'holds', demo)['reasons'] == ['The analysis code has changed']


def edit(demo, name, f):
    cfg = pipeline.load_json(demo/f'{name}.config.json')
    f(cfg)
    return pipeline.analyze(cfg, demo)


@pytest.mark.parametrize('f,text', [
    (lambda c: c['source']['columns'][2].update(unit='um'), "says 'mm' but the config says 'um'"),
    (lambda c: c['source']['columns'][2].update(column='Length'), 'appears 0 times'),
    (lambda c: c['source']['columns'][0].pop('origin'), 'missing origin'),
    (lambda c: c.update(anlyses={}), 'unknown setting'),
    (lambda c: c['source'].update(decimal=','), 'decimal'),
    (lambda c: c.update(measurement_kind='blocked'), 'held-length'),
    (lambda c: c.update(flags=['specimen_failed']), 'specimen_failed'),
    (lambda c: c.pop('cycles'), 'cycle selection'),
    (lambda c: c.update(additional_sources=[dict(c['source'])]), 'clocks are never assumed equal')])
def test_config_errors_are_refused(demo, f, text):
    with pytest.raises(LCEError, match=text):
        edit(demo, 'cycles20', f)


def test_nonfinite_text_in_file_refused(demo, tmp_path):
    d = copy(demo, tmp_path)
    for bad in ('nan', 'inf', 'n/a', '1e999'):
        lines = (demo/'holds.csv').read_text().splitlines()
        lines[5] = lines[5].rsplit(',', 1)[0] + ',' + bad
        (d/'holds.csv').write_text('\n'.join(lines))
        with pytest.raises(LCEError, match='record-6'):
            pipeline.analyze(pipeline.load_json(d/'holds.config.json'), d)


def test_empty_cell_masked_row_and_second_clock(demo, tmp_path):
    d = copy(demo, tmp_path)
    lines = (demo/'joule.csv').read_text().splitlines()
    cells = [x.split(',') for x in lines]
    (d/'a.csv').write_text('\n'.join(','.join([r[0], *r[3:]]) for r in cells))
    (d/'b.csv').write_text('\n'.join(','.join([r[0] if i == 0 else str(float(r[0]) + 1000), '' if i == 31 else r[1], r[2]]) for i, r in enumerate(cells)))
    cfg = pipeline.load_json(demo/'joule.config.json')
    cols = {c['channel']: c for c in cfg['source']['columns']}
    main_, second = {**cfg['source'], 'file': 'a.csv'}, {**cfg['source'], 'file': 'b.csv'}
    main_['columns'] = [cols[k] for k in ('time', 'temperature', 'length', 'force')]
    second.update(columns=[cols[k] for k in ('time', 'voltage', 'current')], clock_offset_s=-1000, max_gap_s=2, basis='trigger')
    cfg.update(source=main_, additional_sources=[second], excluded_rows=[{'row': 'record-90', 'reason': 'spike'}])
    cfg['cycles'] = {**pipeline.load_json(d/'joule.cycles.json')}
    r = pipeline.analyze(cfg, d)[0]
    e = r['results']['electrical']
    assert e['energy']['value'] == pytest.approx(58) and not e['energy']['complete']      # the 2 s around the empty cell add nothing
    assert e['efficiency'][0]['efficiency']['state'] == 'unavailable'
    assert r['manifest']['sources'][1]['clock_offset_s'] == -1000 and r['manifest']['masked_rows'][0]['row'] == 'record-90'


def test_xlsx_import_matches_csv(demo, tmp_path):
    openpyxl = pytest.importorskip('openpyxl')
    d = copy(demo, tmp_path)
    wb = openpyxl.Workbook()
    rows = list(csv.reader((demo/'holds.csv').read_text().splitlines()))
    wb.active.append(rows[0])
    for r in rows[1:]:
        wb.active.append([float(v) for v in r])
    wb.save(d/'holds.xlsx')
    cfg = pipeline.load_json(d/'holds.config.json')
    cfg['source'] = {'file': 'holds.xlsx', 'format': 'xlsx', 'sheet': 'Sheet', 'bounds': [1, len(rows), 1, 3], 'header_rows': 1, 'decimal': '.',
                     'columns': [{**c, 'column': i + 1} for i, c in enumerate(cfg['source']['columns'])]}
    sel = pipeline.load_json(d/'holds.cycles.json')
    sel.pop('dataset_sha256')
    sel = json.loads(json.dumps(sel).replace('record-', 'row-'))
    cfg['cycles'] = sel
    a = [c['amplitude']['value'] for c in pipeline.analyze(cfg, d)[0]['results']['actuation']['cycles']]
    assert a == [c['amplitude']['value'] for c in record.reopen(demo/'results'/'holds')['results']['actuation']['cycles']]


def test_comparison_counts_specimens(demo):
    c = json.loads((demo/'results'/'comparison.json').read_text(encoding='utf-8'))
    assert {g: v['n'] for g, v in c['groups'].items()} == {'LCE': 3, 'LCE-TBD': 3, 'LCE-no-TBD': 3, 'IPN': 2} and c['synthetic'] is True
    assert c['unmatched'][0]['specimen_id'] == 'ipn-3-s1' and '110' in c['unmatched'][0]['reason']
    assert len(c['individual']) == 11 * 2
    # LCE amplitudes 0.32·(0.97, 1, 1.03)·(mean of 0.99 and 0.98): mean 31.52 %, SD 0.03·31.52.
    assert c['groups']['LCE']['mean']['value'] == pytest.approx(31.52) and c['groups']['LCE']['sd']['value'] == pytest.approx(.9456)


def test_unknown_condition_is_not_matched():
    rec = {'specimen_id': 'a', 'sample_id': 's', 'material_class': 'IPN', 'synthetic': True, 'conditions': {}, 'basis': {},
           'cycles': [{'number': 1, 'value': 3.0, 'included': True, 'reason': '', 'conditions': {}, 'basis': {}}]}
    s = {'metric': 'm', 'unit': '%', 'reference_conditions': {'load_mpa': 1}, 'tolerances': {'load_mpa': 0}, 'cycles': 'all_included'}
    r = compare([rec], s)
    assert not r['groups'] and 'not recorded' in r['unmatched'][0]['reason']
    r = compare([{**rec, 'conditions': {'load_mpa': 1}}], s)
    assert r['groups']['IPN']['sd']['state'] == 'unavailable'


def test_estimates_are_not_compared(demo):
    rec = record.reopen(demo/'results'/'blocked')
    assert comparison_record(rec, 'blocking_stress_mpa')['cycles'][0]['value'] == pytest.approx(.25927, abs=1e-4)
    rec['results']['blocking']['stress']['state'] = 'extrapolated'
    assert comparison_record(rec, 'blocking_stress_mpa')['cycles'][0]['value'] is None


def test_formula_text_is_neutralised():
    assert record.table(['a'], [['=1+1'], ['ok']]).decode('utf-8-sig').splitlines() == ['a', "'=1+1", 'ok']


def test_module_runs_and_works_offline(tmp_path):
    code = ("import socket,sys;sys.path.insert(0,sys.argv[1])\n"
            "def no(*a,**k): raise SystemExit('network used')\n"
            "socket.socket.connect=no;socket.getaddrinfo=no\n"
            "from kpa_lce.cli import main\nsys.exit(main(['demo',sys.argv[2],'--run']))")
    r = subprocess.run([sys.executable, '-c', code, str(ROOT), str(tmp_path/'x')], capture_output=True, text=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    r = subprocess.run([sys.executable, '-m', 'kpa_lce', 'show', str(tmp_path/'x'/'results'/'holds')], cwd=ROOT, capture_output=True, encoding='utf-8')
    assert r.returncode == 0 and 'SYNTHETIC' in r.stdout


def test_render_keeps_unmeasured_intervals_open(demo, tmp_path):
    pytest.importorskip('matplotlib')
    d = copy(demo, tmp_path)
    assert main(['render', str(d/'results'/'holds')]) == 0
    assert (d/'results'/'holds'/'preview'/'hold_stability.png').read_bytes()[:4] == b'\x89PNG'
    assert record.check(d/'results'/'holds', d)['status'] == 'current'
    assert main(['render', str(d/'results'/'joule')]) == 0          # one cycle: the work figure has a single point
    assert (d/'results'/'joule'/'preview'/'work_density.png').is_file()


def test_benchmark_reports_real_sizes():
    from kpa_lce.cli import benchmark
    r = benchmark([300])[0]
    assert r['rows'] == 301 and r['total_s'] > 0 and r['context_bytes'] < r['raw_bytes'] and math.isfinite(r['context_vs_raw'])
