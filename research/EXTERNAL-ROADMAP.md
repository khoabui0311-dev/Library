# External intake — actionable work packages

Library-only; no downstream app change or automation authorized. Only execute approved scope. Stage RESEARCHED -> candidate adapter -> tested -> independently validated -> READY.

| WP | Assets | Deliverable | Gate |
|---|---|---|---|
| A01 | EXT01 | GI-PICK-01 experimental point/segment selection, source rows, overlap policy | T01, browser integration and 100k-point benchmark |
| A02 | EXT02–03 | Renderer-independent region and line state machine; preview vs commit | T02, no scientific solver on drag |
| A03 | EXT04 | Glide grid adapter spike, not dataset rewrite | T03, owner UX and memory/latency measurement |
| A04 | EXT05–06 | Explicit baseline API and synthetic accuracy comparisons | T04, method choice recorded |
| A05 | EXT07–09 | Instrument import/calibration comparison; MPR remains HOLD | T05–06, license and scientific acceptance |
| A06 | EXT10–11 | Lin-KK adapter and safe circuit grammar study | T07, no arbitrary eval, independent review |
| A07 | EXT12 | Units adapter and case-sensitive declared-unit checks | T08, released version compatibility |
| A08 | EXT13 | Confidence/profile interval adapter | T09, known reference models |

## Proposed acceptance scenarios (not executed except preliminary T01 subset)
- T01: screen-space projection on transformed axes; midpoint of (0,0)-(10,0) from (5,2) distance 2, t=.5, no measured row; nearest point mode separate; no gap bridging, repeated X, hidden curves, duplicate IDs, overlap chooser, plot clipping, log/reversed/Y2, decimation/source mapping; measure 1k/10k/100k points on fixed hardware. Current prototype uses first tie and linear scan; future UI chooser required.
- T02: preview-only movement; pointer release commits one command, cancel restores original; independent left/right handles, explicit crossing/clamping; data anchoring after zoom, no solver on move; reject invalid bounds.
- T03: 100k rows; ragged paste, 100x20 block undo one action, exact original tokens, multiple independent X/Y and error columns; keyboard/clipboard accessibility; compare existing grid on same machine.
- T04: synthetic baseline b(x)=0.1+0.002x plus known Gaussian peaks/noise; compare baseline RMSE and integrated peak bias vs known baseline; positive/negative peaks, uneven x, missing data, nonconvergence; record parameters and raw bytes unchanged. Scientific thresholds require method owner.
- T05: synthetic and licensed instrument examples; compare MPT/MPR same acquisition (where available), units, time, cycle, order, original file SHA; unsupported firmware explicitly rejected. Reader dependencies independently licensed.
- T06: explicit reference offset, current vs density and iR correction; for I=0.01 A, R=10 ohm, E=0.5 V under anodic-positive convention, E corrected=0.4 V; area 2 cm2 gives 5 mA/cm2; already-corrected data not transformed twice.
- T07: Z=R_s+R_p/(1+j*2*pi*f*R_p*C), positive frequencies, known Rs/Rp/C, sign convention and residual weighting; clean vs perturbed spectra, Lin-KK residuals not a circuit uniqueness claim; grammar rejects arbitrary calls/attributes/imports. No eval of raw input.
- T08: 1 GPa=1000 MPa, 1 mPa=1e-3 Pa, 0 C=273.15 K absolute, delta C not absolute C; incompatible dimensions and scientific quantities rejected; raw unit token preserved.
- T09: known linear least squares and constrained nonlinear fit; independently compare interval coverage/definition, parameter bounds, covariance singularity and nonidentifiability; report failure, never invent confidence; frozen fit hash unchanged after review.
