# GI-WORKSPACE-VIEWS-01 — multi-graph preview integration (WP3.2)

Experimental TESTED component. Reuses GI-WORKSPACE-01, GI-SCHEDULER-01 and GI-DOM-01. No replacement renderer.

```js
import {createWorkspaceViews} from './workspace-views.mjs';
const manager = createWorkspaceViews((identity, dpi) => api.preview(identity, dpi));
// Each graph has its own existing attachOverlay controller.
await manager.mount(openedPacket, overlay);
await manager.preview(openedPacket.graph_id, 180);
// The caller sends one durable edit with its captured base revision and view ID.
const committed = await api.edit(command);
await manager.publishEdit(committed);
// After successful backend close:
manager.detach(openedPacket.graph_id);
```

The scheduler requests exact current document revision and view ID; graph ID, revision, DPI and data hash are checked. After actual image decode, the new optional guard argument to overlay.show is checked immediately before committing image and geometry. A newer preview, edit publication or detach invalidates an obsolete preview. Closing/reopening invalidates the scheduler state and overlay instance. Same-revision DPI requests remain distinct. The default show(next) call remains source-compatible.

Durable commands must be serialized separately, never put through the coalescing scheduler. The caller must retain the graph/view/base revision captured when the user made the edit, not rewrite it to the latest revision. Mount/detach manage local display, not backend lifetime. If backend edit succeeds but display fails, recover the committed revision with a fresh preview and block editing against stale displayed metadata until synchronized. Caller owns status/error UI and transport failure recovery. Scheduler still cannot cancel a hung render.

## Tests

```bash
PYTHONPATH=components/graph-interaction python -m pytest -q tests/test_workspace_views.py tests/test_workspace.py
```

14 passed in 14.69 s: 4 new Chromium integration tests and 10 prior workspace regression tests. Two actual Matplotlib graph views (DMA, FTIR) are displayed in Chromium DPR=2. Tests exercise independent double-click dispatch, legend drag and revision changes, separate DPI previews, closing/reopening with a delayed preview, supersession after native PNG decode, and edit invalidation of pending previews. Existing workspace tests cover four graph types. All three changed Git blobs match the tested files. The browser test loads local ES modules into about:blank and calls Python Workspace via Playwright; this is not a native HTTP browser application test. See WORKSPACE-VIEWS-SOURCE.json.

## Next
Build the actual local multi-graph application with explicit open/close and error handling; integrate editor/format mapping UI and registry; attach range/zoom/reset with gesture ownership; connect workbook selection provenance and durable graph persistence. Full regression and independent review remain open. No downstream app changes or production approval.
