"""Regression tests for the independent review 6487482187 of a06b047, through config files as a user writes them.

Expected values are in reference/expected.json, derived without the toolkit. Each test fails on a06b047,
except those of the delta review of 14a3d6f, which are marked.
"""
import csv
import json
import re

import pytest

from kpa_lce import headers, pipeline, record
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
    text = '80 % of 0 to 10 s observed; between rows voltage: linear, current: linear; 200 J with the other rule'
    assert text in record.context(r) and text in record._from_record(r)['summary.csv'].decode('utf-8-sig')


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


# ------------------------------------------------------------------ delta review of 14a3d6f, N1: scale factors in headers

FACTORS = ['10^-3', '10**-3', '10e-3', '1e-3', '1E+03', 'E-3', '0.001', '0,001', '.001', '1000', '1,000', '1 000', '1/1000', '10-3', 'x10^-3', 'X 1000', 'x1000', '*1000',
           '·1000', '⋅1000', '×1000', '✕1000', '/1000', '÷1000', '10⁻³', '10⁺³', '×10⁻³', '10−³', '10^−3', '10^–3', '10^‐3', '10^‑3', '１０^－３', '10⏨-3', '½', '1\u202f000',
           '10\u200b00', '٠٫٠٠١', 'thousand', 'kilo', 'milli', '千']


@pytest.mark.parametrize('form', ['Force ({} N)', 'Force [{} N]', 'Force （{} N）', 'Force (N {})', 'Force (N, {})', 'Force (N) {}', 'Force (N) ({})', 'Force ({}) [N]',
                                  'Force {} (N)', 'Force {} N', 'Force_{}_N', 'Force / {} N', 'Force, {} N', 'Force {} / N', 'Channel 2 Force ({} N)'])
def test_scale_factor_in_the_header_is_never_a_confirmed_unit(form):
    for factor in FACTORS:
        header = form.format(factor)
        with pytest.raises(LCEError, match='"unit_basis"'):
            headers.check(header, 'force', 'N', 'x')
        assert headers.check(header, 'force', 'N', 'x', 'manual, page 4') == 'owner', header


@pytest.mark.parametrize('header,quantity,unit', [
    ('Time (10^3 s)', 'time', 's'), ('Temp (0.1 °C)', 'temperature', 'degC'), ('T ×10 deg C', 'temperature', 'degC'), ('Length (10⁻³ mm)', 'length', 'mm'),
    ('Strain (10^-3 mm/mm)', 'strain', '1'), ('Strain x 100 (%)', 'strain', '%'), ('Strain (.1)', 'strain', '1'), ('Stress (10³ N/mm²)', 'stress', 'MPa'),
    ('Stress x10^-3 N/mm^2', 'stress', 'MPa'), ('Voltage (1e-3 V)', 'voltage', 'V'), ('Current x10^-6 (A)', 'current', 'A'), ('Force/1000 (N)', 'force', 'N'),
    ('Force (N)×10⁻³', 'force', 'N'), ('x1000 Force (N)', 'force', 'N'), ('Force (% of N)', 'force', 'N'), ('Force k N', 'force', 'N'), ('Force (N m)', 'force', 'N'),
    # Ambiguous: the range of a load cell, or a factor.
    ('Load Cell 500 N (N)', 'force', 'N'), ('Force 10 (N)', 'force', 'N')])
def test_scale_factor_in_every_kind_of_column(header, quantity, unit):
    with pytest.raises(LCEError, match='never applied'):
        headers.check(header, quantity, unit, 'x')
    assert headers.check(header, quantity, unit, 'x', 'manual, page 4') == 'owner'


