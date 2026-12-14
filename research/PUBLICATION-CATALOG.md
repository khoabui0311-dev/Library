# Publication figure source review — 2026-12-14

Six external repositories, 11 asset groups at pinned commits. No bulk copying; only four SciencePlots style files and their MIT notice archived. All other sources indexed for reference/dependency evaluation.

| ID | Source | Action | Requirements |
|---|---|---|---|
| PUB01 | [garrettj403/SciencePlots: Base science rcParams](https://github.com/garrettj403/SciencePlots/blob/b9b16959570bd2fbc9ff5118bacc423c3bddd592/src/scienceplots/styles/science.mplstyle#L1) | ARCHIVE_REFERENCE | Inward ticks, line weights, serif math and palette; default LaTeX and tight crop not appropriate for offline exact-size export. |
| PUB02 | [garrettj403/SciencePlots: Nature-style preset](https://github.com/garrettj403/SciencePlots/blob/b9b16959570bd2fbc9ff5118bacc423c3bddd592/src/scienceplots/styles/journals/nature.mplstyle#L1) | ARCHIVE_REFERENCE | 7 pt type and 3.3 inch reference size; style is not proof of current journal compliance. |
| PUB03 | [garrettj403/SciencePlots: IEEE-style preset](https://github.com/garrettj403/SciencePlots/blob/b9b16959570bd2fbc9ff5118bacc423c3bddd592/src/scienceplots/styles/journals/ieee.mplstyle#L1) | ARCHIVE_REFERENCE | Combined line style/color cycle and 600 dpi figure setting; verify final size and target journal. |
| PUB04 | [garrettj403/SciencePlots: Offline mathtext preset](https://github.com/garrettj403/SciencePlots/blob/b9b16959570bd2fbc9ff5118bacc423c3bddd592/src/scienceplots/styles/misc/no-latex.mplstyle#L1) | ARCHIVE_REFERENCE | Disable external LaTeX; note this preset also changes serif/math fonts; do not blindly override chosen family. |
| PUB05 | [Phlya/adjustText: get_bboxes; iterate; adjust_text](https://github.com/Phlya/adjustText/blob/92b0397b5de118151b788d5fb35aa7272f32c0ce/adjustText/__init__.py#L66) | DEPENDENCY_CANDIDATE | Auto-label layout in display coordinates; freeze after final axes layout; use explicit bounded iterations and report residual overlaps; SciPlotStudio already references adjustText. |
| PUB06 | [btel/svg_utils: SVG; MplFigure; Text; Panel; Figure; tile](https://github.com/btel/svg_utils/blob/5b3e09008181965e3b8b168f4dcda39e8722c568/src/svgutils/compose.py#L101) | DEPENDENCY_CANDIDATE | Combine existing SVG panels with text/vector artwork; verify viewBox, physical size, clipping, unique IDs and safe parsing of untrusted SVG. |
| PUB07 | [ponnhide/patchworklib: inset; hstack; vstack; align_xlabels; align_ylabels](https://github.com/ponnhide/patchworklib/blob/8a1e9cb06c4c2ec36004c408e209f42c0e91469f/patchworklib/patchworklib.py#L1085) | REFERENCE_ONLY | GPL-3.0: use as design/benchmark reference; no code import into permissive toolkit without separate license review. |
| PUB08 | [callumrollo/cmcrameri: _load_cmaps; show_cmaps](https://github.com/callumrollo/cmcrameri/blob/5e4853d6ea536810965d900d512598aa4c706307/cmcrameri/cm.py#L73) | DEPENDENCY_CANDIDATE | Perceptual colormap registry; choose sequential/diverging/categorical map by data type; attribute original colormaps; verify grayscale and color-vision accessibility. |
| PUB09 | [Atilaac/journalfig: figsize; _pin_size; mosaic; panel_labels](https://github.com/Atilaac/journalfig/blob/596aed370c0d20b483cd68e147095d67f5a8dded/src/journalfig/_core.py#L250) | REFERENCE | Physical figure dimensions, nested panel layout and label placement; validate actual rendered figure. |
| PUB10 | [Atilaac/journalfig: fonts; check; save](https://github.com/Atilaac/journalfig/blob/596aed370c0d20b483cd68e147095d67f5a8dded/src/journalfig/_core.py#L766) | DEPENDENCY_CANDIDATE | Check machine-readable requirements: font fallback, linewidth, size, vector-heavy artists; full-canvas export; independently verify current journal rules. |
| PUB11 | [Atilaac/journalfig: Source; SOURCES; JournalSpec; SPECS](https://github.com/Atilaac/journalfig/blob/596aed370c0d20b483cd68e147095d67f5a8dded/src/journalfig/_specs.py#L46) | REFERENCE | Record publisher URL and retrieval date per rule; journal-specific differences; no guarantee of acceptance; verify official author guidance before submission. |

## License evidence
- [garrettj403/SciencePlots: MIT](https://github.com/garrettj403/SciencePlots/blob/b9b16959570bd2fbc9ff5118bacc423c3bddd592/LICENSE) — blob 2836bf3caa6bbe90069af47ae3a3d7f5e78e948d.
- [Phlya/adjustText: MIT](https://github.com/Phlya/adjustText/blob/92b0397b5de118151b788d5fb35aa7272f32c0ce/LICENSE) — blob c7292c7d330de8933fd29c6907c7fe4d6c6d67b1.
- [btel/svg_utils: MIT](https://github.com/btel/svg_utils/blob/5b3e09008181965e3b8b168f4dcda39e8722c568/LICENSE) — blob 3259b70b5415eeb5379609378312d5b2f395fabe.
- [ponnhide/patchworklib: GPL-3.0](https://github.com/ponnhide/patchworklib/blob/8a1e9cb06c4c2ec36004c408e209f42c0e91469f/LICENSE) — blob 94a9ed024d3859793618152ea559a168bbcbb5e2.
- [callumrollo/cmcrameri: MIT (colormaps and Python code; separate authors)](https://github.com/callumrollo/cmcrameri/blob/5e4853d6ea536810965d900d512598aa4c706307/LICENSE.txt) — blob fc6cda012534c6049f1e47b779113a1787973643.
- [Atilaac/journalfig: MIT](https://github.com/Atilaac/journalfig/blob/596aed370c0d20b483cd68e147095d67f5a8dded/LICENSE) — blob 44f0d25ee61dbd6d7422e62fd7f909bc76fbb10e.

## SciPlotStudio integration
Original sciplot.py 54–144 PALETTES, set_theme; 155–175 _palette; 199–240 _finish; 1649–1707 panel and _tag; 1719–1731 save. The theme mutates global rcParams and save uses tight bbox, which can change physical dimensions. Keep palette and mosaic concepts, isolate styles using rc_context, preserve full canvas and pinned scientific data. No implicit fitting or normalization during export.

## Journal requirements
journalfig contains dated publisher source URLs and machine checks; these are third-party interpretations. Verify the actual target journal's current official author instructions before marking any preset validated. No journal-specific compliance claims made by this research.
