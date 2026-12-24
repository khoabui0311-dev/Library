import pytest

from kpa_lce import electro as E, mechanics as M
from kpa_lce.contract import gauge_length
from kpa_lce.cycles import check_selection
from kpa_lce.quantities import LCEError
from helpers import cyc, no, sel, track, val

G = {'max_gap_s': 1.5}


def energy(t, a, b, **kw):       # between two rows, as for a cycle
    return E.energy(t, t.data['time'][a], t.data['time'][b], rows=(a, b), **kw)


def test_ramp_energy_and_gap(ref):
    r, t = ref['power_ramp'], list(range(11))
    full = track(time=t, voltage=[2 * x for x in t], current=[x / 2 for x in t])
    e = energy(full, 0, 10, gaps=G, interpolation='linear')
    assert val(e) == pytest.approx(r['energy']) and e['complete'] and e['coverage_pct'] == 100
    for broken in (track(time=t, voltage=[None if x == 5 else 2 * x for x in t], current=[x / 2 for x in t]),
                   track(time=[x for x in t if x != 5], voltage=[2 * x for x in t if x != 5], current=[x / 2 for x in t if x != 5])):
        e = energy(broken, 0, len(broken) - 1, gaps=G, interpolation='linear')
        assert val(e) == pytest.approx(r['with_gap']) and not e['complete'] and e['coverage_pct'] == pytest.approx(r['coverage'])


def step(n=81):
    on = [10 <= k < 70 for k in range(n)]
    return dict(time=range(n), voltage=[2 if o else 0 for o in on], current=[.5 if o else 0 for o in on])


def test_step_energy(ref):
    t = track(**step())
    assert val(energy(t, 0, 80, gaps=G, interpolation='previous')) == ref['power_step']['energy']
    # Repeated time stamps at the switch make the linear rule exact too.
    t = track(time=[0, 10, 10, 70, 70, 80], voltage=[0, 0, 2, 2, 0, 0], current=[0, 0, .5, .5, 0, 0])
    assert val(energy(t, 0, 5, gaps={'max_gap_s': 100}, interpolation='linear')) == pytest.approx(60)


def test_energy_unavailable():
    no(energy(track(time=[0, 1], voltage=[1, 1], current=[None, None]), 0, 1, gaps=G, interpolation='linear'), 'Fewer than two')
    no(energy(track(time=[0, 2, 1, 3], voltage=[1] * 4, current=[1] * 4), 0, 3, gaps={'max_gap_s': 5}, interpolation='linear'), 'Time decreases')
    no(energy(track(time=[0, 9], voltage=[1] * 2, current=[1] * 2), 0, 1, gaps=G, interpolation='linear'), 'No observed interval')
    with pytest.raises(LCEError, match='not provided: current'):
        energy(track(time=[0, 1], voltage=[1, 1]), 0, 1, gaps=G, interpolation='linear')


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
    assert energy(t, 0, 30, gaps=G, interpolation='linear')['state'] == 'extrapolated'
    no(eff(t), 'extrapolated')


def test_alignment_is_explicit():
    base = track(time=[0, 1, 2, 3, 9], length=[20] * 5)
    other = track(time=[100, 101, 102, 103, 109], force=[0, 10, 20, 30, 90])
    a = E.align(base, other, offset_s=-100.5, max_gap_s=1, basis='trigger pulse')
    v = a.data['force'].tolist()
    assert v[:3] == pytest.approx([5, 15, 25]) and v[3] != v[3] and v[4] != v[4] and a.origin['force'] == 'interpolated'
    exact = E.align(base, other, offset_s=-100, max_gap_s=1, basis='trigger pulse')
    assert exact.data['force'].tolist() == [0, 10, 20, 30, 90] and exact.origin['force'] == 'derived'
    with pytest.raises(LCEError, match='basis'):
        E.align(base, other, offset_s=0, max_gap_s=1, basis='')
    with pytest.raises(LCEError, match='Both files'):
        E.align(base, track(time=[0, 1], length=[1, 1]), offset_s=0, max_gap_s=1, basis='x')
    fast = track(time=[k / 10 for k in range(31)], force=[.2] * 31)
    assert any('rows between two main rows are not used' in w for w in E.align(base, fast, offset_s=0, max_gap_s=1, basis='x').warnings)


