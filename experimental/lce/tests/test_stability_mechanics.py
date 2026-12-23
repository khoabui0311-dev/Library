import pytest

from kpa_lce import mechanics as M, stability as S
from kpa_lce.contract import gauge_length
from kpa_lce.cycles import check_selection
from kpa_lce.quantities import LCEError
from helpers import GAPS, cyc, no, sel, track, val

HOLD = {'axis': 'thermal_hold', 'hold_kind': 'incremental', 'hold_unit': 'h', 'baseline': 'a'}


def entries(kind='hold', values=(0, 2, 8), amps=(40, 38, 28), **over):
    out = [{'label': l, kind: v, 'amplitude': a, 'included': True, 'reason': ''} for l, v, a in zip('abc', values, amps)]
    for i, d in over.items():
        out[int(i[1:])].update(d)
    return out


def test_unequal_holds(ref):
    r = ref['holds']
    s = S.series(entries(), {**HOLD, 'estimate_at_h': [6, 10, 11], 'fit_range_h': [0, 10], 'retention_thresholds_pct': [90, 50]})
    assert [e['x'] for e in s['entries']] == r['x'] and [val(e['retention']) for e in s['entries']] == pytest.approx(r['retention'])
    assert [val(i['rate']) for i in s['intervals']] == pytest.approx(r['rates']) and val(s['slope']) == pytest.approx(r['slope'])
    e6, e10, e11 = (e['retention'] for e in s['estimates'])
    assert val(e6) == pytest.approx(r['at6']) and e6['state'] == 'estimate' and e10['state'] != 'estimate'
    no(e11, 'extrapolation is refused')
    assert s['thresholds'][0]['between_h'] == [2, 10] and s['thresholds'][1]['between_h'] is None
    assert any('unequal' in w for w in s['warnings'])
    assert [e['x'] for e in S.series(entries(values=(0, 120, 600)), {**HOLD, 'hold_kind': 'cumulative', 'hold_unit': 'min'})['entries']] == r['x']


def test_excluded_hold_still_ages_but_is_not_bridged():
    s = S.series(entries(_1={'included': False, 'reason': 'slip'}), {**HOLD, 'estimate_at_h': [6]})
    assert s['entries'][2]['x'] == 10 and s['intervals'][0]['spans_unused_entries'] == ['b']
    no(s['entries'][1]['retention'], 'slip')
    no(s['estimates'][0]['retention'], 'inside this interval')


def test_cycles_and_holds_are_not_mixed():
    with pytest.raises(LCEError, match='unknown setting cycle_number'):
        S.series(entries(_2={'cycle_number': 3}), HOLD)
    assert S.series(entries('cycle_number', (1, 2, 3)), {'axis': 'cycle_count', 'baseline': 'a'})['x_unit'] == 'cycle'
    assert any('cycling' in w for w in S.series(entries(_2={'cycles_before': 10}), HOLD)['warnings'])


@pytest.mark.parametrize('e,s', [(entries(values=(0, 0, 1)), HOLD), (entries(), {**HOLD, 'baseline': 'z'}), (entries(), {**HOLD, 'hold_unit': 'day'}),
                                 (entries(_0={'included': False, 'reason': 'x'}), HOLD), (entries(_1={'included': False}), HOLD)])
def test_bad_hold_series_refused(e, s):
    with pytest.raises(LCEError):
        S.series(e, s)


def prog(**kw):
    return S.programming({'specimen_id': 'a', 'material_id': 'm', 'treatment': 'RT', 'programming_temperature_c': 25, 'dwell_h': 1,
                          'initial_length_mm': 10, 'programmed_length_mm': 20, 'fixed_length_mm': 18, 'recovered_length_mm': 11, **kw})


def test_programming(ref):
    p = prog()
    assert [val(p['programmed_strain']), val(p['fixity']), val(p['recovery'])] == pytest.approx(list(ref['programming'].values()))
    no(prog(fixed_length_mm=None)['fixity'], 'not given')
    tol = dict(strain_tolerance_pct=1, temperature_tolerance_c=1, dwell_tolerance_h=.1)
    assert S.compare_programming(p, prog(specimen_id='b', programming_temperature_c=120), **tol)['changed'] == ['programming temperature (°C)']
    assert 'cannot be assigned' in S.compare_programming(p, prog(specimen_id='b', programming_temperature_c=120, dwell_h=5), **tol)['warnings'][0]
    with pytest.raises(LCEError, match='same material_id'):
        S.compare_programming(p, prog(specimen_id='b', material_id='other'), **tol)


# ------------------------------------------------------------------ blocking

