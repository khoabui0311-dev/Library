# Fix round 3

Base `586bcb1f`. Synthetic regressions reproduce the [#43 review](https://github.com/khoabui0311-dev/Library/pull/43#issuecomment-7839546424) and [#44 review](https://github.com/khoabui0311-dev/Library/pull/44#issuecomment-7839851956). Independent scientific review pending.

## A · #43 high priority

All seven initial cases in `tests/round3.test.mjs` failed before the changes and passed afterwards.

- FIXED · IO-H4. The v3 fixture loses 18 or 306 bytes and keeps 99 or 83 genuine records starting at 500 s. The declared module length must agree with the reported count, layout and record width.
- FIXED · IO-H1/H2/H3. Consecutive and terminal gaps retain the original dropped indices. Whole unit expressions must match. Unicode impedance labels block positional E/I fallback.
- FIXED · EIS-H2. The rank check runs even for finite diagonals. The 7-point series sum is 49.96742 ± 0.18506 Ω. Individual parameters are unresolved. Checked n=5…80. Fixed evaluation labels its zero separately.
- FIXED · membrane H1 and MB-H1. Draw 1959 is flagged. Prefixes retain SI case and unsupported prefixes raise an error.

The three new IO-R3 patches and the revised existing patches retain their archived original lines. Run `node tests/instrument-io.test.mjs` and `node tests/membrane.test.mjs` for source comparisons.
