# ANA-WORKSPACE-01 — shared measured and result workspace

Experimental controller, not an application UI. Reuses GI-WORKSPACE-01, WB-IMPORT-01, ANA-OLS-01, ANA-RESULT-GRAPH-01 and the same History, template registry and Matplotlib renderer. `Workspace.add_many` registers graph pairs atomically; `document(cmd)` is a guarded defensive snapshot. Existing checkpoint method preserved.

## API

- `AnalysisWorkspace.import_plot(raw, format=..., dataset_id=..., graph_id=..., options=..., bindings=..., axes=None, title=...)`: explicit import mapping (see IMPORT-FIT.md), returns graph ID and import receipt. If axes absent, linear display limits only are padded from mapped values. Units remain explicit.
- `open(graph_id)`, `edit(command)`, `preview(command,dpi)`, `close(command)`: existing shared workspace lifecycle.
- `select(command)`: read-only workbook-backed range proposal including graph revision, view ID, data hash and exact row IDs. Result views reject scientific selection.
- `fit(command,reviewed,run_id=...,acknowledge_warnings=False)`: recomputes proposal, confirms exact receipt, runs existing OLS, preflights fit/residual graphs, registers both or neither. Duplicate run IDs reject; original graph and prior results remain unchanged.
- `workbook(command)`, `result(run_id)`: detached records.
- `pick(command,pick)`, `row(command,row_id)`: exact view/revision/data SHA and DPI required; use existing measured/derived role-aware resolution and projection. Rendered packets carry context and derived series roles.

Each graph has its own presentation history. Source zoom and cosmetic edits do not refit; stale reviews reject. A completed run uses the captured source document and workbook snapshot. Result graphs use independent display domains. The existing graph-only Store cannot restore workbook ownership or frozen runs, so bound analysis workspaces refuse graph-only checkpointing rather than discard provenance.

## Verification

`python -m pytest -q tests/test_analysis_workspace.py tests/test_result_graph.py tests/test_import_fit.py tests/test_workbook_bridge.py`

41 passed (9 new, 32 prior regressions) locally. Both CSV and XLSX flow through the actual shared renderer and fit/residual creation. Tests cover role-aware picking and row projection, style/undo parity, stale views, duplicate run/graph IDs, failed fit atomicity, scoped CV reverse branch, and checkpoint refusal. See ANALYSIS-WORKSPACE-SOURCE.json for exact dependency hashes. No HTTP or Chromium tests for this adapter yet. No downstream changes or production approval.

Next: connect these APIs to the existing multi-graph app (do not duplicate renderer/UI), import and table panel, reviewed Run action and row highlight. Then lineage-aware checkpoint with raw source archival and durable run records.

## Local HTTP extension

The existing `examples/workspace_app.py` now builds AnalysisWorkspace instead of the graph-only Workspace. Existing routes retained; POST `/import` takes `raw_base64` plus import_plot options, `/workbook` takes guarded graph identity, `/fit` takes `command`, `reviewed`, `run_id`, optional `acknowledge_warnings`, `/result` takes `run_id`, `/pick` takes `command`, `pick`, and `/row` takes `command`, `row_id`. Pick/row commands include current graph/view/revision, data SHA and DPI. Import and fit JSON are capped at 2 MiB; other routes retain 64 KiB cap. This is a local trusted-data prototype, not a public upload service.

Two real HTTP tests passed; the combined command `python -m pytest -q tests/test_analysis_workspace_http.py tests/test_analysis_workspace.py tests/test_result_graph.py tests/test_import_fit.py tests/test_workbook_bridge.py` passed 43 tests in 7.93 s. Browser UI unchanged, existing workspace app regression suite and Chromium not rerun here. Do not equate transport verification with a finished GUI.
