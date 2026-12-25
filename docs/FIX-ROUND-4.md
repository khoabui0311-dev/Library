# Fix round 4: numerical defects in shared tools

Base `c063f97`. Closes F-ORA-1, F-PM-1 and F-PM-2 of the
[#45 review](https://github.com/khoabui0311-dev/Library/pull/45#issuecomment-7850066964) and four defects the
Electrochemistry suite already guards against in the app but the Library did not. All data are synthetic; nothing here
is a validation on measured data. Independent numerical review pending.

## A · Fit curve and confidence band

Reference: ordinary least squares in exact rational arithmetic (`fractions`), written in the test and sharing no code
with the tools. The band drawn by Matplotlib is read back from the figure.

| Case | Before | After |
|---|---|---|
| SCIPLOT-PLOTS-01, `poly2`, x offset 300 or 2000 | band 27 % too narrow | matches the reference |
| same, x offset 1e4 | curve wrong, band 140 % too wide | matches |
| same, absolute time 1.7e9 s | band 220 % too wide | matches |
| two groups of nearly equal x, SCIPLOT-PLOTS-01 | 28 of 68 checks more than 0.1 % off | 0 of 68 (worst 0.02 %) |
| same, SCIPLOT-01 | zero, NaN or inflated band; curve correct | within 0.1 % |

- FIXED · F-PM-1 (`_fit_line`, patches PL-F1 and PL-F2). It fitted raw powers of x and formed a pseudo-inverse of
  XᵀX. It now fits centred and scaled x by QR, as `sciplot_core.fit_line` does.
- FIXED · F-ORA-1 (`sciplot_core.fit_line`). The covariance is no longer formed; the inverse triangular factor is
  propagated and its row norms give the standard error. Forming the covariance squares the condition number.
- Model, band definition and t quantile are unchanged. The band is the pointwise 95 % confidence interval of the fitted
  mean. No tool draws a prediction interval; the docstrings and limits now say so.
- Refused with a warning: fewer than 3 points, or fewer distinct x than parameters (upstream drew a minimum-norm curve).
  With no residual degree of freedom the curve is drawn without a band (upstream drew one of zero width).
- Copies: `kpa_sciplot.py`; `kpa_sciplot_plots.py` and the copies embedded in `kpa_sciplot_quick.py` and
  `kpa_sciplot_studio.py`. All agree to 1e-12. The studio's own series fits were already correct.
- FIXED · B2 of the [#68 review](https://github.com/khoabui0311-dev/Library/pull/68#issuecomment-8060612717). When x
  values almost coincide, a quadratic fit now carries the warning "nearly rank-deficient" in every copy. An earlier text
  here put the error at a few %; with 1 or 2 residual degrees of freedom it can be far larger (55 times in the review,
  about 250 times in its pinned example). The curve and band are still returned; do not use them.
  - Criterion: condition number of the centred and scaled design at or above 1/√ε = 6.7e7, reached when a group is
    narrower than roughly 1e-8 to 1e-7 of the range. The error of a least-squares solution contains a term in κ²ε, which reaches
    1 there. R's `lm`, whose band this is, drops columns as collinear at a similar tolerance (1e-7).
  - Check: 5168 random clusters with 1, 2 or 5 residual degrees of freedom against the exact reference. Without the
    warning the worst band error was 1e-7; every larger error carried it. The warning is cautious: many warned results
    between 1e-13 and 1e-8 are still accurate. A linear fit never reaches the limit.

## B · Butler-Volmer fit of a pure resistor (F-PM-2)

Reproduced with the review's own draws (seed 20261218, 150 per cell): 5 of 900 pure resistors got a finite j0 with an R
up to 44 % wrong. All five already carried the flag `linear-regime`.

- FIXED · Below RT/nF the Butler-Volmer law is linear to first order, so with alpha and R both fitted only the sum of R and the kinetic
  resistance is determined. `polarizationFit` now withholds j0 in exactly that state through the existing
  `j0-undetermined` path: j0 NaN, R the sum, `j0Fit` and `Rfit` the unconstrained values. No threshold was added and no
  other model is selected.
- FIXED · B1 of the #68 review. Four further pure resistors still got a finite j0 with `status: ok`. The equilibrium
  potential is interpolated between the two noisy points around zero current, and the ohmic reference inherited its
  error, so the kinetic model could win by absorbing it. The reference is now also fitted as a straight line with its
  own weighted intercept (same weights; slope 1/R when R is given). j0 is reported only when the kinetic fit beats that
  line too, by the two existing margins (Δχ² above 25 on the residual scale and 4 on the nominal scale). When it does not, R is the line's.
  The rejected numbers are named in the new field `unconstrained`.
  - The four cases give j0 NaN and R within 0.1 %.
  - New null draws, noise 0.4 % of i plus 0.1 % of the largest i: 0 of 5630 finite j0, R within 0.4 %. They cover n = 21 to
    249, both cell types, R or alpha given, and `lim: true` (414 draws, of them 26 at n ≥ 200). Largest Δχ² 21.9.
  - Kinetic controls, same data before and after: every fit with Rct/R 0.6 to 3 at ±0.06 to ±0.3 V, with R given, or with
    a limiting current is kept with an unchanged value. Withheld in addition: 1 of 16 at Rct/R 0.3 (its j0 was 15 % off)
    and 2 of 16 with alpha given at ±0.05 V.
- After (first set): 0 of 900 finite j0, R within 0.5 %; 0 of 300 on fresh draws (seed 20261225).
- Kept: cells whose overpotential exceeds RT/nF (Rct/R 1 and 3 over ±0.1 V, 16 of 16 each, same values), and fits with
  R given (16 of 16) or alpha given (0 of 450 pure resistors got a j0 there before the change).
- Cost: noise-free data in that range used to give the exact j0 and are now withheld; `j0Fit` still has it.
- The five cases are pinned in `tests/piezo-bv-fpm2.json`.

## C · App guards brought back to the Library

| Tool | Before | After |
|---|---|---|
| MEMBRANE-01 `membraneResistance` | method `arc` on a full arc (5 + 100 Ω) returned the intercept 5.0 Ω unflagged | same R, `flagged` with a warning |
| MEMBRANE-01 table units | `Zreal_kohm` read as Ω; Ω cm² and Ω cm read as Ω | kΩ read; area- or length-scaled units refused |
| CV-01 `dunn` | a given selection was confirmed at median R² 0.947 with `r2thr` 0.98 | confirmed only at or above `r2thr`, as the automatic selection |
| GCD-01 `selfDischargeSet` | n = 1 assumed for the crossover flux | without n: flux NaN and a warning |

## Checks

- `tests/test_fit_band_numerics.py` and `tests/round4.test.mjs` run every component and its toolbox copy. Both contain
  mutation checks: each old formula or condition, put back, must fail.
- The component without its recorded patches is still compared byte for byte with the archived upstream file.

## Consumers

- VitriFit vendors SCIPLOT-01 at the old blob but calls only `plot_bar`, `hist_edges` and `summary`: not affected.
- The Electrochemistry suite calls `polarizationFit` and will withhold j0 in the cases of B once it re-pins. It has its
  own guards for C, which stay valid. Its main branch copies MEMBRANE-01.
- PolyLab uses none of these tools. No app was re-pinned.

## Open: method choices for the owner

Not changed here, because each needs a decision on the method and not a correction.

- CV: peak definition, baseline and point spacing; the lower bound of quasi-reversible k0 and the ψ(ΔEp) range near
  212 mV; the wording of the most likely cause.
- GCD: charge of the switching interval; `stepStart` without rests; an IR drop below half the voltage step read as zero.
- ECHEM-BASIC: `ErevT` temperature limits, water phase and its value when E_tn is unknown; the current sign in `cell`.
- PIEZO: averaging in `shape`, the `modelPeak` label, the shortest event of `detectEvents`.
- MEMBRANE: from which residual a `fit` should be flagged (58 % is only noted today).
- VitriFit: identifiability of the dual KWW fit.

- PIEZO, found while checking B1 and not changed: with `lim: true`, a fast interface that really reaches a limiting current
  can still get a finite, far too low j0 without a warning (three-electrode, R 10 Ω, Rct/R 0.001, ±0.3 V: all 39 draws,
  more than 99 % low; also without noise). The data are not ohmic, so no straight line catches it. The fast reference keeps the
  limiting current of the kinetic fit instead of refitting it. The decision needed is which transport-limited reference
  to compare with. Until then, do not read j0 from a curve with a visible current plateau.

> Status December 2026: the points above were closed or made safe in [fix round 5](FIX-ROUND-5.md); its section G lists what is still yours to decide.

## Next scientific package

DMA N1–N6 of Library #67: N1 repeated crossings on an exact row, N2 decimal hold limits, N3 reported slope range,
N4 duplicate IDs in the batch API, N5 the tracked `.pyc` file, N6 per-frequency windows on the page.
The LCE candidate (#65) stays separate and experimental.
