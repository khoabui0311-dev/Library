# PUB-PREFLIGHT-01 — experimental ACS figure checker

Original implementation in [journal_preflight.py](journal_preflight.py). Provenance and evidence: [PREFLIGHT-SOURCE.json](PREFLIGHT-SOURCE.json).

Supported profiles: macromolecules, acs-ami, acs-macro-letters; manuscript main-text graphics only. Science and unsupported stages return UNKNOWN. Rules verified against official author instructions on 2026-12-15. Macromolecules checklist targets (82.55 / 177.8 mm) checked separately from general Appendix 2 ranges. Figure size rules are in points converted to mm, not approximate rounded inches. KPA tolerance is not a publisher rule.

```python
from journal_preflight import preflight
report = preflight(fig, "macromolecules", "single",
                   stage="manuscript", caption_lines=2,
                   raster="figure.png", artwork="color")
for result in report:
    print(result)
```

Per-rule PASS/FAIL/UNKNOWN, no overall compliance certification. Raster is optional; if supplied, decode actual PNG/TIFF, check pixel resolution on both axes against intended physical dimensions and embedded DPI size. Explicit artwork category (color/grayscale/bw-line). Live font-size and Line2D linewidth only. Manual review remains UNKNOWN. Draw call may update renderer state. No scientific transforms. Use alongside PUB-CORE-01, not a replacement.

Run:
```bash
PYTHONPATH=components/publication python -m unittest discover -s tests -p test_journal_preflight.py -v
```
9 tests passed locally (Matplotlib 3.10.8 Agg, Pillow 12.3.0), exact Git blob identity verified on remote. TIFF metadata rational parsing issue detected and fixed before passing rerun. Tests cover manuscript width, selected column, unsupported profile/stage, small text/line, caption depth, PNG, wrong-height TIFF and data preservation. Not an independent review; actual publisher acceptance, SVG/PDF QA, true font fallback, all artist types, clipping and data provenance remain open. No downstream integration or release approval.
