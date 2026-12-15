# GI-WORKSPACE-APP-01 — integrated local multi-graph demo

Experimental, TESTED in split transport/UI harness; not READY. Reuses Workspace, workspace views, shared scheduler, overlay, range tool, viewport, format transfer and template registry. Four synthetic graphs: DMA (dual Y), FTIR (reversed X), stress relaxation (log time), CV (nonmonotonic X).

## Run

From the full Library checkout, with Python and Matplotlib/NumPy/Pillow available:

```bash
python examples/workspace_app.py --templates /path/to/existing/local-directory/templates.json
```

Open http://127.0.0.1:8767/ on the same machine. On Windows choose an appropriate existing private directory for the registry path. `--port` changes the loopback port. Do not store user templates or experimental data in the public repo. Native browser navigation must still be checked on an unrestricted machine.

Use one card per graph. Edit mode allows double-clicking text labels and dragging legend; Zoom X and Analysis range own the horizontal range gesture. Reset view restores the domains at the time the card was opened. Undo/redo is graph-local. Copy format captures only anonymous color/linewidth/linestyle slots; Paste format asks for explicit target-series mapping. Save template appends a version with expected-version guard; Load template asks for exact revision and uses its digest. Preview is a read-only scheduler operation, never a durable edit. Graph view IDs and captured revisions remain attached to commands. Close and reopen retains graph state while the server is alive.

## Reproducible tests

```bash
python -m pytest -q tests/test_workspace_app.py tests/test_workspace_app_browser.py
```

12 passed in 11.91 s: 9 adapter/fixture tests, 1 actual Python Workspace API roundtrip, 1 actual local HTTP/Matplotlib integration test, 1 actual Chromium UI workflow test. The browser test requires Playwright and Chromium (set CHROMIUM_PATH if necessary). Optional WORKSPACE_SCREENSHOT writes an actual browser screenshot.

Native browser navigation was blocked in the environment. The Chromium test loads the real HTML and modules into about:blank and forwards fetch calls through a Python callback to the real API. The actual HTTP server is exercised separately, not through Chromium. An earlier browser HTTP-through-callback attempt timed out and is not counted. Initial missing-dependency skip was resolved by reconstructing and checking the exact Git blobs of all 13 runtime dependencies. All five new/changed remote code/test blobs match the final local run.

Browser workflow: open four cards, copy DMA style slot to FTIR, undo, drag zoom on reversed FTIR axis, reset, save template v1, load that version into relaxation with explicit mapping, select a CV range and receive multi-run warning without fitting, change DMA preview DPI, close/reopen FTIR with same revision and new view ID. All four scientific data hashes remained unchanged; no browser page errors. HTTP workflow checks static assets, open, label edit, preview, CV selection, graph isolation and stale edit rejection.

## Open gates

Graph persistence is RAM-only; templates are persistent separately. Single writer, loopback prototype only. No native browser HTTP pass, full regression, independent review, multi-tab recovery or performance validation. A lost or ambiguous mutating response blocks edits rather than automatically replaying a command; restart is currently required (which loses in-memory graph edits). Client disconnect handling does not retry server responses. No dedicated disconnect regression yet.

This UI does not yet include all single-graph editor features, direct curve style editor, 2D zoom, measured-point picking, real dataset import or workbook-backed selection receipts. Preserve the existing single-graph demo. Next: finish editor parity, durable graph snapshot and reload/resync, workbook linkage, full integrated regression and independent review. No downstream application changes or production approval.

## Analysis API extension

The existing server now uses ANA-WORKSPACE-01. It exposes explicit import, workbook, reviewed fit, result, pick and row endpoints (see [contract](../components/workbook/ANALYSIS-WORKSPACE.md)). Two new HTTP tests exercise the actual server, measured and result graphs, frozen results and malformed input/origin rejection. The existing browser frontend remains synthetic-first; import/fit/table UI is still pending. The 2 MiB JSON cap for import and fit is a prototype transport limit. The older evidence above applies to its original baseline; full prior browser regression has not been rerun on this change.

## Unified workbook and scientific checkpoint UI

[ANA-WORKBOOK-UI-01](ANALYSIS-UI.md) merges the prior import/fit UI candidate with the existing scientific checkpoint UI. 47 local tests passed, including 4 actual Chromium workflows via test transport. Save/restore retains frozen runs and graph-to-workbook lineage without solver replay; source raw bytes are not stored. Full native browser, real datasets and independent audit pending.
