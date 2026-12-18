# Review backlog of the toolbox port (waves 1–16)

> Copied from branch `work/lib-review-backlog` at commit 1038bb4cd8fd2e40254b6746075ab9c7559edc27 (fix round 3),
> so that the references to this file in the components and TOOLS.json resolve on every branch. The two status
> sections below were updated on 2026-12-18; the findings are unchanged.

This list was written on 2026-12-17 from the reviews posted on PRs #24–#32: Claude Scientific QA and a
supplementary ChatGPT review. Every finding has a reproduction
script in the PR comment that is cited.

## Status (2026-12-18): closed
This backlog is kept as the record of the findings. All items below were handled in fix rounds 1–3
([FIX-ROUND-1](FIX-ROUND-1.md), [FIX-ROUND-2](FIX-ROUND-2.md), [FIX-ROUND-3](FIX-ROUND-3.md)), merged into `main`
through PR #45: a finding the user cannot see or correct was fixed with a regression test; a guess the user can see
and correct in an app is listed in the tool's `limits` in TOOLS.json.

## Owner decisions (taken)
- **Defects inside the VERBATIM blocks of Thuan PHAM's code:** option (A) was used. Each verbatim block stays
  unchanged and a separate recorded `KPA PATCH` block overrides the faulty code, with a test per patch; the tests
  also assert the list of patch IDs.
- **QA-25-04:** PUB-FIGURE-01, PUB-PREFLIGHT-01, KPA-OVERLAY-01, GI-GEOMETRY-01 and GI-PICK-01 are labelled
  `experimental`. EIS-01, CV-01, GCD-01, MEMBRANE-01 and INSTRUMENT-IO-01 stay `usable` now that their findings are
  fixed or listed in `limits`.
- **QA-24-05:** #20 was merged first.

## Review status
| PR | Tool | Verdict |
|---|---|---|
| #19, #20, #22 | infra, fixes | ACCEPT |
| #24 | toolbox base | CHANGES REQUIRED |
| #25 | figure tools | ACCEPT (4 LOW) |
| #27 | ECHEM-BASIC-01 | ACCEPT (6 LOW) |
| #28 | EIS-01 | CHANGES REQUIRED |
| #29 | CV-01 | CHANGES REQUIRED |
| #30 | GCD-01 | CHANGES REQUIRED |
| #31 | MEMBRANE-01 | CHANGES REQUIRED |
| #32 | INSTRUMENT-IO-01 | CHANGES REQUIRED |
| #33–#35 | PIEZO-01, SCIPLOT-01, PZSIM-01 | not reviewed yet |

## Findings to fix (in stack order)
### #24: toolbox base
- QA-24-02 (MEDIUM): `kpa_numeric.py` embeds the old `core.py`, which has the numeric guard defects of issue #14.
- QA-24-06 (MEDIUM): `build_toolbox.py` does not detect every name clash. Names bound by try/except, aliases and loops
  are missed.
- QA-24-03, -04, -05, -07 (LOW):
  - Boolean, string and complex inputs are accepted by OLS.
  - SOURCE.json has no entry for `ols.py` and `peak_measure.py`.
  - The docs still refer to the CI files of #20.
  - The validation labels cite a deleted test file.

### #28: EIS-01
- H1: noisy spectra of simple circuits converge to a local minimum (4 of 40 seeds) and no flag is raised.
  Fix: robust starts plus an explicit failure flag.
- H2: a singular covariance gives Rse = 0. Unknown covariance must not be shown as perfect precision.
- M1: `use` takes internal ids instead of element names (`use: ['R2']` returns R = 0).
- M2: a circuit whose parameters are all fixed crashes with a TypeError.
- M3: a spectrum with mismatched lengths is accepted, and `model()` accepts f ≤ 0.
- LOW:
  - fixed values ≤ 0 and n > 1 are silently fitted;
  - `spectrum()` drops rows without reporting them;
  - a bad circuit string throws a SyntaxError although the contract says `{error}`;
  - the accuracy of the graphical estimators is not documented;
  - the parser renames elements.

### #29: CV-01
- H1: null currents become 0 (Float64Array.from) and the fit is still reported as confirmed. In the reproduction k1
  comes out with the wrong sign.
- M1: repeated indices or scan rates get past the minimum-points rule; there must be at least 3 distinct rates.
- M2: opposing terms give percentages outside 0–100 % with no warning.

### #30: GCD-01
- H1: ESR divides by 2·I_nominal even when Iarr is given. It is +50 % off for unequal charge and discharge currents.
  Use the measured current step instead.
- M1: the precedence of Qth is unclear. Passing Qth directly gives util = NaN.
- M2: the length of Iarr is not validated, so rows come back with NaN values.
- L1: `ocvFit` ignores T and always uses 298.15 K.

### #31: MEMBRANE-01
- H1 (Claude QA): with `auto`, R is up to 3× too high when the arc apex lies above f_max, and `fit` can return
  6e21 Ω.
- H1 (ChatGPT): unit prefixes are read wrongly.
  - MΩ and Mohm are read as mΩ, an error of 10⁹.
  - mS/m and µS/m are read as S/m.
  - kHz is not scaled.
