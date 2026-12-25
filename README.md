# Library — tested scientific tools to copy into new apps

A public toolbox of tested, self-contained code for scientific data analysis and plotting. An agent building another
app takes a tool from here and copies it into that code base, without developing and testing it again. The Library
is not an app to run; its tests and CI exist so that a copied tool is already verified.

## Start here

1. Open [TOOLS.md](TOOLS.md) (or the machine-readable [TOOLS.json](TOOLS.json)) and pick a tool.
2. Copy that one file from [`toolbox/`](toolbox/) into your repository and keep its header (API, example, limits,
   license, sources).
3. Read the tool's **Limits** before relying on it. Where a tool guesses something from a file (a unit from a column
   header, a decimal or column separator, an encoding), the guess is only a suggestion: the app must show it and let
   the user confirm or change it.

## Status (2026-12-18)

- **23 tools** in `toolbox/`: 18 `usable`, 5 `experimental` (PUB-FIGURE-01, PUB-PREFLIGHT-01, KPA-OVERLAY-01,
  GI-GEOMETRY-01, GI-PICK-01). See [TOOLS.md](TOOLS.md) for what each status means.
- **Tests:** every tool's example runs on its own copy in CI, and the component suites pass
  (`tools/run_tests.sh`; CI: [`.github/workflows/tests.yml`](.github/workflows/tests.yml)).
- **Review:** three fix rounds closed the review findings that a user could not see or correct in an app; findings
  the user can see and correct are listed in each tool's `limits`. Records: [FIX-ROUND-1](docs/FIX-ROUND-1.md),
  [FIX-ROUND-2](docs/FIX-ROUND-2.md), [FIX-ROUND-3](docs/FIX-ROUND-3.md), [FIX-ROUND-4](docs/FIX-ROUND-4.md),
  [FIX-ROUND-5](docs/FIX-ROUND-5.md), [review backlog](docs/REVIEW-BACKLOG.md).
- **Not claimed:** independent validation for every scientific use, or production release. A new finding is fixed
  here (one branch, one PR with a test) and the regenerated file is copied again.

## Licenses

SciPlotStudio by Lê Hoài Phong is MIT; its license text travels in each SciPlot tool header. Thuan PHAM's code is used
with the author's permission, confirmed to the repository owner; no open-source license is asserted for it. Adapted
open-source snippets (MIT, Zlib) carry their notices in the tool header. See [licenses/README.md](licenses/README.md).
Public repository: synthetic data only, no secrets.

## Maintaining the Library

- Add or change a tool: see *For Library maintainers* in [TOOLS.md](TOOLS.md); regenerate with
  `python tools/build_toolbox.py` (CI runs `--check`).
- Run the tests: `pip install -r requirements-test.txt`, then `tools/run_tests.sh` (set `CHROMIUM_PATH` for the
  browser tests).
- Rules for agents: [AGENTS.md](AGENTS.md); current direction: top of [ROADMAP.md](ROADMAP.md).

## Further reading

- [Component catalog](CATALOG.md) and [machine-readable manifest](MANIFEST.json)
- [Agent instructions](AGENTS.md)
- [Development roadmap](ROADMAP.md)
- [Validation policy](VALIDATION.md)
- [SciPlotStudio source archive](sources/phong-sciplot/README.md)
- [Thuan electrochemistry and piezoionic reference](sources/thuan-electrochemistry/README.md)
- [Graph interaction geometry](components/graph-interaction/README.md)

## History (kept for provenance)

The sections below are the chronological record of how the Library was built. Statements of "experimental",
"not yet run" or "priority" in them describe the state at the time they were written; the current state is above.

**Current Figure Studio P0:** [Direct Matplotlib figure editing — renderer, hitboxes, drag and object editors](research/FIGURE-STUDIO-P0.md). This takes priority over further journal profile work; browser integration not yet demonstrated.

### Initial state (2026-12-14)

- 16 upstream files archived with Git blob identity verified against a pinned public SciPlotStudio commit.
- 37 upstream source groups cataloged. Archive is a partial reference snapshot, not an installed application.
- One experimental, dependency-free graph geometry component; 30 isolated JavaScript assertions passed in the authoring environment. Node test script supplied, not yet run under Node or browser.
- No production-ready components yet. Scientific methods and complete GUI remain unvalidated.
- Both Thuan PHAM HTML originals archived with project-owner authorization and verified Git blob hashes. See the full source record; no production license is asserted.

### Layout

`sources/` immutable licensed upstream references; `components/` isolated adapted modules; `tests/` reproducible checks; `fixtures/` synthetic inputs; `examples/` runnable examples; `licenses/` license policy. No proprietary application code, private research data, secrets, or restricted sources.

Upstream SciPlotStudio is by Lê Hoài Phong, under MIT. This repository is independent; see [license policy](licenses/README.md). No blanket license is asserted for all future contributions.

