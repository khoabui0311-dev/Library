"""Synthetic REL-LIB-01 contracts for the isolated copies. Qualification pending."""
import math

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
