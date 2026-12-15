# Figure Studio — complementary regression checks

The canonical example is `examples/figure_studio.py`, not a second renderer or a duplicate app. A concurrent implementation already provided the integrated vertical slice, so this follow-up retains it unchanged and adds a separately authored regression suite.

```bash
python examples/figure_studio.py
# open http://127.0.0.1:8766
python -m pytest -q tests/test_studio_canonical.py
```

5/5 tests passed (4 HTTP + 1 Chromium). Browser uses actual app HTML/JS and real gestures at DPR=2 with a test transport that sends requests to a real local HTTPServer; direct browser navigation still requires verification. The suite asserts direct Y2 tick editing after resize, double-click on measured curve, style changes, legend anchor geometry, undo/redo PNG parity, no-op/stale/redo branch semantics, source row selection, Escape cancellation, data hash invariance and HTTP scope rejection. Some coverage overlaps the original tests; this is complementary verification, not a new independent-review certification. See STUDIO-REGRESSION.json for exact code hashes.

Next: persist the graph document, add safe cosmetic format transfer and publication export from the same document, improve clipped curve picking and multi-graph routing. Keep downstream apps unchanged until separately approved.
