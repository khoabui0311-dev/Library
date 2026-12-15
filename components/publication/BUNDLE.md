# PUB-BUNDLE-01 — original figure contract and integrity bundle

Experimental, TESTED, not READY. Implements a narrow first slice of P10/P12, using PUB-CORE-01 for rendering rather than a second engine.

## Contract
- `version`, `figure_id`, physical `canvas.width_mm/height_mm`, and target `journal/stage/column/profile_version`.
- `sources`: stable source IDs, flat CSV filenames, SHA-256, dataset revision, explicit measurement/analysis_result/synthetic kind; analysis results also require analysis revision.
- `panels`: unique IDs, x/y labels/units/linear or log scale, ordered series bindings (source, x/y columns, units, label).
- No implicit conversion, fitting, normalization, filtering, sorting or averaging. Invalid log values and nonfinite numeric fields are rejected. Raw CSV bytes remain untouched.

## Usage
Create a fresh local directory containing authorized CSV files. Construct the spec as in [unit tests](../../tests/test_figure_bundle.py). Render outside untrusted directories; use distinct artifact names.

```python
from figure_bundle import render, seal, verify
render(root, spec, root / "figure.svg")
seal(root, spec, artifacts=["figure.svg"],
     runtime={"matplotlib": "3.10.8"})
restored = verify(root)
# Re-render into a separate directory or output path; keep sealed originals unchanged.
```

Bundle contains original CSV, figure_spec.json, declared artifact files and bundle_manifest.json with SHA-256 and runtime metadata. verify() rejects missing, additional, changed or symlinked files and revalidates the source bindings. Hashes detect changes relative to the manifest; they are not a digital signature. Do not publish private research data in the public Library. No network activity.

## Tests
11 local unit tests passed (Python 3.13.5, Matplotlib 3.10.8 Agg), remote code/test blobs match. Includes actual SVG generation, preserved source bytes/acquisition order, incompatible units, unknown source, duplicate panel, changed/missing/extra files, path escape, nonpositive log input and a single-to-double-column re-render with unchanged curve values. See [BUNDLE-SOURCE.json](BUNDLE-SOURCE.json). Run from repo root:
```bash
PYTHONPATH=components/publication python -m unittest discover -s tests -p test_figure_bundle.py -v
```

## Limitations and next work
Only vertical line panels and one x/y axis per panel; no error bars, twin axes, images, annotations, custom layout or explicit style configuration. Target profile is recorded, not enforced: call PUB-PREFLIGHT-01 separately. Units and revision metadata are caller assertions, not independently authenticated. Rendering converts numeric values to floats, preserving source bytes but not arbitrary decimal precision in plotted values. Seal is not atomic; avoid concurrent writes, untrusted filesystems and oversized inputs. No signed manifest, dependency lock, automatic QA/report generation, standalone render script or byte-identical reproducibility. No independent review yet. Next: strict typed schema, twin axes/mosaic, source and analysis registry, atomic bundle creation, renderer/version lock, actual PDF/PNG/TIFF checks and integrated preflight. 
