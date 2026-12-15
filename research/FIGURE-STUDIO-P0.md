# Figure Studio — P0 interactive editing (owner priority)

User direction 2026-12-15: direct interaction with the actual Matplotlib-rendered figure, following SciPlotStudio's renderer + hitbox overlay design, is the highest priority of Figure Studio. Journal presets, preflight and bundle extensions are secondary until a usable interactive vertical slice is demonstrated. This is a Library priority, not authorization to change consumer repositories or declare production readiness.

## Core architecture
One graph document is the presentation source of truth; scientific dataset and analysis revisions are immutable references. Python renders the figure and obtains artist bounds from the same renderer/crop/DPI, returning one atomic preview packet (image bytes or URL, actual decoded image size, graph ID, document/render revision, panel/axis metadata, stable hit IDs, object IDs, bbox and z-priority). JS places overlays over the actual image using its content rectangle, independent x/y CSS scale, pointer coordinates and device-pixel ratio where applicable. No duplicated chart styling in JS. On edits, JS sends typed presentation commands referencing stable IDs and base revision; Python re-renders from the updated graph document. Ignore stale render results. Export from the same graph document through PUB-CORE-01; preview crop and publication canvas are explicit, distinct modes.

## Reuse first: exact archived sources
SciPlotStudio by Lê Hoài Phong, MIT, pinned cde89d0d2f2ee3c50e449568f6ef6c90f54ad1ba. Use MANIFEST and original archive for exact blob identities.
| Source group | Existing source | Use |
|---|---|---|
| SP09 | studio.py 897–983: _bbox_img, _union, render_graph | Python renderer metadata and artist bounds |
| SP10–11 | app.js 1055–1084: drawHits, hitAt, localXY, pxToData, graphHover | overlay, picking, coordinate display |
| SP12–13 | app.js 1085–1148: graphMouseDown, startDrag, startRubber | drag ghost, commit once, rubber-band zoom |
| SP14 | app.js 991–1053: zoom and renderGraph | responsive preview and revision handling |
| SP15–17 | app.js 1149–1172, 1208–1478: double-click/context and object dialogs | object-specific edit dispatch and draft/apply/cancel |
| SP18–19, SP21, SP30 | plotDetails, styleOf/applyStyle, legend/text rendering, export_graph | curve style, format transfer, annotation positions and export |
| GI-GEOMETRY-01 / GI-PICK-01 | components/graph-interaction/geometry.mjs, curve-picking.mjs | reuse tested-in-isolate geometry and curve picking candidates; Node/browser gates still open |

Static review findings: upstream pxToData uses primary yscale even for y2 limits; axis metadata has only y2lim, no y2scale; axes[0] assumes a single panel; legend/fit identity partly relies on index; drag/reference values are rounded; render_graph uses tight crop and shared LAST state. Upstream drag uses mousemove/mouseup rather than pointer capture/cancel. Correct these in adaptation, do not port whole app unchanged. Render-only path must not implicitly fit/recalculate scientific results.

