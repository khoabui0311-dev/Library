# P08 source extraction audit — ACS / Science figure tools

Date: 2026-12-14. Scope: PUB12, PUB13, PUB16. Static review and byte-verified partial archives, not runtime/scientific validation.

## PUB13 — mphowardlab-mpl (BSD-3-Clause)

Pinned commit 596aa0c8184c6391ce23e79c8e2798d7849deeeb. Local archive [SOURCE.json](../sources/mphowardlab-mpl/SOURCE.json).
- stylelib/mphowardlab.mplstyle: base rcParams, sans-serif with Arial fallback, 10 pt base, 9 pt ticks, 8 pt legend, 1 pt lines/axes, inward ticks, ColorBrewer-derived cycle, 600 display DPI, tight save bounding box.
- stylelib/acs.mplstyle: 3.25 × 1.90 in (82.55 × 48.26 mm).
- stylelib/acs-tall.mplstyle: 3.25 × 3.38 in (82.55 × 85.852 mm).
- stylelib/acs-wide.mplstyle: 7 × 1.90 in (177.8 × 48.26 mm).
- install.py at upstream commit: installs style files into shared Matplotlib configuration by default. Do NOT run installer; use local files and scoped rc_context instead.
- All four style files and license archived unmodified; local Git blob IDs verified against source.
- Integration: reuse base styling selectively; separate target-journal width from style defaults, set full canvas explicitly, resolve actual fonts, choose export DPI per artwork type. These are historical style preferences, not certified ACS rules.

## PUB12 — cnsplots (BSD-3-Clause confirmed)

Pinned commit 117b02ba2a5f48f32e5200502979780b2b2cf1f6. LICENSE.md resolved; partial source archive [SOURCE.json](../sources/cnsplots/SOURCE.json).
| File / symbols | Lines | Reuse decision |
|---|---|---|
| _multipanels.py: _PanelGeometry, _PanelLayout, _layout_panels | 80–218 | Extractable geometry candidate: unique labels, parent references, cycle detection, recursive subtree bounds, row wrapping and placement. Validate oversize root/subtree, empty layout, gaps, non-overlap; reject impossible fixed journal widths rather than silently overflow. |
| _multipanels.py: _get_artist_bbox, _update_left_layout_metrics, _capture_linked_helper_axes, _on_draw, _calculate_layout | 532–776 | Adapt two-phase layout: measure real decorations, update layout with bounded redraw; check convergence, twinx, colorbars/inset, renderer/DPI changes; report residual clipping. |
| _multipanels.py: _create_or_update_figure, panel, get_axes, newline | 783–1163 | Reference flexible layout and stable axes identity; retain explicit axes bindings instead of current axes reliance. |
| _utils.py: figure, savefig, _get_export_bbox_inches | 343–620 | Explicit units and export bbox; validate finite DPI and preserve canvas/DPI. Full canvas must override global tight crop. Export should not silently mutate text fonts or data; compare before/after. |
| _utils.py: add_panel_label, get_palette_colors, apply_unicode_font | 692–934 | Candidate reference for labels, palette selection and glyph coverage; inspect function bodies before adaptation. |
| _svg.py: _save_svg, _correct_svg, _process_text_elements_lxml, _normalize_text_fonts, _flatten_groups | 46–296 | Candidate reference only pending deeper review: optional MuPDF subprocess, XML rewriting. Do not execute automatically or transform scientific marks; test text, transforms, clipping, unique IDs, external links and safe XML. |
Dependency boundary: _multipanels imports internal sizing/settings/setup/utils; _utils imports numpy, pandas, scipy, seaborn, num2tex, statannotations and statsmodels plus internal modules; _svg imports lxml and subprocess. These are not standalone modules. pyproject archived for dependency analysis. Prefer a small geometry extraction or an original narrow implementation over importing broad biological/statistical stack. Preserve BSD notice for adaptation. Do not call automatic significance annotation on polymer data without an explicitly selected statistical design.

## PUB16 — journal-figure-studio (license unresolved; no source copying)

Pinned commit 521139a3e46a8c86de1f902fdbabfc77de2126b3. Root LICENSE and LICENSE.md not found; no permission inferred. Reference only. Source paths and Git blob identities:
- [build_figure_bundle.py](https://github.com/panxiande/journal-figure-studio/blob/521139a3e46a8c86de1f902fdbabfc77de2126b3/journal-figure-studio/scripts/build_figure_bundle.py) blob 677c73fd2162abdd1e8fcc5af61fadc469c29bb4: contract -> validation -> rendering -> QA -> manifest; sequential subprocess calls. Manifest records paths, not content hashes. KPA should implement original typed workflow, require explicit evidence inputs, atomic output, relative paths and hashes; no execution of upstream scripts.
- [figure_layout.py](https://github.com/panxiande/journal-figure-studio/blob/521139a3e46a8c86de1f902fdbabfc77de2126b3/journal-figure-studio/scripts/figure_layout.py) blob 4981603fdfbb3e8bf96eca38c5779dc017c76323, lines 43–93: infer shape by archetype, choose generic widths. Static defect: wide multipanel defaults to 183 mm for unspecified journals including ACS; single nonwide defaults to 89 mm; not faithful to selected ACS/Science widths. Replace with explicit profile/stage/column selection.
- [validate_panel_contract.py](https://github.com/panxiande/journal-figure-studio/blob/521139a3e46a8c86de1f902fdbabfc77de2126b3/journal-figure-studio/scripts/validate_panel_contract.py) blob 5be7a2ef6969d515c927c98c6edfd08c4aaec7f4, symbol validate_contract lines 46–105; further semantic review pending.
- [generate_qa_report.py](https://github.com/panxiande/journal-figure-studio/blob/521139a3e46a8c86de1f902fdbabfc77de2126b3/journal-figure-studio/scripts/generate_qa_report.py) blob 2410996d792846bf942b988735efa0be6df62524, lines 28–83: checks SVG text presence, raster width-derived DPI, profile max width, declared formats and font. Static limitations: any SVG text node does not prove all text editable; raster height not used in effective DPI; selected column not validated; format declaration not proof of actual file; source data presence not integrity. KPA must check both dimensions, explicit column, actual outputs, per-artist font, hashes and source IDs. Unknown or absent evidence cannot PASS. No blanket submission approval.
- profile_rules.json at journal-figure-studio/assets/templates/profile_rules.json, blob 11a89a5828461df8388eecce3e35c1015893f72d: indexed only, not verified against publishers.

## Next implementation gates
1. P09: verify official publisher guidance per journal and stage; create versioned rule records with source, severity, applicability and units. Do not use any of the archived width values as verified rules.
2. P10: geometry-only contract; independent deterministic fixtures for nested rows, overwide panel, missing parent, cycle, long labels, dual axes and mixed panels. Compare input data hashes before/after render.
3. P11: preflight both physical axes, actual file type, effective raster DPI x/y, actual font, clipping, layout and column-specific size. Negative fixtures: Science single with double-column width, missing TIFF, only one SVG text node, wrong height with correct width, missing source data, changed data hash.
4. P12: original bundle manifest with SHA-256, source IDs, transform provenance and renderer version. Distinguish sample/synthetic evidence and real measurements. No generated evidence.

Status: P08 partial static source review for three priority candidates completed; no extracted runnable component, no install, no runtime test, no validated journal profile. Other PUB14–PUB15 and PUB17–PUB19 remain discovery.