GEO = {'width_mm': 5, 'thickness_mm': .4, 'configuration': 'programmed', 'u_width_mm': .05, 'u_thickness_mm': .01}
BLOCK = {'force_zero': {'mode': 'rows', 'first': 'r1', 'last': 'r2'}, 'preload': {'mode': 'declared', 'force_n': .05}, 'statistic': 'max',
         'time_window_s': [2, 5], 'temperature_window_c': [100, 130], 'length_tolerance_pct': .5, 'programmed_strain_pct': 50, 'gaps': GAPS}
BT = dict(time=range(7), temperature=[30, 30, 100, 120, 120, 120, 30], force=[.01, .01, .31, .51, .50, .49, .9])


def block(s=None, geometry=GEO, flags=(), kind='blocked', length=None, cols=BT):
    t = track(**cols, **({'length': length} if length else {}))
    return M.blocking(t, {**BLOCK, **(s or {})}, geometry=geometry, flags=flags, measurement_kind=kind,
                      length=gauge_length(t, {'source': 'length'})[0] if length else None)


def test_blocking(ref):
    r = ref['blocking']
    b = block({'u_force_n': .005}, length=[24] * 7)
    assert [val(b['force']), val(b['stress']), val(b['stress_increment'])] == pytest.approx([r['force'], r['stress'], r['increment']])
    assert b['stress']['standard_uncertainty'] == pytest.approx(r['u'])
    assert b['geometry_sensitivity']['width_mm']['stress_change_pct_for_plus_1_pct'] == pytest.approx(r['one_pct'])
    assert b['force']['at']['row'] == 'r4' and not b['warnings']          # 0.9 N outside the window is not used
    rows = block({'preload': {'mode': 'rows', 'first': 'r3', 'last': 'r3'}})
    assert val(rows['preload']) == pytest.approx(.30) and val(rows['force_increment']) == pytest.approx(.20)
    assert val(block({'statistic': 'mean'})['force']) == pytest.approx((.30 + .50 + .49 + .48) / 4)


def test_blocking_without_geometry_reports_force_only():
    b = block(geometry=None)
    assert val(b['force']) == pytest.approx(.5)
    no(b['stress'], 'No specimen geometry')


def test_blocking_refusals():
    no(block(length=[24, 24, 24, 23, 23, 23, 24])['stress'], 'Not blocked')
    for f in ('geometry_jamming', 'specimen_failed'):
        b = block(flags=[f])
        no(b['force'], f)
        no(b['stress'], f)
    no(block({'temperature_window_c': [200, 210]})['force'], 'No complete row')
    assert any('not checked' in w for w in block()['warnings'])
    for kw in (dict(kind='free_actuation'), dict(kind='constant_load'), dict(flags=['broken'])):
        with pytest.raises(LCEError):
            block(**kw)


# ------------------------------------------------------------------ work

COLD = {'width_mm': 5, 'thickness_mm': .4, 'configuration': 'cold'}
ZERO = {'mode': 'declared', 'force_n': 0}
WORK = {'path': 'force_length', 'force': {'mode': 'column', 'force_zero': ZERO}, 'reference_configuration': 'cold', 'reference_length_mm': 20,
        'loop_closure_mm': .001, 'gaps': GAPS}


def work(F, L, h, e, s=None, geometry=COLD, kind='constant_load', **kw):
    t = track(time=range(len(L)), temperature=[30] * len(L), length=L, **({'force': F} if F else {}))
    return M.work(t, check_selection(t, sel(cyc(1, 1, h, e))), {**WORK, **(s or {})}, length=gauge_length(t, {'source': 'length'})[0],
                  length_state='measured', geometry=geometry, measurement_kind=kind, **kw)


def test_constant_load(ref):
    r = ref['constant_load']
    w = work([.2] * 5, [20, 18.3, 15, 17, 20], 3, 5)
    c = w['cycles'][0]
    assert [val(c['start_to_turn']['output_work']), val(c['turn_to_end']['output_work'])] == pytest.approx([r['heating_mj'], r['cooling_mj']])
    assert val(c['start_to_turn']['output_density']) == pytest.approx(r['density']) and val(c['hysteresis']) == pytest.approx(0, abs=1e-12)
    d = work(None, [20, 18.3, 15, 17, 20], 3, 5, {'force': {'mode': 'declared_constant', 'force_n': .2, 'confirmed': True}})
    q = d['cycles'][0]['start_to_turn']['output_work']
    assert val(q) == pytest.approx(1) and q['state'] == 'declared'
    with pytest.raises(LCEError, match='confirm'):
        work(None, [20, 15, 20], 2, 3, {'force': {'mode': 'declared_constant', 'force_n': .2, 'confirmed': False}})


