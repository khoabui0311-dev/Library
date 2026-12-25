"""MECH-TENSILE-01: closed-form checks on synthetic curves (no measured data)."""
import math

import numpy as np
import pytest

from tensile_mech import (MechError, analyze_cycles, compare_cycles, correct_compliance, correct_toe, correct_zero,
                          level_crossings, observed_yield, offset_yield, propose_reversals, secant_modulus,
                          signed_work, tangent_modulus, value_at, window_work)


def tri_cycle(e_peak, e1, e2, n=11):
    """Load σ = E1 ε to e_peak, unload σ = E2 (ε − ε_r) to σ = 0 at ε_r = e_peak (1 − E1/E2)."""
    er = e_peak * (1 - e1 / e2)
    up = np.linspace(0, e_peak, n)
    down = np.linspace(e_peak, er, n)[1:]
    eps = np.r_[up, down]
    sig = np.r_[e1 * up, e2 * (down - er)]
    return eps, sig, er


def test_signed_work_follows_record_order():
    assert signed_work([0, 1, 2], [0, 1, 2]) == 2.0
    assert signed_work([2, 1, 0], [2, 1, 0]) == -2.0
    assert signed_work([0, 1], [0, 2], 1, 1) == 0.0
    with pytest.raises(MechError):
        signed_work([0, 1], [0, True])
    with pytest.raises(MechError):
        signed_work([0, float('nan')], [0, 1])


def test_elastic_cycle_has_zero_loss():
    up = np.linspace(0, 0.05, 21)
    eps = np.r_[up, up[::-1][1:]]
    sig = 2e6 * eps
    r = analyze_cycles(eps, sig, [{'start': 0, 'peak': 20, 'end': 40}], reference_stress=0.0)
    c = r['cycles'][0]
    assert c['status'] == 'closed' and c['closure']['net_work_is_enclosed_area']
    assert c['loading_work'] == pytest.approx(0.5 * 2e6 * 0.05 ** 2, rel=1e-12)
    assert abs(c['net_work']) < 1e-9 and c['loss_ratio'] == pytest.approx(0, abs=1e-12)
    assert c['residual_strain']['value'] == 0 and c['residual_strain']['recoverable_fraction'] == 1.0


def test_triangular_open_loop_analytic():
    E1, E2, ep = 1e6, 4e6, 0.2
    eps, sig, er = tri_cycle(ep, E1, E2)
    r = analyze_cycles(eps, sig, [{'start': 0, 'peak': 10, 'end': len(eps) - 1}], reference_stress=0.0)
    c = r['cycles'][0]
    sp = E1 * ep
    assert c['loading_work'] == pytest.approx(0.5 * sp * ep, rel=1e-12)
    assert c['recovered_energy'] == pytest.approx(0.5 * sp * (ep - er), rel=1e-12)
    assert c['net_work'] == pytest.approx(0.5 * sp * er, rel=1e-12)  # enclosed area: chord at σ = 0 does no work
    assert c['status'] == 'open' and c['closure']['net_work_is_enclosed_area']
    assert c['residual_strain']['value'] == pytest.approx(er, rel=1e-12)
    assert c['residual_strain']['recoverable_fraction'] == pytest.approx((ep - er) / ep)
    assert any('Open loop' in w for w in c['warnings'])
    # declared tolerance closes it, nothing else changes
    r2 = analyze_cycles(eps, sig, [{'start': 0, 'peak': 10, 'end': len(eps) - 1}], closure_strain_tolerance=0.2)
    assert r2['cycles'][0]['status'] == 'closed' and r2['cycles'][0]['net_work'] == c['net_work']


def test_kelvin_voigt_loop_matches_pi_eta_omega_a2_on_nonuniform_time():
    E, eta, A, w = 1e6, 2e4, 0.01, 2 * math.pi
    u = np.linspace(0, 1, 4001)
    t = (u + 0.15 * np.sin(2 * math.pi * u) / (2 * math.pi)) * (2 * math.pi / w)  # nonuniform, increasing
    eps = A * (1 - np.cos(w * t))
    sig = E * eps + eta * A * w * np.sin(w * t)
    peak = int(np.argmax(eps))
    r = analyze_cycles(eps, sig, [{'start': 0, 'peak': peak, 'end': len(t) - 1}], time_s=t)
    c = r['cycles'][0]
    assert c['net_work'] == pytest.approx(math.pi * eta * w * A ** 2, rel=2e-4)
    assert c['duration_s'] == pytest.approx(1.0) and r['warnings'] == []


