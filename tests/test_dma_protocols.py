"""Closed-form synthetic oracles for DMA-PROTO-01 (no measured data)."""
import math

import pytest

from dma_protocols import ProtocolError, frequency_arrhenius, hold_analysis, value_at

R = 8.314462618


def ids(n):
    return [f'line-{i + 2}' for i in range(n)]


# ------------------------------------------------------------------ value_at

def test_value_at_exact_and_linear_known_answers():
    x, y = [0, 2, 5, 9], [10, 14, 20, 28]          # y = 10 + 2x on non-uniform x
    r = value_at(x, y, 5, row_ids=ids(4), method='exact_row')
    assert r['valid'] and r['value'] == 20 and r['source_rows'] == ['line-4'] and r['kind'] == 'measured'
    r = value_at(x, y, 7, row_ids=ids(4), method='linear_consecutive', max_step=4)
    assert r['valid'] and r['value'] == pytest.approx(24) and r['source_rows'] == ['line-4', 'line-5']
    assert not value_at(x, y, 7, row_ids=ids(4), method='exact_row')['valid']


def test_value_at_refuses_gap_missing_extrapolation_and_double_crossing():
    x, y = [0, 2, 5, 9], [10, 14, 20, 28]
    gap = value_at(x, y, 7, row_ids=ids(4), method='linear_consecutive', max_step=3.9)
    assert not gap['valid'] and 'exceeds the declared largest step' in gap['reason']
    miss = value_at(x, [10, 14, None, 28], 3, row_ids=ids(4), method='linear_consecutive', max_step=10)
    assert not miss['valid'] and 'missing value' in miss['reason']
    # a missing x row breaks adjacency: no bracket across it
    hole = value_at([0, 2, None, 9], [10, 14, 20, 28], 5, row_ids=ids(4), method='linear_consecutive', max_step=10)
    assert not hole['valid'] and 'no interpolation across a missing row' in hole['reason']
    out = value_at(x, y, 12, row_ids=ids(4), method='linear_consecutive', max_step=10)
    assert not out['valid'] and 'no extrapolation' in out['reason']
    loop = value_at([0, 2, 4, 2, 0], [1, 2, 3, 4, 5], 1, row_ids=ids(5), method='linear_consecutive', max_step=5)
    assert not loop['valid'] and 'crossed 2 times' in loop['reason']
    dup = value_at([0, 1, 1, 2], [1, 2, 3, 4], 1, row_ids=ids(4), method='exact_row')
    assert not dup['valid'] and '2 measured rows share' in dup['reason']
    with pytest.raises(ProtocolError):
        value_at(x, y, 7, row_ids=ids(4), method='linear_consecutive')   # step must be declared
    with pytest.raises(ProtocolError):
        value_at(x, [1, 2, float('nan'), 4], 7, row_ids=ids(4), method='exact_row')
    with pytest.raises(ProtocolError):
        value_at(x, [1, 2, True, 4], 7, row_ids=ids(4), method='exact_row')


# ------------------------------------------------------------------ hold

def linear_hold(times, e0=2.0e9, k=1e-4):
    return [e0 * (1 - k * t) for t in times]


def test_hold_linear_decay_nonuniform_known_answers_and_units():
    t = [0, 10, 30, 70, 80, 150, 300, 450, 600]        # s, non-uniform
    e = linear_hold(t)                                  # Pa
    ep_mpa = [v / 1e6 for v in e]
    epp_kpa = [v / 1e3 * 0.05 for v in e]               # E'' declared in a different unit than E'
    r = hold_analysis([v / 60 for v in t], {'storage': {'values': ep_mpa, 'unit': 'MPa'},
                                            'loss': {'values': epp_kpa, 'unit': 'kPa'}},
                      row_ids=ids(9), time_unit='min', signal='storage', start=0, duration=10, reference_time=0,
                      method='linear_consecutive', max_step=3, evaluation_times=[5, 7.5],
                      slope_interval=[0, 10])
    assert r['reference']['valid'] and r['reference']['value'] == pytest.approx(2.0e9)
    ev5, ev75 = r['evaluations']
    assert ev5['value'] == pytest.approx(2.0e9 * (1 - 1e-4 * 300)) and ev5['kind'] == 'measured'
    assert ev75['value'] == pytest.approx(2.0e9 * (1 - 1e-4 * 450))
    assert ev75['retention_percent'] == pytest.approx(100 * (1 - 0.045))
    assert ev75['relative_change'] == pytest.approx(-0.045)
    assert ev75['absolute_change'] == pytest.approx(-0.045 * 2.0e9)
    assert r['end_of_hold']['value'] == pytest.approx(2.0e9 * (1 - 0.06))
    s = r['slope']
    assert s['valid'] and s['value'] == pytest.approx(-2.0e5) and s['n'] == 9 and s['unit'] == 'Pa/s'
    assert s['percent_of_reference_per_h'] == pytest.approx(-100 * 1e-4 * 3600)
    row = r['series'][3]
    assert row['row_id'] == 'line-5' and row['time_s'] == pytest.approx(70)
    assert row['loss'] == pytest.approx(e[3] * 0.05) and row['retention_percent'] == pytest.approx(100 * (1 - 7e-3))
    assert r['declared_units'] == {'time': 'min', 'storage': 'MPa', 'loss': 'kPa'}
    assert r['diagnostics']['largest_step_s'] == pytest.approx(150)
    assert r['warnings'] == []


