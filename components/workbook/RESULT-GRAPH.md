# ANA-RESULT-GRAPH-01 — frozen analysis result views

Reuse the existing graph document and Matplotlib renderer for fit and residual plots. The adapter does not invoke a solver. A completed run is linked to its exact workbook, selection receipt, dataset hash and result hash. Presentation edits never recalculate the result.

`build_result_graph(book, source, result, graph_id=..., view="fit" | "residual", axes=...)` returns a new independent graph document, with caller-declared display axes. Fit view contains measured observations plus fitted values at selected measured coordinates; residual view contains residual values. Unselected and masked vertices stay null, preserving acquisition order and gaps. No automatic extrapolation or bridging of excluded rows. Use distinct graph IDs for each view.

`render_result(book, source, result, graph)` validates scientific identity and renders the same Matplotlib image/geometry packet as other graph contexts. A result view has explicit role metadata. The legacy renderer calls vertex identifiers rowId; for derived series these are opaque derived IDs, not measured rows. Do not feed such packets to a legacy measured-row-only consumer. Use `resolve_result_pick(..., packet, pick)` for graph-to-workbook selection and `project_result_row(..., packet, row_id)` for the reverse link. A fitted or residual vertex references its original measured row without claiming to be an experimental observation. Reject stale render packets, incompatible source data, altered result values with an unchanged digest, unknown rows and segment-interior picks.

## Agent example

```python
# Use book, graph, result from the reviewed OLS workflow in IMPORT-FIT.md.
from result_graph import build_result_graph, render_result, project_result_row

fit = build_result_graph(book, graph, result, graph_id="fit-view", view="fit",
    axes=dict(x=dict(label="E (V)", limits=[0,4], scale="linear"),
              y=dict(label="I (mA)", limits=[0,10], scale="linear")))
packet = render_result(book, graph, result, fit)
vertices = project_result_row(book, graph, result, fit, packet, "record-3")
# Distinguish vertices by role and measured flag; use actual screen coordinates.
```

`python -m pytest -q tests/test_result_graph.py tests/test_import_fit.py tests/test_workbook_bridge.py`: 32 passed locally (7 new, 25 existing). Tested actual Agg render, label edits, derived/measured distinction, row-to-both mapping, stale/mutated records, masked gaps and explicitly scoped CV reverse sweep.

Next: wire the canonical shared browser editor to workbook, selection review and Run; display fit/residual views with role-aware pick routing and independent histories. API adapter only in this increment. No new browser test, durable result store, native UI or downstream app integration. Hashes are consistency checks, not signatures. See RESULT-GRAPH-SOURCE.json.
