# ANA-PEAK-WORKSPACE-01 — frozen peak/area analysis in shared workspace

Phase 4 integration of the existing ANA-PEAK-AREA-01 method. No new numerical engine, plotting framework or source research.

After explicit selection review, call AnalysisWorkspace.measure_peak or POST /peak-area:

```python
review = workspace.select(command)
out = workspace.measure_peak(
    command, review, run_id="peak-1",
    baseline={"kind": "anchors", "row_ids": [
        review["row_ids"][0], review["row_ids"][-1]
    ]},
    polarity="positive", mode="peak"
)
```

The HTTP JSON body uses command, reviewed, run_id, baseline, polarity, mode and optional peak_row_id. Baseline options and analysis restrictions are those of peak_area.py. The operator must explicitly select the method and baseline; the example is not an automatic baseline recommendation.

Two frozen result documents (baseline and corrected) are registered together after render validation, using the same Matplotlib renderer, presentation history, stable run ID and row mapping as linear fit/residual views. Outside the reviewed range, derived vertices are null. A result vertex retains its measured source row ID and derived role, never masquerading as raw measurement. Editing/zooming a view does not run analysis. A mixed project can retain OLS and peak/area runs, restore them without analysis replay, and reject inconsistent lineage. Existing OLS result view IDs remain unchanged. Old OLS-only readers cannot restore new peak-containing projects.

Known-answer synthetic case: peak position 2 V, height 4 mA, FWHM 2 V, baseline-corrected area 8 mA·V. The generic mathematical area is not automatically electrochemical charge or DSC enthalpy.

42 tests passed in 20.82 s: 9 new and 33 existing analysis/workspace/store/HTTP regression cases. All five modified/test file blobs verified. Browser UI is not modified or rerun; /peak-area is currently API-only, and result views can be opened through the existing graph list. Frozen checkpoint checks are not a full independent numerical audit. No automatic refitting, raw archive or persistent undo. See PEAK-WORKSPACE-SOURCE.json for limitations.

```bash
python -m pytest -q tests/test_peak_workspace.py tests/test_analysis_workspace.py tests/test_project_store.py tests/test_workspace_app.py
```

Next: integrate explicit method, baseline, polarity and candidate selection controls into existing reviewed-range UI; show results and warnings, open the two method-specific graphs. Keep method-specific acceptance gates and run full qualification before downstream adoption.
