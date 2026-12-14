# Library — reusable scientific software components

A public, versioned collection of source references, extracted utilities, technical contracts and validation fixtures for scientific data analysis and visualization.

## Start here

- [Component catalog](CATALOG.md) and [machine-readable manifest](MANIFEST.json)
- [Agent instructions](AGENTS.md)
- [Development roadmap](ROADMAP.md)
- [Validation policy](VALIDATION.md)
- [SciPlotStudio source archive](sources/phong-sciplot/README.md)
- [Thuan electrochemistry and piezoionic reference](sources/thuan-electrochemistry/README.md)
- [Graph interaction geometry](components/graph-interaction/README.md)

## Initial state (2026-12-14)

- 16 upstream files archived with Git blob identity verified against a pinned public SciPlotStudio commit.
- 37 upstream source groups cataloged. Archive is a partial reference snapshot, not an installed application.
- One experimental, dependency-free graph geometry component; 30 isolated JavaScript assertions passed in the authoring environment. Node test script supplied, not yet run under Node or browser.
- No production-ready components yet. Scientific methods and complete GUI remain unvalidated.
- Thuan PHAM reference excerpts published with project-owner authorization; see the partial source record. No full HTML originals or production license are asserted.

## Layout

`sources/` immutable licensed upstream references; `components/` isolated adapted modules; `tests/` reproducible checks; `fixtures/` synthetic inputs; `examples/` runnable examples; `licenses/` license policy. No proprietary application code, private research data, secrets, or restricted sources.

Upstream SciPlotStudio is by Lê Hoài Phong, under MIT. This repository is independent; see [license policy](licenses/README.md). No blanket license is asserted for all future contributions.

## Tool retrieval

`python tools/find_tool.py --id CV-03` or `python tools/find_tool.py --id IMP-04` searches the unified manifest. 37 SciPlot groups and 25 Thuan groups are catalogued; the latter are partial references, not 25 runnable modules.

## External tool research (2026-12-14)

[External source catalog](research/EXTERNAL-CATALOG.md) · [Intake work packages and test scenarios](research/EXTERNAL-ROADMAP.md) · [Internal-source intake policy](research/INTERNAL-INTAKE.md).

13 source groups across 8 public upstream repositories indexed at exact commits. New experimental curve-picking component: [GI-PICK-01](components/graph-interaction/PICKING.md). No external dependency is yet approved for production.
