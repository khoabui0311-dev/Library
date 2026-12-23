# Stress relaxation · experimental

Copy one generated file from [toolbox](../../../toolbox) with its header. Each includes its own dependencies from these components and an executable example. See [SOURCE.json](SOURCE.json) for the upstream commit, blobs and ranges and [LICENSE](LICENSE) for non-commercial academic and research terms. Follow the attribution requirement in publications. No application, storage or raw datasets are required.

## Fit a reviewed selection · REL-FIT-01

```python
import numpy as np
from kpa_rel_fit import analyze_selected
t = np.geomspace(4, 300, 150)  # seconds from loading, after masking
g = 2 * np.exp(-np.sqrt(t/16))  # MPa
definition, tau_s, raw, analysis = analyze_selected(t, g, 90., "Single_KWW")
prediction = analysis["Fits"]["Single_KWW"]["curve"] * analysis["Raw"]["G0"]
```

VitriFit Workbook and project fits use this path. Supply a finite temperature above −273.15 °C and matching finite vectors of at least eight increasing nonnegative times and positive moduli. Invalid observations must be explicitly excluded before fitting. Prediction requires finite positive relaxation times. Select rows before fitting. Retain the source mask separately. Downsampling targets 250 with nearest geometric bins, keeping endpoints. `fit_retained` takes an already normalized reviewed grid without resampling. `fit_one_temp` accepts Time and Modulus columns for automatic sorting, smoothing-based trimming and optional below-Tg exclusion. Its host supplies the original pandas group mean for duplicate times via DataProcessor.group_duplicate_times and CurveAnalyzer.processor_type. Without that hook automatic duplicates raise. Manual selections always reject duplicates.

Model | popt order
---|---
Maxwell | tau
Single_KWW | tau, beta
Dual_KWW | A, tau1, beta1, tau2, beta2
Two-Maxwell (Prony) | fast fraction, tau fast, tau slow

Tau bounds are 1e-9 to 1e12 s, beta 0.1 to 1, fractions 0 to 1. Choose characteristic for single modes or fast/slow for dual modes. Predictions use a retained-reference ratio at the original elapsed times. Zero is default. Fixed uses MPa below the reference. Fit appends a fraction up to 1−1e-9 to the optimizer vector. Dual_KWW permits Zero only. Bounded SciPy least squares uses Jacobian scaling, 15000 evaluations and normalized residuals. Prony uses 13 deterministic starts (25 with fitted plateau). Dual_KWW uses 13 plus about 15 from a coarse scan of all pairs of modes, which finds weak modes. The scan starts stop after 400 evaluations. Both keep the minimum RSS and ordered modes with transformed covariance. The first Dual_KWW start is the historical guess. Multiple starts reduce the risk of a local minimum but do not guarantee the global one. The historical aic field stores AICc. Inspect success, flags, flag_codes, residuals, full_covariance and optimization before interpreting modes.

**Mode checks.** A two-mode fit gets the flag code `modes_unresolved` for amplitudes below 5%, time ratios below 1.2, near-best starts whose times differ by over 25%, or a standard error above 50% of either time. Dual_KWW is also compared with one KWW plus a reference offset, and is flagged when that has a BIC at least as low. Structured residuals (|r| ≥ 0.5) also flag it. `mode_resolution` lists the reasons.

**Dual_KWW times are unqualified.** These cutoffs are provisional and cannot establish that two modes are resolved. In noisy synthetic tests, 19 of 121 fits that passed them all had a time more than 25% off, although the search had found the lowest residual. A Dual_KWW fit that passes the cutoffs therefore has the status `not_established` and still carries `modes_unresolved`. The fit is returned in full. By default `kinetic_inputs` leaves it out. A researcher can choose it by naming its run ID in `exploratory`. It is then included, listed under `unqualified` and warned, never treated as validated. The same applies to Dual_KWW fits saved without the code (`legacy_mode_resolution_unverified`) and to any fit coded `modes_unresolved`. Times outside the measured window stay excluded. The software does not choose a model or a mode. Two-Maxwell fits keep the status `no_screening_flag`, which does not prove two processes.