def test_force_offset_changes_work():
    c = work([.3] * 3, [20, 15, 20], 2, 3, {'force': {'mode': 'column', 'force_zero': {'mode': 'declared', 'force_n': .1}}})['cycles'][0]
    assert val(c['start_to_turn']['output_work']) == pytest.approx(1)


def test_ramp_load_loop(ref):
    r = ref['ramp_load']
    # Repeated length at the turn: the load rises at constant length, which does no work.
    c = work([.5, .3, .1, .5, .5], [20, 17.5, 15, 15, 20], 3, 5)['cycles'][0]
    assert val(c['start_to_turn']['output_work']) == pytest.approx(r['out_mj']) and val(c['turn_to_end']['output_work']) == pytest.approx(r['back_mj'])
    assert val(c['hysteresis']) == pytest.approx(r['loop_on_specimen_mj'])


def test_partial_loop_and_gap():
    c = work([.2] * 4, [20, 15, 17, 19], 2, 4)['cycles'][0]
    no(c['hysteresis'], 'Partial loop')
    assert val(c['loop']['output_work']) == pytest.approx(.2)
    c = work([.2, None, .2, .2], [20, 17, 15, 20], 3, 4)['cycles'][0]
    no(c['start_to_turn']['output_work'], 'missing or masked')
    no(c['loop']['output_density'], 'missing or masked')
    assert val(c['turn_to_end']['output_work']) == pytest.approx(-1)
    no(work([.2, .2], [20, 15], 2, None)['cycles'][0]['loop']['output_work'], 'Incomplete')


def test_density_needs_one_consistent_reference():
    for geo, s, text in ((None, {}, 'No specimen geometry'), ({**COLD, 'configuration': 'programmed'}, {}, 'reference configuration is cold'),
                         (COLD, {'reference_length_mm': None}, 'No reference length')):
        c = work([.2] * 3, [20, 15, 20], 2, 3, s, geo)['cycles'][0]
        assert val(c['start_to_turn']['output_work']) == pytest.approx(1)
        no(c['start_to_turn']['output_density'], text)


def test_work_refusals():
    for kind in ('blocked', 'free_actuation'):
        with pytest.raises(LCEError):
            work([.2] * 3, [20, 15, 20], 2, 3, kind=kind)
    no(work([.2] * 3, [20, 15, 20], 2, 3, flags=['specimen_failed'])['cycles'][0]['loop']['output_work'], 'specimen_failed')


def test_stress_strain_path(ref):
    r = ref['stress_strain']
    e = [i / 100 for i in range(11)]
    s = {'path': 'stress_strain', 'measure': 'engineering', 'same_reference_confirmed': True, 'strain_positive': 'elongation',
         'loop_closure_strain': 1e-9, 'gaps': {'max_gap_s': 10}}
    t = track(time=range(21), strain=e + e[-2::-1], stress=[2 * x for x in e] + [20 * x * x for x in e[-2::-1]])
    w = M.work(t, check_selection(t, sel(cyc(1, 1, 11, 21))), s, measurement_kind='load_displacement')
    c = w['cycles'][0]
    assert val(c['start_to_turn']['work_on_specimen']) == pytest.approx(r['load'])
    assert val(c['turn_to_end']['output_work']) == pytest.approx(r['unload_trapezoid'])
    assert val(c['hysteresis']) == pytest.approx(r['load'] - r['unload_trapezoid']) and w['volume_basis'] == 'reference volume'
    with pytest.raises(LCEError, match='same reference'):
        M.work(t, check_selection(t, sel(cyc(1, 1, 11, 21))), {**s, 'same_reference_confirmed': False}, measurement_kind='load_displacement')


def test_estimate_is_labelled(ref):
    from kpa_lce.quantities import result
    a = result(.25, 'MPa', 'x'), result(25, '%', 'x')
    s = {'form': 'linear_half', 'justification': 'same film, same load history', 'same_reference_confirmed': True, 'same_conditions_confirmed': True}
    h = M.blocked_free_estimate(*a, s)
    assert val(h) == pytest.approx(ref['estimate']['half']) and h['state'] == 'estimate' and h['not_measured_work'] is True
    assert val(M.blocked_free_estimate(*a, {**s, 'form': 'rectangle'})) == pytest.approx(ref['estimate']['rectangle'])
    no(M.blocked_free_estimate(*a, {**s, 'same_conditions_confirmed': False}), 'not confirmed')
    with pytest.raises(LCEError):
        M.blocked_free_estimate(*a, {**s, 'justification': ''})
