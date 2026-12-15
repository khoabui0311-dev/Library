# ANA-PROJECT-STORE-01 — scientific project checkpoints

Experimental TESTED backend for Phase 3 WP3.7. Reconciles graph persistence with the current AnalysisWorkspace model. The earlier graph-only checkpoint UI candidate is on integration/checkpoint-ui; do not merge it blindly. This component leaves both the existing graph-only Store and the AnalysisWorkspace graph-only safety guard unchanged.

## Usage

```python
from project_store import ProjectStore, snapshot_project
store = ProjectStore("private-scientific-project.json")
record = store.save(analysis_workspace, expected_generation=0)
restored, generation = store.restore(registry)
# The returned object is AnalysisWorkspace, not a plain Workspace.
record = store.save(restored, expected_generation=generation)
```

Add components/workbook, components/graph-interaction and components/electrochemistry to PYTHONPATH as in existing AnalysisWorkspace examples. Use a private local path in an existing directory. Scientific project checkpoint schema is kpa-scientific-project-1, distinct from kpa-workspace-1. No automatic migration or fallback.

## State and validation contract

- Graph documents: exact presentation, revisions, series arrays, row identity and binding metadata.
- Workbook registry: numeric snapshots and import records, including original-source fingerprint and column mapping. **Raw CSV/XLSX bytes are not retained by the existing importer and are not included. Archive them separately.**
- Frozen runs: original source graph, exact workbook, reviewed selection, method/engine, result parameters, units/statistics, rows and result fingerprint.
- Result-view registry: both fit and residual views, exact graph IDs and run ownership. Reference graphs remain unbound.
- Templates remain in their separate registry; live view IDs, undo history and rendered cache are transient.

snapshot_project returns detached copies and is deliberately coupled to the current AnalysisWorkspace private maps and Workspace base snapshot API. restore_project builds a separate AnalysisWorkspace, checks ownership of every measured/result graph, import digest and workbook binding, frozen source identity/revision, and exactly two expected result views per run. Then the existing bound renderer validates result receipts, measured rows and derived graph payload while rendering all graphs. No solver invocation. Return only after validation; caller can then swap its live workspace. New open views have fresh IDs. Save checks generation, serializes canonical JSON, validates candidate, writes a same-directory temporary file, fsyncs and replaces. A no-op keeps the generation. The old file is checked for its envelope/schema/digest, not fully revalidated for nested lineage before a new valid candidate replaces it.

## Evidence

```bash
python -m pytest -q tests/test_project_store.py tests/test_analysis_workspace.py
```

22 passed in 8.08 s: 13 new and 9 existing AnalysisWorkspace regression cases. Actual CSV import, linear OLS (slope 2, intercept 1), fit/residual views, graph edit, save and restore; exact PNG equality for measured and fit graphs in the tested environment; derived vertex correctly links to record-4 and remains identified as non-measured. A monkeypatch makes run_linear raise during save and restore, so the roundtrip demonstrates no solver replay. Nine negative lineage cases recompute the outer checkpoint digest yet still fail, including missing book/view, changed import fingerprint without matching import digest, invalid frozen source revision, changed result parameter without matching result digest, modified measured/derived arrays, orphan view and wrong fit/residual binding. Stale generation and simulated file replacement failure also tested. Existing regression suite includes XLSX and CV branch handling. Two new source/test blobs and 16 dependency/test blobs match exact tested copies. Full repository clone unavailable due container DNS, so local copies were reconstructed and checked by Git blob hash. No native browser, HTTP, full-repository regression or independent review in this iteration. See PROJECT-STORE-SOURCE.json.

## Integration gate

Merge the checkpoint UI behavior, not the old graph-only backend, onto the current AnalysisWorkspace app. Use ProjectStore for status, save, startup restore and confirmed restore, with dirty state based on snapshot_project (including imported books and completed runs). Preserve import/workbook/fit/result/pick/row endpoints. Validate candidate before swapping live API state; block restore while views are open; ensure private checkpoint/template paths differ; test import → reviewed fit → save → backend restart → result graph → workbook point resolution. Add browser regression and record exact merged revision. Do not mark READY.

Limits: single writer, 64 MiB and 256 graph documents (prototype policies), no multiprocess lock, backup rotation, migration, directory fsync, encryption, power-loss guarantee or large-data benchmark. Stored result checks are integrity and lineage checks, not independent numerical audit or proof of original-file authenticity. No raw-data archive; no persistent undo/redo. Version-specific use of private state requires compatibility review on future changes. Keep project files out of the public Library.
