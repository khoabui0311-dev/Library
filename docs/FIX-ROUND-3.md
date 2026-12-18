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

## C · Added on top of A and B

Commits after `4215dc1` (branch `work/lib-fix-round3b`). Rule used: a finding the user cannot see or correct (a wrong
number, a hidden uncertainty, a value lost or written wrongly) is fixed with a regression test that fails before the fix;
a guess the user can see and correct in the app (a unit read from a header, a separator, an encoding, a selection of
points) is written in the tool's `limits`, and the app must show what was read and let the user choose. TOOLS.json
`usage` now says so.

- FIXED · R44-1 threshold. With Δχ² > 4, 7 of 340 pure-resistor fixtures (41 points, 0.5 % noise, Python
  `random.Random(seed)` as in the review) still returned a finite j0; the largest null value was 15.7. `J0_DCHI2 = 25`
  leaves none of 380 ohmic fixtures, keeps every identifiable control (Δχ² ≥ 4e5) and withholds 6 of 40 where the
  kinetic resistance is about 13 % of R. The design of B (ohmic null, nominal scale, current-envelope bound) is kept.
  Seeds 3 and 7 and the three null seeds with the largest statistic are pinned in `tests/piezo-bv-r44.json`.
- FIXED · R44-5 gaps. A hole of more than a quarter cycle in the lock-in window is refused.
- FIXED · R44-9. A BET window with fewer than 3 points is not admissible.
- FIXED · R44-10. `round(x, 2)` keeps a literal whole number of decimals (−15…15).
- FIXED · R44-11 additions. A missing non-numeric field (coup, model, levels) is refused instead of a TypeError; the
  converted parameters are checked (phi0 ≤ 1, h in [0, 1], Ω ≥ 0, E and k positive).
- FIXED · R44-15. Number fields follow `<input type=number>` (finite values only: no Infinity, 1e400, '+1', hex);
  reference values must be finite; `autosave_text()` writes the same strict JSON as `to_json()` (NaN/inf as null, lone
  surrogates escaped) instead of Infinity or a UnicodeEncodeError.
- FIXED · R44-18. An HFR that is not a finite number ≥ 0 is refused ('abc', Infinity); a potential unit other than V/mV
  on an E stability trace is refused.
- FIXED · #43 CV M1. The automatic zero baseline is used only where the forward current at the vertex is still at least
  30 % of the forward peak; the review's negative control keeps 0.56/0.44 V.
- FIXED · #43 M3 and membrane L3. A fixed EIS model needs data; membrane frequencies must be finite numbers.
- FIXED · #43 wording. Boolean guard wording narrowed to scalar and frequency arguments; `docs/REVIEW-BACKLOG.md` copied
  in so its references resolve.
- NOTED (user checks in the app) · R44-4 force mN/MN left out with a warning, 'P (xyz)' without one (PIEZO-01);
  R44-13 auto delimiter and BOM-less UTF-16 (SCIPLOT-SHEET-01); R44-14 load_table sniffing (SCIPLOT-01); #43 Trasatti
  repeated selection and comma text (CV-01). Each was checked on the current code.
- DEV TOOLING (not in a copied tool) · #43 QA-24-06 generator collision analysis (walrus defaults, conditional imports;
  no current bundle affected); R44-17 breadth of the sheet parity exemption.
- FIXED LATER · R44-16: `js_imports` reads a token stream (multiline, same-line and comment cases) and `unpatch_py`
  fails closed on nested, mismatched, duplicate and unclosed markers. Taken from branch `claude/gifted-rubin-fz4paa`
  (commit 482760c); tests in `tests/test_r44_16_build_guards.py` (14 of 23 fail on the previous code). The generated
  `toolbox/` is unchanged.