- H2: inductive spectra are sign-flipped.
- H3: plateau checks mix Ω with 1/σ.
- H4 (also Claude QA L1): with `weights: 'sd'` the AICc values of Arrhenius and VTF are computed on different SSR
  bases, which can reverse the model choice.
- M: hh:mm:ss times under a Time (h) header are multiplied by 3600.
- M: negative R and T ≤ 0 K are accepted.
- M: invalid resistances are dropped silently.
- LOW:
  - Sets are required where Arrays should also work;
  - spectrum integrity is not checked;
  - the test coverage has gaps.

### #32: INSTRUMENT-IO-01
- H1: one incomplete row in the middle of a block truncates the rest of the file without a warning (Instr.tableFrom).
- H2: unknown prefixes (pA, µV) default to the base SI unit.
- H3: EIS files get through as CV/GCD data by the unlabeled-pair fallback.
- M1: hh:mm:ss times are multiplied by 3600 (Instr.hms combined with unitFactor).
- M2: an all-quoted CSV is not read.

## Defects in Thuan PHAM's original code (to report to the author)
- Instr.unitFactor
- Instr.tableFrom
- Instr.hms with a unit
- Memb.fromTable (unit regex, sign guess)
- Memb.fitCustom (covariance)
- Memb.arrhenius (weighted SSR)
- GCD.cycleMetrics (ESR)
- Dunn input (null to 0)

The original app is affected by the same defects.

## Notes from waves 10–16 (SciPlot and Thuan UI layer), to handle in the fix round
These were found while porting. The tools keep the upstream behaviour (the parity tests pin it); each needs an owner
decision: report it upstream only, or also patch the Library copy (as a `KPA PATCH`, like option A above).

### Upstream SciPlotStudio defects and quirks (report to Lê Hoài Phong)
- SCIPLOT-STUDIO-01 (wave 11):
  - the xlabel and ylabel click boxes are off across their axis by the crop margin, about 9 px left and 7 px up at
    100 dpi, and more with a second axis;
  - `w`, `h` are rounded from the box while the PNG is truncated, so they can exceed the image by 1 px.
- SCIPLOT-SHEET-01 (wave 12):
  - a text cell in a numeric column stays text, but the column still counts as numeric at 80 % numbers;
  - a single cell such as `1,2e-3` is not read by the per-cell guess.
- SCIPLOT-PROJECT-01 (wave 13):
  - copy format, templates and `style_of` throw on a graph missing one of theme, font, fontsize, palette, size or
    frame.
- SCIPLOT-PROJECT-01 (wave 14):
  - after Apply in Plot Details, the dialog keeps editing the graph's own series and reference-line lists, so later
    edits change the graph with no undo step;
  - the context-menu Rescale, Copy image and Export act on the active graph, not on the graph that was clicked.
- SCIPLOT-PROJECT-01 (wave 16):
  - typing one character over a worksheet cell and pressing Enter at once saves nothing, because the typed character
    becomes the text compared in `startEdit`/`commitEdit`;
  - the autosave stops silently above 4.5 M characters, with no message to the user.
- SCIPLOT-QUICK-01 (wave 16, `docs/glue.py`):
  - with a wide table (`_melt`) the generated script adds `x` from the melt settings but the drawing does not, so a
    request without `x` fails with a TypeError;
  - the script imports `sciplot`, which is not the name of the toolbox file.

### Library-side items
- Two browser tests fail on the stacked branches (`test_studio_canonical::test_browser_dom_http`,
  `test_workspace_views::test_two_overlays_drag_and_previews`). They are fixed by #22 and must pass again after the
  merge.
- The stacked branches #24–#42 carry no CI workflow. Run the full suite once on `main` after the merges.
- The SP31 export helpers and the SCIPLOT-QUICK-01 glue have behaviour tests only, with no mutation check yet.
- The validation texts in TOOLS.json quote test counts by hand. They drift: a check could count them.

### Gap left open (not a defect)
- Thuan workbook export: the per-analysis sheet layouts of `buildWorkbook` (`gcdSheets`, `rfbSheets`, `ecSheets`,
  `mbSheets`, the CV-energy, Trasatti, Performance and Kinetics sheets and the Summary) are not ported. The file
  writer and the formats are (`exportSheets`, wave 15). A port needs the page's full GCD, RFB, EC, membrane and
  kinetics state (gcdCompute, GU/gu, cRef, gcdEquations, knSummary, knEquations…).

## Next steps after the fixes
1. Self-audit PIEZO-01, SCIPLOT-01 and PZSIM-01 against the same classes of defect: units, null values, signs,
   array lengths and a silent "ok".
2. Validate against real files. This needs the owner's anonymised EC-Lab .mpr/.mpt files, a piezoionic recording and
   a membrane EIS spectrum.
3. Thuan's UI layer was ported in wave 15 (performance, stability, Faradaic efficiency, electrolyzer, programmes,
   export formats); only the `buildWorkbook` sheet layouts remain (see above).
