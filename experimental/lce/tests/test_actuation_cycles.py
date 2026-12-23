import math

import pytest

from kpa_lce import actuation, cycles as C
from kpa_lce.contract import gauge_length
from kpa_lce.quantities import LCEError
from helpers import cyc, no, sel, settings, track, triangle, val


def run(t, s, selection):
    L, st, _ = gauge_length(t, {'source': 'length'})
    return actuation.analyze(t, L, st, C.check_selection(t, selection), s)


def one(T, L, h, e, s=None, **kw):
    t = track(time=range(len(T)), temperature=T, length=L, **kw)
    return run(t, s or settings(), sel(cyc(1, 1, h, e)))[0][0]


@pytest.mark.parametrize('heat,cool', [((30, 41, 55, 70, 83, 104, 130), (121, 110, 96, 70, 44, 30)),
                                       (tuple(range(30, 131)), tuple(range(129, 29, -1))),
                                       ((30, 80, 130), (110, 100, 100, 99.5, 65, 31, 30))])
def test_triangle_against_reference(ref, heat, cool):
    r = ref['triangle']
    T, L, h, e = triangle(heat, cool)
    c = one(T, L, h, e, settings(transition_fractions=[.1, .5], compare_at_temperatures_c=[70], loop_closure_c=0))
    assert val(c['amplitude']) == pytest.approx(r['cold_pct']) and c['amplitude']['reference'] == 'cold'
    assert val(c['contraction']['hot']) == pytest.approx(r['hot_pct'])
    t10, t50 = c['transition']
    assert [val(t50['heating']), val(t50['cooling']), val(t50['hysteresis'])] == pytest.approx([r['t50_heating'], r['t50_cooling'], 10])
    assert [val(t10['heating']), val(t10['cooling'])] == pytest.approx([r['t10_heating'], r['t10_cooling']])
    s = c['at_temperature'][0]
    assert [val(s['heating']), val(s['cooling'])] == pytest.approx([r['strain70_heating'], r['strain70_cooling']])
    assert val(c['hysteresis_area']) == pytest.approx(r['area'])
    assert val(c['recovery']) == pytest.approx(100) and c['direction'] == 'contracts on heating' and not c['warnings']


def test_references_and_signs(ref):
    T, L, h, e = triangle()
    r = ref['triangle']
    for kind, want in (('cold', r['cold_pct']), ('hot', r['hot_pct']), ('fixed', r['fixed16_pct'])):
        d = {'kind': kind, **({'length_mm': 16, 'description': 'as programmed'} if kind == 'fixed' else {})}
        assert val(one(T, L, h, e, settings(reference=d))['amplitude']) == pytest.approx(want)
        assert val(one(T, L, h, e, settings(reference=d, positive='extension'))['amplitude']) == pytest.approx(-want)
    up = one([30, 80, 130], [20, 21, 22], 3, None)
    assert val(up['amplitude']) == pytest.approx(-10) and up['direction'] == 'extends on heating'     # never clamped


def test_drift(ref):
    T, L, h, e = triangle(end=20.4)
    c = one(T, L, h, e)
    assert val(c['recovery']) == pytest.approx(ref['drift']['recovery']) and val(c['cold_end_drift']) == pytest.approx(ref['drift']['drift'])


def test_incomplete_cycle_keeps_heating_only():
    T, L, h, _ = triangle()
    c = one(T[:h], L[:h], h, None, settings(transition_fractions=[.5], loop_closure_c=1))
    assert val(c['amplitude']) == pytest.approx(25) and not c['complete']
    for q in (c['recovery'], c['cold_end_drift'], c['transition'][0]['cooling'], c['transition'][0]['hysteresis']):
        no(q, 'ncomplete' if q is not c['transition'][0]['hysteresis'] else 'both legs')
    no(c['hysteresis_area'], 'Partial loop')


def test_partial_loop_has_no_area():
    T, L, h, e = triangle()
    no(one(T[:-1], L[:-1], h, e - 1, settings(loop_closure_c=5))['hysteresis_area'], 'Partial loop')


def test_gap_is_never_bridged():
    # Rows at 70 and 83 °C are lost, so L = 17.5 mm (80 °C) falls inside the gap.
    T, L, h, e = triangle()
    s = settings(transition_fractions=[.5], loop_closure_c=0)
    lost = [None if i in (3, 4) else v for i, v in enumerate(L)]
    c = one(T, lost, h, e, s)
    no(c['transition'][0]['heating'], 'inside a gap')
    no(c['hysteresis_area'], 'gaps')
    assert val(c['transition'][0]['cooling']) == pytest.approx(70) and val(c['amplitude']) == pytest.approx(25)
    # The same rows masked by the owner, and the same hole as a large time step, give the same refusal.
    t = track({'r4': 'spike', 'r5': 'spike'}, time=range(len(T)), temperature=T, length=L)
    no(run(t, s, sel(cyc(1, 1, h, e)))[0][0]['transition'][0]['heating'], 'inside a gap')
    keep = [i for i in range(len(T)) if i not in (3, 4)]
    t = track(time=[i * 5 if i < 3 else i * 5 + 40 for i in keep], temperature=[T[i] for i in keep], length=[L[i] for i in keep])
    no(run(t, s, sel(cyc(1, 1, h - 2, e - 2)))[0][0]['transition'][0]['heating'], 'time gap')


