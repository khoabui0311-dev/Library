# GI-FORMAT-01 — safe Copy Format / Paste Format

Experimental TESTED component. Source reference: SciPlotStudio app.js 1597–1621 (Lê Hoài Phong, MIT), SP19/SP20. The upstream styleOf/applyStyle copies remaining axis options after removing min/max/label, and cycles series styles by position. KPA instead allows only supported line presentation keys, and requires explicit target-series-to-source-series mapping. This prevents accidentally transferring axis scale/reversal, labels, units or scientific settings, and avoids ambiguous label matching.

## API

```python
from format_transfer import capture
from transactions import History

template = capture(source_doc)
history = History(target_doc)
packet = history.apply({
    "graph_id": target_doc["id"],
    "base_revision": target_doc["revision"],
    "kind": "style-template",
    "object_id": "graph",
    "value": {
        "template": template,
        "mapping": {"target-series-A": "source-series-1"}
    }
}, renderer)
```

The versioned template is JSON-compatible and contains only source series IDs and color/linewidth/linestyle. Map more than one target to the same source explicitly for broadcast. Unmapped series and target properties absent in the source style remain unchanged. Reject unknown keys, invalid styles, unsupported template versions and invalid mappings. The existing History owns validation, monotonic revisions, render-before-commit, one history entry per paste, no-op detection and undo/redo. History records style snapshots only, not measurement arrays. A renderer callback is optional; when supplied it must raise on failed render. No scientific calculation or fitting occurs.

## Evidence

```bash
PYTHONPATH=components/graph-interaction python -m pytest -q tests/test_format_transfer.py
```

19 local tests passed; the existing transaction base and all three changed Git blobs match the tested files. Checks: JSON roundtrip, explicit partial mapping/broadcast, missing style fields, duplicate legend names, immutable data/order/axis/fit fields, malicious or unsupported style keys, invalid mapping, atomic undo/redo, stale/no-op edits and render-callback failure. No browser, actual Matplotlib render or full-repo regression was run in this iteration. See [FORMAT-SOURCE.json](FORMAT-SOURCE.json).

## Open gates

Only three supported line style attributes. Next integrate copy/paste UI and named/versioned persistent template storage, add renderer and browser integration tests, extend marker/typography/layout only when corresponding renderer support exists, and verify scheduler/zoom in multiple graph windows. Do not copy series bindings, label, axis scale/domain/unit, fit or dataset revision into format templates. No downstream repository modification or release approval. Source IDs in saved templates may themselves be sensitive; sanitize before sharing.
