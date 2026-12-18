# LIB-C01-R1 — frozen result semantic integrity
Manual CORE implementation candidate; issue #9. Not independently accepted or released.

## Identity and scope

- Base main: `35ff213f7d7b2909668317ab40aca596c0c3831c`; tree `301f9bd042e767bcd48f6a574c7cf86939998c03`. Relative to authorized `944374b667faedd2f9dcdaa2576b252d5b07baba`, only AGENTS.md and ROADMAP.md changed.
- Branch: `work/lib-c01-r1`; original result_graph.py blob `afe04142b6eecba698c1a360ad47a89c9e84b230`.
- Candidate result_graph.py blob `f5e37ec7de6e5bb6010511ee7a1b805514786879`; new tests/test_lib_c01_r1.py blob `e1f71e6a217c580c7395bc8a89ef2f8c4f2fd924`.
- PR #6 independent evidence: head `f8c89dd38f1ff8917642f8192ab7bf30e2b03bde`; unchanged oracle tests/test_lib_s01_scientific_validation.py blob `b12898e3249e1e7efc52378e6e5de6f808409292`. NOT included in this branch.
- Source/contract: existing RESULT-GRAPH.md, IMPORT-FIT.md, PEAK-AREA.md, PEAK-WORKSPACE.md and PROJECT-STORE.md. Reuse existing workbook, reviewed selection, graph adapter, NumPy (existing dependency), renderer and checkpoint. No changes to scientific methods, scientific schema, persistence, browser, root registries or source inventory.

## Defect and remediation

Digest checks alone accepted inconsistent resealed summary scalar or unit records if the view's result digest was also replaced. The shared result-graph validation boundary now rejects inconsistent records before rendering, projecting/picking or checkpoint restore. It checks:

- Measured rows, receipt, source revision (allows later cosmetic revisions, refuses future receipt), stable run ID, dataset/series, units and role identity.
- Peak/area: mode and polarity; strict X direction, actual measured bounds, complete coverage; explicit zero/anchored baseline (unique measured endpoints and optional interior anchors), corrected-row subtraction, signed trapezoidal area from frozen corrected rows in increasing-X order, acquisition-direction and polarity-adjusted net integral. No clipping or absolute area.
- Peak metadata: maximal positive-in-polarity interior maxima/plateaus and their measured row order, selected candidate/position/height and nearest bracketing half-height crossings, width or null, overlap/plateau/truncation warnings; area-only has no selected peak.
- OLS: units from selected X and Y (including Y2), acknowledgement, row prediction/residual arithmetic, count, degrees of freedom, RSS; mean and centered normal equations verify stored coefficients without refitting. R-squared and SciPy v1 contract standard errors from measured variance and checked R-squared; constant Y, repeated X and selection warnings retained. No actual fit or peak/area entrypoint invocation; no modification of records or plots.

Numerical comparisons use relative tolerance 1e-10, no fixed absolute unit floor; where cancellation is expected, allow 64 binary64 eps times the local operand scale (e.g. sum of absolute trapezoids, centered covariance scale). R-squared uses an absolute 64 eps dimensionless allowance. Sample coordinates/bounds, nearest crossing coordinates (same frozen binary64 representation), coverage, row identities, unit strings and null structure use exact comparisons. Peak FWHM and height use native-unit relative comparisons; no physical unit conversion. Nonfinite/ill-conditioned arithmetic is refused. Very small numerical inconsistencies within tolerance are not detectable; near-perfect-fit uncertainty is limited by rounding of R-squared in the existing SciPy contract. Cross-platform floating-point and extreme-scale qualification remains necessary. Hashes are not signatures: this does not authenticate source files, engine/version strings, user intent/anchor choices or a fully coherent substituted record, nor prove scientific inference or experimental uncertainty.

## Reproduction and actual evidence

Environment: Linux x86_64, Python 3.12.16, NumPy 2.3.5, SciPy 1.17.0, Matplotlib 3.10.8 (Agg), openpyxl 3.1.5, pytest 9.2.0 (installed locally for test execution only). Native Git ls-remote failed with SSL certificate problem: self-signed certificate in certificate chain; no insecure override. Reconstructed pinned subset through GitHub connector, verifying each retrieved file with git hash-object against blob SHA (115 main files + one independent oracle). This is **verified subset + independent probe**, NOT full exact checkout. No tests edited/disabled; --runxfail intentionally executes the four original strict xfails, unchanged.

On the base, before any implementation, with independent oracle copied read-only:

```bash
python -m pytest -q --runxfail tests/test_lib_s01_scientific_validation.py -k resealed --tb=short
# 4 failed, 25 deselected: all DID NOT RAISE ValueError.
```

On an exact checkout with Git access, acquire the same oracle without merging PR #6:

```bash
git fetch origin work/lib-s01
git show f8c89dd38f1ff8917642f8192ab7bf30e2b03bde:tests/test_lib_s01_scientific_validation.py > tests/test_lib_s01_scientific_validation.py
git hash-object tests/test_lib_s01_scientific_validation.py
# b12898e3249e1e7efc52378e6e5de6f808409292

PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 MPLBACKEND=Agg python -m pytest -q --runxfail \
  tests/test_lib_c01_r1.py tests/test_lib_s01_scientific_validation.py \
  tests/test_result_graph.py tests/test_peak_area.py tests/test_import_fit.py \
  tests/test_workbook_bridge.py tests/test_peak_workspace.py tests/test_project_store.py \
  tests/test_analysis_workspace.py tests/test_analysis_workspace_http.py tests/test_workspace_app.py --tb=short
# 193 passed in 29.86 s in the reconstructed subset, including all 4 original probes.
# Remove the borrowed oracle from the local checkout afterwards; do not commit it.
```

63 new tests: tampered scalar/units/row identities/direction/peak candidates/anchors, a coordinated forged OLS line that satisfies the mean equation but violates the centered normal equation, valid irregular descending/negative/mixed/plateau/overlap/undefined FWHM and tiny/high-offset measurements, OLS repeated X/constant Y/missing/masked/reverse/near-perfect/zero covariance/high offset, Y2 units and stale receipt, mixed project save/restore and real Agg views with both method entrypoints and underlying solver functions forbidden. Existing regressions include real loopback HTTP. Final focused six-suite command (new tests, oracle, result_graph, peak_area, import_fit, workbook_bridge): 149 passed in 4.76 s.

Additional attempt on the earlier candidate with the same core checks plus tests/test_dual_axis_import.py yielded 192 passed, 5 setup errors (Chromium launcher missing /usr/lib/chromium/chromium; no usable local cached executable found). Backend Y2 unit regression added and passed in final suite. Browser tests unchanged; no native browser qualification claimed. No full repository regression, cross-platform or independent review claim. The four historical strict xfails must be executed with --runxfail until the independent reviewer separately reconciles the evidence-only PR #6; R1 does not edit it.

Next: SCI independent review at exact submitted head, then PM coordination of C01/R1/R2 and external exact checkout/native browser qualification gates. No merge, READY component certification, consumer transfer or release authorization.
