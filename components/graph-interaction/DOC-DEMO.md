# Figure Studio P0 — document adapter and local integration demo

This candidate **reuses GI-RENDER-01** for rendering, GI-GEOMETRY-01 for coordinate conversion/hit testing, and GI-PICK-01 for measured-point selection. No duplicate renderer and no scientific recalculation. See [provenance](DOC-DEMO-SOURCE.json).

## Try on a development machine

From the repository root, with Python and Matplotlib, NumPy and Pillow installed:

```bash
python examples/figure_demo.py
```

Open http://127.0.0.1:8765 locally. Synthetic DMA: primary log storage modulus, independent linear right tan delta. Intended interaction: double-click axis label/title/legend text, apply a new label, click a measured point to inspect row identity. Render packets contain actual PNG, geometry, axes and data hash. Presentation edits create a new revision; stale commands return HTTP 409. Labels do not convert units. Do not expose this demonstration server publicly or use it for private data.

## Verified evidence

```bash
python -m pytest -q tests/test_renderer_bridge.py tests/test_demo_api.py
python tests/browser_renderer_smoke.py
```

9/9 Python tests passed: actual pixel dimensions at 80/120/240 DPI, visible ink in selected hitboxes, independent Y and Y2 mapping, reversed/nonmonotonic series, missing points, data hash invariance and HTTP edit/stale/static asset integration. Three dependencies match the Git blob identities recorded in DOC-DEMO-SOURCE.json. Browser smoke was blocked at localhost navigation with ERR_BLOCKED_BY_ADMINISTRATOR; real DOM interaction, resize and high-DPI remain unverified. Browser script retained for a permitted development environment.

GI-P0-01: render bridge available; integration adapter tested. GI-P0-02: candidate browser wiring present; end-to-end gate OPEN. GI-P0-03 through 06 remain open. No downstream changes or production approval. 
