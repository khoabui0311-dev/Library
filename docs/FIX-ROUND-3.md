# Fix round 3: findings of the independent reviews of fix rounds 1 and 2

Branch `claude/gifted-rubin-fz4paa`, stacked on fix round 2 (`work/lib-fix-round2` @ 586bcb1, PR #44, itself on PR #43).
It answers the Codex "CHANGES REQUIRED" reviews on PR #43 (findings 1–10) and PR #44 (findings R44-1 to R44-18).
The owner handed this work over directly ("Take fix round 3"). All test data are synthetic.

The rules of fix rounds 1 and 2 still apply:
- Wrapper fixes go outside VERBATIM blocks.
- Defects inside a VERBATIM block are fixed with recorded patches (`tools/kpa_patch.py`; `unpatch()` / `unpatch_py()` restore the upstream bytes).
- Ports are edited directly, and their deviations are listed in the module docstring.

Each finding is pinned by a test on the reviewer's own counterexample. Each commit's new tests were run against its parent commit: the counterexample tests failed there. The tests that passed on the parent are control cases, such as well-conditioned fits, delimiters the old sniffer already handled, and import forms the old regex already caught.

## Status

| Review | Finding | Tool | Status | Test |
|---|---|---|---|---|
| #43 | 1 · v3 .mpr start inside zero padding | INSTRUMENT-IO-01 | Fixed (patches IO-H4f, IO-H4e) | tests/instrument-io.test.mjs |
| #43 | 2 · incomplete row runs, whole unit token, typographic EIS headers | INSTRUMENT-IO-01 | Fixed (IO-H1b, IO-H1, IO-H2 bodies; wrapper `eisOf`) | tests/instrument-io.test.mjs |
| #43 | 3 · Rse from rank-aware covariance only sometimes | EIS-01 | Fixed: rank checked on every fit with free parameters; all-fixed gives Rse null | tests/eis.test.mjs |
| #43 | 4 · SI prefix case (m vs M), unknown prefix as 1 | MEMBRANE-01 | Fixed (MB-H1, MB-H1b, MB-H1c, new MB-H1e) | tests/membrane.test.mjs |
| #43 | 5 · R + CPE fallback not cross-checked | MEMBRANE-01 | Fixed: checked against the spike | tests/membrane.test.mjs |
| #43 | 6 · kinetics baseline switch without carryover | CV-01 | Fixed: needs a carryover of at least 0.1 | tests/cv.test.mjs |
| #43 | 7 · bundler misses walrus targets in defaults, annotations, bases; nested imports | toolbox | Fixed | tests/test_build_toolbox_clash.py |
| #43 | 8 · non-finite frequencies, Trasatti selections | MEMBRANE-01, CV-01 | Fixed | tests/membrane.test.mjs, tests/cv.test.mjs |
| #43 | 9 · lax numeric text | CV-01, GCD-01 | Fixed: strict, with a decimal option | tests/cv.test.mjs, tests/gcd.test.mjs |
| #43 | 10 · Booleans as numbers; unpinned backlog reference | KPA-NUMERIC core, docs | Fixed; references pinned to `work/lib-review-backlog @ 1038bb4c` | tests/test_fix_round3.py |
| #44 | R44-1–R44-5 · j0 bound, mixed clocks, analog/force units, cadence | PIEZO-01 | Fixed: full nuisance profile, solved bound, j0 withheld when undetermined | tests/piezo.test.mjs, tests/fixtures_review44_bv.json |
| #44 | R44-6 · numerical rank loss in fit_line | SCIPLOT-01 | Fixed: scaled-design singular values; ill-conditioned (eps·cond > 1e-6) refused | tests/test_sciplot_core.py |
| #44 | R44-7 · polynomial SE 33 % low | SCIPLOT-STUDIO-01 | Fixed: SE by triangular solves; ill-conditioned refused | tests/test_sciplot_studio.py |
| #44 | R44-8 · constant decimal PCA has variance | SCIPLOT-01 | Fixed: constant columns zeroed before centring | tests/test_sciplot_core.py |
| #44 | R44-9 · BET with NaN admissible | SCIPLOT-01 | Fixed | tests/test_sciplot_core.py |
| #44 | R44-10 · round(i, 2) TypeError | SCIPLOT-STUDIO-01 | Fixed: bounded integer literal; docstring separates refusal from NFKC | tests/test_sciplot_studio.py |
| #44 | R44-11 · missing parameters bypass validation | PZSIM-01 | Fixed: every field required, choices and SI ranges checked | tests/pzsim.test.mjs |
| #44 | R44-12 · null t/V usable after shift | PZSIM-01 | Fixed: finite pairs filtered before the arithmetic | tests/pzsim.test.mjs |
| #44 | R44-13 · quoted delimiter, BOM-less UTF-16 with Δε | SCIPLOT-SHEET-01 | Fixed; BOM-less claim narrowed in TOOLS.json | tests/test_sciplot_sheet.py |
| #44 | R44-14 · semicolon CSV escapes width check | SCIPLOT-01 | Fixed: header delimiter, `delimiter=`; padding documented | tests/test_sciplot_core.py |
| #44 | R44-15 · Infinity in fields, autosave not strict | SCIPLOT-PROJECT-01 | Fixed | tests/test_sciplot_project.py |
| #44 | R44-16 · js_imports and unpatch_py guards | toolbox, kpa_patch | Fixed: token-aware scan; markers fail closed | tests/test_fix_round3.py |
| #44 | R44-17 · parity exemption too broad | SCIPLOT-SHEET-01 tests | Fixed: per cell, or by counterfactual neutralisation | tests/test_sciplot_sheet.py |
| #44 | R44-18 · HFR 'abc'/Infinity, stability E units | ECHEM-BASIC-01 | Fixed | tests/echem-ui.test.mjs |

## Notes for the reviewer

- **R44-7 / R44-6, choice of refusal.** At x = 0, 0, 1e-12, 2e-12, 1, 1, the design's condition number is 9e11. Even triangular solves give SE(a0) only to 3e-5 relative (5.815850 against 5.815695), and a0 to 3e-4. So the fit is refused there, at eps·cond > 1e-6.
  - At d = 1e-9 (cond 9e8), the SE agrees with the rational covariance to 1e-8, and the fit is kept.
  - Fits with a large offset (Unix time) are unaffected, because the design is centred and scaled first.
- **R44-17, how an exemption is now earned:**
  - A one-cell operation (numFrom, isNumStr, parseCell) is excused only for the value its deviation predicts. For a zero group, upstream |v| = 1000 × port |v|, or the port has no number with dec '.'. For an underflow, the port keeps the text.
  - Any other operation is excused only when the same case, with its deviating tokens replaced by `7`, agrees exactly between JavaScript and Python.
  - `test_r44_17_exemption_is_per_cell_and_counterfactual` plants an unrelated mismatch beside a genuine exception and requires the comparison to fail.
- **R44-13, delimiter rule.** When nothing is found outside quotes (one quoted column such as `"1,5"`), the upstream choice is kept. This makes the deviation apply only when the text outside quotes names a different delimiter. The parity tests on about 17 000 generated inputs still pass.
- **Not covered here:** the composition findings F1–F3 of integration PR #45. They belong to that PR.

## Checks run

These were run in a container with Node 22 and Python 3 with numpy, scipy, matplotlib and Playwright 1.63 (Chromium at /opt/pw-browsers):
- `python3 -m pytest -q -p no:cacheprovider tests`, with PYTHONPATH set as in `tools/run_tests.sh`
- every `tests/*.mjs` and `tests/*.cjs` with Node
- `python3 tools/build_toolbox.py --check`

Results at the final commit of this round:
- pytest: 657 passed, 2 failed. The two failures are browser timeouts in `tests/test_studio_canonical.py::test_browser_dom_http` and `tests/test_workspace_views.py::test_two_overlays_drag_and_previews`. They fail the same way on the base commit 586bcb1 in this container, so they come from the environment and were not caused by this round.
- All 18 Node test scripts pass.
- The toolbox is up to date (23 files).
