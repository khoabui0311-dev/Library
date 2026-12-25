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
- Limit: for groups closer than about 1e-13 of the x range, just above the unchanged numerical rank refusal, the band
  can still be a few % off.

## B · Butler-Volmer fit of a pure resistor (F-PM-2)

Reproduced with the review's own draws (seed 20261218, 150 per cell): 5 of 900 pure resistors got a finite j0 with an R
up to 44 % wrong. All five already carried the flag `linear-regime`.

- FIXED · Below RT/nF the Butler-Volmer law is linear to first order, so with alpha and R both fitted only the sum of R and the kinetic
  resistance is determined. `polarizationFit` now withholds j0 in exactly that state through the existing
  `j0-undetermined` path: j0 NaN, R the sum, `j0Fit` and `Rfit` the unconstrained values. No threshold was added and no
  other model is selected.
- After: 0 of 900 finite j0, R within 0.5 %; 0 of 300 on fresh draws (seed 20261225).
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

## Next scientific package

DMA N1–N6 of Library #67: N1 repeated crossings on an exact row, N2 decimal hold limits, N3 reported slope range,
N4 duplicate IDs in the batch API, N5 the tracked `.pyc` file, N6 per-frequency windows on the page.
The LCE candidate (#65) stays separate and experimental.
