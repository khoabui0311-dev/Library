# GI-TRANSACTION-01 — presentation history and browser round trip

Experimental TESTED, not READY. Extends GI-DOC-DEMO-01 without replacing its renderer; uses GI-DOM-01 and GI-RENDER-01. Architecture reference: SciPlotStudio by Lê Hoài Phong, MIT; original archive unchanged. [Evidence](TRANSACTION-SOURCE.json).

## API
```python
from transactions import History
from figure_document import overlay_packet
history = History(doc)
packet = overlay_packet(history.document())
moved = history.apply({
    "graph_id": doc["id"], "base_revision": doc["revision"],
    "kind": "legend", "object_id": "legend", "panel_id": "panel-1",
    "anchor": {"x": .42, "y": .8}
}, overlay_packet)
undone = history.undo({"graph_id":doc["id"], "base_revision":moved["revision"]}, overlay_packet)
```
The existing render() return format remains compatible; overlay_packet() adds PNG and panel metadata expected by GI-DOM-01. The renderer honors explicit legend anchors (upper-left axes fraction, borderaxespad=0) and optional linewidth/linestyle. Each successful state change increments revision, including undo/redo. No-op and empty history return None. If rendering raises, do not advance state or history. New edit clears redo. Default history cap is 60 (local policy, configurable). Input document and exposed renderer copies are isolated; history stores only changed presentation values, not whole datasets.

Supported commands: title, axis-label, axis-domain (limits + linear/log scale, reversed limits allowed), series-label, series-color (hex), series-linewidth (0.1–10 pt), series-linestyle, legend. Legend coordinates bounded to [-1,2] per axis (prototype policy, not scientific rule). Series ID resolves at apply time; no add/reorder/delete. No scientific processing, source edits or implicit fitting.

## Runtime evidence
```bash
python -m pytest -q tests/test_transactions.py tests/test_browser_transactions.py tests/test_browser_overlay.py
```
21 passed in 14.91 s: 13 new Python tests, 1 new real Chromium integrated test, 7 existing browser overlay regression tests. Integrated browser test uses actual pointer gestures and GI-DOM-01 with Playwright exposed Python callback: drag legend entry -> one presentation command -> Matplotlib render -> display matching packet -> Undo -> Redo -> double-click Y2 label -> apply. Data SHA-256 unchanged throughout; undo/redo PNG equals the corresponding earlier PNG in the tested environment. Changed Git blobs match the tested local files. No claim of byte reproducibility across environments.

## Open gates
Browser test harness is not a deployed app or HTTP integration. Legacy HTTP demo unchanged, prior loopback smoke block not resolved; old tests not rerun here. History is in-memory, single-graph and single-threaded; copies still occur for renderer isolation, no memory benchmark. No full schema/security review, persistence, render scheduler, direct curve-editor form, template transfer, multi-panel transaction routing, source registry or independent review. Axis log masking remains existing renderer behavior; data arrays are not changed. Next wire validated history into HTTP demo and visible editors, implement per-graph request tokens and then copy/paste format and zoom.
