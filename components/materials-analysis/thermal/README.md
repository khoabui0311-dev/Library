# Thermal analysis: TGA and DSC · experimental

Copy one generated file, `toolbox/kpa_tga.py` (TGA-CORE-01, standard library only) or `toolbox/kpa_dsc.py`
(DSC-CORE-01, NumPy), with its header. Extracted from VitriFit. [SOURCE.json](SOURCE.json) lists the upstream
blobs and changes. [LICENSE](LICENSE) allows non-commercial academic and research use.

## TGA definitions

| ID | Result |
|---|---|
| `tga_declared_reference_basis_v1` | mg and percent of one declared reference mass |
| `tga_loss_threshold_crossing_v1` | T5, T10, T50. One downward crossing between adjacent rows, linear in temperature |
| `tga_residue_at_temperature_v1` | Residue on an observed row, or interpolated between adjacent rows and labelled so |
| `tga_dtg_three_point_v1` | Signed dm/dT, unequal spacing, fastest loss at an observed row |
| `tga_dtg_time_three_point_v1` | Signed dm/dt per second, same formula |
| `tga_dtg_supplied_extremum_v1` | Fastest loss in an instrument DTG column whose sign is declared |
| `tga_onset_tangent_intersection_v1` | Two least-squares lines |
| `tga_onset_tangent_at_max_dtg_v1` | Baseline and the tangent at the dm/dT minimum |
| `tga_mass_loss_steps_v1` | Loss per ordered interval, sum and loss outside the intervals |

Pass `rows` with the original row numbers when observations were excluded. A crossing whose bracket spans an
excluded row returns `masked_bracket` with the bracket and no temperature.

## DSC definitions

| ID | Result |
|---|---|
| `dsc_midpoint_half_step_height_v1` | Approved Tg midpoint, unchanged |
| `dsc_tg_two_tangent_onset_endset_v1` | New. Line through a selected transition window against both baselines |
| `dsc_endpoint_baseline_peak_v1` | Observed extremum and signed area over a straight endpoint baseline |
| `turning_point_hysteresis_v1` | Heating and cooling passes proposed from temperature |
| `dsc_cycle_order_v1` | New. Passes numbered per direction, short holds not counted |

Enthalpy (J/g) = area / scan speed, divided once by the mass only for total heat flow. Endothermic is positive.

**Decision required:** the owner has not approved the onset/endset definition. The alternative is a tangent at the
inflection point, which needs an agreed derivative and smoothing policy for noisy data.

## Why existing tools are not substituted

- ANA-PEAK-AREA-01 uses the same trapezoid but binary arithmetic and exact ties. The VitriFit method needs a 1e-12
  relative tie rule and exact sums for its saved results. Tests compare both.
- ANA-OLS-01 gives the same line. The midpoint keeps its own centered formula so saved digests can be reproduced
  bit for bit. Tests compare both.
- KPA-NUMERIC-01 integration has no baseline, direction or event convention.
