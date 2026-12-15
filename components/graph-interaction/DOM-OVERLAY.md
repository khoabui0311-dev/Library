# GI-DOM-01 — browser-tested Matplotlib hitbox overlay

P0 scope: partial GI-P0-02 and GI-P0-03. Reuse actual GI-RENDER-01 preview packets and GI-GEOMETRY-01. Architecture based on SciPlotStudio by Lê Hoài Phong (MIT); original upstream unchanged. [Evidence](DOM-SOURCE.json).

## API and interaction
Create a position-relative stage, a block image with width 100% and no border/padding, and an absolute inset-zero overlay. Call:
```js
import {attachOverlay} from './overlay.mjs';
const controller = attachOverlay({
  stage, image, layer,
  onEdit(hit, packet) { /* open object-specific editor */ },
  onMove(command) { /* validate and apply typed presentation command */ },
  onSelect(hit, packet) { /* optional selection UI */ }
});
await controller.show(renderPacket);
```
Consumes the direct render_bridge.preview packet (base64 png, axes array, hits). Do not confuse this with the separately flattened figure_document.render packet; adapter integration is a separate task.

- Actual image rectangle -> image pixels -> priority hitTest. Double-click legend entry preserves entry identity; dragging the same entry resolves the containing legend.
- Pointer capture, 3 CSS-pixel drag threshold, dashed ghost, single move command on release. No callback during the drag. Escape, pointercancel and lostpointercapture discard the gesture. Clipped objects cannot be dragged because their true anchor is unknown.
- The move payload contains graph_id, base_revision, object_id, panel_id, kind and unrounded upper-left axes-fraction anchor. Renderer must use the same anchor convention (legend upper left, borderaxespad=0).
- show() validates hit IDs, predecodes image, checks dimensions, rejects older document revisions including a pending newer packet, and suppresses superseded decodes. Assigns image source and metadata in one JS task. Same-revision request ordering is still the caller's responsibility.
- editById() exposes an editor dispatch path for accessible buttons/menus. dispose() detaches listeners. Full accessible UI is not supplied.

## Browser evidence
```bash
python -m pytest -q tests/test_browser_overlay.py
```
Requires pytest, Playwright, local Chromium (CHROMIUM_PATH overrides /usr/bin/chromium), Matplotlib, Pillow and NumPy. Seven tests passed in 8.00 s on Chromium 144 with DPR=2. Actual browser DOM and pointer gestures; Python generates the PNG and hitboxes, with Matplotlib rendering the moved legend after the command. Test harness injects local modules into about:blank as data URLs rather than navigating to localhost. Tests cover double click after resize, keyboard dispatch, dragging from an entry, one callback at release, exact anchor within 0.01 axes fraction after rerender, Escape and sub-threshold moves, stale/invalid packet, concurrent decode order, and synthetic pointercancel.

## Open integration gates
Not wired to the existing HTTP demo or graph document store. No persistent edit transaction, undo/redo, actual axis editor, text drag test, direct curve pick integration, multi-window scheduler, mobile browser or full accessibility QA. Same-revision request token and resize-during-drag policy still open. Keep original synthetic HTTP demo and blocked browser smoke evidence unchanged. Next: adapt figure_document to direct packet shape or map its flattened metadata; implement validated legend anchor edit; wire controller, then run real app end-to-end where localhost permitted. Add undo/redo and per-graph request coordinator before production use.
