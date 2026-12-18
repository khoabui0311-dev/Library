# Fix round 1: review findings of the wave PRs

Branch `work/lib-fix-round1`, stacked on wave 16 (`work/lib-wave16-sciplot-export`). It answers the independent
reviews posted on PRs #24, #28, #29, #30, #31 and #32 (the list of findings is kept in `docs/REVIEW-BACKLOG.md` on
branch `work/lib-review-backlog`). All test data are synthetic.

## How defects inside VERBATIM blocks are fixed

A fix from outside the block (wrapper override) is not possible when the functions call each other inside the
module closure. Such defects are fixed in place as **recorded patches** (the backlog's open "option A/B" question,
decided for B):

```
  /* KPA PATCH ID { */
  ...new lines...
  /* } KPA PATCH ID was: ["original line", ...] */
```

- `tools/kpa_patch.py FILE ID OLD NEW` writes a patch; the original lines stay in the comment.
- `tests/kpa-patch.mjs` exports `unpatch()` (restores the originals) and `patchIds()`.
- The verbatim tests compare `unpatch(block)` with `sources/` byte for byte, so `sources/` stays the reference and
  every change to an upstream block is listed and reversible. Each test file asserts its list of patch ids last.
- Every patch was checked by removing it alone: the test file fails each time.

## Status

| Tool | Finding | Status |
|---|---|---|
| INSTRUMENT-IO-01 (#32) | IO-H1 incomplete rows, IO-H2 unknown units, IO-H4 .mpr end alignment, IO-M1 clock × unit, IO-M2 quoted CSV, IO-L1 dropped rows, IO-L2 sheet names | fixed (patches IO-*) |
| | EIS file detection in readInstrumentFile | fixed (wrapper) |
| | IO-L3 NaN written as an empty cell | documented in `limits` |
| MEMBRANE-01 (#31) | MB-H1 unit prefixes (MΩ/mΩ, mS/m, µS/m, kHz/MHz/mHz) | fixed (patches MB-H1*) |
| | MB-H2 silent sign flip | fixed (MB-H2*, warning instead) |
| | MB-H3 R and σ mixed in the plateau test | fixed (wrapper) |
| | MB-H4 / L1 AICc on different residuals | fixed (MB-H4) |
| | MB-M1 clock × unit | fixed (MB-M1*) |
| | MB-M2 / M1 invalid R, T ≤ 0 K, σ ≤ 0 | fixed (MB-M2*, wrapper) |
| | H1 resistance when the arc apex is above f_max | fixed (wrapper guard; 400-spectrum sweep, 0 unflagged > 5 %) |
| | L2 Arrays for exclude/manual, L3 spectrum integrity, L5 coverage | fixed |
| | L4 graphical estimator bias | documented in `limits` |
| EIS-01 (#28) | H1 degenerate local minima | fixed (wrapper: judged, restarted, flagged) |
| | EIS-H2 Rse = 0 for undetermined parameters | fixed (rank-aware covariance) |
| | M1 `use` by name, M2 all fixed, M3 malformed spectra / f ≤ 0 | fixed |
| | L1 fixed values, L2 dropped rows, L3 bad circuit → {error} | fixed |
| | L4 graphical bias, L5 parser renaming | documented in `limits` |
| CV-01 (#29) | CV-H1 missing current read as 0 A | fixed (wrapper) |
| | CV-M1 / L3 repeated indices and rates | fixed |
| | CV-M2 shares outside 0–100 % | fixed (flagged, not confirmed) |
| | M1 linear baseline near the vertex | fixed (zero baseline used and reported; checked with an independent CV simulator) |
| | M2 quasi-reversible bias, L1 Klingler–Kochi bias | documented in `limits` |
| | L2 v = Infinity | fixed |
| GCD-01 (#30) | GCD-H1 ESR with unequal currents / CC-CV | fixed (patch GCD-H1, wrapper esrFit) |
| | GCD-M1 Qth contract, GCD-M2 input checks | fixed (wrapper) |
| | GCD-M3 first charge marked incomplete | fixed (patches GCD-M3*) |
| | GCD-M4 CC-CV tail cut at 2 % | fixed (patch GCD-M4) |
| | L1 ocvFit T, L2 pseudo-OCV charge axis | fixed |
| Toolbox base (#24) | QA-24-02 core.py defects shipped as usable | fixed: the PR #17 commit (Issue #14 guards) is included unchanged, bundles regenerated |
| | QA-24-03 fit_xy coercion | fixed |
| | QA-24-06 generator name clashes | fixed (full module-scope bindings, import aliases, aliases in place; `tests/test_build_toolbox_clash.py`) |
| | QA-24-07 stale test references | fixed |
| | QA-24-04 SOURCE.json entries for the split modules | open (provenance files and MANIFEST: PM/owner) |
| | QA-24-05 references to CI files of #20 | open (merge order: #20 first) |

Upstream defects (Thuan PHAM's and Lê Hoài Phong's sources) are fixed here only; reporting them to the authors goes
through the repository owner.
