"""Synthetic REL-LIB-01 contracts for the isolated copies. Qualification pending."""
import math
from decimal import Decimal

import numpy as np
import pytest

from test_toolbox import load

fit = load('toolbox/kpa_rel_fit.py')
cross = load('toolbox/kpa_rel_crossings.py')
kin = load('toolbox/kpa_rel_kinetics.py')
tts = load('toolbox/kpa_rel_tts.py')
spectrum = load('toolbox/kpa_rel_spectrum.py')


@pytest.fixture
def trimmed():
    t = np.geomspace(2., 900., 400)
    return t, .35 + 1.2*np.exp(-t/4.) + .6*np.exp(-t/68.)


@pytest.mark.parametrize('mode, starts', [('Fit', 25), ('Fixed', 13)])
def test_prony_retained_origin_and_plateau(trimmed, mode, starts):
    t, g = trimmed
    definition, tau, _, record = fit.analyze_selected(t, g, 100., fit.PRONY, mode, .35, 'slow')
    result = record['Fits'][fit.PRONY]
    assert definition == 'fit:Two-Maxwell (Prony):slow'
    assert tau == pytest.approx(68., rel=1e-4)
    np.testing.assert_allclose(result['popt'], [2/3, 4., 68.], rtol=1e-4)
    np.testing.assert_allclose(result['mode_moduli_MPa'], [1.2, .6], rtol=1e-4)
    assert result['G_inf'] == pytest.approx(.35, abs=1e-6)
    assert result['optimization']['attempted_starts'] == starts
    assert record['Raw']['t'][0] == 2.
    assert record['Raw']['G0'] == g[0]
    assert len(record['Raw']['t']) <= 250
    np.testing.assert_array_equal(record['Raw']['full_t'], t)


def test_kww_interval_and_intrinsic_tau_are_distinct():
    t = np.linspace(4., 100., 193)
    g = 2*np.exp(-np.sqrt(t/16.))
    _, tau, raw, _ = fit.analyze_selected(t, g, 80.)
    assert tau == pytest.approx(16., rel=1e-5)
    assert raw['tau'] == pytest.approx(32.)
    assert raw['crossing_time'] == pytest.approx(36.)
    with pytest.raises(ValueError, match='strictly increasing'):
        fit.analyze_selected(np.r_[t[0], t], np.r_[g[0], g], 80.)


def test_dual_order_and_model_reference():
    t = np.geomspace(1., 400., 100)
    g = .6*np.exp(-(t/5)**.8) + .4*np.exp(-(t/80)**.5)
    y = fit.conditional_relaxation('Dual_KWW', t, [.6, 5., .8, 80., .5], t[0])
    np.testing.assert_allclose(y, g/g[0])
    with pytest.raises(ValueError, match='fast or slow'):
        fit.analyze_selected(t, g, 100., 'Dual_KWW')


def test_measured_and_verified_model_gaps():
    i, t, g = cross.retained(dict(time_s=[1., 2., 4.], modulus_mpa=[4., 2., 1.], mask=[True, False, True]))
    assert cross.observed_crossing(i, t, g, .5)['status'] == 'masked_bracket'
    root, _, _ = cross.model_crossing("Maxwell", [2.], t, .5, i, 0., 2.)
    assert root['status'] == 'model_in_masked_gap'
    assert root['elapsed_interval_s'] == pytest.approx(2*math.log(2))
    assert cross.model_crossing("Maxwell", [2.], t, .5, i, .6, 2.)[0]['elapsed_interval_s'] is None
    assert fit.relaxation_crossing([1, 2, 3], [4, 1, 2])['status'] == 'ambiguous'


def test_exact_temperature_weighting_and_units():
    temperatures = np.array([45., 45., 70., 95., 120.])
    logs = -10 + 5000/(temperatures+273.15)
    logs[:2] += [-.25, .25]
    args = temperatures, np.exp(logs)
    result = kin.fit_arrhenius(*args)
    assert len(result['Plot']['x']) == 4
    assert result['Ea'] == pytest.approx(5*8.314462)
    assert len(kin.fit_arrhenius(*args, kin.LEGACY_POLICY)['Plot']['x']) == 5
    ols = load('toolbox/kpa_ols.py')
    assert kin.fit_arrhenius(*args, ols=ols.fit_xy)['Params'] == result['Params']
    assert math.isnan(kin.fit_arrhenius([45, 70], [3, 1], ols=ols.fit_xy)['Ea_std'])