### Tool retrieval

`python tools/find_tool.py --id CV-03` or `python tools/find_tool.py --id IMP-04` searches the unified manifest. 37 SciPlot groups and 26 Thuan groups are catalogued; the latter map to 14 extracted reference modules and the immutable originals. These are not 26 validated production tools.

### External tool research (2026-12-14)

[External source catalog](research/EXTERNAL-CATALOG.md) · [Intake work packages and test scenarios](research/EXTERNAL-ROADMAP.md) · [Internal-source intake policy](research/INTERNAL-INTAKE.md).

13 source groups across 8 public upstream repositories indexed at exact commits. New experimental curve-picking component: [GI-PICK-01](components/graph-interaction/PICKING.md). No external dependency is yet approved for production.

### Full Thuan original archive

Both original HTML files are now byte-verified and available in [sources/thuan-electrochemistry/original](sources/thuan-electrochemistry/original). Use [module index](sources/thuan-electrochemistry/MODULE_INDEX.json) and [catalogue](sources/thuan-electrochemistry/CATALOG.md). Source availability does not imply scientific release approval.

### Publication figure research

[Publication catalog](research/PUBLICATION-CATALOG.md) · [Roadmap](research/PUBLICATION-ROADMAP.md) · [PUB-CORE-01 toolkit](components/publication/TOOLKIT.md). Fourteen external repositories, 19 publication asset groups (PUB01–PUB19), four archived SciencePlots presets. PUB12/PUB13 are partial byte-verified source archives; PUB16 is a static review only; PUB14–15/PUB17–19 are discovery references. Three actual Python unit tests passed (PNG/SVG dimensions, mosaic, style scope). Still experimental.

### Library v0.4 draft — agent-ready retrieval

[Agent tool workflow](docs/AGENT_TOOL_WORKFLOW.md) · [Thuan modules]( sources/thuan-electrochemistry/modules/README.md) · [Independent numerical core](components/electrochemistry/README.md) · [Plotting toolkit](components/plotting/README.md).

```bash
python tools/get_tool.py --wp WP3
python tools/get_tool.py --id EIS-03 --verify --bundle ./scratch/eis-reference
```

14 exact original ESM modules, 6 shared duplicates consolidated; 22 Node checks and 23 Python tests passed locally (including 3 retrieval tests on a real-source fixture). 63 collaborator source groups and 24 external reference groups. No production-ready claim; use individual method-specific validation gates. The prior graph and publication components remain intact.

[Source-level audit P08](research/PUBLICATION-SOURCE-AUDIT.md) · [ACS style archive](sources/mphowardlab-mpl/SOURCE.json) · [cnsplots archive](sources/cnsplots/SOURCE.json). Ten additional original files, all verified by Git blob identity; not runnable components.

### Polymer formulation and scientific validation research

[PolyLab source catalog](research/POLYLAB-CATALOG.md) — 12 pinned upstream reference groups (PL01–PL12) with source/license blob identities, adoption constraints and required tests. Retrieve with `python tools/get_tool.py --id PL01` or `python tools/get_tool.py --wp PL-WP6`. No production dependency approved. Additional discovery queue remains unpinned.

[PUB-PREFLIGHT-01](components/publication/PREFLIGHT.md): tested experimental ACS manuscript preflight; nine unit tests, three limited profiles. No production approval.

[PUB-BUNDLE-01](components/publication/BUNDLE.md): experimental figure contract and integrity bundle, 11 passing local tests, source/outputs SHA-256, SVG rerender through PUB-CORE-01. Not production ready.

[GI-RENDER-01](components/graph-interaction/RENDER-BRIDGE.md): experimental same-draw Matplotlib PNG and hitbox bridge, seven tests passed; [interactive source audit](research/FIGURE-STUDIO-SOURCE-AUDIT.md). Browser integration still open.

[GI-DOM-01](components/graph-interaction/DOM-OVERLAY.md): actual Chromium-tested interactive overlay for GI-RENDER-01 (7 tests), direct legend drag and double-click dispatch. Standalone DOM harness only; existing HTTP demo integration still open.

[GI-TRANSACTION-01](components/graph-interaction/TRANSACTIONS.md): presentation-only command history and real Chromium-to-Python-to-Matplotlib round trip. 21 tests in combined run (14 new, 7 regression). Not HTTP app integration or production release.

[GI-STUDIO-DEMO-02](examples/FIGURE-STUDIO.md): runnable local Figure Studio example with axis/curve editors, legend drag, undo/redo and point inspection. Combined 25 tests passed, including a real Chromium UI harness with HTTP adapter. Native browser navigation not verified; experimental.

