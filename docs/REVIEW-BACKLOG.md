# Review backlog of the toolbox port (waves 1–9)

This list was written on 2026-12-17 from the reviews posted on PRs #24–#32: Claude Scientific QA and a
supplementary ChatGPT review. It is kept here while the SciPlot work goes first. Every finding has a reproduction
script in the PR comment that is cited.

## Owner decisions still open
- **How to fix defects inside the VERBATIM blocks of Thuan PHAM's code.** There are two options:
  - (A) keep each verbatim block unchanged and add a separate `KPA PATCH` block that overrides the faulty functions,
    with one test for each patch. This option is recommended.
  - (B) edit the verbatim block itself and record the diff.
- Mark EIS-01, CV-01, GCD-01, MEMBRANE-01 and INSTRUMENT-IO-01 `review` instead of `usable` until they are fixed.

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

## Next steps after the fixes
1. Self-audit PIEZO-01, SCIPLOT-01 and PZSIM-01 against the same classes of defect: units, null values, signs,
   array lengths and a silent "ok".
2. Validate against real files. This needs the owner's anonymised EC-Lab .mpr/.mpt files, a piezoionic recording and
   a membrane EIS spectrum.
3. Port the remaining P2/P3 parts of Thuan's UI:
   - performance summaries;
   - transient fits;
   - Faradaic efficiency and cell breakdown;
   - programmes and plateaus;
   - workbook export.