def test_vft_kelvin_and_distinct_temperature_floor():
    engine = kin.KineticsEngine()
    assert engine.fit_vft([50, 50, 75, 100], [3, 3, 2, 1]) is None
    temp = np.linspace(50, 150, 9)
    fit = engine.fit_vft(temp, np.exp(-10 + 1000/(temp+273.15-250)))
    assert fit['Params']['T0'] == pytest.approx(250., abs=1e-4)
    assert fit['T0_at_bound'] is None


def test_inclusive_windows_and_conservative_any_mode_exclusion():
    runs = [dict(id=str(i), curve_id=str(i), sample_id='s', temperature_c=temp,
                 results=dict(tau_s=10., flag_codes=codes))
            for i, (temp, codes) in enumerate([(49, []), (50, []), (70, [kin.TAU_OUTSIDE_WINDOW])])]
    _, audit = kin.kinetic_inputs(runs, windows={'s': [50, 70]})
    assert audit['included_run_ids'] == ['1']
    assert [row['reason'] for row in audit['excluded']] == ['temperature_outside_window', 'tau_outside_window']
    rows = [dict(run_id=str(i), revision_id=str(i), parent_excluded=False, temperature_c=temp,
                 observed=dict(status='observed_interpolation', elapsed_interval_s=interval),
                 reference_time_s=0, internal_mask_gaps=0)
            for i, (temp, interval) in enumerate([(50, 8), (50, 2), (70, 1), (80, 1)])]
    result = kin.fit_observed_window(rows, 50, 70, 1)
    assert result['n_distinct_temperatures'] == 2 and result['n_observations'] == 3
    assert result['Ea_ci95_kj_mol'] is None
    assert result['membership'][-1]['reason'] == 'outside_selected_window'


def test_tts_arithmetic_reference_and_mask_support():
    t = np.array([1., 2., 20., 40.])
    g = np.exp(-t/20.)
    records = [dict(Temp=temp, Curve_ID=str(i), Valid=True, Best_Model='Maxwell',
                    Fits={'Maxwell': dict(success=True, popt=[tau])}, Raw=dict(t=t, g=g/g[0], G0=g[0]))
               for i, (temp, tau) in enumerate([(50., 30.), (50., 10.), (90., 5.)])]
    master = tts.TTSEngine().generate_mastercurve(records, ref_temp=50.)
    assert master['Tau_ref'] == 20 and master['Shifts']['2'] == .25
    a = t, g, np.array([0, 1, 5, 6])
    diagnostic = tts.overlap(a, a)
    assert 0 < diagnostic['supported_fraction'] < 1 and diagnostic['rmse'] == 0


def test_spectrum_single_mode_and_tail():
    t = np.geomspace(.2, 1000., 320)
    g = 2*np.exp(-t/100.)
    result = spectrum.solve_spectrum(t, g, 80, 1e-4, False)
    assert result['relative_rmse'] < .001
    assert result['diagnostics']['solver'] == 'scipy_nnls_augmented_v1'
    assert result['diagnostics']['relative_kkt_violation'] <= 1e-9
    assert np.min(result['weights']) >= 0
    assert sum(result['weights']) == pytest.approx(2., rel=.02)
    flat = spectrum.solve_spectrum(t, np.ones_like(g), 10, .1, True)
    assert flat['tail_provenance']['status'] == 'ignored_above_90_percent'


@pytest.mark.parametrize("temps, times", [
    ([10, 20], [4, 3, 2]), ([10, 20, 30], [4, 3]), ([[10], [20]], [[4], [3]]),
    ([-273.15, 20], [3, 2]), ([-274, 20], [3, 2]), ([10, np.nan], [3, 2]),
    ([10, np.inf], [3, 2]), ([10, 20], [3, np.nan]), ([10, 20], [3, np.inf]),
    ([10, 20], [3, 0]), ([10, 20], [3, -1]),
])
def test_reject_invalid_kinetic_observations_before_pairing(temps, times):
    for policy in (kin.MEAN_POLICY, kin.LEGACY_POLICY):
        with pytest.raises(ValueError):
            kin.fit_arrhenius(temps, times, policy)
        with pytest.raises(ValueError):
            kin.r2_diagnostics(None, temps, times, policy)
    with pytest.raises(ValueError):
        kin.temperature_means(temps, times)
    assert kin.KineticsEngine().fit_arrhenius(temps, times) is None
    assert kin.KineticsEngine().fit_vft(temps, times) is None


