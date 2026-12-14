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