## P0 implementation sequence / gates
| ID | Deliverable | Acceptance |
|---|---|---|
| GI-P0-01 | Renderer bridge for real Matplotlib plot (linear/log, independent y2, stable artist IDs) | rendered PNG dimensions and hitboxes agree with same draw; labels, ticks, legend, title, plot area, annotations identifiable; crop offsets and reversed axes tested |
| GI-P0-02 | Actual browser overlay and event dispatch | double click axes/labels opens specific editor; legend entry selects series by ID; direct curve picking by projected geometry; overlapping hits disambiguated; keyboard accessible alternative; resize/zoom/scroll/high-DPI tested |
| GI-P0-03 | Edit transaction and dragging | drag legend/text with local ghost; one commit per completed gesture; cancel/Escape/pointercancel rollback; undo/redo; separate axis-fraction vs data-coordinate anchors; right-click context actions |
| GI-P0-04 | Axis/curve editors and responsive re-render | X/Y/Y2 limits/scales independent, edit label vs unit conversion distinct, style color/marker/line/width, hide/reorder by ID; reject stale revision, no re-fit or source changes |
| GI-P0-05 | Real browser integration demo | synthetic DMA dual-axis (G' and tan delta), log stress relaxation, CV nonmonotonic X, FTIR reversed axis; multiple independent graph windows; reload/export preserve edits, data hashes/order unchanged; reproducible Node and browser tests with screenshots and commands |
| GI-P0-06 | Multi-panel and publication connection | panel-aware routing and stable IDs, independent zoom, same graph document feeds publication export; preflight remains a secondary concern |

Do not treat screenshot illustration or JS-only assertions as evidence of actual browser integration. Deliver an executable vertical slice first, not another broad specification or duplicate plotting engine. Defer additional journal profiles/graphical abstracts until GI-P0-01 through GI-P0-05 have evidence. No new UI framework chosen by owner; use minimal framework-neutral prototype where possible and reuse existing application adapter later. No downstream modifications, automation, production release or private data publishing authorized.

Current status: priority/specification saved; existing geometry and picking modules are EXTRACTED with isolated assertions, no actual DOM bridge or browser integration demonstrated. GI-P0-01 next.

### GI-P0-01 progress
[GI-RENDER-01](../components/graph-interaction/RENDER-BRIDGE.md): narrow same-draw Agg bridge, seven local tests passed; code/test blobs verified. [Deep source audit](FIGURE-STUDIO-SOURCE-AUDIT.md) covers render scheduling, undo/redo, editing and style transfer. GI-P0-01 partial tested; GI-P0-02 browser overlay next, no actual browser tests yet.

### GI-P0-02/03 progress — direct DOM overlay
[GI-DOM-01](../components/graph-interaction/DOM-OVERLAY.md) passed 7 real Chromium tests using actual Matplotlib packets, DPR=2, without localhost navigation. Direct double-click routing, legend-entry drag, one command at release, cancellation, stale packet rejection and re-rendered legend anchor demonstrated. Separate GI-DOC-DEMO-01 HTTP demo remains unchanged and its previous localhost smoke test remains blocked. Next connect overlay to graph document/server and implement typed transaction, undo/redo and multi-graph scheduling. No production approval.

### GI-P0-03/04 progress — transaction round trip
[GI-TRANSACTION-01](../components/graph-interaction/TRANSACTIONS.md) implements presentation delta history, legend anchor, axis-domain and series-style commands, undo/redo and render-before-commit. 13 new Python + 1 new Chromium integrated test + 7 overlay regressions passed in one run (21 total). Actual drag -> Python callback -> Matplotlib -> browser -> Undo/Redo -> label edit demonstrated; source SHA unchanged. Legacy HTTP demo still unchanged; persistence, multi-graph scheduling, actual visible curve/axis editor and independent review remain open.

### GI-P0-04/05 progress — interactive example
[GI-STUDIO-DEMO-02](../examples/FIGURE-STUDIO.md) connects actual HTML/JS editors, GI-DOM-01, History and Matplotlib through a local HTTP server. Combined 25 tests passed (3 new HTTP, 1 new Chromium UI workflow, 21 regressions). Chromium navigation blocked; app assets loaded directly and test-only fetch adapter forwards to real HTTP. Seven presentation revisions preserved data SHA. One synthetic DMA graph only. Next multi-graph render scheduler, zoom/rescale, style transfer, normal browser smoke, persistence and independent review.

### GI-P0-04/05 progress — scheduler and viewport
[GI-SCHEDULER-01 / GI-VIEWPORT-01](../components/graph-interaction/SCHEDULER-VIEWPORT.md): 15 Node tests and 28 Python/Chromium tests passed (18 new, 25 regression across two commands). Scheduler tested using controlled promises, not multi-window application. Atomic X/Y/Y2 zoom and original-domain reset tested on actual Matplotlib; no new DOM rubber-band gesture. Next connect scheduler to immutable revision provider and atomic image commit, build zoom pointer mode and multi-graph browser integration. Preview coalescing must never discard durable edits. No production approval.

### GI-P0-04 progress — safe style transfer
[GI-FORMAT-01](../components/graph-interaction/FORMAT-TRANSFER.md) implements explicit stable-ID mapping, three whitelisted line style fields, versioned JSON template and atomic paste/undo/redo in existing History. 19 focused local tests passed, three changed remote blobs match. No browser, actual Matplotlib or full-repo regression rerun in this iteration. UI, template persistence, multi-window scheduler integration and independent review remain open.

### GI-P0-04 progress — persistent template registry
[GI-TEMPLATE-01](../components/graph-interaction/TEMPLATE-REGISTRY.md) implements anonymous style slots, versioned single-writer local JSON, stale revision checks, strict schema/digest validation and atomic replacement. 37 tests passed (18 new, 19 format regressions); actual minimal Matplotlib Agg callback verifies style paste and undo/redo PNG equality. Existing Figure Studio renderer/UI and Chromium not exercised in this iteration. Next integrate explicit mapping UI and actual graph renderer, multi-graph scheduling and range gestures. No production approval.

### Phase 3 / WP3.1 — multi-graph controller
[GI-WORKSPACE-01](../components/graph-interaction/WORKSPACE.md) joins existing renderer, separate graph histories, pinned template versions and read-only analysis selections. Ten focused tests passed with actual Matplotlib across synthetic DMA, FTIR, relaxation and CV; six dependency blobs and two new source/test blobs match. Close/reopen is RAM-only, with a new view UUID rejecting old commands. No scheduler/UI or workbook-binding integration, no full regression or production approval. WP3.2 next: one overlay per graph and exact-revision scheduler/decode commit with view-ID guard.

### Phase 3 / WP3.2 — browser workspace view coordination
[GI-WORKSPACE-VIEWS-01](../components/graph-interaction/WORKSPACE-VIEWS.md) composes existing scheduler, Workspace and separate DOM overlays. Optional overlay commit guard checked after image decode. 14 focused tests passed (4 new Chromium integration, 10 workspace regressions); two real Matplotlib graphs, independent interaction, DPI requests, close/reopen and stale decode tested. Native HTTP app, full regression, transport recovery, mapping UI and durable persistence remain open. Next build the actual multi-graph app and connect template and range controls. No production approval.

### Phase 3 / WP3.3–3.6 — integrated four-graph local example
[GI-WORKSPACE-APP-01](../examples/WORKSPACE-APP.md) connects actual multi-graph UI, scheduler, overlay, format mapping, versioned template registry, horizontal zoom/reset and analysis-range preview. 12 tests passed in 11.91 s: 9 adapter/fixture, 1 actual workspace direct API, 1 actual HTTP/Matplotlib and 1 actual four-graph Chromium UI workflow. Browser UI uses Python callback; HTTP transport is tested separately; native browser navigation remains blocked/unverified. All five changed code/test blobs and 13 runtime dependency blobs match. Data hashes unchanged, no fit executed. WP3.7 durable graph storage, reload/resync, full editor parity and WP3.8 integrated regression/independent review remain open. No downstream changes or production approval.

### Phase 3 / WP3.7 — explicit checkpoint backend
[GI-WORKSPACE-STORE-01](../components/graph-interaction/WORKSPACE-STORE.md): explicit local versioned JSON checkpoints with data and presentation, validation by actual renderer, atomic replacement and generation conflict checks. 22 tests passed (10 new, 12 app regressions). Restore has fresh view IDs and empty history. Save/Restore UI, dirty state, backup/migration and workbook provenance remain open; no production approval.

### Phase 3 / WP3.7 — lineage-aware scientific checkpoint
[ANA-PROJECT-STORE-01](../components/workbook/PROJECT-STORE.md) stores graph documents, workbook snapshots/import fingerprints, frozen OLS runs and result-view ownership. 22 focused tests passed (13 new, 9 AnalysisWorkspace regression), using actual CSV import/OLS/Matplotlib and exact pinned dependencies. No refit on restore; raw files still require external archive. New backend on main; integration/checkpoint-ui remains isolated graph-only candidate. Next port its UI and status logic onto current AnalysisWorkspace with ProjectStore; test restart and point lineage through HTTP/browser. No production approval.

### Phase 3 / WP3.7 — unified scientific checkpoint UI
[ANA-PROJECT-UI-01](../examples/PROJECT-UI.md) reconciles the prior graph-only checkpoint UI with AnalysisWorkspace and ProjectStore, retaining all workbook/analysis HTTP endpoints. 5 new and 44 regression tests passed across two local runs; actual HTTP scientific roundtrip with no solver replay, separate Chromium callback UI test. All four changed code/test blobs match. Import and fit remain API-only; native browser navigation, raw archive, persistent history and full independent qualification remain open.

### Phase 3 / WP3.8 preparation — direct agent retrieval
[Recipe index](../recipes/README.md) and tools/get_component.py address the adapted-component ID retrieval gap. Nine resolver tests passed on temporary Git repositories; three explicit workflow recipes indexed against the current manifest. Full recipe checkout test, Workbook import/fitting UI, all-repo regression and independent review remain open. No phase-completion or production claim.

### Phase 3 / WP3.8 — explicit secondary Y import
[ANA-DUAL-IMPORT-01](../examples/DUAL-IMPORT.md) extends existing Workbook UI with optional explicit Y2 mapping, shared X and independent quantities/units. 27 tests passed (5 actual Chromium import-panel tests + 22 existing analysis/store regressions); secondary-series OLS and checkpoint without refit verified. No full app UI regression, independent review or production approval. Owner scope frozen to sources already researched on 14–15 December; no new framework or source intake without approval. Finish qualification and reuse existing advanced-analysis/publication components.

### Phase 4 — method-aware result views
[ANA-PEAK-WORKSPACE-01](../components/workbook/PEAK-WORKSPACE.md) joins the existing reviewed-window peak/area calculation to frozen baseline/corrected views, row lineage, mixed-method checkpoints and HTTP execution. 42 focused tests passed (9 new + 33 regressions), with five verified modified/test blobs. No browser method-selection dialog, area shading or independent numerical qualification. Reuse existing sources only.

### Phase 4 — explicit peak/area browser controls
[ANA-PEAK-UI-01](../examples/PEAK-UI.md) connects existing range review to Linear fit, Peak and Signed area with explicit baseline/polarity, multi-peak row choice, warnings, signed units and method-specific frozen views. 42 focused tests passed across two runs (5 new Chromium, 37 regression); three changed blobs match. No new sources or numerical engine. Interior baseline anchors, visual peak picking/shading, tangent/onset and publication composition remain open; no production approval.
