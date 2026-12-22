# RHEO-01 · Oscillatory shear

Copy [kpa_rheology.py](../../../toolbox/kpa_rheology.py) and install NumPy.
VitriFit's Academic and Research License accompanies the code. See [SOURCE.json](SOURCE.json).

```python
from kpa_rheology import analyze_frequency_sweep, analyze_amplitude_sweep
r = analyze_frequency_sweep([1, 10], [1000, 1200], [1000, 500], frequency_unit="Hz", modulus_unit="Pa")
assert abs(r["complex_viscosity_pa_s"][0] - 225.079) < .001
a = analyze_amplitude_sweep([1,2,3,4], [100,100,100,90], [10]*4, plateau_points=3)
assert a["first_departure_strain_percent"] == 4
print("ok", r["crossovers"])
```

Pass unique positive integer `source_rows` in acquisition order. List any masked
IDs in `excluded_rows` and keep their original coordinates in the vectors.
Number observations, not text lines. A jump in `source_rows` means an omitted
observation, so blank or multi-line file records must not advance the count.
All vectors must align. Sorted outputs carry the input IDs. A source gap or
an excluded frequency inside a bracket suppresses log-frequency interpolation.
Measured equalities are reported separately. Use Hz or rad/s and Pa, kPa or MPa.

For amplitude, choose strain in % or fraction, or shear stress in Pa, kPa or MPa.
Select inclusive `plateau_start_row` and `plateau_end_row`, or use the lowest
`plateau_points` (default 5). At least three reference points and a higher
test amplitude are needed. The reference is median G′. The sample standard
deviation divided by that median may not exceed `max_plateau_cv` (0.03).
The first absolute relative deviation above `departure_fraction` (0.05)
marks departure. A deviation equal to the fraction is still in range. Percent,
fraction and modulus prefixes are converted on the written decimal value, so
the choice of unit cannot move a bound. Review instrument limits and enter `quality_flags` such as
slip or drift to withhold a bound. G″ is optional only for G′-only screening.

`screen_frequency_points` compares the two reports. Both condition dictionaries
need temperature_c, geometry_id, material_state_id and specimen_id. Supply
strain_percent for the frequency sweep and frequency_hz for the amplitude sweep.
Declare experiment_mode for non-oscillatory data. Only oscillatory shear with
measured matching conditions and strain-based evidence qualifies. No temperature
interpolation or step-strain inference. Legacy tolerance arguments cannot widen
evidence beyond exact temperature and roundoff-level frequency matching.
With source IDs, split reversing amplitude scans into monotone regions. Independent scientific review is pending.
