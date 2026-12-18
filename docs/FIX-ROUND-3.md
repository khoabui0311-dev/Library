# Fix round 3

Base `586bcb1f`. Synthetic regressions reproduce the [#43 review](https://github.com/khoabui0311-dev/Library/pull/43#issuecomment-7839546424) and [#44 review](https://github.com/khoabui0311-dev/Library/pull/44#issuecomment-7839851956). Independent scientific review pending.

## A · #43 high priority

All seven initial cases in `tests/round3.test.mjs` failed before the changes and passed afterwards.

- FIXED · IO-H4. The v3 fixture loses 18 or 306 bytes and keeps 99 or 83 genuine records starting at 500 s. The declared module length must agree with the reported count, layout and record width.
- FIXED · IO-H1/H2/H3. Consecutive and terminal gaps retain the original dropped indices. Whole unit expressions must match. Unicode impedance labels block positional E/I fallback.
- FIXED · EIS-H2. The rank check runs even for finite diagonals. The 7-point series sum is 49.96742 ± 0.18506 Ω. Individual parameters are unresolved. Checked n=5…80. Fixed evaluation labels its zero separately.
- FIXED · membrane H1 and MB-H1. Draw 1959 is flagged. Prefixes retain SI case and unsupported prefixes raise an error.

The three new IO-R3 patches and the revised existing patches retain their archived original lines. Run `node tests/instrument-io.test.mjs` and `node tests/membrane.test.mjs` for source comparisons.

## B · #44 high priority

Six Node and four pytest cases failed before these changes and pass afterwards.

- FIXED · R44-1. Compare the fit with the weighted ohmic null, keeping the existing threshold of 4 and requiring improvement on both nominal and fitted residual scales. Seed 3 H now reports unresolved kinetics and 10.05405 Ω. Instead of freezing nuisance parameters to claim a profile interval, bound the absolute current by Ae × j0 × expm1(nF |U−Eeq|/RT). Passive voltage drops, splitting between two electrodes and transport limits can only lower this envelope. Each residual is bounded by the total allowed norm. The resulting necessary lower bound is intentionally loose, conditional on the fitted equilibrium and noise model, and has no confidence-level interpretation. H seed 7 gives 0.002095 A/cm², compatible with the independent 0.02740446 fit. This screen can withhold weak kinetics. It does not change solver estimates retained for diagnostics.
- FIXED · R44-2/3/5. Mixed numeric and clock times are converted before sorting. Missing rows are named. Analog units are checked as voltage. Lock-in cadence uses retained pairs in the fit window.
- FIXED · R44-6/7/8. Check numerical design rank, propagate the covariance factor before taking row norms and identify constant features before centering. The clustered quadratic SE agrees with rational OLS within 1e-4 relative.
- FIXED · R44-11/12. Validate complete form parameters and SI diffusion/mesh inputs. Drop invalid pairs before time arithmetic. The bench fixture recovers 30 instead of 29.58.
