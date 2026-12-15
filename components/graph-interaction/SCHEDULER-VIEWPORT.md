# GI-SCHEDULER-01 and GI-VIEWPORT-01

Experimental components for GI-P0-04/05, based on the architecture of SciPlotStudio by Lê Hoài Phong (MIT); original archive unchanged. See [SCHEDULER-VIEWPORT-SOURCE.json](SCHEDULER-VIEWPORT-SOURCE.json) for exact identities and test evidence.

## 1. Preview scheduling
```js
import {createRenderScheduler} from './render-scheduler.mjs';
const scheduler = createRenderScheduler(async ticket => {
  // Resolve the exact immutable document revision, not the current mutable graph.
  return renderPreview(ticket.graphId, ticket.revision, ticket.dpi);
});
scheduler.open('dma');
const result = await scheduler.request({graphId:'dma',revision:4,dpi:120});
if (result.status === 'ready') {
  const decoded = await decodePreview(result.packet);
  if (scheduler.isCurrent(result.ticket)) {
    // Must synchronously publish matching image and metadata, not await again.
    publish(decoded, result.packet);
  }
}
scheduler.close('dma');
```
One render at a time; per-graph latest pending request, with FIFO position retained when replacing it. Graph close invalidates old tickets even if the same ID is reopened. Same document revision at different DPI gets a new ticket. Results: ready, superseded, stale, closed, failed. Graph ID, revision and DPI must match the request. Failed current jobs do not stop the next queued graph. Do not send user edits, undo/redo, scientific fitting or other durable actions through this scheduler. It intentionally discards superseded previews. No hung-job timeout or actual cancellation; caller must ensure renderer resolves/rejects. The callback must not commit state itself. A future adapter must recheck the ticket after image decoding; simply calling the existing asynchronous overlay.show is insufficient for the full latest-request guarantee.

## 2. Viewport zoom and reset
```js
import {zoomDomains,originalDomains} from './viewport.mjs';
const domains = zoomDomains(packet.axes[0], startImagePoint, endImagePoint,
                            {scaleX:cssWidth/packet.width,scaleY:cssHeight/packet.height});
if(domains) send({graph_id:packet.graph_id,base_revision:packet.revision,
                  kind:'axis-domains',object_id:'panel-1',value:domains});
// Reset initial view: value = originalDomains(initialPacket.axes[0])
```
Image coordinates are top-left; actual panel geometry comes from GI-RENDER-01. The drag must begin within the panel, and its end is clamped. Minimum extent defaults to six CSS pixels in both directions. Each axis uses its own linear/log mapping, including reversed axes; no rounding or sorting by numeric value. All X/Y/Y2 domains are applied in a single transaction through the extended GI-TRANSACTION-01. A malformed axis rejects the entire edit. Partial axis-domain maps are supported. Undo/redo restore the whole prior viewport. Reset explicitly restores supplied initial limits and scale (not autoscale). Scientific values and row order remain unchanged.

## 3. Validation
```bash
node --test tests/test_render_scheduler.mjs tests/test_viewport.mjs
python -m pytest -q tests/test_zoom_transaction.py tests/test_transactions.py tests/test_figure_studio.py tests/test_browser_transactions.py tests/test_browser_overlay.py
```
15 Node tests passed (8 scheduler and 7 viewport) and 28 Python/Chromium tests passed (3 new atomic zoom transaction tests and 25 previous integration/regression cases) on 2026-12-15. Actual Matplotlib zoom/reset/undo/redo checked PNG equality in the same environment and unchanged data SHA-256. All six changed code/test Git blobs match the locally tested versions.

## Open integration gates
No actual multi-window scheduling, no DOM rubber-band gesture, no zoom toolbar or browser integration for these new modules. The existing browser tests are regression tests using the documented harness, not new multi-window/zoom UI evidence. Next: connect scheduler to immutable revision provider and atomic decode/commit adapter; add zoom-mode gesture arbitration, Escape/pointercancel, resize policy and reset button; run browser tests with multiple independent graphs. Then style copy/paste. Keep TESTED, not READY. No downstream application changes.
