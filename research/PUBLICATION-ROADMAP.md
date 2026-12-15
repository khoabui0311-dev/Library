# Publication Toolkit — implementation and validation roadmap

| WP | Source | Deliverable | Gate |
|---|---|---|---|
| P01 | SP19, PUB01–04 | Style presets with provenance, scoped rc_context, offline fonts | PUB-T01 |
| P02 | SP29–30, PUB09–10 | Exact physical canvas, validated mosaic, SVG live text | PUB-T02, PUB-T03; prototype PUB-CORE-01 tested for PNG/SVG only |
| P03 | PUB05 | Label placement adapter, freeze final geometry | PUB-T04 |
| P04 | PUB06–07 | Vector SVG assembly, aligned panels, inset layout; GPL reference only | PUB-T03, PUB-T05 |
| P05 | PUB08 | Perceptually appropriate color maps and consistent sample colors | PUB-T04 |
| P06 | PUB10–11 | Journal-specific checker: sourced versioned rules, font and file verification | PUB-T06 |
| P07 | SP32 | Reproducible figure manifest with data/analysis hashes and style version | PUB-T05 |

Tests:
- PUB-T01: style restoration after success/error, no LaTeX requirement, font fallback explicitly reported, no shared global state across independent figures.
- PUB-T02: 170x90 mm at 300 and 600 dpi, PNG/TIFF within one pixel, PDF page and SVG size within 0.1 mm; reject mismatch; test with global tight rcParam; no crop or clip accepted unnoticed.
- PUB-T03: rectangular mosaic spans, invalid disjoint spans rejected, layout ratios, panel letters, axis alignment, independent dual-axis and inset. Check clipping at final output dimensions.
- PUB-T04: dense labels overlap assessment, color-vision/grayscale evaluation, consistent sample mapping across panels, no scientific data modification, color map type explicit.
- PUB-T05: combine vectors without rasterizing unnecessarily, preserve text and unique SVG IDs, safe input parsing; repeat export from pinned inputs and manifest; no solver rerun.
- PUB-T06: independently retrieve current official target-journal specifications, date and cite them per rule; test font fallback, line width, sizes, resolution, accepted formats; distinguish draft preview and final artwork; machine checks cannot guarantee acceptance.

Current state: P02 preliminary prototype; all other WPs research only. No dependency installation or consumer integration authorized. No target-journal preset certified.

## Journal-focused extension (PUB12–PUB19)

Owner authorizes Library research, reuse where permitted, and behavioral reverse engineering where useful; no downstream app change or production release implied. Extend existing PUB-CORE-01 rather than creating duplicate engine.

1. **P08 — Source extraction:** inspect exact pinned implementation paths and symbols; record dependency graph and source/license blob hashes; classify each candidate as dependency, licensed adaptation, independent implementation, or hold. For unresolved/restrictive licenses, document observable behavior and author original implementation without copying expressive code. Preserve notices for permissive adaptations. Do not archive third-party fonts, artwork or confidential data without rights. No whole-repository mirroring by default.
2. **P09 — Journal registry:** start with Macromolecules, ACS Macro Letters, ACS AMI, Science, Science Advances, then Nature Materials, Nature Communications, Advanced Materials, AFM and Polymer. Separate journal, article type and submission stage; every rule has official URL, retrieval date, applicability, units, value/range and severity (required/recommended/unknown). Sources: https://researcher-resources.acs.org/publish/author_guidelines?coden=mamobx ; https://researcher-resources.acs.org/publish/author_guidelines?coden=aamick ; https://www.science.org/content/page/instructions-preparing-initial-manuscript . Do not treat initial-submission rules as final-artwork rules. Unknown rules remain unknown; conflicts block certification. Verify official sources before numeric presets are approved.
3. **P10 — Common figure contract:** immutable data/analysis IDs and hashes, panel IDs, axis bindings/units, selected series, transforms, physical canvas, layout and style, explicit legend and labels, journal profile version. Support log and twin axes, error bars, inset, mixed raster/vector and multi-panel figures. Style changes must not change scientific data or fits. Export through PUB-CORE-01; separate SVG/PDF/PNG/TIFF artifact checks.
4. **P11 — Preflight:** verify actual physical extent and raster dimensions, font substitution/embedding, linewidth, panel labels, clipping, overlap and safe SVG; distinguish FAIL/WARN/UNKNOWN/PASS per rule and machine vs manual check. Never claim publisher acceptance. Use independently verified ACS/Science width fixtures and negative fixtures for wrong size and font.
5. **P12 — Reproducible bundle:** original figure_spec.json, source_data.csv (or authorized references), render.py, figure files, preflight.json, QA.md, provenance.json with input/output hashes, runtime/dependencies and profile version. Rerender using pinned synthetic fixture; no implicit refit, rounding of raw scientific data, or network transmission. Treat generated illustrations separately from experimental data. 

### Agent dispatch
- Resolve tool ID: `python tools/find_tool.py --id PUB13 --json` (ACS styles), `PUB16` (reproducible bundles), `PUB12` (multi-panel), `PUB17` (schematics). Read prior PUB01–PUB11 and PUB-CORE-01 before adapting anything.
- Next deliverable: P08 source-level audit for PUB13, PUB12 and PUB16; then P09 registry and P11 preflight test fixtures. Independent review before VALIDATED/READY. No duplicate engines or unreviewed install scripts.
- Acceptance: existing PUB-T01–06 plus new PUB-T07 (profile version and stage selection, conflict/unknown rule fixtures), PUB-T08 (bundle hashes + rerender + data integrity), PUB-T09 (license provenance and dependency audit). Run existing regression tests before any consumer integration. Status: discovery only for new sources.

### P08 progress
[Source audit](PUBLICATION-SOURCE-AUDIT.md): selected priority source-level review and two verified partial archives completed. Next P09 and original P11 prototype; remaining source intake and dependency review still open. No runtime tests on newly archived source.

### P09/P11 progress — 2026-12-15
[PUB-PREFLIGHT-01](../components/publication/PREFLIGHT.md) tested prototype; three ACS manuscript profiles with official source references, Science blocked by cookie wall (UNKNOWN). Nine unit tests passed; remote code/test blobs match tested local files. P09 and P11 partial, no certification. Next: Science official rules, actual vector/artist/font QA, P10 contract, P12 bundle hashes, independent review.

### P10/P12 progress — 2026-12-15
[PUB-BUNDLE-01](../components/publication/BUNDLE.md) implements a limited contract, explicit CSV bindings, SHA-256 sealing/verification and SVG line rendering using PUB-CORE-01. Eleven local unit tests passed; remote blobs match. Partial P10/P12 only: strict schema, twin axes/mosaic, atomic bundle, renderer lock, integrated preflight and independent review remain open.
