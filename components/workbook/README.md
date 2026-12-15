# Numeric workbook and graph bridge — experimental

**WB-SNAPSHOT-01 / WB-GRAPH-01** are tested independent KPA candidates. Use the existing GI-DOC-DEMO-01 renderer and GI-RANGE-01 selection engine; do not make a separate workbook plotting system. Original reference groups SP04–06, SP24–26 remain in the catalogue. This is not a full worksheet application or production library.

## Contract

- A numeric snapshot contains dataset ID, revision, stable row and column IDs, column labels, explicit quantities and units, finite numeric values or null, row exclusion mask and SHA-256. A new mask creates a new revision without deleting values. It is an isolated dictionary, not an immutable object or trusted persistent store; verify it at the boundary.
- Graph binding maps explicit X/Y column IDs to stable measured series, with optional Y2. Shared axes require matching declared quantities and units, not auto conversion. Acquisition order, duplicate X values and missing/masked rows remain intact. Axis labels are presentation only.
- Measured point selection is by series ID plus row ID and verified index. An interpolated segment is not a measured vertex. A row can map to several series. Clipped points carry no screen coordinate.
- Analysis proposals extend the existing range selector with dataset/column lineage and exact scope. Confirm recomputes the proposal and produces a content-addressed selection receipt, not a fit. The caller must review warnings; changed revisions reject old proposals. Masked and missing rows are separately reported; existing conservative missing-Y warning retained.
- One numeric snapshot, one panel, explicit axis domains; no automatic branch selection or derived-point support yet.

## API usage

```python
# PYTHONPATH includes components/workbook and components/graph-interaction
from workbook import snapshot, graph_document
from figure_document import overlay_packet, data_hash
from analysis_bridge import propose, confirm, project_row

book = snapshot("sample", 0, ["r0","r1","r2"], [
    dict(id="E", label="Potential", quantity="potential", unit="V", values=[0,.5,1]),
    dict(id="I", label="Current", quantity="current", unit="mA", values=[0,2,4])
])
graph = graph_document(book, "g1", [
    dict(id="cv", x_column="E", y_column="I", axis="y", color="#236b9b")
], dict(x=dict(label="E (V)", limits=[0,1], scale="linear"),
        y=dict(label="I (mA)", limits=[0,5], scale="linear")))
packet = overlay_packet(graph)
points = project_row(book, graph, packet, "r1")
command = dict(kind="analysis-range", graph_id="g1", base_revision=0,
               data_sha256=data_hash(graph), panel_id="panel-1",
               series_id="cv", bounds=[.25,.75])
proposal = propose(book, graph, command)
# After explicit caller review:
receipt = confirm(book, graph, command, proposal)
```

`python -m pytest -q tests/test_workbook_bridge.py` from repository root: 13/13 passed locally (Python 3.13.5, Matplotlib 3.10.8). Three existing dependency Git blobs matched exactly. The test uses real render packets, but feeds a constructed GI-PICK-01 payload; no new DOM workbook interaction or user-facing analysis confirmed. See SOURCE.json.

Next: CSV/Excel import with explicit mapping, UI table selection/highlight, dataset persistence and a confirmed method-specific analysis run. Add real instrument fixtures and independent validation. No duplicate graph renderer.

## Import and first scientific run

[WB-IMPORT-01 / ANA-OLS-01](IMPORT-FIT.md) connects explicit CSV/XLSX import, the existing measured graph and confirmed selection to generic OLS. 12 new + 13 prior tests passed locally. Results are content-addressed records, not persistent runs or measured curves. Browser workflow and fit overlays remain pending.

## Analysis result views

[ANA-RESULT-GRAPH-01](RESULT-GRAPH.md) provides fit and residual graph documents using the same Matplotlib renderer, explicit measured/derived identities and bidirectional row resolution. 7 new tests and 25 regressions passed. Browser result routing remains pending; do not treat opaque derived IDs as measured row IDs.

## Shared analysis workspace

[ANA-WORKSPACE-01](ANALYSIS-WORKSPACE.md) joins import, guarded selection, OLS and fit/residual graph registration to the existing multi-graph Workspace. 41 local tests passed. Browser/HTTP wiring and lineage-aware persistence are pending.

## Browser workflow

[ANA-WORKBOOK-UI-01](../../examples/ANALYSIS-UI.md) connects numeric import, read-only workbook, graph picking, reviewed fit and frozen scientific checkpoint in the existing multi-graph app. 47 local tests passed. No duplicate graph or solver. Pending scientific tools and independent review.

## Peak, baseline and area analysis

[ANA-PEAK-AREA-01](PEAK-AREA.md) is a reviewed-selection API candidate with explicit baseline, polarity, peak ambiguity handling and signed area. 25 new tests and 47 integration regressions passed. GUI, generic run storage and method-specific scientific validation remain pending.
