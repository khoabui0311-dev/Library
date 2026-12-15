# WB-IMPORT-01 and ANA-OLS-01 — first analysis vertical slice

Use the existing KPA-NUMERIC-01 parser, WB-SNAPSHOT-01, WB-GRAPH-01 and Matplotlib graph document. No duplicate graph or numeric parser. These are tested research candidates, not a released application.

## Data intake

`csv_snapshot(raw, dataset_id, encoding=..., delimiter=..., header_rows=..., decimal=..., mapping=...)` returns a numeric workbook and a separate import receipt. Explicit encoding, decimal convention, header count and column indices required. Mapping entry: index (zero-based), id, label, quantity, unit. Unknown numeric text, ragged records and conflicting decimal conventions reject; blank mapped cells become null. Unmapped columns are explicitly recorded. Record IDs are logical CSV records, not physical text line numbers.

`xlsx_snapshot(raw, dataset_id, sheet=..., bounds=(first_row,last_row,first_col,last_col), header_rows=..., decimal=..., mapping=...)` reads an explicit worksheet rectangle (inclusive one-based indices). Mapping index is relative to that rectangle. Native Excel numbers stay numbers, text numbers use declared decimal. Selected formula/error/date/bool cells reject. No cached formula or macro evaluation. No silent default sheet. Original-byte SHA-256 and imported snapshot SHA-256 are both recorded; caller must archive source bytes and receipts together. Quantity and units are user declarations, not verified or inferred from labels. Basic resource caps: 16 MiB raw, 1 million cells, 64 MiB uncompressed XLSX. Not a hardened hostile-file parser.

## Fit contract

`run_linear(book, graph, receipt, run_id=..., acknowledge_warnings=False)` requires a confirmed current selection receipt and recomputes it before execution. Caller explicitly requests fit; selection warnings must be acknowledged. Requires at least 3 finite observations and 2 distinct X values. Unweighted ordinary least squares with intercept in original declared coordinates, using SciPy linregress except for constant Y. Returns slope/intercept, residual-based standard errors, R squared (null for constant Y), RSS, n, degrees of freedom, source row IDs, observed/fitted/residual values, dimensional unit labels, assumptions, warnings, method/engine version and result SHA-256. Zero residual-based SE for a perfect constant or line does not establish zero experimental uncertainty. Result rows are not new measured data. View edits do not mutate a completed result; a new fit from a stale graph receipt rejects.

## Agent example

```python
# PYTHONPATH: components/workbook, components/graph-interaction, components/electrochemistry
from table_import import csv_snapshot
from workbook import graph_document
from figure_document import overlay_packet, data_hash
from analysis_bridge import propose, confirm
from linear_fit import run_linear

mapping = [
    dict(index=0,id="E",label="Potential",quantity="potential",unit="V"),
    dict(index=1,id="I",label="Current",quantity="current",unit="mA")
]
book, imported = csv_snapshot(b"E;I\n0;1\n1;3\n2;5\n3;7\n4;9\n", "example",
    encoding="utf-8", delimiter=";", header_rows=1, decimal=".", mapping=mapping)
graph = graph_document(book,"g1",[
    dict(id="scan",x_column="E",y_column="I",axis="y",color="#236b9b")
], dict(x=dict(label="E (V)",limits=[0,4],scale="linear"),
        y=dict(label="I (mA)",limits=[0,10],scale="linear")))
packet = overlay_packet(graph)
command = dict(kind="analysis-range",graph_id="g1",base_revision=0,
    data_sha256=data_hash(graph),panel_id="panel-1",series_id="scan",bounds=[0,4])
proposal = propose(book,graph,command)
# Caller reviews proposal and explicitly requests execution.
receipt = confirm(book,graph,command,proposal)
result = run_linear(book,graph,receipt,run_id="fit-1")
assert abs(result["parameters"]["slope"]-2) < 1e-12
```

## Verification

`python -m pytest -q tests/test_import_fit.py tests/test_workbook_bridge.py`

25 passed locally, including 12 new tests and 13 prior workbook regressions. Real Agg preview in CSV-to-fit test; XLSX import tested separately, not full XLSX-to-fit workflow. Analytical noisy benchmark: x=0,1,2,3,4; y=2,2,5,8,8; slope 1.8, intercept 1.4, RSS 3.6, slope SE sqrt(0.12), intercept SE sqrt(0.72). Code and tested dependency Git blob hashes recorded in IMPORT-FIT-SOURCE.json. Initial constant-Y issue fixed; erroneous expected RSS in test corrected using explicit residuals.

Next: attach the existing range tool and workbook UI to these APIs; derived fit/residual series with distinct roles and row lineage, numeric review and explicit run action; persistent run store. No new browser UI, fit/residual plotting, real instrument validation, independent audit, or downstream application modifications in this increment.