def test_empty_endpoint_is_not_replaced_by_a_neighbour():
    T, L, h, e = triangle()
    L[0] = None
    no(one(T, L, h, e)['amplitude'], 'empty or masked')


def test_reversal_and_ambiguous_crossing():
    T = [30, 60, 90, 75, 100, 130]
    L = [20 - 5 * (t - 30) / 100 for t in T]
    s = settings(transition_fractions=[.5], reversal_tolerance_c=5)
    c = one(T, L, 6, None, s)
    assert any('reverses by up to 15' in w for w in c['warnings'])
    no(c['transition'][0]['heating'], 'ambiguous')
    first = one(T, L, 6, None, {**s, 'crossing_rule': 'first'})['transition'][0]['heating']
    assert val(first) == pytest.approx(80) and first['n_crossings'] == 3


def test_repeated_temperatures_kept():
    c = one([30, 30, 80, 80, 130], [20, 20, 17.5, 17.5, 15], 5, None, settings(transition_fractions=[.5]))
    assert val(c['transition'][0]['heating']) == 80      # one plateau at the level is one crossing
    no(one([30, 80, 80, 130], [20, 18, 17, 15], 4, None, settings(compare_at_temperatures_c=[80]))['at_temperature'][0]['cooling'], 'Incomplete')


def test_window_mean_with_noise():
    T = [30, 31, 32, 80, 128, 129, 130]
    L = [20.03, 19.97, 20.00, 17.5, 15.02, 14.98, 15.00]
    c = one(T, L, 7, None, settings(state_rule={'kind': 'window_mean', 'cold_c': [29, 33], 'hot_c': [127, 131]}))
    assert val(c['amplitude']) == pytest.approx(25) and c['cold_length']['n_rows'] == 3
    assert c['cold_length']['row_scatter_sd'] == pytest.approx(.03)
    no(one(T, L, 7, None, settings(state_rule={'kind': 'window_mean', 'cold_c': [10, 20], 'hot_c': [127, 131]}))['amplitude'], 'No complete row')


def test_hot_colder_than_cold_refused():
    with pytest.raises(LCEError, match='not warmer'):
        one([30, 20, 10], [20, 18, 15], 3, None)


def test_typing_errors_in_settings_refused():
    T, L, h, e = triangle()
    for bad in (settings(transition_fraction=[.5]), settings(reference={'kind': 'cold', 'length_mm': 3}), settings(gaps={}),
                settings(positive='shrink'), settings(transition_fractions=[50]), {k: v for k, v in settings().items() if k != 'reference'}):
        with pytest.raises(LCEError):
            one(T, L, h, e, bad)


# ------------------------------------------------------------------ cycle proposals

def ramp(n):
    T = [30.0]
    for _ in range(n):
        T += [60, 90, 120, 90, 60, 30]
    return T


def test_proposal_hot_row_rules():
    t = track(time=range(13), temperature=ramp(2))
    kw = dict(cold_at_or_below_c=31, hot_at_or_above_c=85)
    p = C.propose_from_temperature(t, hot_row='last_at_maximum', cold_end_row='first_return', **kw)
    assert [(c['number'], c['start'], c['hot'], c['end']) for c in p['items']] == [(1, 'r1', 'r4', 'r7'), (2, 'r7', 'r10', 'r13')]
    assert C.propose_from_temperature(t, hot_row='last_in_range', cold_end_row='first_return', **kw)['items'][0]['hot'] == 'r5'     # below the peak on a ramp
    with pytest.raises(LCEError, match='proposal'):
        C.check_selection(t, p)


def test_proposal_flags_ambiguous_and_unfinished():
    t = track(time=range(9), temperature=[30, 120, 60, 119, 30, 60, 120, None, 90])
    p = C.propose_from_temperature(t, cold_at_or_below_c=31, hot_at_or_above_c=100, hot_row='last_at_maximum', cold_end_row='first_return')
    first, second = p['items']
    assert 're-entered 1 time' in first['notes'][0] and first['included']
    assert second['end'] is None and second['included'] is False and 'no return' in second['reason'] and '1 row(s) without' in second['notes'][0]
    far = C.propose_from_temperature(t, cold_at_or_below_c=31, hot_at_or_above_c=200, hot_row='last_at_maximum', cold_end_row='first_return')
    assert [c['included'] for c in far['items']] == [False, False] and 'not reached: peak 120' in far['items'][0]['reason']


