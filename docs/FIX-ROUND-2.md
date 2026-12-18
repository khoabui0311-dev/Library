# Fix round 2: review findings of the wave PRs

Branch `work/lib-fix-round2`, stacked on fix round 1 (`work/lib-fix-round1`, PR #43). It answers the independent
reviews posted on PRs #25, #27, #33, #34, #35, #36, #37, #38, #39, #40, #41 and #42, and the open QA-24-04 item of
fix round 1. All test data are synthetic.

## How the fixes are made

- **Wrapper first.** Where the defect sits in the KPA code around a VERBATIM block, the wrapper is fixed: it checks
  the input, refuses what it cannot read, and reports a status or a warning instead of a confident wrong number.
- **Recorded patches** where the defect sits inside a VERBATIM block (the rule of fix round 1). `tools/kpa_patch.py`
  now also writes Python patches:

  ```
  # KPA PATCH ID {
  ...new lines...
  # } KPA PATCH ID was: ["original line", ...]
  ```

  `unpatch_py()` restores the original lines, so the fidelity tests still compare with `sources/` byte for byte, and
  each test file asserts its list of patch ids.
- **Ports** (`sciplot_core.py`, `sciplot_sheet.py`, `sciplot_project.py`) are edited directly. Each deviation from
  the upstream behaviour is listed in the module docstring, and the parity tests excuse exactly those inputs.
- **Documented** means the behaviour is kept (faithful to the source, or a method limit) and written in the tool's
  `limits` in `TOOLS.json`, mostly with a pinning test so a change is noticed.

## Status

| Tool | Finding | Status |
|---|---|---|
| Toolbox base (#24) | QA-24-04 SOURCE.json entries for the split modules | fixed (`split_modules` records in IMPORT-FIT and PEAK-AREA SOURCE.json) |
| Figure tools (#25) | QA-25-01 `save_exact` keeps every figure | fixed (`close=True` opt-in; test of 50 exports) |
| | QA-25-02 `overlay` accepts Booleans and text | fixed (refused; None kept as a gap) |
| | QA-25-03 JS guard sees only `import ` at line start | fixed (`js_imports()` finds static, re-export and dynamic imports; test over the whole source) |
| | QA-25-04 `usable` label vs canonical records | fixed (owner decision: the 5 tools are `experimental`; each copy starts with an `EXPERIMENTAL:` line; TOOLS.md defines the label) |
| ECHEM-BASIC-01 (#27) | L1 `iRCorrect` with a missing current, L2 `Ru = Infinity` | fixed (NaN at that point; finite Ru required) |
| | L3 negative C_dl in `ecsa` | fixed (refused) |
| | L4 negative reaction current at η | fixed (warning) |
| | L5 `noEly` dropped for ORR/H2O, CO2RR/H2, NO3RR/H2 | fixed |
| | L6 Tafel window width, swapped range, `rheEquation` sign text | swapped range: warning; the rest documented in `limits` |
| PIEZO-01 (#33) | PZ-H1 lock-in S without a load harmonic (1.8e13, Infinity) | fixed (wrapper: no S or phase unless M1 ≥ 5 SE and ≥ 4 samples per cycle; status `undefined`) |
| | PZ-H2 mPa read as MPa, µs as s, µε as a fraction | fixed (wrapper: case-aware unit table, unknown units refused, a load column left out for its unit is named) |
| | PZ-H3 timestamp resets sorted into interleaved blocks | fixed (refused with the rows; `order: 'sort'` opt-in returns the row map) |
| | PZ-M1 flat load log gives shift −5 s | fixed (status `undetermined`, shift NaN) |
| | PZ-M2 event timing biases τr (+7 % at 10 samples) | documented, with a warning from `detectEvents` and a pinning test (typed event times recover τr to 0.1 %) |
| | PZ-Q-H1 confident wrong j0 when the ohmic drop dominates | fixed (wrapper: profile test against j0 → ∞; j0 NaN with a lower bound, R at j0 → ∞, flags for α at a bound and the linear regime) |
| | PZ-Q-M1 Ru corrects peak potentials only | documented, flagged `ru-currents` in the result |
| | PZ-Q-M2 Klingler–Kochi bias +8 to +11 % | documented, flagged `kk-bias` in the result |
| | PZ-Q-L1 empty `se`, Q-L2 per-rate CV analysis overwritten, Q-L3 silent thinning | fixed (`se: null` + note; `pts` analysed and `peaks` raw; `decimated` warning, `nIn`) |
| SCIPLOT-01 (#34) | SP-H1..H3, SP-M1..M3, QA-M1..M3, QA-L1..L4 | fixed (port): fit on centred, scaled x with rank and dof checks; duplicate headers renamed; p outside [0, 1] dropped and counted; PCA degenerate input refused; histogram keeps the maximum; Tauc/BET admissibility flags; strict decoding with `encoding=`; ragged rows refused; 1e400 read as inf; Booleans not numeric |
| SciPlot plots (#36) | M1 current-unit spellings, M2 `cdl` with a Δj column, L1 hidden inductive Nyquist points, L2 unit without area, L3 `half='always'` | documented and pinned (the component stays byte-identical to upstream) |
| SciPlot Studio (#37) | H1 formula sandbox escape | fixed (patches ST-H1/H1b: AST whitelist, NFKC look-alikes refused) |
| | H2 offset x breaks the polynomial fits | fixed (patches ST-H2/H2b: centred QR, SVD rank check; exact rational oracle to x = 1.7e9) |
| | M1 silent text → NaN, L1 linear0 with x = 0, L2 blank groups dropped | fixed (patches ST-M1*, ST-L2) |
| SCIPLOT-SHEET-01 (#38) | SHEET-01 0,125 read as 125 | fixed (port; a zero integer part is never a thousands group) |
| | SHEET-02..05 multi-line quoted cells, UTF-16 without BOM, huge integers, underflow | fixed (port; deviations listed in the docstring) |
| SCIPLOT-PROJECT-01 (#39) | PROJ-01..07 | fixed (repaste refused after another step, unique text ids, formula errors as empty cells, strict JSON, JavaScript number grammar) |
| SCIPLOT-PROJECT-01 (#40) | WIN-01 right log axis, WIN-02 non-numeric fields, WIN-03 bad context action, WIN-05 Infinity/NaN text | fixed (patch ST-W1 for `y2scale`) |
| | WIN-04 | documented |
| PZSIM-01 (#35) | M1 form not validated, L1–L3 fit inputs | fixed (wrapper) |
| | L4–L6 discretisation bias, epsr in PNP mode, comma split of levels | documented |
| CV-01 / ECHEM-BASIC-01 (#41) | UI-01 `storagePerformance` ignores `unit` with `normalized: true` (×1000) | fixed (another unit is refused; the standard densities are documented) |
| | UI-02 silent fallbacks in the Electrolyzer API | fixed (`RangeError` for FE outside (0, 100], bad HFR, unknown voltage and time units) |
| | UI-03 six surviving wrapper mutants | fixed (new checks; all six, and two more for UI-02, are killed) |
| SCIPLOT-QUICK-01 (#42) | D1 number rule skipped on the pandas 3 str dtype, D4 BOM | fixed (patches QK-D1*, QK-D4) |
| | D2 `@@` quoting, D3 autosave length, D5 copy precision | documented |

Every recorded patch was checked by removing it alone: its test file fails each time. For #41 the reviewer's six
mutants and two more were applied one by one: `tests/echem-ui.test.mjs` fails on each.

## What was not done

- QA-24-05 (references to the CI files of #20): owner decision, merge #20 first; nothing changed here.
- No real instrument recordings were available: the fixes are checked against synthetic data, the modules' own
  generators and, where the reviews gave them, independent oracles (exact rational OLS, the reviewer's fixtures).
- Upstream defects (Thuan PHAM's and Lê Hoài Phong's sources) are fixed here only; reporting them to the authors goes
  through the repository owner.