@pytest.mark.parametrize('header,quantity,unit', [(h, 'force', 'N') for h in (
    'Force (N)', 'Force / N', 'Force/N', 'Force_N', 'Force_1 (N)', 'Force 1 (N)', 'Force 2 N', 'Channel 2 Force (N)', 'Force Channel 10 (N)', 'Ch2 Force (N)', 'Force (N, channel 2)', 'Force (sample 3, N)',
    'Force (N) channel 2', 'Force (channel 2) (N)', 'Force #3 (N)', 'LCE-2 Force (N)', 'LCE_001 Force (N)', 'S100 Force (N)', '2024-11-05 Force (N)', '05.11.2024 Force (N)', 'Sample 1000 Force (N)',
    'Force at 120 °C (N)', 'Force at 0.5 strain (N)', 'Force (N).1', 'Force (in N)', 'Force (raw, N)', 'Force （Ｎ）', 'Micro tester Force (N)', '2nd run Force (N)')] + [
    (h, 'temperature', 'degC') for h in ('T (°C)', 'T/°C', 'T °C', 'Temp 1 (°C)', 'TC1 (°C)', 'TC 10 (°C)', 'T1 (° C)', 'T_1/°C', 'Temp_1_C', 'Pt100 (°C)', 'Temp (°C, oven)', 'Temp (T in °C)')] + [
    (h, 'length', 'mm') for h in ('L0 (mm)', 'L0/mm', 'Sample 10 Length (mm)', 'x1 (mm)', 'Position x (mm)', 'L-L0 (mm)', 'Length (mm) LVDT 2')] + [
    (h, 'strain', '%') for h in ('Strain (%)', 'Strain %', 'ΔL/L0 (%)', '(L-L0)/L0 (%)', 'ε₁ (%)', 'Strain (% of L0)')] + [
    ('Strain 1 (1)', 'strain', '1'), ('Stress F/mm² (MPa)', 'stress', 'MPa'), ('Stress N/mm^2', 'stress', 'MPa'), ('F/A0 (MPa)', 'stress', 'MPa'), ('Force (mN)', 'force', 'mN'),
    ('Time s', 'time', 's'), ('Voltage_2 (V)', 'voltage', 'V'), ('Dev1/ai0 (V)', 'voltage', 'V'), ('Sample A Current (A)', 'current', 'A')])
def test_numbers_in_a_name_do_not_need_a_statement(header, quantity, unit):
    assert headers.check(header, quantity, unit, 'x') == 'header'


POWERS_IN_WORDS = ['10 exp -3', '10exp-3', '10 exp(-3)', '10 EXP −3', '10 exp 3', '10 EE -3', 'exp -3', 'exp(-3)', '10 exp minus 3', '10 to the power of -3']
FACTORS_IN_WORDS = ['factor 10', 'factor: 5', 'factor 50', 'factor ten', 'scale: 10', 'scale factor 2', 'scaled by a factor of 10', 'scaling 10', 'gain 20', 'times 10', '10 times',
                    'multiplied by 10', 'multiply 10', 'multiplier 5', 'divided by 10', 'divisor 20', '10-fold', 'tenfold', '10 gain', 'Faktor 10', 'tenths']


# Correction after the delta review of 3d3c5da: factors written in words.
@pytest.mark.parametrize('factor', POWERS_IN_WORDS + FACTORS_IN_WORDS)
def test_factor_in_words_is_never_a_confirmed_unit(factor):
    for quantity, unit in (('force', 'N'), ('time', 's'), ('temperature', '°C'), ('length', 'mm'), ('strain', '%'), ('stress', 'MPa'), ('voltage', 'V'), ('current', 'A')):
        for form in ('Value {} ({})', 'Value {} {}', 'Value ({} {})', 'Value ({1}) {0}', 'Value ({1}) ({0})', 'Value ({1}, {0})', 'Value ({}) ({})', '{} Value ({})', 'Value_{}_({})'):
            header = form.format(factor, unit)
            with pytest.raises(LCEError, match='"unit_basis"'):
                headers.check(header, quantity, unit, 'x')
            assert headers.check(header, quantity, unit, 'x', 'manual, page 4') == 'owner', header


@pytest.mark.parametrize('header', ['Exp 2 Force (N)', 'Force exp 2 (N)', 'Force (N) exp 2', 'Exp. 10 Force (N)', 'Sample 10 Exp 2 Force (N)', 'S10 exp 2 Force (N)', 'Experiment 3 Force (N)',
                                    'Scaled Force (N)', 'Force scaled (N)', 'Scaled Force 1 (N)', 'Full scale Force (N)', 'Channel 2 gain Force (N)', 'Scaffold 2 Force (N)', 'Fold 2 Force (N)',
                                    'Multiplex 2 (N)', 'Amplifier 2 (N)', 'Powder 2 Force (N)', 'Tensile Force 2 (N)', 'Film 5 by 5 Force (N)', 'Draw ratio 2 Force (N)'])
def test_names_that_resemble_a_factor_in_words(header):
    assert headers.check(header, 'force', 'N', 'x') == 'header'


def test_owner_states_the_scaled_or_the_plain_unit_but_no_other():
    ok = lambda header, unit: headers.check(header, 'force', unit, 'x', 'manual, page 4') == 'owner'
    assert all(ok(h, 'mN') for h in ('Force (10^-3 N)', 'Force (N) ×10⁻³', 'Force (0,001 N)', 'Force (N x 1/1000)', 'Force (milli N)', 'Force x10^3 / N', 'Force 10 exp -3 (N)', 'Force (exp(-3) N)'))
    assert ok('Force (x1000 N)', 'kN')
    for header, unit in (('Force (10^-3 g)', 'N'), ('Force (10^-6 N)', 'mN'), ('Force (mN)', 'N'), ('Force 10^-3 (V)', 'N')):
        with pytest.raises(LCEError, match='says'):
            ok(header, unit)
    with pytest.raises(LCEError, match='says'):         # the 10 of 10^-3 is not a factor of its own
        headers.check('Length (10^-3 mm)', 'length', 'cm', 'x', 'manual, page 4')