[GI-SCHEDULER-01 / GI-VIEWPORT-01](components/graph-interaction/SCHEDULER-VIEWPORT.md): isolated fair preview scheduling and atomic multi-axis zoom/reset helpers. 15 Node + 28 Python/Chromium tests passed, including 25 regressions. Multi-window scheduler and DOM zoom UI integration remain open.

### Shared interactive graph contract

[All KPA graph contexts](docs/SHARED_GRAPH_CONTRACT.md): ordinary plotting, analysis and publication share the renderer/editor. GI-RANGE-01 adds explicit zoom vs read-only analysis-range proposals to the canonical Figure Studio demo. 3 Node + 28 Python/HTTP/Chromium tests passed locally; no scientific fit or downstream integration claimed.

[GI-FORMAT-01](components/graph-interaction/FORMAT-TRANSFER.md): tested style-only Copy/Paste Format backend, explicit series mapping and atomic undo/redo (19 focused tests); UI and persistent templates not yet implemented.

[GI-TEMPLATE-01](components/graph-interaction/TEMPLATE-REGISTRY.md): persistent versioned local line-style templates, anonymous slots and integrity checks; 37 focused tests including format regressions and actual Matplotlib callback. Single writer; no UI yet.

### Workbook to shared graph

[WB-SNAPSHOT-01 / WB-GRAPH-01](components/workbook/README.md): explicit numeric workbook snapshot, measured series binding, bidirectional row resolution and analysis selection receipt. 13 local tests passed using the existing Matplotlib renderer. No new workbook UI or solver yet.

[GI-WORKSPACE-01](components/graph-interaction/WORKSPACE.md): Phase 3 serialized multi-graph backend, independent histories, view identity, pinned style templates and analysis-range preview; 10 focused actual-renderer tests. No browser workspace or durable graph persistence yet.

### First numeric import-to-fit slice

[WB-IMPORT-01 / ANA-OLS-01](components/workbook/IMPORT-FIT.md): explicit CSV/XLSX intake and confirmed generic linear fit with units, standard errors and row-level provenance. 25 local tests (12 new, 13 workbook regressions); API candidate only, no new browser integration or production approval.

### Analysis result graph adapter

[ANA-RESULT-GRAPH-01](components/workbook/RESULT-GRAPH.md) — frozen fit/residual graph documents, actual shared Matplotlib rendering, role-aware row mapping and selection integrity; 7 new + 25 regression tests passed locally. Browser integration remains open.

[GI-WORKSPACE-VIEWS-01](components/graph-interaction/WORKSPACE-VIEWS.md): Phase 3 browser view coordinator, shared scheduler and guarded image decode; 14 focused tests including real two-graph Chromium integration. Standalone multi-graph application still open.

[GI-WORKSPACE-APP-01](examples/WORKSPACE-APP.md): experimental local four-graph app, explicit Copy/Paste Format and versioned templates, independent history, zoom and read-only analysis ranges. 12 focused tests passed; actual Chromium UI via Python callback and HTTP tested separately. Native browser HTTP loading and durable graph persistence remain open.

[GI-WORKSPACE-STORE-01](components/graph-interaction/WORKSPACE-STORE.md): versioned local graph checkpoints, renderer validation and atomic replacement; 22 focused tests including app regression. Explicit backend API, no save/restore UI yet.

[ANA-PROJECT-STORE-01](components/workbook/PROJECT-STORE.md): scientific project checkpoints with workbook and frozen result lineage; 22 focused tests including actual OLS/renderer roundtrip. Raw files external; UI merge pending.

[ANA-PROJECT-UI-01](examples/PROJECT-UI.md): unified scientific project Save/Restore controls backed by AnalysisWorkspace and ProjectStore. 49 focused tests across two runs; retains import/workbook/fit/result/pick/row API. Supersedes the graph-only checkpoint UI candidate; experimental, no independent release approval.

### Direct component retrieval and workflow recipes

[Recipe index](recipes/README.md): `python tools/get_component.py --id ANA-PROJECT-UI-01 --verify` or `python tools/get_component.py --recipe scientific-workspace --verify`. The resolver passed 9 temporary-Git-repository tests; direct ID and explicit recipe inventories include provenance/test paths and pinned checkout blob checks. Three initial recipes: scientific-workspace, publication-bundle and line-format. The full inventory has not been validated on a complete checkout in this iteration. No new scientific qualification or downstream release.

[ANA-DUAL-IMPORT-01](examples/DUAL-IMPORT.md): optional Y2 in existing CSV/XLSX import panel, explicit mapping, secondary-series provenance and checkpoint test. 27 focused tests passed. Reuses existing components only; scope limited to 14–15 December source research. No independent release approval.

[ANA-PEAK-WORKSPACE-01](components/workbook/PEAK-WORKSPACE.md): reviewed peak/area API, shared baseline/corrected graph views and mixed-method project checkpoints. 42 focused tests passed; no browser measurement controls or production approval yet.