def test_hold_exponential_interpolation_is_chord_not_curve():
    tau, e0 = 200.0, 1.0e6
    t = [0, 50, 120, 260, 400]
    e = [e0 * math.exp(-v / tau) for v in t]
    r = hold_analysis(t, {'storage': {'values': e, 'unit': 'Pa'}}, row_ids=ids(5), time_unit='s', signal='storage',
                      start=0, duration=400, reference_time=50, method='linear_consecutive', max_step=200,
                      evaluation_times=[190])
    f = (190 - 120) / (260 - 120)
    chord = e[2] + f * (e[3] - e[2])
    ev = r['evaluations'][0]
    assert ev['value'] == pytest.approx(chord) and ev['source_rows'] == ['line-4', 'line-5']
    assert ev['retention_percent'] == pytest.approx(100 * chord / e[1])
    assert r['series'][0]['time_from_reference_s'] == -50


def test_hold_reports_drift_duplicates_missing_and_gaps_without_reordering():
    t = [0, 60, 60, 180, None, 300, 900, 960]
    e = [1.0, 0.99, 0.99, None, 0.97, 0.96, 0.95, 0.94]
    temp = [150 + 0.002 * v if v is not None else None for v in t]
    r = hold_analysis(t, {'storage': {'values': e, 'unit': 'GPa'}}, row_ids=ids(8), time_unit='s', signal='storage',
                      start=0, duration=960, reference_time=0, method='linear_consecutive', max_step=120,
                      evaluation_times=[200, 600, 2000], temperature=temp, temperature_unit='°C',
                      temperature_setpoint=150, drift_limit=1.0)
    d = r['diagnostics']
    assert d['missing_time_rows'] == ['line-6'] and d['missing_signal_rows'] == ['line-5']
    assert d['repeated_times'] == [['line-3', 'line-4']]
    assert d['gaps'] == [['line-7', 'line-8', 600.0]]
    assert [row['row_id'] for row in r['series']] == ids(8)       # acquisition order kept
    ev200, ev600, ev2000 = r['evaluations']
    assert not ev200['valid'] and 'missing row' in ev200['reason']     # next row has no time
    assert not ev600['valid'] and 'exceeds the declared largest step' in ev600['reason']
    assert not ev2000['valid'] and 'outside the hold' in ev2000['reason']
    dr = r['temperature_drift']
    assert dr['range_c'] == pytest.approx(0.002 * 960) and dr['max_abs_deviation_c'] == pytest.approx(1.92)
    assert dr['within_limit'] is False and any('Thermal drift' in w for w in r['warnings'])
    assert any('repeated time' in w for w in r['warnings'])
    dup = hold_analysis(t, {'storage': {'values': e, 'unit': 'GPa'}}, row_ids=ids(8), time_unit='s',
                        signal='storage', start=0, duration=960, reference_time=60, method='exact_row')
    assert not dup['reference']['valid'] and dup['series'][0]['retention_percent'] is None


