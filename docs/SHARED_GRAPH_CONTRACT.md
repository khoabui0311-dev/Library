# One interactive graph system across KPA — owner requirement

All **workbook/quick plots**, **analysis plots** (input, transformed, fit, residual, result) and **Figure Studio** figures must use the same presentation and interaction component contracts. Do not implement an interactive editor only in Figure Studio or a static chart-only analysis screen. Each consumer adapts the dataset/analysis context; the renderer and editor are shared. This is a product requirement and library candidate, not an assertion that any downstream application has integrated it.

## Context and permissions

| Context | Shared tools | Additional behavior |
|---|---|---|
| Workbook / quick plot | direct axis/title/legend/series edits, cursor, selection, zoom, undo/redo | trace measured points to workbook and column/row IDs; editable plot configuration, never overwrite raw rows |
| Scientific analysis | same presentation tools | explicit source, branch, axis and method-specific selection; review proposal, run new versioned analysis only on explicit action; fit and residual curves carry result-run identity |
| Figure Studio / publication | same presentation tools | compose panels and export frozen result/dataset revisions; no implicit fit on export |

Do not label a derived/interpolated point as a measured row. Do not mix display coordinates (log, normalized, transformed) with scientific coordinates: consumers must bind axis quantities, units, transform identity, dataset and analysis revisions; selection is made in declared coordinates. A label change is not a unit conversion. View zoom, cosmetic changes, legend moves and export must never change fitting range, data selection, parameters, residuals or solver results. Scientific edits are a separate transaction and result revision, never part of cosmetic history. An analysis proposal is not permission to fit or exclude data. Preserve acquisition order, original row IDs and missing-value masks. A repeated X coordinate in CV can belong to distinct sweeps; do not infer cycle solely from X range. Inspect known axis/series identity and explicit scope first.

## GI-RANGE-01 — implemented experimental vertical slice

Use range-tool.mjs with GI-DOM-01 and GI-GEOMETRY-01; use analysis_selection.py against the graph document. No new rendering engine. Toolbar in the canonical example now switches between Edit/pick, Zoom X, and Analysis range with a series selector. A horizontal drag yields either an axis-domain presentation command (Undo/Redo) or a read-only analysis-range proposal with graph ID, revision, data hash, selected series and bounds. Analysis proposal returns acquisition-ordered measured row IDs, runs, missing Y row IDs and explicit warnings. Optional scope_row_ids narrows an explicitly selected branch; API only, not a branch picker yet. Always requires review; never calls solver. Range is inclusive in data coordinates, not restricted by displayed Y limits. Reversed/log X zoom preserves orientation. Escape cancels gesture, capture prevents drag/curve-edit conflict. Reject stale packet and invalid scope; reject multi-panel range commands until routing exists. Single-panel adapter, no derived/transform metadata yet. GI-VIEWPORT-01 remains the distinct full X/Y/Y2 rectangular zoom and reset helper; GI-RANGE-01 handles horizontal ranges and analysis intent only.

```bash
python examples/figure_studio.py
# open http://127.0.0.1:8766
node --test tests/range-tool.test.mjs
python -m pytest -q tests/test_analysis_selection.py tests/test_shared_graph.py tests/test_studio_canonical.py tests/test_renderer_bridge.py tests/test_demo_api.py
```

Local evidence: 3 Node tests + 28 Python/HTTP/Chromium tests (14 new Python tests including one real browser workflow, 14 existing regressions). Test-only transport forwards actual Chromium events to real local HTTP; native browser navigation unverified. Older tests/test_figure_studio.py harness import updated for compatibility but that suite was not run in this pass. Synthetic data only. No scientific fit, branch-selection GUI, numeric range alternative, multi-panel routing, export, persistence, real instrument validation or independent reviewer approval. Tested candidates, not production release.

## Next acceptance gates
- Apply this same component to a real workbook XY plot and a versioned analysis plot (CV/Dunn, EIS, stress relaxation); no duplicate renderer/editor.
- Implement review/confirm workflow with declared dataset/analysis revision, units, quantity, role, branch/cycle, transform and exact source rows. Derived result roles link to analysis run rather than pretend to be raw points.
- Distinguish fitting range, display viewport, annotation and integration bounds; explicit preview and confirmation; retain prior result until successful new analysis.
- Bidirectional graph ↔ workbook selection; multi-series and multi-panel identity and context-specific tools. Keyboard range control, cancellation and accessibility.
- Graph document persistence and cosmetic format transfer; export from same graph document. Test direct edits during analysis, not only in publication mode. No downstream modifications authorized by this library change.

## Workbook bridge candidate

[WB-SNAPSHOT-01 / WB-GRAPH-01](../components/workbook/README.md) implements a numeric dataset snapshot and explicit X/Y/Y2 bindings to the existing graph document. Actual Agg packet tests establish row-to-projection and measured vertex-to-row mapping, CV acquisition order, masks and selection provenance; the new workbook browser UI is not implemented. Confirmation yields a reviewed selection receipt, not an analysis run. 13 local tests passed. Consumer integration must still satisfy all prior acceptance gates.

## Confirmed generic linear fit candidate

[WB-IMPORT-01 / ANA-OLS-01](../components/workbook/IMPORT-FIT.md) adds explicit CSV/XLSX import and an OLS solver consuming reviewed selection receipts. CSV → existing Matplotlib graph → confirmed fit tested at API level; XLSX intake tested separately. 25 local tests passed including 13 workbook regressions. Fit/residual result roles are recorded but rendering, browser review/run actions, durable storage and consumer adoption remain open. No automatic fit from viewport edits.

## Frozen result graph adapter

[ANA-RESULT-GRAPH-01](../components/workbook/RESULT-GRAPH.md) establishes the API for fitted and residual views, using the existing renderer and distinct result/source identities. Actual render and label edits tested; the browser must route derived point picks through resolve_result_pick, not the legacy measured-row path. 32 combined tests passed. No new browser workflow or downstream integration yet.