@pytest.mark.parametrize("bad", [-273.15, -300., np.inf, np.nan])
def test_reject_impossible_temperature_at_all_fit_boundaries(bad, trimmed):
    t, g = trimmed
    with pytest.raises(ValueError, match="absolute zero"):
        fit.analyze_selected(t, g, bad)
    with pytest.raises(ValueError, match="absolute zero"):
        fit.CurveAnalyzer().fit_retained(bad, t, g/g[0], g[0], "Maxwell")
    with pytest.raises(ValueError, match="absolute zero"):
        fit.CurveAnalyzer().fit_one_temp(90, dict(Time=t, Modulus=g), Tg=bad)


def test_no_implicit_dropping_or_invalid_model_times(trimmed):
    t, g = trimmed
    for invalid in (g[:-1], np.r_[np.nan, g[1:]], np.r_[g[1:], np.inf]):
        with pytest.raises(ValueError):
            fit.analyze_selected(t, invalid, 90)
        with pytest.raises(ValueError):
            fit.CurveAnalyzer().fit_one_temp(90, dict(Time=t, Modulus=invalid))
    for invalid in (0, -1, np.inf, np.nan):
        with pytest.raises(ValueError):
            fit.conditional_relaxation(fit.PRONY, t, [.5, 1, invalid], t[0])
    assert kin.fit_arrhenius([], []) is None


def test_compressed_rows_and_mask_before_fit_sampling():
    t = np.arange(12.)
    g = np.exp(-t/4.5)
    revision = dict(time_s=t.tolist(), modulus_mpa=g.tolist(), mask=[False]+[True]*11,
                    raw_indices=[i if i < 6 else i+3 for i in range(12)])
    ids, time, modulus = cross.retained(revision)
    _, tau, raw, _ = fit.analyze_selected(time, modulus, 70., "Maxwell",
        crossing=lambda x, y: cross.observed_crossing(ids, x, y, 1/math.e))
    assert tau == pytest.approx(4.5)
    assert raw["status"] == "masked_bracket" and raw["bracket_raw_indices"] == [5, 9]
    assert raw["elapsed_interval_s"] is None
    with pytest.raises(ValueError):
        cross.retained({**revision, "raw_indices": ids})


def dual_curve(t, fraction, fast, beta_fast, slow, beta_slow):
    """Analytic reference, independent of the fitted implementation."""
    return fraction*np.exp(-(t/fast)**beta_fast) + (1-fraction)*np.exp(-(t/slow)**beta_slow)


@pytest.mark.parametrize('truth', [
    (.3, 20., .6, 1000., .8), (.2, 30., .5, 900., .8), (.4, 20., .8, 1000., .9), (.3, 60., .8, 600., .8)])
def test_dual_kww_linear_grid_avoids_historical_local_minimum(truth):
    t = np.linspace(0., 20000., 2001)
    result = fit.analyze_selected(t, 2*dual_curve(t, *truth), 130., 'Dual_KWW', component='slow')[3]['Fits']['Dual_KWW']
    np.testing.assert_allclose(result['popt'], truth, rtol=1e-6)
    search = result['optimization']
    historical = search['trials'][0]
    assert search['attempted_starts'] > 13
    assert [trial['origin'] for trial in search['trials']].count('grid') == 13
    assert search['best_rss'] < 1e-15 and historical['rss'] > 1e9*search['best_rss']
    # Passes every provisional screen, and is still exploratory.
    assert result['mode_resolution'] == {'status': 'not_established', 'reasons': ['resolution_not_established']}
    assert result['flag_codes'] == [fit.MODES_UNRESOLVED]
    again = fit.analyze_selected(t, 2*dual_curve(t, *truth), 130., 'Dual_KWW', component='slow')[3]['Fits']['Dual_KWW']
    np.testing.assert_array_equal(again['popt'], result['popt'])


