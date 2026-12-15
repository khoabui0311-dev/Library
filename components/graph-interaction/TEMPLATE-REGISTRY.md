# GI-TEMPLATE-01 — persistent versioned graph style templates

Experimental TESTED component. Reuses GI-FORMAT-01 and GI-TRANSACTION-01. Architecture reference: SciPlotStudio by Lê Hoài Phong (MIT), app.js 1597–1621, saveTemplate/styleOf/applyStyle. No upstream code copied.

## API

```python
from template_registry import Registry, capture_slots
from transactions import History

registry = Registry("templates.json")
template, source_to_slot = capture_slots(source_doc)
record = registry.save("Paper", template, expected_version=0)
# Later, reload a specific version rather than implicitly taking the newest.
record = Registry("templates.json").get("Paper", 1)
history = History(target_doc)
history.apply({
    "graph_id": target_doc["id"],
    "base_revision": target_doc["revision"],
    "kind": "style-template",
    "object_id": "graph",
    "value": {
        "template": record["template"],
        "mapping": {"target-series-A": "slot-1"}
    }
}, renderer)
```

capture_slots strips source IDs and all scientific metadata; the ephemeral source_to_slot mapping is returned separately, never saved by Registry. Only color, linewidth and linestyle survive. Slot numbering follows source series order; destination mapping is explicit. Do not infer semantic equivalence from order or labels. Use an existing local directory and an innocuous template ID; template names themselves are not anonymized.

save requires an expected revision (0 to create). A changed template appends a numbered record; an identical latest template returns the existing record. get can retrieve any recorded revision; list returns latest revision and digest for each ID. Stored schema and each revision are validated on read, including the SHA-256 of canonical template JSON. Duplicate JSON keys, unsupported schema, invalid styles or mismatched digest are rejected without resetting the file. Same-directory temporary file, fsync and os.replace protect against a simulated replacement failure. Local policy: single writer, 2 MiB cap, 256 slots, ASCII IDs of at most 64 characters. No multi-process lock, directory fsync, migration or power-loss guarantee.

## Runtime evidence

```bash
PYTHONPATH=components/graph-interaction python -m pytest -q tests/test_format_transfer.py tests/test_template_registry.py
```

37 tests passed in 1.10 s (18 new, 19 regression). The exact local base blobs and both new remote blobs match. The new tests exercise anonymous slots, historical versions after reloading from disk, stale revisions, no-op, corrupt/future schemas, duplicate JSON keys, digest mismatch, invalid names/fields, simulated os.replace failure and a real Matplotlib Agg callback that renders a style paste and confirms PNG equality for undo/redo within this environment. This callback is a minimal test renderer, not the existing Figure Studio renderer or UI. No full repository regression, Chromium test, Windows test or independent review in this iteration.

## Next integration

Wire registry and explicit mapping UI into Figure Studio, use actual figure_document.overlay_packet, test across two independent graphs and connect existing render scheduler and range tool. Extend template attributes only when validated renderer support exists. Persist template revision/digest with figure presentation provenance; do not silently reapply latest template when opening an old figure. Never store private data or publish experimental source IDs in the public Library. Keep TESTED, not READY.