def test_offset_cycle_and_unequal_ranges():
    E1, E2 = 1e6, 3e6
    a, sa, _ = tri_cycle(0.1, E1, E2)
    b, sb, _ = tri_cycle(0.2, E1, E2)
    off = 0.01
    eps = np.r_[a, b[1:] + a[-1]] + off
    sig = np.r_[sa, sb[1:]]
    na = len(a)
    cyc = [{'start': 0, 'peak': 10, 'end': na - 1}, {'start': na - 1, 'peak': na - 1 + 10, 'end': len(eps) - 1}]
    r = analyze_cycles(eps, sig, cyc, reference_stress=0.0)
    c1, c2 = r['cycles']
    assert c1['net_work'] == pytest.approx(0.5 * E1 * 0.1 * 0.1 * (1 - E1 / E2), rel=1e-9)
    assert c2['net_work'] == pytest.approx(0.5 * E1 * 0.2 * 0.2 * (1 - E1 / E2), rel=1e-9)
    assert c1['residual_strain']['value'] == pytest.approx(off + 0.1 * (1 - E1 / E2))
    assert r['drift'][1]['start_strain_change'] == pytest.approx(0.1 * (1 - E1 / E2))
    s = compare_cycles(eps, sig, r, matched_strain=off + 0.05 + 0.1 * (1 - E1 / E2))
    assert s['unequal_strain_ranges'] and s['warnings']
    # cycle 1 never reaches that strain on its loading branch from its own start: refused, not extrapolated
    s2 = compare_cycles(eps, sig, r, matched_strain=off + 0.15)
    assert s2['cycles'][0]['matched_stress'] is None and 'not reached' in s2['cycles'][0]['matched_reason']
    assert s2['cycles'][1]['matched_stress'] is not None
    assert s2['cycles'][1]['peak_stress_retention'] == pytest.approx(2.0)


def test_softening_at_matched_strain():
    e = np.linspace(0, 0.1, 11)
    eps = np.r_[e, e[::-1][1:], e[1:], e[::-1][1:]]
    sig = np.r_[2e6 * e, 2e6 * e[::-1][1:], 1.5e6 * e[1:], 1.5e6 * e[::-1][1:]]
    r = analyze_cycles(eps, sig, [{'start': 0, 'peak': 10, 'end': 20}, {'start': 20, 'peak': 30, 'end': 40}])
    s = compare_cycles(eps, sig, r, matched_strain=0.05)
    assert s['cycles'][1]['matched_softening'] == pytest.approx(0.25)
    assert s['cycles'][1]['softening'] == pytest.approx(0.25)
    assert not s['unequal_strain_ranges']


def test_incomplete_cycle_and_reference_not_reached():
    e = np.linspace(0, 0.1, 11)
    eps = np.r_[e, [0.09, 0.08]]
    sig = np.r_[1e6 * e, [0.08e6, 0.07e6]]
    r = analyze_cycles(eps, sig, [{'start': 0, 'peak': 10, 'end': 12}], reference_stress=0.0)
    rs = r['cycles'][0]['residual_strain']
    assert not rs['available'] and 'no extrapolation' in rs['reason']
    r2 = analyze_cycles(eps[:11], sig[:11], [{'start': 0, 'peak': 10, 'end': None}])
    c = r2['cycles'][0]
    assert c['status'] == 'incomplete' and c['net_work'] is None and c['loading_work'] > 0
    with pytest.raises(MechError):
        analyze_cycles(eps, sig, [{'start': 0, 'peak': 10, 'end': None}, {'start': 11, 'peak': 12, 'end': None}])
    with pytest.raises(MechError):
        analyze_cycles(eps, sig, [{'start': 5, 'peak': 3, 'end': 12}])
    with pytest.raises(MechError):
        analyze_cycles(eps, sig, [{'start': 0, 'peak': 10, 'end': 12, 'smooth': True}])