def scaled_force(folder, header, unit, name='B', time='Time (s)', **extra):
    """Force 0 to 500 on 2 mm². Under a header that means 10⁻³ N, the blocking stress is 0.25 MPa."""
    (folder/f'{name}.csv').write_text(f'{time};Temperature (degC);{header}\n' + ''.join(f'{t};{30 + 3 * t};{500 * t / 30!r}\n' for t in range(31)), encoding='utf-8')
    src = {'file': f'{name}.csv', 'format': 'csv', 'encoding': 'utf-8', 'delimiter': ';', 'header_rows': 1, 'decimal': '.', 'columns': [
        {'column': 1, 'channel': 'time', 'unit': 's', 'origin': 'measured'}, {'column': 2, 'channel': 'temperature', 'unit': 'degC', 'origin': 'measured'},
        {'column': 3, 'channel': 'force', 'unit': unit, 'origin': 'measured', **extra}]}
    return specimen(folder, name, [], analyses={'blocking': {**BLOCK, 'statistic': 'max'}}, kind='blocked', src=src, cycles=None,
                    geometry={'width_mm': 5, 'thickness_mm': .4, 'configuration': 'hot'}, conditions={'peak_c': 120})


def test_scaled_force_is_not_a_thousand_times_too_large(tmp_path):
    for header in ('Force (10^-3 N)', 'Force (N) x10^-3', 'Force ×10⁻³ N', 'Force 10 exp -3 (N)', 'Force (N) factor 10'):
        with pytest.raises(LCEError, match=re.escape(repr(header))):
            scaled_force(tmp_path, header, 'N')
    with pytest.raises(LCEError, match='B.csv, column 1.*never applied'):
        scaled_force(tmp_path, 'Force (N)', 'N', time='Time (10^3 s)')
    scaled_force(tmp_path, 'Force (10^-3 N)', 'mN', unit_basis='export settings: values in mN')
    r = record.reopen(tmp_path/'B')
    assert val(r['results']['blocking']['stress']) == pytest.approx(.25)
    c = r['manifest']['sources'][0]['columns'][2]
    assert {k: c[k] for k in ('header', 'unit', 'unit_from', 'unit_basis')} == {
        'header': 'Force (10^-3 N)', 'unit': 'mN', 'unit_from': 'owner', 'unit_basis': 'export settings: values in mN'}
    assert record.check(tmp_path/'B', tmp_path)['status'] == 'current'


def test_factor_in_a_second_header_row_or_in_excel(tmp_path):
    openpyxl = pytest.importorskip('openpyxl')
    col = {'column': 1, 'channel': 'force', 'unit': 'N', 'origin': 'measured'}
    (tmp_path/'u.csv').write_text('Force\n10^-3 N\n1\n', encoding='utf-8')
    (tmp_path/'e.csv').write_text('Force\n10 exp -3\nN\n1\n', encoding='utf-8')
    (tmp_path/'f.csv').write_text('Force (N)\nfactor 10\n1\n', encoding='utf-8')
    for name, rows in (('e.csv', 3), ('f.csv', 2)):
        with pytest.raises(LCEError, match='never applied'):
            pipeline.load_track({'file': name, 'format': 'csv', 'encoding': 'utf-8', 'delimiter': ',', 'header_rows': rows, 'decimal': '.', 'columns': [col]}, tmp_path, 'x')
    wb = openpyxl.Workbook()
    for v in ('Force x10⁻³', 'N', 1.0):
        wb.active.append([v])
    wb.save(tmp_path/'u.xlsx')
    for src in ({'file': 'u.csv', 'format': 'csv', 'encoding': 'utf-8', 'delimiter': ','}, {'file': 'u.xlsx', 'format': 'xlsx', 'sheet': 'Sheet', 'bounds': [1, 3, 1, 1]}):
        with pytest.raises(LCEError, match='never applied'):
            pipeline.load_track({**src, 'header_rows': 2, 'decimal': '.', 'columns': [col]}, tmp_path, 'x')