def test_single_process_fitted_as_dual_is_unresolved_and_kept_out_of_kinetics():
    t = np.geomspace(1., 5000., 200)
    runs = []
    for i, tau in enumerate((900., 600., 300.)):
        g = np.exp(-(t/tau)**.6)
        definition, value, _, record = fit.analyze_selected(t, g, 110.+20*i, 'Dual_KWW', component='slow')
        result = record['Fits']['Dual_KWW']
        assert fit.MODES_UNRESOLVED in result['flag_codes']
        assert 'single_mode_sufficient' in result['mode_resolution']['reasons']
        runs.append(dict(id=str(i), curve_id=str(i), sample_id='s', temperature_c=110.+20*i, model='Dual_KWW',
                         results=dict(tau_s=value, flags=result['flags'], flag_codes=result['flag_codes'],
                                      mode_resolution=result['mode_resolution'])))
    groups, audit = kin.kinetic_inputs(runs)
    assert not groups and [e['reason'] for e in audit['excluded']] == ['modes_unresolved']*3
    # Same numbers saved before mode checks: left out too, unless the researcher names them.
    for run in runs:
        run['results'].update(flags=[], flag_codes=[], mode_resolution=None)
    groups, audit = kin.kinetic_inputs(runs)
    assert not groups and {e['reason'] for e in audit['excluded']} == {'legacy_mode_resolution_unverified'}
    _, audit = kin.kinetic_inputs(runs, exploratory=['0', '1', '2'])
    assert len(audit['included']) == len(audit['unqualified']) == 3
    assert {w['reason'] for w in audit['warnings']} == {'legacy_mode_resolution_unverified'}


def test_noisy_single_process_is_never_reported_as_two_modes():
    t, rng = np.geomspace(1., 5000., 200), np.random.default_rng(3)
    for _ in range(8):
        g = np.exp(-(t/600.)**.6) + rng.normal(0, .003, len(t))
        result = fit.CurveAnalyzer().fit_retained(100., t, g/g[0], g[0], 'Dual_KWW')['Fits']['Dual_KWW']
        assert fit.MODES_UNRESOLVED in result['flag_codes']


@pytest.mark.parametrize('model,mode,truth,plateau', [
    ('Maxwell', 'Zero', (600.,), 0.), ('Single_KWW', 'Fit', (600., .6), .2), ('Single_KWW', 'Fixed', (600., .6), .2)])
def test_standard_errors_cover_truth_with_noisy_reference(model, mode, truth, plateau):
    t, rng, sd = np.geomspace(1., 1e4, 150), np.random.default_rng(11), .003
    clean = plateau + (1-plateau)*np.exp(-(t/truth[0])**(truth[1] if len(truth) > 1 else 1.))
    scores, plateau_scores = [], []
    for _ in range(200):
        g = clean + rng.normal(0, sd, len(t))
        g = np.maximum(g, 1e-4)
        result = fit.CurveAnalyzer().fit_retained(100., t, g/g[0], g[0], model, mode, plateau)['Fits'][model]
        scores.append((result['popt']-truth)/np.sqrt(np.diag(result['covariance'])))
        if mode == 'Fit':
            plateau_scores.append((result['G_inf']-plateau)/result['G_inf_std'])
    for z in (*np.transpose(scores), *([plateau_scores] if plateau_scores else [])):
        assert .85 < np.std(z) < 1.2 and .89 < np.mean(np.abs(z) < 1.96) < .99
    assert result['uncertainty']['method'] == 'reference_noise_sandwich_v1'
    assert result['uncertainty']['noise_sd_normalized'] == pytest.approx(sd, rel=.3)


@pytest.mark.parametrize('t,g', [
    ([0., 1., 1., 2.], [4., 3., 1., .5]), ([0., 5., 3., 6.], [4., 3., 1., .5]),
    ([0., 1., 2., 3.], [4., math.nan, 3., 1.]), ([0., 1., 2., 3.], [4., math.inf, 3., 1.]),
    ([0., math.nan, 2., 3.], [4., 3.5, 3., 1.]), ([-1., 0., 1., 2.], [4., 3., 1., .5]),
    ([0., 1., 2., 3.], [4., 3., 1., -.5]), ([0., 1., 2., 3.], [0., 3., 1., .5])])
def test_standalone_crossing_withholds_invalid_observations(t, g):
    result = cross.observed_crossing(range(4), t, g, math.exp(-1))
    assert result['status'] == 'invalid_observations' and result['reason']
    assert result['crossing_time_s'] is result['elapsed_interval_s'] is None
    assert fit.relaxation_crossing(np.array(t), np.array(g))['status'] != 'observed'