def test_rest_period_and_time_order():
    eps = [0, .05, .1, .05, 0, 0, 0, .05, .1, .05, 0]
    sig = [0, 1, 2, 1, 0, 0, 0, 1, 2, 1, 0]
    t = [0, 1, 2, 3, 4, 10, 20, 21, 22, 22, 24]
    r = analyze_cycles(eps, sig, [{'start': 0, 'peak': 2, 'end': 4}, {'start': 6, 'peak': 8, 'end': 10}], time_s=t)
    assert r['rests'] == [{'after_cycle': 1, 'first_row': 4, 'last_row': 6, 'strain_change': 0.0,
                           'stress_change': 0.0, 'duration_s': 16.0}]
    assert r['warnings'] and 'ambiguous' in r['warnings'][0]


def test_propose_reversals_is_a_proposal():
    eps = [0, .05, .1, .1, .05, 0, .05, .1, .12, .06]
    p = propose_reversals(eps)
    assert [(x['row'], x['kind']) for x in p['reversals']] == [(2, 'max'), (5, 'min'), (8, 'max')]
    assert p['reversals'][0]['flat'] and p['holds'] == [{'first_row': 2, 'last_row': 3}]
    assert p['cycles'] == [{'start': 0, 'peak': 2, 'end': 5}, {'start': 5, 'peak': 8, 'end': 9, 'end_is_last_row': True}]
    assert p['proposal_only']
    noisy = [0, .05, .049, .1, .05, 0]
    assert [x['row'] for x in propose_reversals(noisy)['reversals']] == [1, 2, 3]
    assert [x['row'] for x in propose_reversals(noisy, min_amplitude=0.005)['reversals']] == [3]
    # proposal is accepted as user confirmation
    analyze_cycles(eps, [1e6 * x for x in eps], p['cycles'])


def test_level_crossings_and_value_at():
    assert level_crossings([0, 1, 2], 1.0) == [{'row_before': 1, 'row_after': 1, 'fraction': 0.0}]
    assert value_at([0, 2], [0, 4], 1.0)['value'] == 2.0
    amb = value_at([0, 2, 0, 2], [0, 1, 2, 3], 1.0)
    assert not amb['available'] and len(amb['crossings']) == 3
    assert not value_at([0, 1], [0, 1], 5.0)['available']


def piecewise(E=1e9, ey=0.01, slope2=0.0, e_end=0.05, n=101, drop=None):
    eps = np.linspace(0, e_end, n)
    sig = np.where(eps <= ey, E * eps, E * ey + slope2 * (eps - ey))
    if drop is not None:
        sig = np.where(eps > drop[0], sig - drop[1], sig)
    return eps, sig


def test_secant_and_tangent_on_piecewise_linear():
    eps, sig = piecewise(E=2e9, ey=0.01, slope2=1e8)
    r = secant_modulus(eps, sig, strain_a=0, strain_b=0.02, reference='origin')
    assert r['value'] == pytest.approx((2e9 * 0.01 + 1e8 * 0.01) / 0.02)
    r2 = secant_modulus(eps, sig, strain_a=0.002, strain_b=0.008)
    assert r2['value'] == pytest.approx(2e9)
    assert not secant_modulus(eps, sig, strain_a=0.01, strain_b=0.9)['available']
    with pytest.raises(MechError):
        secant_modulus(eps, sig, strain_a=0.01, strain_b=0.02, reference='origin')
    t = tangent_modulus(eps, sig, strain_center=0.03, half_width=0.00501)
    assert t['value'] == pytest.approx(1e8) and t['n'] == 21
    assert not tangent_modulus(eps, sig, strain_center=0.03, half_width=1e-6)['available']


def test_offset_yield_known_answer():
    E, ey = 1e9, 0.01
    eps, sig = piecewise(E=E, ey=ey, slope2=0.0)
    r = offset_yield(eps, sig, modulus=E, intercept=0.0, offset=0.002, search_from=5)
    assert r['available'] and r['value'] == pytest.approx(E * ey) and r['strain'] == pytest.approx(ey + 0.002)
    with_hardening = piecewise(E=E, ey=ey, slope2=1e8)
    r2 = offset_yield(*with_hardening, modulus=E, intercept=0.0, offset=0.002, search_from=5)
    ey2 = (E * ey - 1e8 * ey + E * 0.002) / (E - 1e8)  # E(ε−0.002) = E ey + h(ε − ey)
    assert r2['strain'] == pytest.approx(ey2) and r2['value'] == pytest.approx(E * (ey2 - 0.002))


