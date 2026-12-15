# ANA-PEAK-AREA-01 — baseline, peak and signed area

Independent reusable scientific primitive on one measured interval, integrated with the existing workbook selection receipt. No new renderer, no copied restricted source, no method-specific physical inference.

## API

`measure_window(x,y,row_ids,baseline=...,polarity=...,mode=...,peak_row_id=None)` takes finite numeric Python lists and unique stable string row IDs in acquisition order. Caller guarantees one contiguous run. Strictly increasing or decreasing X only; repeated X, reversals, gaps and nonfinite samples reject. `run_peak_area(book,graph,receipt,run_id=...,baseline=...,polarity=...,mode=...,peak_row_id=None)` recomputes the reviewed receipt, rejects stale/tampered selection, rejects any selection warnings/masks/missing rows or disconnected runs, then records exact units, selected rows, method, baseline specification and result digest.

- Baseline is explicitly zero or piecewise-linear measured anchors: both selected endpoints required; optional interior anchors; no extrapolation. Each row retains observed, baseline and corrected Y.
- Polarity positive/negative explicit. Area-only or peak mode explicit. A single positive-in-polarity interior maximum or plateau can be selected automatically; multiple peaks require explicit peak row. Plateaus have position interval and no unique measured location.
- Height signed and magnitude; FWHM from nearest linearly interpolated half-height crossings, null if either absent. Overlap warning when another local peak lies inside half-height interval. No smoothing, peak fitting, uncertainty or deconvolution.
- Area is signed trapezoidal integral over actual measured endpoints, not requested-boundary extrapolation. Report signed increasing-X, signed acquisition-direction and polarity-adjusted net integral separately. No absolute/clipped integration. Units Y×X; CV I–E integral is not charge unless a separately validated scan-rate/time conversion is applied.

```python
# PYTHONPATH includes components/workbook, graph-interaction, electrochemistry
from peak_area import measure_window
r = measure_window([0,1,2,3,4],[2,5,8,7,6],["r0","r1","r2","r3","r4"],
    baseline={"kind":"anchors","row_ids":["r0","r4"]},
    polarity="positive",mode="peak")
assert r["peak"]["position"] == 2
assert r["peak"]["signed_height"] == 4
assert r["peak"]["fwhm"] == 2
assert r["area"]["signed_increasing_x"] == 8
```

## Verification

25 new tests passed, including analytic Gaussian width/area, triangular peak with linear baseline, decreasing negative peak, piecewise anchors, irregular sampling, signed cancellation, plateaus, multiple/overlapping peaks, absent crossings, invalid baseline, receipt tampering, style invariance, masked and disconnected/reversed samples. Combined targeted regression command:

`python -m pytest -q tests/test_peak_area.py tests/test_analysis_checkpoint_ui.py tests/test_analysis_ui_browser.py tests/test_workspace_app_browser.py tests/test_analysis_workspace_http.py tests/test_analysis_workspace.py tests/test_result_graph.py tests/test_import_fit.py tests/test_workbook_bridge.py`

72 passed in 20.87 s. Exact tested code/test Git blobs verified. No complete repository regression, real instrument validation, browser peak interaction, independent review or production approval.

Next: generic analysis-run registry and derived graph/persistence contracts (currently OLS-specific), explicit measured anchor/peak selection using the same interactive graph engine, visual baseline/area overlay, review and method-specific validation. Do not register this result under the OLS-only run schema.