def test_marker_proposal():
    t = track(temperature=[30, 120, 30, 25, 30, 120, 30], cycle_marker=[4, 4, 4, 0, 7, 7, 7])
    assert [(c['number'], c['hot']) for c in C.propose_from_marker(t, hot_row='last_at_maximum')['items']] == [(4, 'r2'), (7, 'r6')]
    for m in ([1, 1, 1, 2, 1, 1, 1], [2, 2, 2, 0, 1, 1, 1], [1, 1.5, 1, 1, 1, 1, 1]):
        with pytest.raises(LCEError):
            C.propose_from_marker(track(temperature=[30, 120, 30, 25, 30, 120, 30], cycle_marker=m), hot_row='last_at_maximum')


@pytest.mark.parametrize('items', [[cyc(1, 1, 4, 7), cyc(1, 7, 10, 13)], [cyc(1, 1, 4, 8), cyc(2, 7, 10, 13)], [cyc(1, 4, 1, 7)],
                                   [cyc(1, 1, 4, 99)], [cyc(1, 1, 4, 7, False, '')], [cyc(1, 1, 4, 7, False, 'x')], []])
def test_bad_selections_refused(items):
    with pytest.raises(LCEError):
        C.check_selection(track(time=range(13), temperature=ramp(2)), sel(*items))


def twenty():
    T = ramp(20)
    amp = [.36] + [.30 - .001 * k for k in range(1, 20)]
    amp[10] = .10
    L = [20.0]
    for a in amp:
        L += [20 * (1 - a * f) for f in (1 / 3, 2 / 3, 1, 2 / 3, 1 / 3, 0)]
    return track(time=range(len(T)), temperature=T, length=L), amp


REP = {'baseline_cycle': 2, 'cold_tolerance_c': 1, 'hot_tolerance_c': 1}


def test_twenty_cycles_excluding_1_and_11():
    t, amp = twenty()
    p = C.propose_from_temperature(t, cold_at_or_below_c=31, hot_at_or_above_c=100, hot_row='last_at_maximum', cold_end_row='first_return')
    s = C.confirm(p, confirmed_by='owner', exclude=[{'number': 1, 'reason': 'conditioning'}, {'number': 11, 'reason': 'slip'}])
    assert p['confirmed'] is False and p['items'][0]['included']                 # the proposal itself is untouched
    rows, curves = run(t, settings(), s)
    r = C.repeatability(rows, REP)
    assert [c['number'] for c in r['cycles']] == list(range(1, 21)) and r['n_recorded'] == 20 and r['n_included'] == 18
    assert r['excluded'] == [{'number': 1, 'reason': 'conditioning'}, {'number': 11, 'reason': 'slip'}]
    assert r['matched_cycles'] == [n for n in range(1, 21) if n not in (1, 11)]
    used = [100 * a for i, a in enumerate(amp) if i not in (0, 10)]
    m = sum(used) / 18
    sd = math.sqrt(sum((x - m) ** 2 for x in used) / 17)
    assert r['amplitude']['n'] == 18 and val(r['amplitude']['mean']) == pytest.approx(m) and val(r['amplitude']['sd']) == pytest.approx(sd)
    assert val(r['trend']) == pytest.approx(-.1)       # % per original cycle number; renumbering would change it
    assert val(r['cycles'][19]['retention']) == pytest.approx(100 * amp[19] / amp[1])
    assert rows[0]['amplitude']['value'] == pytest.approx(36)                    # excluded cycles are still shown
    assert 'not independent specimens' in r['amplitude']['basis']


def test_unmatched_cycle_left_out_with_reason():
    t = track(time=range(7), temperature=[30, 120, 30, 110, 30, 120, 30], length=[20, 15, 20, 17, 20, 15.2, 20])
    rows, _ = run(t, settings(gaps={'max_gap_s': 5}), sel(cyc(1, 1, 2, 3), cyc(2, 3, 4, 5), cyc(3, 5, 6, 7)))
    r = C.repeatability(rows, {**REP, 'baseline_cycle': 1})
    assert r['matched_cycles'] == [1, 3] and '-10 °C' in r['unmatched'][0]['reason']
    no(r['trend'], 'three')


def test_baseline_must_be_included():
    t, _ = twenty()
    rows, _ = run(t, settings(), sel(cyc(1, 1, 4, 7, False, 'x'), cyc(2, 7, 10, 13)))
    with pytest.raises(LCEError):
        C.repeatability(rows, {**REP, 'baseline_cycle': 1})


def test_specimen_statistics(ref):
    values = [2, 4, 4, 4, 5, 5, 7, 9]
    r = C.between_specimens([{'specimen_id': str(i), 'values': [v - 1, v + 1]} for i, v in enumerate(values)])
    assert r['n'] == 8 and val(r['mean']) == ref['sd']['mean'] and val(r['sd']) == pytest.approx(ref['sd']['sd'])
    no(C.between_specimens([{'specimen_id': 'a', 'values': values}])['sd'], 'n = 1')          # eight cycles are one specimen
    with pytest.raises(LCEError, match='twice'):
        C.between_specimens([{'specimen_id': 'a', 'values': [1]}, {'specimen_id': 'a', 'values': [2]}])
