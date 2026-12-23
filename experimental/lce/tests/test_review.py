"""Regression tests for the independent review 6487482187 of a06b047, through config files as a user writes them.

Expected values are in reference/expected.json, derived without the toolkit. Each test fails on a06b047.
"""
import csv
import json

import pytest

from kpa_lce import pipeline, record
from kpa_lce.cli import main, run_compare
from kpa_lce.quantities import LCEError
from helpers import no, val

UNIT = {'time': 's', 'temperature': 'degC', 'length': 'mm', 'force': 'N', 'voltage': 'V', 'current': 'A', 'stress': 'MPa'}
HEAD = {k: f'{k.capitalize()} ({u})' for k, u in UNIT.items()}


def source(folder, name, channels, rows, **extra):
    with open(folder/name, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow([HEAD[c] for c in channels])
        w.writerows([['' if v is None else repr(float(v)) for v in r] for r in rows])
    return {'file': name, 'format': 'csv', 'encoding': 'utf-8', 'delimiter': ',', 'header_rows': 1, 'decimal': '.',
            'columns': [{'column': HEAD[c], 'channel': c, 'unit': UNIT[c], 'origin': 'measured'} for c in channels], **extra}


def config(src, analyses, kind='free_actuation', specimen='S1', sample='film-A', **extra):
    return {'schema': 'kpa-lce-config-1', 'dataset_id': f'd-{specimen}', 'experiment_id': 'e1', 'measurement_kind': kind, 'source': src,
            'specimen': {'specimen_id': specimen, 'sample_id': sample, 'material_class': 'LCE', 'synthetic': True}, 'analyses': analyses,
            **({'length_source': {'source': 'length'}} if any(c['channel'] == 'length' for c in src['columns']) else {}), **extra}


def cycles(*items):
    """(number, start, hot, end) in file lines."""
    return {'method': 'manual', 'confirmed': True, 'confirmed_by': 'test', 'items': [
        {'number': n, 'start': f'record-{a}', 'hot': f'record-{b}', 'end': None if e is None else f'record-{e}', 'included': True, 'reason': ''}
        for n, a, b, e in items]}


# ------------------------------------------------------------------ finding 1 and 12: electrical energy

VI = ('time', 'voltage', 'current')
A = [10.0 if 30 <= k % 100 < 70 else 0.0 for k in range(1001)]
B = [10.0 if k % 100 < 10 else 0.0 for k in range(1001)]


def joule(folder, volts, rule, *, max_gap=.02, lose=()):
    main_ = source(folder, 'mech.csv', ('time', 'temperature', 'length', 'force'), [(t, 30 + t, 20 - .1 * t, .2) for t in range(11)])
    supply = source(folder, 'vi.csv', VI, [(k / 100, v, v / 4) for k, v in enumerate(volts) if k not in lose],
                    clock_offset_s=0, max_gap_s=max_gap, basis='shared trigger')
    work = {'path': 'force_length', 'force': {'mode': 'column', 'force_zero': {'mode': 'declared', 'force_n': 0}}, 'reference_configuration': 'cold',
            'reference_length_mm': 20, 'loop_closure_mm': .1, 'gaps': {'max_gap_s': 1.5}}
    c = config(main_, {'work': work, 'electrical': {'signal_type': 'dc_instantaneous', 'interpolation': rule, 'window_s': [0, 10],
               'gaps': {'max_gap_s': 1.5}, 'efficiency': {'leg': 'start_to_turn'}}}, 'electrothermal', cycles=cycles((1, 2, 12, None)),
               additional_sources=[supply])
    return pipeline.analyze(c, folder)


@pytest.mark.parametrize('volts,rule,key', [(A, 'previous', 'a_held'), (A, 'linear', 'a_linear'), (B, 'previous', 'b_held'), (B, 'linear', 'b_linear'),
                                            ([10.0] * 1001, 'linear', 'constant')])
def test_pulses_of_a_faster_file_are_integrated(tmp_path, ref, volts, rule, key):
    r, figs = joule(tmp_path, volts, rule)
    e = r['results']['electrical']
    assert val(e['energy']) == pytest.approx(ref['pulses'][key]) and e['energy']['complete'] and e['energy']['state'] == 'derived'
    # 0.2 N over 1 mm is 0.2 mJ.
    assert val(e['efficiency'][0]['efficiency']) == pytest.approx(100 * .0002 / ref['pulses'][key])
    assert val(e['peak_power']) == 25
    power = next(f for f in figs if f['figure_id'] == 'joule_power')['series'][0]
    assert len(power['x']) == 1001 and power['rows'][0].endswith(':record-2')      # every recorded row, named by its own file


def test_hole_in_the_fast_file_lowers_the_coverage(tmp_path, ref):
    r, _ = joule(tmp_path, [10.0] * 1001, 'linear', lose=range(301, 500))         # nothing recorded between 3 and 5 s
    e = r['results']['electrical']
    assert val(e['energy']) == pytest.approx(200) and e['energy']['coverage_pct'] == pytest.approx(80) and not e['energy']['complete']
    no(e['efficiency'][0]['efficiency'], '3–5 s')
    assert any('covers 80 %' in w for w in r['warnings'])


def test_held_supply_log(tmp_path, ref):
    main_ = source(tmp_path, 'm.csv', ('time', 'temperature'), [(t, 30) for t in range(11)])
    supply = source(tmp_path, 's.csv', VI, [(0, 0, 0), (4, 2, .5), (10, 2, .5)], clock_offset_s=0, max_gap_s=20, basis='logs every change')
    c = config(main_, {'electrical': {'signal_type': 'dc_instantaneous', 'interpolation': 'previous', 'window_s': [0, 10],
                                      'gaps': {'max_gap_s': 1.5}}}, 'electrothermal', additional_sources=[supply])
    assert val(pipeline.analyze(c, tmp_path)[0]['results']['electrical']['energy']) == pytest.approx(ref['held_log']['energy'])


def test_coverage_refers_to_the_declared_window(tmp_path, ref):
    src = source(tmp_path, 'j.csv', VI, [(t, 2, .5) for t in range(20, 81)])
    c = config(src, {'electrical': {'signal_type': 'dc_instantaneous', 'interpolation': 'linear', 'window_s': [0, 100],
                                    'gaps': {'max_gap_s': 1.5}}}, 'electrothermal')
    e = pipeline.analyze(c, tmp_path)[0]['results']['electrical']['energy']
    assert val(e) == pytest.approx(ref['short_record']['energy']) and e['coverage_pct'] == pytest.approx(ref['short_record']['coverage'])
    assert not e['complete'] and e['gap_examples'][0] == '0–20 s: voltage and current not recorded'


# ------------------------------------------------------------------ finding 5: units in headers

def load(folder, header, channel, unit, **extra):
    (folder/'h.csv').write_text(f'{header}\n50\n51\n', encoding='utf-8')
    col = {'column': 1, 'channel': channel, 'unit': unit, 'origin': 'measured', **extra}
    return pipeline.load_track({'file': 'h.csv', 'format': 'csv', 'encoding': 'utf-8', 'delimiter': ';', 'header_rows': 1, 'decimal': '.',
                                'columns': [col]}, folder, 'x')


@pytest.mark.parametrize('header,channel,unit', [
    ('Force (g)', 'force', 'N'), ('Force (gf)', 'force', 'N'), ('Force [kgf]', 'force', 'N'), ('FORCE (G)', 'force', 'N'), ('Force_g', 'force', 'N'), ('Force_g (corrected)', 'force', 'N'),
    ('Force lbf', 'force', 'N'), ('Force (V)', 'force', 'N'), ('Force (MN)', 'force', 'mN'),
    ('Temp (F)', 'temperature', 'degC'), ('Temp (°F)', 'temperature', 'degC'), ('Temp (ºF)', 'temperature', 'degC'), ('Temp (℉)', 'temperature', 'degC'),
    ('Temp (deg. F)', 'temperature', 'degC'), ('T/°F', 'temperature', 'degC'), ('Temp_F', 'temperature', 'degC'), ('temperature deg f', 'temperature', 'K'),
    ('Temp (Fahrenheit)', 'temperature', 'degC'), ('Temp (K)', 'temperature', 'degC'), ('Stress (psi)', 'stress', 'MPa'), ('Stress (PSI)', 'stress', 'MPa'),
    ('Stress (mPa)', 'stress', 'MPa'), ('Stress (N/m²)', 'stress', 'MPa'), ('Time (m)', 'time', 's'), ('Time (min)', 'time', 's'), ('L (in)', 'length', 'mm'),
    ('L (%)', 'length', 'mm'), ('Strain (%)', 'strain', '1'), ('Strain (µε)', 'strain', '%'), ('Length (µm) channel 2', 'length', 'mm')])
def test_contradicting_header_unit_is_refused(tmp_path, header, channel, unit):
    for extra in ({}, {'unit_basis': 'I am sure'}):          # a statement cannot override what the header says
        with pytest.raises(LCEError, match='header'):
            load(tmp_path, header, channel, unit, **extra)


@pytest.mark.parametrize('header,channel,unit,value', [
    ('Force (N)', 'force', 'N', 50), ('Force (mN)', 'force', 'mN', .05), ('Temp (℃)', 'temperature', 'degC', 50), ('Temp (ºC)', 'temperature', 'C', 50),
    ('Temp (deg C)', 'temperature', '°C', 50), ('TEMP (CELSIUS)', 'temperature', 'degC', 50), ('T/°C', 'temperature', 'degC', 50),
    ('Stress (N/mm²)', 'stress', 'MPa', 50), ('Stress [MPa]', 'stress', 'N/mm2', 50), ('Length (μm)', 'length', 'um', .05), ('Length (µm)', 'length', 'um', .05),
    ('LENGTH (MM)', 'length', 'mm', 50), ('Length_mm', 'length', 'mm', 50), ('Time (sec)', 'time', 's', 50), ('Strain (percent)', 'strain', '%', .5),
    ('Force, corrected (N)', 'force', 'N', 50), ('Force (N, corrected)', 'force', 'N', 50)])
def test_equivalent_header_unit_is_accepted(tmp_path, header, channel, unit, value):
    t, p = load(tmp_path, header, channel, unit)
    assert t.data[channel][0] == pytest.approx(value) and p['columns'][0]['unit_from'] == 'header'


@pytest.mark.parametrize('header,channel,unit', [('Force', 'force', 'N'), ('Value 3', 'force', 'N'), ('Load cell A', 'force', 'N'), ('Temp (sample)', 'temperature', 'degC'),
                                                 ('Stress (mpa)', 'stress', 'MPa'), ('Force (mn)', 'force', 'mN'), ('Time (m)', 'time', 'min'), ('Strain', 'strain', '%'), ('Strain 1', 'strain', '1')])
def test_generic_or_ambiguous_header_needs_a_statement(tmp_path, header, channel, unit):
    with pytest.raises(LCEError, match='unit_basis'):
        load(tmp_path, header, channel, unit)
    _, p = load(tmp_path, header, channel, unit, unit_basis='instrument export settings, screenshot in notebook')
    assert p['columns'][0]['unit_from'] == 'owner' and p['columns'][0]['unit_basis'].startswith('instrument')


def test_duplicate_headers(tmp_path):
    (tmp_path/'d.csv').write_text('Force (N),Force (N),Force (g)\n1,2,3\n', encoding='utf-8')
    spec = lambda col: {'file': 'd.csv', 'format': 'csv', 'encoding': 'utf-8', 'delimiter': ',', 'header_rows': 1, 'decimal': '.',
                        'columns': [{'column': col, 'channel': 'force', 'unit': 'N', 'origin': 'measured'}]}
    with pytest.raises(LCEError, match='appears 2 times'):
        pipeline.load_track(spec('Force (N)'), tmp_path, 'x')
    t, p = pipeline.load_track(spec(2), tmp_path, 'x')
    assert t.data['force'][0] == 2 and p['columns'][0]['number'] == 2
    with pytest.raises(LCEError, match='says'):
        pipeline.load_track(spec(3), tmp_path, 'x')


def test_unit_in_a_second_header_row(tmp_path):
    (tmp_path/'u.csv').write_text('Force\ng\n1\n', encoding='utf-8')
    with pytest.raises(LCEError, match='says'):
        pipeline.load_track({'file': 'u.csv', 'format': 'csv', 'encoding': 'utf-8', 'delimiter': ',', 'header_rows': 2, 'decimal': '.',
                             'columns': [{'column': 1, 'channel': 'force', 'unit': 'N', 'origin': 'measured'}]}, tmp_path, 'x')


# ------------------------------------------------------------------ finding 6 and 10: thermal lag and the choice of rows

TTL = ('time', 'temperature', 'length')
ACT = {'reference': {'kind': 'cold'}, 'positive': 'contraction', 'state_rule': {'kind': 'endpoint'}, 'gaps': {'max_gap_s': 5}}


def ramp(up, dwell=30, lag=0, peak=120, contraction=5.0, t0=0):
    T = lambda t: 30 if t <= 0 else 30 + (peak - 30) * t / up if t <= up else peak - (peak - 30) * (t - up) / up if t <= 2 * up else 30
    return [(t0 + t, T(t), 20 - contraction * (T(t - lag) - 30) / 90) for t in range(2 * up + dwell + 1)]


def chain(*parts):
    rows = []
    for kw in parts:
        rows += ramp(t0=rows[-1][0] + 1 if rows else 0, **kw)
    return rows


def save(path, obj):
    path.write_text(json.dumps(obj), encoding='utf-8')
    return str(path)


def by_cli(folder, rows, propose, confirm=(), analyses=None, edit=None, cold=30, name='run'):
    """propose → (edit) → confirm → analyze → reopen, as a user does it."""
    cfg = config(source(folder, f'{name}.csv', TTL, rows), analyses or {'actuation': ACT})
    assert main(['propose', save(folder/f'{name}.json', cfg), '--cold', str(cold), '--hot', '100', *propose, '--out', str(folder/f'{name}.cyc')]) == 0
    sel = pipeline.load_json(folder/f'{name}.cyc')
    if edit:
        edit(sel)
        save(folder/f'{name}.cyc', sel)
    assert main(['confirm', str(folder/f'{name}.cyc'), '--by', 'KB', *confirm]) == 0
    cfg['cycles'] = {'file': f'{name}.cyc'}
    assert main(['analyze', save(folder/f'{name}.json', cfg), '--out', str(folder/f'{name}.out')]) == 0
    return record.reopen(folder/f'{name}.out')


def test_lag_at_the_peak_row_reports_the_larger_contraction(tmp_path, ref, capsys):
    r, x = by_cli(tmp_path, ramp(45, lag=5), ['--hot-row', 'peak', '--cold-end-row', 'first-return']), ref['lag']
    c = r['results']['actuation']['cycles'][0]
    assert (c['hot'], c['end']) == ('record-47', 'record-92') and c['row_rules'] == {'start': 'last_cold_row', 'hot': 'last_at_maximum', 'end': 'first_return'}
    assert val(c['amplitude']) == pytest.approx(x['at_peak']) and val(c['largest_change']) == pytest.approx(x['largest'])
    assert c['largest_change']['row'] == 'record-52' and c['largest_change']['seconds_after_hot_row'] == 5
    assert val(c['recovery']) == pytest.approx(x['recovery_peak_first']) and val(c['cold_end_drift']) == pytest.approx(x['drift_first'])
    assert val(c['cold_dwell']['recovery']) == pytest.approx(x['recovery_dwell']) and val(c['cold_dwell']['drift']) == pytest.approx(0)
    assert c['cold_dwell']['row'] == 'record-122' and val(c['heating_rate']) == pytest.approx(x['rate_c_per_min'])
    text = ' '.join(r['warnings'])
    assert '25 %, is at record-52, 5 s after the hot row' in text and 'still changed during the cold dwell: recovery 87.5 %' in text
    out = capsys.readouterr().out
    assert 'hot row: last_at_maximum | cold end: first_return' in out and 'cold_end_row first_return' in out
    row = next(csv.DictReader(open(tmp_path/'run.out'/'cycles.csv', encoding='utf-8-sig')))
    assert row['largest_change_row'] == 'record-52' and float(row['largest_change [%]']) == pytest.approx(25) and row['hot_row_rule'] == 'last_at_maximum'
    assert float(row['recovery at dwell end [%]']) == pytest.approx(100)


@pytest.mark.parametrize('window', [['--hot-window-c', '100', '125'], ['--hot-window-s', '40', '60']])
def test_shortest_length_and_dwell_end(tmp_path, ref, window):
    r, x = by_cli(tmp_path, ramp(45, lag=5), ['--hot-row', 'shortest', *window, '--cold-end-row', 'dwell-end']), ref['lag']
    c = r['results']['actuation']['cycles'][0]
    assert (c['hot'], c['end']) == ('record-52', 'record-122')
    assert val(c['amplitude']) == pytest.approx(x['largest']) and val(c['recovery']) == pytest.approx(100) and val(c['cold_end_drift']) == pytest.approx(0)
    # The hot row is not the peak: this is said too.
    assert val(c['hot_temperature']) == 110 and val(c['peak_temperature']) == 120 and any('10 °C below the peak' in w for w in r['warnings'])


def test_rules_are_required(tmp_path, capsys):
    cfg = save(tmp_path/'c.json', config(source(tmp_path, 'c.csv', TTL, ramp(45)), {'actuation': ACT}))
    base = ['propose', cfg, '--cold', '30', '--hot', '100', '--out', str(tmp_path/'o')]
    for extra, text in ((['--cold-end-row', 'first-return'], '--hot-row'), (['--hot-row', 'peak'], '--cold-end-row'),
                        (['--hot-row', 'shortest', '--cold-end-row', 'dwell-end'], 'hot_window_c'),
                        (['--hot-row', 'peak', '--hot-window-c', '1', '2', '--cold-end-row', 'dwell-end'], 'length rules')):
        assert main(base + extra) == 2 and text in capsys.readouterr().err


def test_end_of_a_hot_hold(tmp_path):
    rows = [(t, T, L) for t, (T, L) in enumerate([(30, 20), (75, 19), (120, 17), (119.5, 15.5), (119.8, 15), (75, 18), (30, 20)])]
    r = by_cli(tmp_path, rows, ['--hot-row', 'hold-end', '--cold-end-row', 'first-return'])
    c = r['results']['actuation']['cycles'][0]
    assert c['hot'] == 'record-6' and val(c['amplitude']) == pytest.approx(25) and not c['warnings']


def test_row_changed_by_hand_is_recorded_as_manual(tmp_path):
    r = by_cli(tmp_path, ramp(45, lag=5), ['--hot-row', 'peak', '--cold-end-row', 'first-return'], edit=lambda s: s['items'][0].update(hot='record-50'))
    c = r['results']['actuation']['cycles'][0]
    assert c['row_rules'] == {'start': 'last_cold_row', 'hot': 'manual', 'end': 'first_return'}
    assert 'Cycle 1: rows changed by hand (hot record-47 → record-50)' in r['warnings']
    assert 'hot row: manual' in record.context(r)


# ------------------------------------------------------------------ finding 7 and 16: cycle numbers

PEAK = ['--hot-row', 'peak', '--cold-end-row', 'first-return']


def listed(r):
    return [(c['number'], c['included'], c['reason']) for c in r['results']['actuation']['cycles']]


def test_missed_threshold_keeps_its_number(tmp_path, capsys):
    rep = {'baseline_cycle': 1, 'cold_tolerance_c': 1, 'hot_tolerance_c': 1}
    parts = [dict(up=30, dwell=5, peak=p, contraction=a) for p, a in ((120, 5), (120, 4.9), (95, 5), (120, 4.7))]
    r = by_cli(tmp_path, chain(*parts), PEAK, analyses={'actuation': ACT, 'repeatability': rep})
    assert listed(r) == [(1, True, ''), (2, True, ''), (3, False, 'hot threshold not reached: peak 95 °C'), (4, True, '')]
    assert 'EXCLUDED: hot threshold not reached' in capsys.readouterr().out
    q = r['results']['repeatability']
    assert q['matched_cycles'] == [1, 2, 4] and val(q['trend']) == pytest.approx(-.5)       # 25, 24.5, 23.5 %: a line against 1, 2, 4 only


def test_partial_first_and_last_cycle_are_listed_as_excluded(tmp_path):
    rows = chain(*[dict(up=30, dwell=5)] * 4)[20:-30]          # starts at 90 °C on the way up, ends at 105 °C on the way down
    r = by_cli(tmp_path, rows, PEAK)
    got = listed(r)
    assert [g[:2] for g in got] == [(1, False), (2, True), (3, True), (4, False)]
    assert 'starts above the cold threshold' in got[0][2] and 'no return to the cold threshold' in got[3][2]
    no(r['results']['actuation']['cycles'][0]['amplitude'], 'No cold start')
    assert r['results']['actuation']['cycles'][3]['amplitude']['value'] == pytest.approx(25)       # heating leg is still shown
    r = by_cli(tmp_path, rows, PEAK, confirm=['--include', '4=heating leg is complete'], name='second')
    assert listed(r)[3] == (4, True, 'heating leg is complete (included by the owner; incomplete: no return to the cold threshold)')
    assert main(['confirm', str(tmp_path/'second.cyc'), '--by', 'KB', '--include', '1=x']) == 2          # no cold start: cannot be included


def test_missing_temperatures_and_small_wiggles_are_reported(tmp_path):
    rows = chain(dict(up=30, dwell=5), dict(up=30, dwell=5, peak=40), dict(up=30, dwell=5))
    rows = [(t, None if 28 <= t <= 32 else T, L) for t, T, L in rows]
    cfg = config(source(tmp_path, 'g.csv', TTL, rows), {'actuation': ACT})
    p = pipeline.propose(cfg, tmp_path, method='temperature', cold_at_or_below_c=30, hot_at_or_above_c=100, hot_row='last_at_maximum', cold_end_row='first_return')
    assert [c['number'] for c in p['items']] == [1, 2] and '5 row(s) without a temperature inside' in p['items'][0]['notes'][0]
    assert any('1 smaller excursion(s)' in n and '65 °C' in n for n in p['notes'])
    p = pipeline.propose(cfg, tmp_path, method='temperature', cold_at_or_below_c=30, hot_at_or_above_c=100, count_from_c=35, hot_row='last_at_maximum',
                         cold_end_row='first_return')
    assert [(c['number'], c['included']) for c in p['items']] == [(1, True), (2, False), (3, True)]


def test_manual_selection_that_skips_an_excursion_is_reported(tmp_path):
    rows = chain(*[dict(up=30, dwell=5)] * 3)
    src = source(tmp_path, 'm.csv', TTL, rows)
    r, _ = pipeline.analyze(config(src, {'actuation': ACT}, cycles=cycles((1, 2, 32, 62), (2, 134, 164, 194))), tmp_path)
    assert any('An excursion to 120 °C near record-98 is not in the selection' in w for w in r['warnings'])
    r, _ = pipeline.analyze(config(src, {'actuation': ACT}, cycles=cycles((1, 2, 32, 62), (3, 134, 164, 194))), tmp_path)
    assert 'Cycle number(s) 2 are not in the selection' in r['warnings']


def test_renumbering_a_proposal_is_refused(tmp_path):
    cfg = config(source(tmp_path, 'r.csv', TTL, chain(*[dict(up=30, dwell=5)] * 2)), {'actuation': ACT})
    p = pipeline.propose(cfg, tmp_path, method='temperature', cold_at_or_below_c=30, hot_at_or_above_c=100, hot_row='last_at_maximum', cold_end_row='first_return')
    p['items'][1]['number'] = 5
    cfg['cycles'] = {**p, 'confirmed': True, 'confirmed_by': 'x'}
    with pytest.raises(LCEError, match='was proposed as cycle 2'):
        pipeline.analyze(cfg, tmp_path)


def test_excluded_cycle_with_a_bad_sensor_does_not_stop_the_others(tmp_path):
    rows = [(t, 25.0 if i == 67 else T, L) for i, (t, T, L) in enumerate(chain(*[dict(up=30, dwell=5)] * 2))]
    sel = cycles((1, 2, 32, 62), (2, 68, 69, 128))
    src = source(tmp_path, 'b.csv', TTL, rows)
    with pytest.raises(LCEError, match='not warmer'):
        pipeline.analyze(config(src, {'actuation': ACT}, cycles=sel), tmp_path)
    sel['items'][1].update(included=False, reason='thermocouple fell off')
    r, _ = pipeline.analyze(config(src, {'actuation': ACT}, cycles=sel), tmp_path)
    assert listed(r) == [(1, True, ''), (2, False, 'thermocouple fell off')] and val(r['results']['actuation']['cycles'][0]['amplitude']) == pytest.approx(25)
    assert any('Cycle 2: the hot state is not warmer' in w for w in r['warnings'])


# ------------------------------------------------------------------ finding 8: different ramps in one repeatability value

def test_unequal_ramps_are_reported_or_unmatched(tmp_path):
    src = source(tmp_path, 'v.csv', TTL, chain(dict(up=90, dwell=20, lag=5), dict(up=15, dwell=20, lag=5)))
    rep = {'baseline_cycle': 1, 'cold_tolerance_c': 1, 'hot_tolerance_c': 1}
    run_ = lambda **kw: pipeline.analyze(config(src, {'actuation': ACT, 'repeatability': {**rep, **kw}}, cycles=cycles((1, 2, 92, 202), (2, 203, 218, 253))), tmp_path)[0]
    assert any('differ in heating rate (60 to 360 °C/min)' in w for w in run_()['warnings'])
    q = run_(rate_tolerance_pct=10)['results']['repeatability']
    assert q['matched_cycles'] == [1] and 'heating rate 360 °C/min' in q['unmatched'][0]['reason']