@pytest.mark.parametrize('scaled', ['Force (10^-3 N)', 'Force 10 exp -3 (N)', 'Force (N) factor 10'])
def test_saved_result_with_a_header_that_is_no_longer_accepted(tmp_path, monkeypatch, capsys, scaled):
    check = headers.check
    monkeypatch.setattr(headers, 'check', lambda *a: 'header')            # as 14a3d6f saved it
    scaled_force(tmp_path, scaled, 'N')
    scaled_force(tmp_path, 'Force (N)', 'N', 'G')
    monkeypatch.setattr(headers, 'check', check)
    before = {p: p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    got = record.check(tmp_path/'B', tmp_path)
    assert got['status'] == 'stale' and len(got['reasons']) == 1 and 'no longer accepted' in got['reasons'][0] and repr(scaled) in got['reasons'][0]
    assert record.check(tmp_path/'G', tmp_path)['status'] == 'current'
    for name, n in (('B', 1), ('G', 0)):
        assert main(['show', str(tmp_path/name)]) == 0 and capsys.readouterr().out.count('no longer accepted') == n
    c = comparison(tmp_path, ['B'], 'all_included', 'blocking_stress_mpa', (('peak_c', 120, 1),))
    assert sum('no longer accepted' in w for w in c['warnings']) == 1
    assert before == {p: p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    pytest.importorskip('matplotlib')
    assert main(['render', str(tmp_path/'B')]) == 0 and 'no longer accepted' in capsys.readouterr().out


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


# ------------------------------------------------------------------ findings 2 to 4: comparison

def specimen(folder, sid, peaks, contraction=5.0, analyses=None, kind='free_actuation', src=None, rows=None, **kw):
    """One saved result; every cycle has 66 rows: 30 s up, 30 s down, 5 s cold."""
    src = src or source(folder, f'{sid}.csv', TTL, rows or chain(*[dict(up=30, dwell=5, peak=p, contraction=contraction) for p in peaks]))
    kw.setdefault('cycles', cycles(*[(i + 1, 2 + 66 * i, 32 + 66 * i, 62 + 66 * i) for i in range(len(peaks))]))
    record.save(*pipeline.analyze(config(src, analyses or {'actuation': ACT}, kind, sid, **kw), folder), folder/sid)
    return sid


def comparison(folder, records, which, metric='contraction_cold_pct', ref=(('hot_temperature_c', 120, 1),), **kw):
    return run_compare({'schema': 'kpa-lce-compare-1', 'records': records, 'metric': metric, 'reference_conditions': {k: v for k, v, _ in ref},
                        'tolerances': {k: t for k, _, t in ref}, 'cycles': which, **kw}, folder)


def test_each_compared_cycle_must_meet_the_condition(tmp_path, ref):
    names = [specimen(tmp_path, 'A', [140, 100]), specimen(tmp_path, 'B', [120, 120], rows=chain(*[dict(up=30, dwell=5)] * 2))]
    c = comparison(tmp_path, names, [1])
    assert [u['specimen_id'] for u in c['unmatched']] == ['A'] and 'hot_temperature_c = 140, reference 120 ± 1' in c['unmatched'][0]['reason']
    assert c['groups']['LCE']['n'] == 1 and val(c['groups']['LCE']['mean']) == pytest.approx(ref['peaks']['120'])
    no(c['groups']['LCE']['sd'], 'n = 1')
    c = comparison(tmp_path, names, 'all_included')
    assert {i['specimen_id'] for i in c['individual']} == {'B'}
    # Values that were not used are listed with value and reason.
    a = [x for x in c['excluded_values'] if x['specimen_id'] == 'A']
    assert [x['value'] for x in a] == pytest.approx([ref['peaks']['140'], ref['peaks']['100']]) and 'hot_temperature_c = 100' in a[1]['reason']


def test_only_the_matching_cycles_of_a_specimen_are_used(tmp_path, ref):
    names = [specimen(tmp_path, 'A', [140, 120]), specimen(tmp_path, 'B', [120, 120], 4.5)]
    c = comparison(tmp_path, names, 'all_included')
    g = c['groups']['LCE']
    assert g['n'] == 2 and {p['specimen_id']: p['n_cycles'] for p in g['specimens']} == {'A': 1, 'B': 2} and not c['unmatched']
    assert val(g['mean']) == pytest.approx((25 + 22.5) / 2) and any('do not meet the conditions' in w for w in c['warnings'])


BLOCK = {'force_zero': {'mode': 'declared', 'force_n': 0}, 'preload': {'mode': 'declared', 'force_n': 0}, 'time_window_s': [0, 30],
         'temperature_window_c': [30, 120], 'length_tolerance_pct': .5, 'programmed_strain_pct': None, 'gaps': {'max_gap_s': 2}}


def blocked(folder, sid, statistic, configuration, top=.5):
    src = source(folder, f'{sid}.csv', ('time', 'temperature', 'force'), [(t, 30 + 3 * t, top * t / 30) for t in range(31)])
    return specimen(folder, sid, [], analyses={'blocking': {**BLOCK, 'statistic': statistic}}, kind='blocked', src=src, cycles=None,
                    geometry={'width_mm': 5, 'thickness_mm': .4, 'configuration': configuration}, conditions={'peak_c': 120})


def test_different_definitions_are_never_pooled(tmp_path):
    names = [blocked(tmp_path, 'P', 'max', 'programmed'), blocked(tmp_path, 'Q', 'mean', 'hot', .52), blocked(tmp_path, 'R', 'max', 'programmed', .54)]
    kw = dict(metric='blocking_stress_mpa', ref=(('peak_c', 120, 1),))
    with pytest.raises(LCEError, match='area_configuration.*statistic'):
        comparison(tmp_path, names, 'all_included', **kw)
    c = comparison(tmp_path, names, 'all_included', reference_basis={'statistic': 'max', 'area_configuration': 'programmed'}, **kw)
    assert c['groups']['LCE']['n'] == 2 and "statistic is 'mean', not 'max'" in c['unmatched'][0]['reason']
    assert c['basis']['statistic'] == 'max' and c['basis']['area_configuration'] == 'programmed' and c['basis']['held_length'] == 'declared'
    # The owner may accept a difference, by name and with a reason; it stays visible.
    names = [names[0], blocked(tmp_path, 'S', 'mean', 'programmed', .56)]
    c = comparison(tmp_path, names, 'all_included', accept_basis_differences={'statistic': 'flat plateau, both agree within 1 %'}, **kw)
    assert c['basis']['statistic'] == ['max', 'mean'] and any('accepted by the owner' in w for w in c['warnings'])


def test_different_hot_row_rules_are_never_pooled(tmp_path):
    rows = chain(dict(up=30, dwell=5, lag=3))
    out = []
    for sid, rule in (('A', ['peak']), ('B', ['shortest', '--hot-window-c', '90', '125'])):
        by_cli(tmp_path, [(t, T, L - (sid == 'B') * .1) for t, T, L in rows], ['--hot-row', *rule, '--cold-end-row', 'first-return'], name=sid)
        d = json.loads((tmp_path/f'{sid}.json').read_text())
        d['specimen']['specimen_id'] = sid
        record.save(*pipeline.analyze(d, tmp_path), tmp_path/f'{sid}.r')
        out.append(f'{sid}.r')
    ref_ = (('peak_temperature_c', 120, 1),)
    with pytest.raises(LCEError, match='hot row rule: last_at_maximum .* shortest_in_window temp_c|hot row rule: last_at_maximum .* shortest_in_window'):
        comparison(tmp_path, out, 'all_included', ref=ref_)
    # The largest contraction does not depend on the hot row, so it can be compared.
    assert comparison(tmp_path, out, 'all_included', metric='largest_contraction_cold_pct', ref=ref_)['groups']['LCE']['n'] == 2


def test_one_recording_is_one_specimen(tmp_path):
    a = specimen(tmp_path, 'A', [120, 120])
    same = pipeline.load_json(tmp_path/'A'/'result.json')['manifest']['config']['source']
    copies = [specimen(tmp_path, 'same-file', [120, 120], src=same)]
    rows = chain(*[dict(up=30, dwell=5)] * 2)
    copies.append(specimen(tmp_path, 'saved-again', [120, 120], src=source(tmp_path, 'again.csv', TTL, [(t + 1000, T, L) for t, T, L in rows])))
    copies.append(specimen(tmp_path, 'cut-out', [120], src=source(tmp_path, 'cut.csv', TTL, rows[:66])))
    copies.append(specimen(tmp_path, 'other-rows', [120, 120], src=same, cycles=cycles((1, 2, 31, 63))))
    for c in copies:
        with pytest.raises(LCEError, match='One recording is one specimen'):
            comparison(tmp_path, [a, c], [1], ref=(('hot_temperature_c', 120, 5),))


def test_two_specimens_in_one_file_are_kept(tmp_path):
    rows = [(t, T, L, 20 - .9 * (20 - L)) for t, T, L in chain(dict(up=30, dwell=5))]
    with open(tmp_path/'both.csv', 'w') as f:
        f.write('Time (s),Temperature (degC),Length 1 (mm),Length 2 (mm)\n' + '\n'.join(','.join(map(str, r)) for r in rows))
    base = source(tmp_path, 'x.csv', TTL, [(0, 30, 20)])
    for k in (1, 2):
        cols = [*base['columns'][:2], {**base['columns'][2], 'column': f'Length {k} (mm)'}]
        specimen(tmp_path, f'S{k}', [120], src={**base, 'file': 'both.csv', 'columns': cols})
    g = comparison(tmp_path, ['S1', 'S2'], [1])['groups']['LCE']
    assert g['n'] == 2 and val(g['mean']) == pytest.approx(23.75)
    # Two specimens one after the other in one column: allowed, but reported.
    src = source(tmp_path, 'long.csv', TTL, chain(dict(up=30, dwell=5), dict(up=30, dwell=5, contraction=4.5)))
    specimen(tmp_path, 'T1', [120], src=src)
    specimen(tmp_path, 'T2', [120], src=src, cycles=cycles((1, 68, 98, 128)))
    c = comparison(tmp_path, ['T1', 'T2'], [1])
    assert c['groups']['LCE']['n'] == 2 and any('different rows of one recorded column' in w for w in c['warnings'])


def test_specimens_and_samples_are_counted_separately(tmp_path, ref):
    for sid, film, pct in (('a', 'film-1', 24), ('b', 'film-1', 26), ('c', 'film-2', 31)):
        specimen(tmp_path, sid, [120], contraction=pct / 5, sample=film)
    c = comparison(tmp_path, ['a', 'b', 'c'], [1])
    g, x = c['groups']['LCE'], ref['nested']
    assert (g['n'], g['n_samples'], g['samples']) == (3, 2, {'film-1': ['a', 'b'], 'film-2': ['c']})
    assert [val(g['mean']), val(g['sd'])] == pytest.approx([x['mean'], x['sd']])
    assert [val(g['between_samples'][k]) for k in ('mean', 'sd')] == pytest.approx([x['sample_mean'], x['sample_sd']]) and g['between_samples']['n'] == 2
    assert any('3 specimens come from 2 sample(s)' in w for w in c['warnings']) and c['individual'][0]['sample_id'] == 'film-1'


def test_conditions_nobody_asked_about_are_reported(tmp_path):
    specimen(tmp_path, 'slow', [120], rows=ramp(90, lag=5), cycles=cycles((1, 2, 92, 212)))
    specimen(tmp_path, 'fast', [120], rows=ramp(15, lag=5), cycles=cycles((1, 2, 17, 62)))
    c = comparison(tmp_path, ['slow', 'fast'], [1])
    assert any('heating_rate_c_per_min is not a declared condition but ranges from 60 to 360' in w for w in c['warnings'])
    c = comparison(tmp_path, ['slow', 'fast'], [1], ref=(('hot_temperature_c', 120, 1), ('heating_rate_c_per_min', 60, 6)))
    assert [u['specimen_id'] for u in c['unmatched']] == ['fast']


# ------------------------------------------------------------------ saved files

def test_removed_file_entry_and_edited_table_are_damage(tmp_path):
    specimen(tmp_path, 'A', [120])
    import hashlib
    table, listing = tmp_path/'A'/'cycles.csv', tmp_path/'A'/'files.json'
    table.write_bytes(table.read_bytes().replace(b',25.0,', b',26.0,'))
    files = json.loads(listing.read_text())
    for change in (lambda d: d.pop('cycles.csv'), lambda d: d.update({'cycles.csv': hashlib.sha256(table.read_bytes()).hexdigest()})):
        change(files['files'])
        listing.write_text(json.dumps(files))
        assert record.check(tmp_path/'A', tmp_path)['status'] == 'damaged'
    with pytest.raises(LCEError, match='damaged'):
        comparison(tmp_path, ['A'], [1])


def test_saved_comparison_can_be_checked(tmp_path, capsys):
    specimen(tmp_path, 'A', [120])
    specimen(tmp_path, 'B', [120], 4.5)
    (tmp_path/'out').mkdir()
    cfg = save(tmp_path/'c.json', {'schema': 'kpa-lce-compare-1', 'records': ['A', 'B'], 'metric': 'contraction_cold_pct', 'cycles': [1],
                                   'reference_conditions': {'hot_temperature_c': 120}, 'tolerances': {'hot_temperature_c': 1}})
    out = tmp_path/'out'/'c.json'
    assert main(['compare', cfg, '--out', str(out)]) == 0 and 'hot row rule = manual' in capsys.readouterr().out
    assert main(['check', str(out)]) == 0
    r, figs = pipeline.analyze(config(source(tmp_path, 'B2.csv', TTL, chain(dict(up=30, dwell=5, contraction=4))), {'actuation': ACT}, specimen='B',
                                      cycles=cycles((1, 2, 32, 62))), tmp_path)
    record.save(r, figs, tmp_path/'B', replace=True)
    assert main(['check', str(out)]) == 1 and 'B was analyzed again' in capsys.readouterr().out
    out.write_text(out.read_text(encoding='utf-8').replace('25.0', '26.0'), encoding='utf-8')
    assert record.check_comparison(out)['status'] == 'damaged'


# ------------------------------------------------------------------ findings 9, 11, 13 to 15 and additional sources

def test_stability_does_not_count_a_cooler_cycle_as_loss(tmp_path):
    src = source(tmp_path, 's.csv', TTL, chain(dict(up=30, dwell=5), dict(up=30, dwell=5, peak=90)))        # the same material twice
    st = {'axis': 'thermal_hold', 'hold_kind': 'cumulative', 'hold_unit': 'h', 'baseline': 'cycle 1',
          'entries': [{'cycle': n, 'hold': h, 'hold_temperature_c': 120} for n, h in ((1, 0), (2, 2))]}
    run_ = lambda **kw: pipeline.analyze(config(src, {'actuation': ACT, 'stability': {**st, **kw}}, cycles=cycles((1, 2, 32, 62), (2, 68, 98, 128))), tmp_path)[0]
    assert any('cycle 2: hot temperature 90 °C, baseline 120 °C' in w for w in run_()['warnings'])
    no(run_(condition_tolerance_c=1)['results']['stability']['entries'][1]['retention'], 'Not matched: hot temperature 90 °C')


@pytest.mark.parametrize('channel', ['temperature', 'length'])
def test_extrapolated_input_marks_every_result_and_figure(tmp_path, channel):
    src = source(tmp_path, 'e.csv', TTL, ramp(45))
    next(c for c in src['columns'] if c['channel'] == channel)['origin'] = 'extrapolated'
    act = {**ACT, 'transition_fractions': [.5], 'compare_at_temperatures_c': [70], 'loop_closure_c': 1}
    r, figs = pipeline.analyze(config(src, {'actuation': act}, cycles=cycles((1, 2, 47, 92))), tmp_path)
    c = r['results']['actuation']['cycles'][0]
    q = [c['transition'][0]['heating'], c['transition'][0]['hysteresis'], c['at_temperature'][0]['cooling'], c['at_temperature'][0]['hysteresis'], c['hysteresis_area']]
    assert [x['state'] for x in q] == ['extrapolated'] * 5
    # A single-row length does not use the temperature value.
    want = {'strain_temperature': 'extrapolated', 'cycle_amplitude': 'derived' if channel == 'temperature' else 'extrapolated'}
    assert {f['figure_id']: f['series'][0]['state'] for f in figs} == want
    specimen(tmp_path, 'X', [], src=src, cycles=cycles((1, 2, 47, 92)))
    if channel == 'temperature':          # an extrapolated temperature cannot show that a condition is met
        assert 'hot_temperature_c not recorded' in comparison(tmp_path, ['X'], 'all_included')['unmatched'][0]['reason']
    else:
        assert 'extrapolated values are not compared' in comparison(tmp_path, ['X'], 'all_included')['unmatched'][0]['reason']


MECH = ('time', 'temperature', 'length', 'force')


def density(folder, l0, **geometry):
    work = {'path': 'force_length', 'force': {'mode': 'column', 'force_zero': {'mode': 'declared', 'force_n': 0}}, 'reference_configuration': 'cold',
            'reference_length_mm': l0, 'loop_closure_mm': .1, 'gaps': {'max_gap_s': 1.5}}
    src = source(folder, 'w.csv', MECH, [(t, 30 + t, 20 - .1 * t, .2) for t in range(11)])
    return pipeline.analyze(config(src, {'work': work}, 'constant_load', cycles=cycles((1, 2, 12, None)),
                                   geometry={'width_mm': 5, 'thickness_mm': .4, 'configuration': 'cold', **geometry}), folder)[0]


def test_reference_length_is_checked_against_the_measured_one(tmp_path):
    r = density(tmp_path, 20, gauge_length_mm=20)
    assert val(r['results']['work']['cycles'][0]['start_to_turn']['output_density']) == pytest.approx(5) and not r['warnings']     # 0.2 mJ / 40 mm³
    assert any('200 mm, but the measured cold length reaches 20 mm' in w and 'factor 10' in w for w in density(tmp_path, 200)['warnings'])
    with pytest.raises(LCEError, match='gauge_length_mm is 20 mm'):
        density(tmp_path, 200, gauge_length_mm=20)


def test_length_change_before_the_window_is_not_blocked(tmp_path):
    src = source(tmp_path, 'k.csv', MECH, [(t, 30 + 3 * t, 20 - .2 * min(t, 20), .5 * t / 30) for t in range(31)])
    base = {**BLOCK, 'statistic': 'max', 'time_window_s': [21, 30]}
    run_ = lambda **kw: pipeline.analyze(config(src, {'blocking': {**base, **kw}}, 'blocked'), tmp_path)[0]
    for kw in ({'preload': {'mode': 'rows', 'first': 'record-2', 'last': 'record-2'}}, {'held_from_row': 'record-2'}):
        no(run_(**kw)['results']['blocking']['force'], 'changes by 20 % between record-2')
    r = run_()          # nothing says when the hold began, so it is reported
    assert val(r['results']['blocking']['force']) == pytest.approx(.5) and any('20 % between the first row and the window' in w for w in r['warnings'])
    assert val(run_(held_from_row='record-22')['results']['blocking']['force']) == pytest.approx(.5)


def test_efficiency_above_100_percent_is_reported(tmp_path):
    src = source(tmp_path, 'eff.csv', (*MECH, 'voltage', 'current'), [(t, 30 + t, 20 - .1 * t, 200, 1, .001) for t in range(11)])
    work = {'path': 'force_length', 'force': {'mode': 'column', 'force_zero': {'mode': 'declared', 'force_n': 0}}, 'reference_configuration': 'cold',
            'reference_length_mm': None, 'loop_closure_mm': .1, 'gaps': {'max_gap_s': 1.5}}
    el = {'signal_type': 'dc_instantaneous', 'interpolation': 'linear', 'window_s': [0, 10], 'gaps': {'max_gap_s': 1.5}, 'efficiency': {'leg': 'start_to_turn'}}
    r, _ = pipeline.analyze(config(src, {'work': work, 'electrical': el}, 'electrothermal', cycles=cycles((1, 2, 12, None))), tmp_path)
    assert val(r['results']['electrical']['efficiency'][0]['efficiency']) == pytest.approx(2000)       # 200 mJ / 0.01 J
    assert any('2000 % is above 100 %' in w for w in r['warnings'])


def test_additional_source_belongs_to_the_same_test(tmp_path):
    main_ = source(tmp_path, 'm.csv', ('time', 'temperature'), [(t, 30) for t in range(11)])
    el = {'signal_type': 'dc_instantaneous', 'interpolation': 'linear', 'window_s': [0, 10], 'gaps': {'max_gap_s': 1.5}}

    def run_(**ids):
        s = source(tmp_path, 'v.csv', VI, [(t, 1, 1) for t in range(11)], clock_offset_s=0, max_gap_s=2, basis='trigger', **ids)
        return pipeline.analyze(config(main_, {'electrical': el}, 'electrothermal', additional_sources=[s]), tmp_path)[0]['manifest']
    assert any('v.csv: no experiment_id or specimen_id is stated' in x for x in run_()['limitations'])
    assert not any('is stated' in x for x in run_(experiment_id='e1', specimen_id='S1')['limitations'])
    with pytest.raises(LCEError, match="belongs to specimen_id 'S2'"):
        run_(specimen_id='S2')


def test_equal_hot_rows_below_different_peaks_do_not_match(tmp_path):
    """Both hot rows are at 102 °C on the way down, but one cycle went to 120 °C and the other to 138 °C."""
    src = source(tmp_path, 'p.csv', TTL, chain(dict(up=30, dwell=5), dict(up=30, dwell=5, peak=138)))
    rep = {'baseline_cycle': 1, 'cold_tolerance_c': 1, 'hot_tolerance_c': 1}
    r, _ = pipeline.analyze(config(src, {'actuation': ACT, 'repeatability': rep}, cycles=cycles((1, 2, 38, 62), (2, 68, 108, 128))), tmp_path)
    c = r['results']['actuation']['cycles']
    assert [val(x['hot_temperature']) for x in c] == pytest.approx([102, 102])
    assert r['results']['repeatability']['unmatched'] == [{'number': 2, 'reason': 'peak temperature differs from cycle 1 by +18 °C'}]


def test_a_typed_condition_does_not_replace_the_measured_one(tmp_path):
    specimen(tmp_path, 'A', [140], conditions={'hot_temperature_c': 120})
    specimen(tmp_path, 'B', [120], 4.5, conditions={'hot_temperature_c': 120})
    c = comparison(tmp_path, ['A', 'B'], [1])
    assert [u['specimen_id'] for u in c['unmatched']] == ['A'] and any('instead of the declared one' in w for w in c['warnings'])
