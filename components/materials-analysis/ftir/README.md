# FTIR spectra

FTIR-CORE-01 measures bands a user selected. Copy [`toolbox/kpa_ftir.py`](../../../toolbox/kpa_ftir.py).

| File | Content | Method identifier |
|---|---|---|
| `ftir_band.py` | Position, height and signed area above a two-anchor straight baseline | `ftir_band_two_point_baseline_v1` (`cl17-band-2`), unchanged |
| `ftir_band.py` | The same construction for arbitrary intensity with a declared polarity | `ftir_arbitrary_band_two_point_baseline_v1`, new |
| `ftir_ratio.py` | Band ratio and conversion series, absorbance only | `ftir_band_ratio_v1`, `ftir_band_ratio_conversion_v1` (`cl24-ratio-1`), unchanged |
| `ftir_tools.py` | Selection by wavenumber, several bands, T/A conversion, normalization, before/after change | `ftir_nearest_observed_row_v1`, `ftir_reference_band_normalization_v1`, `ftir_band_change_v1`, new |

## Definitions

- Baseline: the line through two observed anchor rows. Area: trapezoids over absolute wavenumber steps, so ascending
  and descending files agree.
- Peak: the unique interior observed extremum. Its position is as fine as the sampling step.
- Ratio: target over reference, height or area, absorbance only. A reference that is not positive is refused.
- Normalization: every observation divided by the reference height or area. The recorded baseline stays in.
- Conversion: A = −log10(%T / 100). Values above 100 %T become small negative absorbances and are counted.
  Zero or negative transmittance is refused.
- Comparison: both spectra need the same signal type, reference and limits. A position change no larger than the
  sampling step is marked `within_sampling`.

## Limits

No smoothing, interpolation, ATR or water-vapour correction, deconvolution, library search or chemical assignment.
Heights and areas compare amounts only at equal path length and contact. No ASTM or ISO claim.
Tests use synthetic data. Independent scientific qualification is pending.

## Why ANA-PEAK-AREA-01 is not substituted

It uses binary arithmetic and exact ties. The saved CL-17 and CL-24 results need exact sums and a stated tie rule.
A test compares both on the same triangle.
