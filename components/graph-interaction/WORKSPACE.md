# GI-WORKSPACE-01 — Phase 3 multi-graph controller

Experimental TESTED, not READY. WP3.1 first backend slice. Reuses existing History, Figure Document renderer, Template Registry and analysis selection. No duplicate plotting engine. Existing workbook and analysis-bridge components remain unchanged.

## Usage

```python
from workspace import Workspace
from template_registry import Registry
w = Workspace(Registry("templates.json"))
w.add(dma_doc)
w.add(ftir_doc)
dma = w.open(dma_doc["id"])
ftir = w.open(ftir_doc["id"])
edited = w.edit({
    "graph_id": dma["graph_id"], "view_id": dma["view_id"],
    "base_revision": dma["revision"], "kind": "series-color",
    "object_id": "loss", "value": "#00aa00"
})
```

Every operation refers to the explicit graph ID, open-view UUID and exact base revision. Closing a graph releases the cached packet but retains its independent document/history in RAM. Reopening generates a fresh view ID; delayed commands from the previous view cannot be applied even if the document revision has not changed. No global active-graph state in backend. History and render-before-commit are reused. Renderer packet graph ID, revision, DPI and data hash must match, and JSON serialization must succeed before commit.

Preview is read-only and accepts only the exact current revision. Higher DPI preview does not change edit-render DPI. Caller must serialize all operations; do not invoke the renderer concurrently. Next attach GI-SCHEDULER-01 to this exact-revision provider, pair each ticket with the current view ID, and recheck ticket/view after decode before display. Never coalesce durable edits.

## Template and scientific selection

save_template takes the source graph view/revision and expected template version, returning a registry record and ephemeral source-to-slot mapping. paste-template command takes a target graph view/revision and value containing name, revision, sha256 and explicit target-to-slot mapping. Resolve that exact stored version, not latest. One paste is one History transaction. Raw style-template remains available for explicitly supplied transient formats. Graph data, labels, units and axis limits are not pasted. Current prototype does not persist a template-use receipt.

select takes the existing analysis-range proposal with graph ID, view ID, base revision, data SHA, panel, series and bounds. It returns read-only rows/warnings. Disconnected or nonmonotonic CV branches require review; explicit scope_row_ids can narrow the selection. No fitting.

## Runtime evidence

```bash
PYTHONPATH=components/graph-interaction python -m pytest -q tests/test_workspace.py
```

10 tests passed in 6.35 s on Linux with Matplotlib 3.10.8 Agg. Exact dependency copies verified by Git blob identity, and the two new remote blobs match the tested files. Actual existing renderer produces DMA dual-axis, FTIR reversed X, log-time stress relaxation and nonmonotonic CV PNG packets. Tests cover graph isolation, undo, close/reopen, stale view/revision, exact preview DPI, pinned cross-graph template transfer, digest rejection, read-only CV selection with branch warning, reversed-axis zoom, render mismatch rollback and defensive packet copies.

No Chromium, native HTTP, full regression suite or multi-window scheduler integration in this iteration. Graph persistence is not implemented (RAM only); registry persistence is separate. WB-SNAPSHOT-01/WB-GRAPH-01 not connected. Data hash is existing inline data fingerprint, not complete source authentication. No large-data performance benchmark or independent review. See [WORKSPACE-SOURCE.json](WORKSPACE-SOURCE.json).

## Next integration gates

WP3.2 multi-graph browser UI with one overlay/controller per graph; connect scheduler exact revision + view ID and atomic decoded image commit. WP3.3/4 explicit format mapping and named registry UI. WP3.5/6 range mode arbitration, zoom/reset and workbook-backed selection receipts. WP3.7 durable save/reopen with schema migration and recovery, then WP3.8 integrated browser and regression evidence. Do not mark READY or modify downstream apps until qualification.
