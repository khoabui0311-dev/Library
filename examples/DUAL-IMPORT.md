# Optional secondary Y import (ANA-DUAL-IMPORT-01)

Reuse the existing import panel, workbook bindings, Matplotlib renderer, AnalysisWorkspace and ProjectStore. No new parser, solver or dependency. Default is the previous single X/Y import. Enable Add secondary Y axis to map a distinct third source column with explicit quantity and unit (1 for dimensionless). Column numbers are relative to the selected table rectangle for XLSX. Stable series IDs: measured (primary Y), measured-y2 (secondary Y). Both share the declared X column. Choose the intended series explicitly for scientific selection. This is generic XY import, not instrument-specific DMA/TGA analysis.

27 tests passed in 17.29 s (5 new Chromium-panel tests + 22 AnalysisWorkspace/ProjectStore regressions). Test data are synthetic. CSV dual-axis and XLSX selected rectangle verified, with row projection and reviewed secondary-series OLS (slope 0.1, intercept 0.2, declared units) through actual backend. Project checkpoint roundtrip preserves data and result without solver replay. Disabling Y2 preserves single-axis workflow; duplicate column and missing Y2 unit reject. Actual panel module is loaded in Chromium with Python callbacks, not native HTTP navigation or full workspace app regression. See DUAL-IMPORT-SOURCE.json. No independent review or production approval.

Run from repository root:

```bash
python -m pytest -q tests/test_dual_axis_import.py tests/test_analysis_workspace.py tests/test_project_store.py
node --check examples/analysis-ui.mjs
```
