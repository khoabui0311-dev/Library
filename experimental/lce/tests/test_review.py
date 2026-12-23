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