@pytest.mark.parametrize('factor', [1., 60., 3600.])
def test_600_second_fixture_is_unit_invariant(factor):
    seconds = np.geomspace(1., 6000., 200)
    recorded = seconds/factor
    _, tau, _, _ = fit.analyze_selected(recorded*factor, 2*np.exp(-seconds/600.), 100., 'Maxwell')
    assert tau == pytest.approx(600., rel=1e-6)


# Exact minima the 13-start search missed (review of the frozen candidate, CP1 and CP3).
WEAK_FAST = [(.049, 11., .59, 820., .87), (.051, 11., .59, 820., .87)]
MISSED = WEAK_FAST + [(.071, 11.82, .656, 886.4, .801), (.071, 161.3, .625, 1180.6, .888),
                      (.925, 71.8, .564, 1242.4, .862), (.088, 73.4, .417, 4625.5, .902)]


@pytest.mark.parametrize('truth', MISSED)
def test_dual_kww_recovers_weak_modes(truth):
    t = np.geomspace(.25, 8000., 243)
    result = fit.analyze_selected(t, 2*dual_curve(t, *truth), 105., 'Dual_KWW', component='slow')[3]['Fits']['Dual_KWW']
    np.testing.assert_allclose(result['popt'], truth, rtol=1e-4)
    exact = dual_curve(t, *truth)
    residual = fit.conditional_relaxation('Dual_KWW', t, result['popt'], t[0]) - exact/exact[0]
    assert residual @ residual < 1e-15
    # The stated 5% amplitude rule now sees the true amplitude.
    small = min(truth[0], 1-truth[0]) < .05
    assert ('small_amplitude' in result['mode_resolution']['reasons']) == small


class HistoricalSearch(fit.CurveAnalyzer):
    """Force the reviewed wrong minimum, so that screening is tested apart from the search."""
    @staticmethod
    def _dual_kww_fit(prediction, t, g, guess, bounds):
        return fit._fit_multistart(prediction, t, g, fit.dual_kww_starts(t, g, guess, bounds), bounds,
                                   fit._ordered_dual, (1, 3), 'dual-KWW', fit.curve_fit)


@pytest.mark.parametrize('truth', WEAK_FAST)
def test_wrong_dual_minimum_cannot_pass_screening(truth):
    t = np.geomspace(.25, 8000., 243)
    _, tau, _, record = fit.analyze_selected(t, 2*dual_curve(t, *truth), 105., 'Dual_KWW', component='slow',
                                             analyzer_type=HistoricalSearch)
    result = record['Fits']['Dual_KWW']
    assert result['popt'][1] > 100. and result['success']          # wrong, and still shown
    assert result['mode_resolution'] == {'status': 'unresolved', 'reasons': ['structured_residuals']}
    assert fit.MODES_UNRESOLVED in result['flag_codes']
    run = dict(id='a', curve_id='a', sample_id='s', temperature_c=105., model='Dual_KWW', results=dict(
        tau_s=tau, flags=result['flags'], flag_codes=result['flag_codes'], mode_resolution=result['mode_resolution']))
    groups, audit = kin.kinetic_inputs([run])
    assert not groups and audit['excluded'][0]['reason'] == fit.MODES_UNRESOLVED
    # The same wrong fit as the frozen candidate saved it is never used without a warning.
    run['results'].update(flags=[], flag_codes=[], mode_resolution={'status': 'no_screening_flag', 'reasons': []})
    legacy = 'legacy_mode_resolution_unverified'
    groups, audit = kin.kinetic_inputs([run])
    assert not groups and [e['reason'] for e in audit['excluded']] == [legacy] and not audit['unqualified']


@pytest.mark.parametrize('codes,reason', [(['modes_unresolved'], 'modes_unresolved'), ([], 'legacy_mode_resolution_unverified'),
                                          (None, 'legacy_mode_resolution_unverified')])
