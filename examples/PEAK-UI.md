# ANA-PEAK-UI-01 — reviewed peak and signed-area UI

Reuse the existing range gesture, scientific workspace, peak_area method, shared renderer and project store. No new sources, numerical algorithms or runtime dependencies.

In a workbook-backed source graph, select Analysis range and drag across the desired X interval. Inspect the proposal and select Linear fit, Peak or Signed area. For Peak/Signed area explicitly choose Zero or Measured endpoints baseline and positive/negative polarity. If multiple peaks are found, specify a measured row ID within the reviewed range and submit again. Selection warnings, missing/masked rows and multiple acquisition runs block peak/area execution. The server independently validates the exact proposal, graph revision and selected rows.

The app displays actual bounds, acquisition direction, signed increasing-X area, signed acquisition area and polarity-adjusted area with product units. Peak mode also displays position (or a nonunique interval), signed height, FWHM (or undefined) and numerical warnings. It opens the method-specific frozen result views using the same workspace graph renderer. No analysis is run by changing the method, selecting a range, editing a result or zooming.

Five new Chromium tests and 37 regression tests passed across two runs (41 in 32.54 s, plus the fifth OLS compatibility test in 3.59 s). Both edited JS modules passed Node syntax checks and the three changed code/test blobs match. The existing browser harness calls the actual Python API object; native browser HTTP navigation remains unverified. Local source subset reconstructed; not a full repository run or independent review. See PEAK-UI-SOURCE.json.

Current UI intentionally limits anchors to the measured endpoints. Candidate row selection is textual, not an interactive peak picker. No area shading, FWHM annotation, instrument-specific charge/enthalpy inference, or automatic rehydration of source-card summary on reopening. Existing project persistence stores frozen result records and graphs. Keep TESTED, not READY.

Next: finish essential tangent/onset and annotation integration using already researched sources, then publication composition/export and qualification. Do not expand source catalog without owner approval.