def test_offset_yield_refusals():
    E = 1e9
    brittle = piecewise(E=E, ey=1.0, e_end=0.02)
    r = offset_yield(*brittle, modulus=E, intercept=0.0, offset=0.002, search_from=5)
    assert not r['available'] and 'does not cross' in r['reason']
    eps = np.linspace(0, 0.06, 61)
    sig = np.interp(eps, [0, .01, .015, .02, .03, .06], [0, 1e7, 1.05e7, 2e7, 2.1e7, 2.2e7])
    m = offset_yield(eps, sig, modulus=E, intercept=0.0, offset=0.002, search_from=5)
    assert not m['available'] and 'choose' in m['reason'] and len(m['candidates']) == 2
    pick = offset_yield(eps, sig, modulus=E, intercept=0.0, offset=0.002, search_from=5, choose=1)
    assert pick['available'] and pick['strain'] == pytest.approx(m['candidates'][1]['strain'])
    below = offset_yield(eps, sig, modulus=E, intercept=5e7, offset=0.0, search_from=5)
    assert not below['available'] and 'assumption' in below['reason']
    with pytest.raises(MechError):
        offset_yield(eps, sig, modulus=-1, intercept=0, offset=0.002, search_from=5)
    with pytest.raises(MechError):
        offset_yield(eps, sig, modulus=E, intercept=0, offset=-0.002, search_from=5)
    assert not offset_yield(eps[:5], sig[:5], modulus=E, intercept=0, offset=0.002, search_from=4)['available']


def test_observed_yield():
    eps = np.linspace(0, 0.1, 11)
    sig = np.array([0, 4, 8, 10, 9, 8.5, 9, 9.5, 11, 12, 12.5]) * 1e6
    r = observed_yield(eps, sig, min_drop=1e6)
    assert r['row'] == 3 and r['value'] == 10e6 and r['drop_row'] == 4
    assert not observed_yield(eps, sig, min_drop=2e6)['available']
    mono = observed_yield(eps, np.cumsum(np.ones(11)), min_drop=0.1)
    assert not mono['available'] and 'no observed yield' in mono['reason']
    frac = observed_yield(eps[:5], sig[:5], min_drop=1e6, end=4)
    assert frac['available'] and 'fracture' in frac['warnings'][0]
    with pytest.raises(MechError):
        observed_yield(eps, sig, min_drop=0)


def test_corrections():
    z = correct_zero([1.0, 2.0], 0.0)
    assert z['values'] == [1.0, 2.0]
    assert correct_zero([1.0, 2.0], 0.5)['values'] == [0.5, 1.5]
    c = correct_compliance([0.0, 1.0, 2.0], [0.0, 10.0, 20.0], 0.01)
    assert c['values'] == pytest.approx([0.0, 0.9, 1.8]) and c['warnings'] == []
    assert correct_compliance([0.0, 1.0], [0.0, 10.0], 0.0)['values'] == [0.0, 1.0]
    over = correct_compliance([0.0, 1.0, 2.0], [0.0, 10.0, 30.0], 0.2)
    assert over['warnings']
    with pytest.raises(MechError):
        correct_compliance([0.0, 1.0], [0.0, 1.0], -0.1)
    with pytest.raises(MechError):
        correct_compliance([0.0, 1.0], [0.0, 1.0], 0.1, signal='extensometer')
    t = correct_toe([0.0, 0.001, 0.002, 0.003], modulus=1e9, intercept=-1e6)
    assert t['toe_strain'] == pytest.approx(0.001) and t['toe_rows'] == [0]
    assert t['values'] == pytest.approx([-0.001, 0, 0.001, 0.002])
    with pytest.raises(MechError):
        correct_toe([0.0, 1.0], modulus=0, intercept=0)