# ------------------------------------------------------------------ voltage and current on their own clocks (review finding 1)

def two(vt, v, it, i, offset=0.0, gap=1.0):
    """Voltage in the main file, current in another file."""
    return E.align(track(time=vt, voltage=v), track(time=it, current=i), offset_s=offset, max_gap_s=gap, basis='trigger')


def test_two_clocks_integrate_on_merged_times(ref):
    vt, it = list(range(11)), [0, *(k + .5 for k in range(10)), 10]
    t = two(vt, [2 * x for x in vt], it, [x / 2 for x in it])
    e = E.energy(t, 0, 10, gaps={'max_gap_s': 1}, interpolation='linear')
    assert val(e) == pytest.approx(ref['two_clocks']['energy']) and e['complete'] and e['state'] == 'interpolated' and e['clocks'] == 'two files'
    late = two(vt, [2 * x for x in vt], it, [x / 2 for x in it], offset=1.0)
    e = E.energy(late, 0, 10, gaps={'max_gap_s': 1}, interpolation='linear')
    assert val(e) == pytest.approx(ref['two_clocks']['shifted']) and e['coverage_pct'] == pytest.approx(90)


def test_slow_signal_is_not_assumed_to_be_smooth():
    """V every 1 s is always 0, but I every 0.01 s shows pulses: V during the pulses was not recorded."""
    it = [k / 100 for k in range(1001)]
    t = two(range(11), [0] * 11, it, [2.5 if 30 <= k % 100 < 70 else 0 for k in range(1001)])
    e = E.energy(t, 0, 10, gaps={'max_gap_s': 1}, interpolation='linear')
    no(e, 'voltage recorded too slowly for the current signal')
    # Declared as held (for example a supply that logs every change): calculated, but marked as declared and refused for efficiency.
    t = two(range(11), [10] * 11, it, [2.5 if 30 <= k % 100 < 70 else 0 for k in range(1001)])
    e = E.energy(t, 0, 10, gaps={'max_gap_s': 1}, interpolation='previous')
    assert val(e) == pytest.approx(100) and e['state'] == 'declared' and e['held_by_declaration_s'] == pytest.approx(10)
    # The same with one rule per channel; I as straight lines adds the edge difference only.
    e = E.energy(t, 0, 10, gaps={'max_gap_s': 1}, interpolation={'voltage': 'previous', 'current': 'linear'})
    assert val(e) == pytest.approx(100) and e['state'] == 'declared'       # one rising and one falling edge: same area
    with pytest.raises(LCEError, match='missing current'):
        E.energy(t, 0, 10, gaps={'max_gap_s': 1}, interpolation={'voltage': 'previous'})


def test_gap_in_one_file_is_not_filled_by_the_other():
    it = [k / 2 for k in range(21) if not 4 < k / 2 < 7]
    t = two(range(11), [1] * 11, it, [1] * len(it))
    e = E.energy(t, 0, 10, gaps={'max_gap_s': 1}, interpolation='linear')
    assert val(e) == pytest.approx(7) and not e['complete'] and e['coverage_pct'] == pytest.approx(70)
    assert e['gap_examples'] == ['4–7 s: current: empty cell or step above 1 s'] and e['gaps'] == 1


def test_window_edges_and_negative_power():
    t = track(time=range(11), voltage=[2 * x for x in range(11)], current=[x / 2 for x in range(11)])
    e = E.energy(t, 2.25, 7.5, gaps=G, interpolation='linear')
    exact = sum(((b ** 3 - a ** 3) / 3) for a, b in [(2.25, 7.5)])
    assert val(e) == pytest.approx(exact) and e['complete']
    r = analyze(joule(voltage=[-2] * 31, current=[.5] * 31))
    assert val(r['energy']) == pytest.approx(-30) and any('negative' in w for w in r['warnings'])