def test_hold_kelvin_temperature_and_explicit_choices_required():
    t, e = [0, 1, 2, 3], [4.0, 4.0, 3.0, 2.0]
    r = hold_analysis(t, {'storage': {'values': e, 'unit': 'MPa'}}, row_ids=ids(4), time_unit='h', signal='storage',
                      start=0, duration=3, reference_time=1, method='exact_row', slope_interval=[1, 3],
                      temperature=[373.15] * 4, temperature_unit='K')
    assert r['temperature_drift']['mean_c'] == pytest.approx(100) and r['temperature_drift']['within_limit'] is None
    assert r['slope']['value'] == pytest.approx(-1e6 / 3600)
    assert r['evaluations'] == [] and r['end_of_hold']['value'] == 2e6
    with pytest.raises(ProtocolError, match='inside the hold'):
        hold_analysis(t, {'storage': {'values': e, 'unit': 'MPa'}}, row_ids=ids(4), time_unit='h', signal='storage',
                      start=0, duration=2, reference_time=3, method='exact_row')
    with pytest.raises(ProtocolError, match='Choose the signal'):
        hold_analysis(t, {'storage': {'values': e, 'unit': 'MPa'}}, row_ids=ids(4), time_unit='h', signal='loss',
                      start=0, duration=3, reference_time=0, method='exact_row')
    with pytest.raises(ProtocolError, match='unit must be'):
        hold_analysis(t, {'storage': {'values': e, 'unit': 'psi'}}, row_ids=ids(4), time_unit='h',
                      signal='storage', start=0, duration=3, reference_time=0, method='exact_row')
    with pytest.raises(ProtocolError, match='contiguous'):
        hold_analysis([0, 1, 9, 2, 3], {'storage': {'values': [1] * 5, 'unit': 'MPa'}}, row_ids=ids(5),
                      time_unit='s', signal='storage', start=0, duration=3, reference_time=0, method='exact_row')
    few = hold_analysis(t, {'storage': {'values': e, 'unit': 'MPa'}}, row_ids=ids(4), time_unit='h',
                        signal='storage', start=0, duration=3, reference_time=0, method='exact_row',
                        slope_interval=[2, 3])
    assert not few['slope']['valid'] and 'at least three' in few['slope']['reason']


# ------------------------------------------------------------------ Arrhenius

def synthetic_tg(freqs_hz, ea=250e3, ln_a=80.0):
    return [ea / (R * (ln_a - math.log(f))) - 273.15 for f in freqs_hz]


def test_frequency_arrhenius_recovers_closed_form_ea():
    f = [0.1, 0.3, 1, 3, 10, 30]
    r = frequency_arrhenius(f, synthetic_tg(f), frequency_unit='Hz', temperature_unit='°C')
    assert r['valid'] and r['value'] == pytest.approx(250e3, rel=1e-9) and r['ea_kj_mol'] == pytest.approx(250)
    assert r['ln_prefactor_hz'] == pytest.approx(80.0, rel=1e-9)
    assert max(abs(v) for v in r['residual_ln_hz']) < 1e-9 and r['r_squared'] == pytest.approx(1.0)
    w = [2 * math.pi * v for v in f]
    rad = frequency_arrhenius(w, synthetic_tg(f), frequency_unit='rad/s', temperature_unit='°C')
    assert rad['value'] == pytest.approx(r['value'], rel=1e-12) and rad['frequency_hz'] == pytest.approx(f)
    k = frequency_arrhenius(f, [v + 273.15 for v in synthetic_tg(f)], frequency_unit='Hz', temperature_unit='K')
    assert k['value'] == pytest.approx(r['value'], rel=1e-12)


def test_frequency_arrhenius_uncertainty_and_refusals():
    f = [1, 3, 10, 30]
    tg = synthetic_tg(f)
    noisy = [tg[0] + 0.4, tg[1] - 0.3, tg[2] + 0.2, tg[3] - 0.5]
    r = frequency_arrhenius(f, noisy, frequency_unit='Hz', temperature_unit='°C', labels=['a', 'b', 'c', 'd'])
    lo, hi = r['ea_ci95_j_mol']
    assert lo < r['value'] < hi and r['degrees_of_freedom'] == 2 and r['labels'] == ['a', 'b', 'c', 'd']
    assert r['ea_se_j_mol'] > 0 and len(r['residual_ln_hz']) == 4
    three = frequency_arrhenius(f[:3], tg[:3], frequency_unit='Hz', temperature_unit='°C')
    assert any('Three points' in w for w in three['warnings'])
    inverted = frequency_arrhenius(f, list(reversed(tg)), frequency_unit='Hz', temperature_unit='°C')
    assert inverted['value'] < 0 and any('Nonpositive' in w for w in inverted['warnings'])
    assert not frequency_arrhenius([1, 10], tg[:2], frequency_unit='Hz', temperature_unit='°C')['valid']
    assert not frequency_arrhenius([1, 1, 10], tg[:3], frequency_unit='Hz', temperature_unit='°C')['valid']
    with pytest.raises(ProtocolError):
        frequency_arrhenius([1, 3, 10], tg[:3], frequency_unit='kHz', temperature_unit='°C')
    with pytest.raises(ProtocolError):
        frequency_arrhenius([1, 3, -10], tg[:3], frequency_unit='Hz', temperature_unit='°C')


def test_hold_zero_reference_withholds_normalisation():
    r = hold_analysis([0, 1, 2], {'tan_delta': {'values': [0.0, 0.1, 0.2], 'unit': '1'}}, row_ids=ids(3),
                      time_unit='s', signal='tan_delta', start=0, duration=2, reference_time=0, method='exact_row')
    assert not r['reference']['valid'] and 'not positive' in r['reference']['reason']
    assert r['series'][1]['retention_percent'] is None and r['signal_unit'] == '1'