def test_researcher_can_choose_unqualified_times_and_they_stay_labelled(codes, reason):
    def run(key, model='Dual_KWW', flag_codes=codes):
        return dict(id=key, curve_id=key, sample_id='s', temperature_c=100., model=model, results=dict(
            tau_s=5., flag_codes=flag_codes, flags=[], fit_time_s=[1., 100.], parameters=[.5, 5., .8, 50., .8]))
    runs = [run('a'), run('b'), run('c', 'Maxwell', [])]
    groups, audit = kin.kinetic_inputs(runs, exploratory=['a'])
    assert audit['included_run_ids'] == ['a', 'c']
    assert [(e['run_id'], e['reason']) for e in audit['excluded']] == [('b', reason)]
    assert [(u['run_id'], u['reason']) for u in audit['unqualified']] == [('a', reason)]
    assert [(w['run_id'], w['reason']) for w in audit['warnings']] == [('a', reason)]
    assert kin.eligibility_for_sample(audit, 's')['unqualified'] == audit['unqualified']
    # Naming a run that needs no choice changes nothing, and the time window still applies.
    assert not kin.kinetic_inputs(runs[2:], exploratory=['c'])[1]['unqualified']
    outside = run('d', flag_codes=(codes or []) + ['tau_outside_window'])
    assert not kin.kinetic_inputs([outside], exploratory=['d'])[0]
    with pytest.raises(ValueError, match='selected run IDs'):
        kin.kinetic_inputs(runs, exploratory=['unknown'])


def test_noise_can_move_the_best_dual_fit_so_passing_screens_is_not_enough():
    """The best fit beats the generating parameters, passes every screen, and is still wrong."""
    truth, t = (.766, 7.542, .46, 50.5, .913), np.geomspace(.25, 8000., 243)
    g = np.maximum(dual_curve(t, *truth) + np.random.default_rng(9).normal(0, .001, len(t)), 1e-6)
    result = fit.CurveAnalyzer().fit_retained(100., t, g/g[0], g[0], 'Dual_KWW')['Fits']['Dual_KWW']
    expected = fit.conditional_relaxation('Dual_KWW', t, truth, t[0])
    assert result['optimization']['best_rss'] < np.sum((g/g[0]-expected)**2)
    assert result['popt'][1] < 3. and result['popt'][3] < 40.
    assert result['mode_resolution'] == {'status': 'not_established', 'reasons': ['resolution_not_established']}
    assert fit.MODES_UNRESOLVED in result['flag_codes']


def test_single_mode_and_prony_fits_are_not_blocked():
    t = np.geomspace(.25, 8000., 243)
    for model, g in [('Single_KWW', np.exp(-(t/600.)**.67)), ('Maxwell', np.exp(-t/600.)),
                     (fit.PRONY, .4*np.exp(-t/11.) + .6*np.exp(-t/820.))]:
        assert fit.CurveAnalyzer().fit_retained(100., t, g/g[0], g[0], model)['Fits'][model]['flag_codes'] == []


@pytest.mark.parametrize('t,g', [
    ([0, 1, 2], ['4', '3', '1']), (['0', '1', '2'], [4, 3, 1]), (np.array(['0', '1', '2']), [4, 3, 1]),
    ([0, 1, 2], [4, '3', 1]), ([0, 1, 2], [b'4', b'3', b'1']), ([0, 1, 2], [Decimal(4), Decimal(3), Decimal(1)]),
    ([False, True, 2], [4, 3, 1]), ([0, 1, 2], [4, None, 1]), ([0, 1, 2], [4, 3+0j, 1]),
    (np.array(['2020', '2021', '2022'], 'M8[Y]'), [4, 3, 1])])
def test_crossing_rejects_values_that_are_not_real_numbers(t, g):
    result = cross.observed_crossing(range(3), t, g, .5)
    assert result['status'] == 'invalid_observations'
    assert result['reason'] == 'Time and modulus must be numeric'
    assert result['crossing_time_s'] is result['bracket_raw_indices'] is None


STAMPS = np.datetime64('2026-01-01T00:00:00', 'ns') + np.arange(3)*np.timedelta64(1, 's')


@pytest.mark.parametrize('values', [
    STAMPS, STAMPS.astype('M8[s]'), list(STAMPS),
    STAMPS - STAMPS[0] + np.timedelta64(1, 'ns'), np.array([1, 2, 3], 'm8[s]'), np.array([1, 2, 3], 'm8'),
    list(np.array([1, 2, 3], 'm8[ns]')), np.array([*np.array([1, 2, 3], 'm8[ns]'), None], object)[:3],
    [1, 2., np.timedelta64(3, 'ns')]],
    ids=['datetime_ns', 'datetime_s', 'datetime_ns_list', 'timedelta_ns', 'timedelta_s', 'timedelta_no_unit',
         'timedelta_ns_list', 'timedelta_ns_objects', 'one_timedelta'])