**Uncertainty.** Every point is divided by the first retained modulus, so its noise shifts the whole curve. `covariance`, `full_covariance` and `G_inf_std` include this term. The noise variance uses residuals orthogonal to the parameters and to the shared error. This assumes independent errors of equal variance in modulus, including at the reference. If noise is proportional to modulus, the errors are too small (82–85% coverage of nominal 95% intervals for single modes in synthetic tests). `uncertainty` records the method, status and parameters at bounds. Undetermined directions are infinite. The method awaits independent approval.

## Timing · REL-CROSS-01

The default standalone fit assumes a contiguous selection. For a masked fit, pass `crossing=lambda t, g: observed_crossing(indices, t, g, THRESHOLDS["one_over_e"][0])` to `analyze_selected`. The third return item then follows the REL-CROSS-01 schema. Use increasing original zero-based indices for the selected rows. For saved diagnostics, pass a dict of time_s, modulus_mpa and mask lists to `retained`, then `observed_crossing(*retained(revision), fraction)` with 1/e, 2/e, half or 0.1. For compressed sources, supply an additional raw_indices list of original zero-based positions before applying the revision mask. Rebounds are ambiguous and a bracket spanning a mask is withheld. Values must be real numbers. Text, booleans, decimals, dates and durations are not converted. Those, nonfinite, negative, repeated or decreasing times and nonfinite or nonpositive moduli give the status `invalid_observations` without a time. Intrinsic fitted tau and observed interval can differ after trimming. `model_crossing` takes verified ordered parameters, retained times, fraction, raw indices, plateau/reference and intrinsic tau. It solves only inside the span and flags gaps. The host checks saved provenance first.

## Kinetics · REL-KIN-01

`kinetic_inputs(runs, windows={"sample": [60, 120]})` expects unique curve_id, id, sample_id, temperature_c, model and results (tau_s, flag_codes, flags and historical observation/parameter evidence). It returns grouped pairs and an eligibility audit. Windows are inclusive. Any outside-window mode excludes fitted tau. Use positive seconds, temperatures above absolute zero and comparable definitions.

`fit_arrhenius(temps, taus)` uses exact temperature means of ln(tau), equal temperature weights and slope × 8.314462/1000 for kJ/mol versus 1/K. LEGACY_POLICY uses individual observations. The optional ANA-OLS-01 fit_xy callback uses the same SciPy regression for nonconstant means with at least three points. Two-temperature and constant cases retain linregress conventions. KPA-NUMERIC-01 conductivity uses the opposite sign, different R, polyfit and three temperatures. It cannot replace this regression. `KineticsEngine().fit_vft(temps, taus)` fits log time with four distinct temperatures, B ≥ 0 and T0 from 0 to min(K)−1. Check T0_at_bound. The policy and grouping functions raise ValueError on unequal lengths, non-vector or nonfinite observations, nonpositive times and temperatures at or below absolute zero. Core KineticsEngine methods retain None on invalid input. Insufficient distinct temperatures give None.

`fit_observed_window(rows, lo, hi, index)` uses the independent centered 1000/K interval regression. Supply run_id, revision_id, temperature_c, parent_excluded, observed crossing, reference_time_s, internal_mask_gaps and, for included points, x_1000_per_k and ln_interval. It reports membership and withholds uncertainty for two temperatures or unresolved residuals. No fitted-tau uncertainty is propagated.

## Advanced candidates

- REL-TTS-01 uses successful analyzer records with unique Curve_ID. Call `TTSEngine().generate_mastercurve(records, ref_curve_id="r1")`. Time divides by tau/tau_ref. A temperature reference averages replicate taus. The project requires an explicit curve and comparable eligible fits. Use `overlap((t1,g1,i1), (t2,g2,i2))` on shifted arrays and original indices for 128-point log overlap without gap bridging. Model-initial normalization is extrapolation.
- REL-SPECTRUM-01 uses `solve_spectrum(t, g, 50, .1, False)` for the v2 fixed-alpha augmented NNLS solver. Use 10–100 bins and alpha 1e-6–100. The optional final 5% tail heuristic ignores fractions above 90%. The relative KKT tolerance is 1e-9. Weights are discrete moduli. Pass a thread_context factory for the host's one-thread BLAS policy. The legacy sklearn Ridge/L-curve workflow stays in VitriFit.

Synthetic contracts in [test_relaxation.py](../../../tests/test_relaxation.py) and isolated examples in TOOLS.json cover the candidate APIs. Independent qualification is pending. No scientific validation or readiness is claimed.