def test_reproducible():
    eps, sig, _ = tri_cycle(0.2, 1e6, 4e6)
    a = analyze_cycles(eps, sig, [{'start': 0, 'peak': 10, 'end': len(eps) - 1}], reference_stress=0.0)
    b = analyze_cycles(list(eps), list(sig), [{'start': 0, 'peak': 10, 'end': len(eps) - 1}], reference_stress=0.0)
    assert a == b


def test_window_work_interpolated_limits_and_coverage():
    eps, sig = piecewise(E=1e9, ey=1.0, e_end=0.05, n=6)  # σ = E ε on rows 0, .01, ..., .05
    r = window_work(eps, sig, strain_low=0.005, strain_high=0.025)
    assert r['value'] == pytest.approx(0.5 * 1e9 * (0.025 ** 2 - 0.005 ** 2))
    assert r['stress_low'] == pytest.approx(5e6) and r['rows_inside'] == [1, 2]
    assert r['mean_stress'] == pytest.approx(1.5e7)
    short = window_work(eps, sig, strain_low=0.005, strain_high=0.06)
    assert not short['available'] and 'insufficient coverage' in short['reason']
    cut = window_work(eps, sig, strain_low=0.005, strain_high=0.025, end=2)
    assert not cut['available']
    loop = window_work([0, .02, 0, .02], [0, 1, 0, 1], strain_low=0.005, strain_high=0.01)
    assert not loop['available'] and 'ambiguous' in loop['reason']
    with pytest.raises(MechError):
        window_work(eps, sig, strain_low=0.02, strain_high=0.01)


def test_repeated_hit_at_same_value_and_holds():
    eps = [0, .05, .1, .05, .02, .02, .02]
    sig = [0, 1, 2, 1, 0, 0, 0]
    t = [0, 1, 2, 3, 4, 9, 14]
    r = analyze_cycles(eps, sig, [{'start': 0, 'peak': 2, 'end': 6}], time_s=t, reference_stress=0.0)
    c = r['cycles'][0]
    assert c['residual_strain']['value'] == 0.02 and any('same value' in w for w in c['warnings'])
    assert c['holds'] == [{'first_row': 4, 'last_row': 6, 'duration_s': 10.0}]
    assert value_at([0, 1, 1, 2], [5, 6, 6, 7], 1.0)['value'] == 6.0


def test_limits_typed_as_decimals_include_their_own_boundary():
    """0.025 lies within 0.005 of 0.02; in binary |0.015 − 0.02| > 0.005, which dropped a third of the end rows."""
    e = [k * 5 / 1000 for k in range(21)]
    s = [2e9 * x for x in e]
    for c in range(1, 20):
        for h in range(1, c + 1):
            r = tangent_modulus(e, s, strain_center=c * 5 / 1000, half_width=h * 5 / 1000)
            assert r['n'] == min(20, c + h) - (c - h) + 1, (c, h)
            assert not r['available'] or r['value'] == pytest.approx(2e9)
    pct = [k * 0.5 / 100 for k in range(21)]                     # strain converted from per cent
    assert tangent_modulus(pct, s, strain_center=0.035, half_width=0.015)['n'] == 7
    assert tangent_modulus([0.01, 0.0149999999, 0.02, 0.0250000001], s[:4], strain_center=0.02, half_width=0.005)['n'] == 1
    assert observed_yield([0, 1, 2], [0, 10.1, 10.0], min_drop=0.1)['available']
    assert not observed_yield([0, 1, 2], [0, 10.1, 10.0000001], min_drop=0.1)['available']
    assert [x['row'] for x in propose_reversals([0, .3, .1, .4], min_amplitude=.2)['reversals']] == [1, 2]
    assert propose_reversals([0, .3, .1001, .4], min_amplitude=.2)['reversals'] == []
    cyc = [dict(start=0, peak=1, end=2)]
    close = lambda end, tol: analyze_cycles([0.1, 1, end], [0, 1, 0], cyc, closure_strain_tolerance=tol)['cycles'][0]['status']
    assert close(0.4, 0.3) == 'closed' and close(0.4001, 0.3) == 'open'
    assert close(0.1, 0) == 'closed' and close(math.nextafter(0.1, 1), 0) == 'open', 'a tolerance of 0 means exactly equal'
