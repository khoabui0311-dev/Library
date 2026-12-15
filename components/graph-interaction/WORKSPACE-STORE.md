# GI-WORKSPACE-STORE-01 — explicit workspace checkpoints (WP3.7)

Experimental TESTED component. The existing Workspace exposes detached graph documents through snapshot_documents(). Store writes a versioned JSON checkpoint with a digest over generation, schema and all documents. It validates every changed candidate by rendering it with the existing default Matplotlib renderer before atomic same-directory replacement. No scientific recalculation or automatic fitting.

```python
from workspace_store import Store
from template_registry import Registry
store = Store("local-workspace.json")
record = store.save(workspace, expected_generation=0)  # first save
restored, generation = store.restore(Registry("local-templates.json"))
record = store.save(restored, expected_generation=generation)
```

Use a private local path outside the public repository. Checkpoints include actual graph data. A fresh restore builds a separate workspace, validates all documents and returns closed graphs; nothing in the old workspace is modified if restore fails. Reopening uses a fresh view ID. Document revisions and presentation survive; undo/redo and image caches are intentionally transient. Templates are stored separately. Identical saves are no-ops; changed saves increment generation. Expected generation rejects stale callers. Unknown schema, corrupt JSON, duplicate keys and inconsistent digest are rejected without overwriting. Limits: 64 MiB JSON, 256 documents, one serialized writer, existing directory. Atomic file replacement is not a power-loss durability guarantee; no directory fsync, file locking, encryption, backup rotation or migration.

## Evidence

```bash
python -m pytest -q tests/test_workspace_store.py tests/test_workspace_app.py tests/test_workspace_app_browser.py
```

22 passed in 17.72 s (10 checkpoint tests and 12 app regressions). Actual Matplotlib restore reproduces PNGs in the tested environment; data, row order, reversed FTIR domain and revisions match. Tests include corruption, stale generation, invalid candidate, simulated replacement failure and new view identity. Three changed remote blobs match local files. Existing app browser regression uses its documented harness; no checkpoint UI test. Not a complete repository regression or independent review.

## Next gate

Expose explicit Save/Restore in the local app (startup path and status, dirty state, fail-closed handling); decide history persistence and backup policy before release. Connect workbook-backed snapshots and provenance in a later integration. No production approval.
