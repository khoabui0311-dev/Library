# ANA-WORKBOOK-UI-01 — unified interactive scientific workspace

The previously tested import/fit UI candidate is now merged with the scientific checkpoint UI. Preserve one shared graph renderer and analysis controller. Import, workbook row selection, point pick, reviewed fit, fit/residual views and presentation edits use existing APIs. No new numerical solver or graph engine.

```bash
python examples/workspace_app.py --templates /private/templates.json --checkpoint /private/project.json
# Open http://127.0.0.1:8767
```

Choose the local file, explicit CSV settings or XLSX sheet and rectangle, X/Y column indices, quantities and units. Import & plot. Select a row to highlight visible vertices. Pick row mode targets a selected series, including derived curves, and resolves exact source row identity. In Analysis range mode drag across measured graph, review the proposal and warnings, specify run ID and explicitly Run. Fit and residual graphs open as independent editable cards. Save/Restore stores graph documents, workbooks, frozen runs and view ownership via ProjectStore. Restore requires all graphs closed. Import and graph operations inhibit concurrent checkpoint actions. Source file bytes are not retained; archive originals separately. Use private paths outside public checkout.

## Test evidence

`python -m pytest -q tests/test_analysis_checkpoint_ui.py tests/test_analysis_ui_browser.py tests/test_workspace_app_browser.py tests/test_analysis_workspace_http.py tests/test_analysis_workspace.py tests/test_result_graph.py tests/test_import_fit.py tests/test_workbook_bridge.py`

47 passed in 21.83 s including 4 Chromium workflows (CSV fit, XLSX warning gate, original multi-graph regression, import→fit→save→close→restore→derived row pick). Actual Matplotlib previews and existing Python API, Chromium callback transport, separate real HTTP tests. The restore test disables run_linear during restore, compares exact result and PNG, checks fresh view ID and measured-source lineage. One test harness import path corrected before final passing run. Exact Git blob identities recorded in ANALYSIS-UI-SOURCE.json.

Limitations: explicit numeric two-column intake, read-only paged table, no automatic header/units inference; no native navigation verification, raw source archive, real instrument validation, full repository regression, independent reviewer, or consumer integration. Checkpoints retain frozen runs, not live views or undo history. This is a TESTED prototype, not READY or production-approved.

Next qualification: scientific peak/baseline/integration primitives, explicit row/branch selection; keep method and graph presentation separate. Do not copy this demo as a second app renderer.
