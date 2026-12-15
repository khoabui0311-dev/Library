# LIB-C01 — reviewed Peak/Area browser workflow (CORE)

Status: TESTED CANDIDATE for PM review, not merged or release-approved by CORE.

Base: `eeeca86cbc281a56084bdfe8d93e8bf5627e5552`. Claim: issue #1. The scoped UI and tests from `integration/peak-area-ui` were reused; its root changes were not merged. The existing ANA-PEAK-AREA-01 and ANA-PEAK-WORKSPACE-01 numerical and result contracts are unchanged.

## Usage

1. Open a workbook-backed source graph and select Analysis range. Drag over the measured interval; the existing selection endpoint returns a review proposal, not a fit.
2. Select Linear fit, Peak or Signed area. For Peak/Area explicitly choose positive or negative polarity and a baseline: Zero, Measured endpoints, or Measured anchors. For Measured anchors, enter distinct interior measured row IDs (comma-separated); endpoints are included in acquisition order. Invalid/out-of-range/duplicate/endpoint entries reject before execution. The server independently validates the exact proposal, row scope and method.
3. For Peak, optionally provide the measured peak row ID. An explicit Signed area run lists actual candidate row IDs and X intervals; subsequent Peak review can suggest those rows when the measured selection, view revision, baseline and polarity match. Suggestions are not a new numerical calculation. Changing any relevant identity invalidates them; the server always verifies the selected candidate. Without an explicit candidate-producing run, enter a known measured row ID or let the existing server accept only a unique peak.
4. Submit explicitly. Incomplete/masked/ambiguous acquisition selections cannot be acknowledged away for peak/area. The summary distinguishes increasing-X, acquisition and polarity-adjusted signed area, actual bounds, peak position/height/FWHM and warnings. I–E area is not automatically electrochemical charge.
5. The app opens the existing frozen result graph pair (fit/residual or baseline/corrected). Style edits and zoom only change presentation. Save/Restore uses the existing ProjectStore without solver replay.

## Evidence

```bash
node --check examples/analysis-ui.mjs
node --check examples/workspace-app.mjs
python -m pytest -q tests/test_lib_c01_browser.py tests/test_peak_ui_browser.py
python -m pytest -q tests/test_peak_workspace.py tests/test_analysis_workspace.py tests/test_project_store.py tests/test_workspace_app.py tests/test_workspace_app_browser.py tests/test_dual_axis_import.py tests/test_checkpoint_app.py tests/test_workspace_store.py
```

Actual results: 7 passed in 25.33 s (2 new C01 tests, 5 reused candidate tests); 63 passed in 57.50 s (existing regression). Two JS syntax checks passed. Four changed code/test blobs match the locally tested bytes. Runtime dependency files and eight baseline regression files match the pinned main blobs. Local reconstructed subset uses the exact verified prefix of the existing browser loader, not its two omitted test functions. See PEAK-UI-SOURCE.json. Actual browser gestures and Matplotlib with Python callback; separate HTTP tests; no native browser HTTP or full-checkout qualification.

New tests cover rejected anchor entries without API call, measured interior anchor selection, candidate hints and invalidation on polarity change, explicit peak selection at X=5, and mixed OLS/area project restoration after color edit and zoom with both numerical execution functions disabled. Frozen results and data hash remain unchanged; restored PNG matches the saved presentation and view ID changes. No scientific primitive changes or independent scientific approval.

## Boundaries and handover

No additional research sources, dependencies, root registry, roadmap, recipe, SCI code, or downstream changes. Baseline anchors and peak choice are row-ID based; graphical drag/shading/inset are not part of this candidate. Candidate hints and source-card summaries are transient; frozen data, results and graph presentation persist. No uncertainty estimation or automatic instrument conversion. SCI S01 independently reviews scientific contracts and limitations; PM reviews this PR and updates manifest/roadmap serially. C02 remains blocked until PM authorizes it. Do not self-merge.
