# GI-STUDIO-DEMO-02 — interactive Figure Studio example

A narrow vertical slice for GI-P0-04/05, not a released application. Reuses the existing Matplotlib renderer, browser overlay, curve picking and transaction history. The legacy example remains unchanged. Synthetic DMA data only.

## Run locally
From the repository root in an environment with Python, Matplotlib, NumPy and Pillow:

```bash
python examples/figure_studio.py
```

Open http://127.0.0.1:8766/ in a browser on the same machine. The optional CLI port argument changes the port. No external service or network binding beyond loopback.

Double-click an axis label, title or legend entry to open an editor; double-click a curve near its projected geometry to select its style. The object dropdown is an alternative, including X/Y/Y2 range and linear/log scales. Drag a legend entry to move the legend; Undo/Redo restore presentation. A single click near a measured point reports its row ID. Apply commits one property; Cancel discards the draft. Commands carry stable IDs and base revision. Real data values and row order remain unchanged.

## Tests
```bash
python -m pytest -q tests/test_figure_studio.py tests/test_transactions.py tests/test_browser_transactions.py tests/test_browser_overlay.py
```

Requires pytest, Playwright, Chromium (CHROMIUM_PATH optional). 25 tests passed locally in 29.38 s: 3 new HTTP tests, 1 new real Chromium UI workflow, 21 prior transaction/overlay regressions. The UI workflow exercised seven revisions (drag, undo, redo, Y2 label, reversed logarithmic Y2 domain via dropdown, direct curve color, legend-entry linewidth) plus measured-point selection and canceled edit. Data SHA-256 remained unchanged. All four new Git blobs match the tested files.

Browser navigation was blocked by the environment's administrator policy. The UI test loaded the actual HTML/JS into an about:blank DOM and forwarded fetch via a test-only Python adapter to the real HTTP server. This verifies app UI behavior and actual HTTP transactions, but is not evidence that ordinary browser navigation or native HTTP module fetching passed. See [STUDIO-DEMO-SOURCE.json](STUDIO-DEMO-SOURCE.json).

## Open gates
Single synthetic graph, in-memory history, one property per edit, no production security or accessibility certification. Direct tick-region editor routing and line-style UI are implemented but not individually exercised in the new browser test. The next steps are normal browser navigation on an unrestricted local development machine, fair per-graph render scheduling, multi-graph isolation, plot zoom/rescale and format transfer; then persistence, multi-panel and publication integration. Do not mark READY.