def test_crossings_reject_dates_and_durations_in_every_position(values):
    """NumPy turns nanosecond dates into integers, so they looked like measurements."""
    results = [cross.observed_crossing(range(3), values, [4., 3., 1.], .5),
               cross.observed_crossing(range(3), [0., 1., 2.], values[::-1], .5)]
    diagnostic, tau, plateau = cross.model_crossing('Maxwell', [1.], values, .5, range(3), 0., 1.)
    assert (tau, plateau) == (1., 0.)
    for result in [*results, diagnostic]:
        assert result['status'] == 'invalid_observations'
        assert result['reason'] == 'Time and modulus must be numeric'
        assert result['crossing_time_s'] is result['elapsed_interval_s'] is result['bracket_raw_indices'] is None


@pytest.mark.parametrize('convert', [list, np.array, lambda v: np.array(v, dtype=np.float32),
                                     lambda v: [np.int64(x) for x in v], lambda v: [float(x) for x in v]])
def test_crossing_numeric_types_give_one_result(convert):
    result = cross.observed_crossing(range(3), convert([0, 1, 2]), convert([4, 3, 1]), .5)
    assert result['status'] == 'observed_interpolation' and result['crossing_time_s'] == 1.5
    assert cross.observed_crossing([0, 1, 3], convert([0, 1, 2]), convert([4, 3, 1]), .5)['status'] == 'masked_bracket'


def _maxwell_records(modulus=5.0):
    t = np.geomspace(.1, 1000, 200)
    return t, [dict(Temp=temp, Curve_ID=str(temp), Valid=True, Best_Model='Maxwell',
                    Fits={'Maxwell': dict(success=True, popt=[tau])},
                    Raw=dict(t=t, g=np.exp(-(t-t[0])/tau), G0=modulus*np.exp(-t[0]/tau)))
               for temp, tau in [(60, 300.), (80, 30.), (100, 3.)]]


def test_tts_maxwell_curves_fall_on_the_closed_form_mastercurve():
    t, records = _maxwell_records()
    for normalization, scale in (('model_initial', 1.), ('absolute', 5.)):
        master = tts.TTSEngine().generate_mastercurve(records, ref_temp=80, normalization=normalization)
        assert master['Shifts'] == pytest.approx({'60': 10., '80': 1., '100': .1})
        assert master['Master_g'] == pytest.approx(scale*np.exp(-master['Master_t']/30.), rel=1e-12)
    # 'observed' divides by the first reading, so the curves need not coincide: the reference is each curve's own
    master = tts.TTSEngine().generate_mastercurve(records, ref_temp=80)
    assert np.max(np.abs(master['Master_g']-np.exp(-master['Master_t']/30.))) > .01
    rows = np.arange(len(t))
    curve = lambda a: (t/a, 5*np.exp(-t/a/30.), rows)
    same = tts.overlap(curve(10.), curve(1.))
    assert same['overlap_decades'] == pytest.approx(3.) and same['supported_fraction'] == 1
    assert same['relative_rmse'] < 1e-4
    assert tts.overlap(curve(10.), (t, 5*np.exp(-t/60.), rows))['relative_rmse'] > .05, 'a wrong shift is visible'


def test_spectrum_two_modes_and_plateau_known_answers_in_any_unit():
    t = np.geomspace(.1, 1000, 200)
    for modulus, second in ((1., 1.), (1e6, 1.), (1., 60.)):
        result = spectrum.solve_spectrum(t*second, (2*np.exp(-t/2)+np.exp(-t/100))*modulus, 80, 1e-4, False)
        tau, w = result['tau_s']/second, result['weights']/modulus
        for part, amplitude, truth in ((tau < 14, 2., 2.), (tau > 14, 1., 100.)):
            assert w[part].sum() == pytest.approx(amplitude, rel=.005)
            assert np.exp((w*np.log(tau))[part].sum()/w[part].sum()) == pytest.approx(truth, rel=.005)
    held = spectrum.solve_spectrum(t, 1.5*np.exp(-t/20)+.5, 80, 1e-4, True)
    assert held['estimated_plateau'] == pytest.approx(.5) and sum(held['weights']) == pytest.approx(1.5, rel=.002)
