# GI-RENDER-01 — same-draw preview and hitbox bridge

Priority: GI-P0-01. State: TESTED prototype, not READY. Original narrow adaptation of the architecture in SciPlotStudio (Lê Hoài Phong, MIT, commit cde89d0d2f2ee3c50e449568f6ef6c90f54ad1ba, studio.py 897–983 and app.js 975–1177). Original archive unchanged.

## Why this adaptation
Upstream draws a figure, computes tight bbox, saves PNG with bbox_inches, and returns rounded bounding boxes. KPA obtains RGBA from the exact Agg draw used to measure artists, then applies the same integer-pixel crop to the image and hitboxes. No second savefig render. Dimensions come from the actual buffer, not rounded inches times DPI. Coordinates are top-left image pixels. Hitboxes are clipped to image bounds; the axes box is intentionally NOT clipped so data mapping remains correct after cropping. Full-canvas preview is default; optional crop is explicitly supplied in full-image pixels, not inferred.

## API
```python
from render_bridge import preview
packet = preview(fig, "graph-1", 3,
                 [("panel-A", ax, ax2)],
                 [("legend-A", "panel-A", "legend", legend, 3),
                  ("entry-sample-1", "panel-A", "legend_entry",
                   legend.get_texts()[0], 4)])
```
Caller registers actual artists and stable identities; no automatic inference of which legend entry corresponds to which series. For each panel the bridge identifies plot, tick labels, axis labels and title, with independent x/y/y2 limits and scale. Explicit registration is used for legend, individual legend entries and annotations. Packet includes version, graph_id, revision, width, height, crop, base64 PNG, axes and hits. Use GI-GEOMETRY-01 for coordinate transforms and priority hit selection. Browser adapter still needs actual image rectangle, image load/decode verification and stale packet rejection. For curve selection use GI-PICK-01 with projected geometry, not whole-line rectangular hitboxes. Do not treat arbitrary artist bounding boxes as precise paths.

## Validation
```bash
PYTHONPATH=components/graph-interaction python -m unittest discover -s tests -p test_render_bridge.py -v
```
7 local unit tests passed (Python 3.13.5, Matplotlib 3.10.8 Agg, Pillow 12.3.0). Actual PNG size, required artist IDs, reversed X and independent log Y2 versus Matplotlib transData, exact crop pixel equality, data and original canvas preservation, invalid crop, duplicate identity, multiple panels. Code and test Git blobs read back from main match tested files.

## Limits
No DOM or browser event dispatch, no actual curve path export, no drag command application, no render queue, no automated legend binding, no automatic tight crop, no PDF/SVG/export integration or browser visual QA yet. Only rectilinear linear/log axes and coincident shared-X twin axes. Tick boxes cover visible text extents, not a full axis spine or tick region. Caller must ensure artist-to-panel association and globally stable IDs, and must not mutate a figure concurrently. Draw can update layout/ticks; restoring original canvas is not a guarantee of zero presentation state mutation. No independent review. Unsupported or malformed cases beyond these tests need further validation. No scientific analysis or data conversion.
