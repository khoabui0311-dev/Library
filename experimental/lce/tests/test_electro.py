import pytest

from kpa_lce import electro as E, mechanics as M
from kpa_lce.contract import gauge_length
from kpa_lce.cycles import check_selection
from kpa_lce.quantities import LCEError
from helpers import cyc, no, sel, track, val

G = {'max_gap_s': 1.5}


def test_ramp_energy_and_gap(ref):
    r, t = ref['power_ramp'], list(range(11))
    full = track(time=t, voltage=[2 * x for x in t], current=[x / 2 for x in t])
    e = E.energy(full, 0, 10, gaps=G, interpolation='linear')
    assert val(e) == pytest.approx(r['energy']) and e['complete'] and e['coverage_pct'] == 100
    for broken in (track(time=t, voltage=[None if x == 5 else 2 * x for x in t], current=[x / 2 for x in t]),
                   track(time=[x for x in t if x != 5], voltage=[2 * x for x in t if x != 5], current=[x / 2 for x in t if x != 5])):
        e = E.energy(broken, 0, len(broken) - 1, gaps=G, interpolation='linear')
        assert val(e) == pytest.approx(r['with_gap']) and not e['complete'] and e['coverage_pct'] == pytest.approx(r['coverage'])


def step(n=81):
    on = [10 <= k < 70 for k in range(n)]
    return dict(time=range(n), voltage=[2 if o else 0 for o in on], current=[.5 if o else 0 for o in on])


def test_step_energy(ref):
    t = track(**step())
    assert val(E.energy(t, 0, 80, gaps=G, interpolation='previous')) == ref['power_step']['energy']
    # Repeated time stamps at the switch make the linear rule exact too.
    t = track(time=[0, 10, 10, 70, 70, 80], voltage=[0, 0, 2, 2, 0, 0], current=[0, 0, .5, .5, 0, 0])
    assert val(E.energy(t, 0, 5, gaps={'max_gap_s': 100}, interpolation='linear')) == pytest.approx(60)


def test_energy_unavailable():
    no(E.energy(track(time=[0, 1], voltage=[1, 1], current=[None, None]), 0, 1, gaps=G, interpolation='linear'), 'Fewer than two')
    no(E.energy(track(time=[0, 2, 1], voltage=[1] * 3, current=[1] * 3), 0, 2, gaps={'max_gap_s': 5}, interpolation='linear'), 'Time decreases')
    no(E.energy(track(time=[0, 9], voltage=[1] * 2, current=[1] * 2), 0, 1, gaps=G, interpolation='linear'), 'No observed interval')
    with pytest.raises(LCEError, match='not provided: current'):
        E.energy(track(time=[0, 1], voltage=[1, 1]), 0, 1, gaps=G, interpolation='linear')


BASE = {'signal_type': 'dc_instantaneous', 'interpolation': 'previous', 'window_s': [0, 30], 'gaps': G}


def joule(**kw):
    n = range(31)
    L = [20 if k <= 10 else 20 - .5 * (k - 10) if k <= 20 else 15 for k in n]
    on = [10 <= k < 20 for k in n]
    cols = dict(time=n, temperature=[25 + k for k in n], length=L, force=[.2] * 31, voltage=[2 if o else 0 for o in on], current=[.5 if o else 0 for o in on])
    cols.update(kw)
    return track(**cols)


def analyze(t, **kw):
    return E.analyze(t, {**BASE, **kw}, length=gauge_length(t, {'source': 'length'})[0], length_state='measured')


RESP = {'signal': 'length', 'switch_on_s': 10, 'baseline_window_s': [0, 9], 'plateau_window_s': [21, 30], 'fractions': [.9]}


def test_response_retention(ref):
    r = analyze(joule(), response=RESP, retention={'signal': 'length', 'baseline_window_s': [0, 9], 'early_window_s': [15, 16], 'late_window_s': [21, 30]})
    assert val(r['response']['times'][0]['time']) == pytest.approx(ref['joule']['t90'])
    assert val(r['retention']) == pytest.approx(100 * 5 / 2.75) and val(r['peak_power']) == 1 and val(r['energy']) == 10
    lost = joule(length=[None if 17 <= k <= 20 else 20 if k <= 10 else 20 - .5 * (k - 10) if k <= 20 else 15 for k in range(31)])
    no(analyze(lost, response=RESP)['response']['times'][0]['time'], 'inside a gap')


def test_ac_rms_refused():
    with pytest.raises(LCEError, match='RMS'):
        analyze(joule(), signal_type='ac_rms')


def eff(t, force=None, elec=None, flags=()):
    cy = check_selection(t, sel(cyc(1, 11, 21, 31)))
    ws = {'path': 'force_length', 'force': force or {'mode': 'column', 'force_zero': {'mode': 'declared', 'force_n': 0}},
          'reference_configuration': 'cold', 'reference_length_mm': None, 'loop_closure_mm': .1, 'gaps': G}
    w = M.work(t, cy, ws, length=gauge_length(t, {'source': 'length'})[0], length_state='measured', measurement_kind='electrothermal', flags=flags)
    return E.efficiency(t, cy[0], w['cycles'][0], w['path'], {'leg': 'start_to_turn'}, {**BASE, **(elec or {})})


def test_efficiency_needs_matching_measured_work_and_energy(ref):
    assert val(eff(joule())) == pytest.approx(ref['joule']['efficiency_pct'])
    no(eff(joule(), force={'mode': 'declared_constant', 'force_n': .2, 'confirmed': True}), 'declared')
    no(eff(joule(voltage=[None if k == 15 else 2 for k in range(31)])), 'gaps')
    no(eff(joule(voltage=[None] * 31)), 'not available')
    no(eff(joule(voltage=[0] * 31)), 'positive')
    no(eff(joule(), flags=['slip']), 'slip')
    no(eff(joule(force=[-.2] * 31)), 'positive')


def test_extrapolated_input_stays_extrapolated():
    n = range(31)
    t = track(origin={'voltage': 'extrapolated'}, time=n, length=[20 - .1 * k for k in n], force=[.2] * 31, voltage=[2] * 31, current=[1] * 31)
    assert E.energy(t, 0, 30, gaps=G, interpolation='linear')['state'] == 'extrapolated'
    no(eff(t), 'extrapolated')


def test_alignment_is_explicit():
    base = track(time=[0, 1, 2, 3, 9], voltage=[1] * 5)
    other = track(time=[100, 101, 102, 103, 109], current=[0, 10, 20, 30, 90])
    a = E.align(base, other, offset_s=-100.5, max_gap_s=1, basis='trigger pulse')
    v = a.data['current'].tolist()
    assert v[:3] == pytest.approx([5, 15, 25]) and v[3] != v[3] and v[4] != v[4] and a.origin['current'] == 'derived'
    exact = E.align(base, other, offset_s=-100, max_gap_s=1, basis='trigger pulse').data['current'].tolist()
    assert exact == [0, 10, 20, 30, 90]
    with pytest.raises(LCEError, match='basis'):
        E.align(base, other, offset_s=0, max_gap_s=1, basis='')
    with pytest.raises(LCEError, match='Both files'):
        E.align(base, track(time=[0, 1], voltage=[1, 1]), offset_s=0, max_gap_s=1, basis='x')
