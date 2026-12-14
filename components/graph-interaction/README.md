# Graph interaction geometry — experimental

Dependency-free ES module adapted from the geometry principles in SciPlotStudio `app.js` (1055–1129) and `studio.py` (897–900). Read SOURCE.json and upstream MIT license. The archived original files remain unchanged.

API: axisValueAtFraction / axisFractionAtValue (linear or log, including reversed limits); imagePointToData / dataToImagePoint (independent axes); cssPointToImage (independent scale factors); mplExtentToImageBox (Matplotlib bottom-origin display pixels and crop in inches -> top-origin image pixels); hitTest (stable ID and priority, last wins on equal priority); dragExceeded (CSS-pixel threshold); anchorFromBox (relative axes coordinates, top-left anchor).

Axis spec: {min, max, scale:"linear"|"log"}; min/max mean values at fraction 0 and 1 and may descend. Box: [left,top,right,bottom] in image coordinates, except Matplotlib extent/crop arguments use [x0,y0,x1,y1] with bottom origin. Use correct y axis explicitly; no inferred axis. No rounding or clamping. An outside point may be returned with inside=false.

Run from repository root: `node tests/geometry.test.mjs`. Example: `node examples/graph-geometry.mjs`.

Limitations: no actual DOM hitboxes, mouse events, nearest curve, renderer, persistence, browser benchmarking or scientific fitting. This module is EXTRACTED with preliminary smoke evidence, NOT READY. The source group IDs are partial mappings, not claims that entire upstream functions were ported.
