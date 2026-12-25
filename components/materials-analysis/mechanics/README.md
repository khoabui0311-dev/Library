# Uniaxial tensile mechanics (MECH-TENSILE-01, experimental)

`tensile_mech.py` → `toolbox/kpa_tensile_mech.py`. Plain arrays in, dicts out; units are in the argument
names (strain mm/mm, stress Pa, force N, displacement mm, compliance mm/N, time s). No unit conversion,
smoothing, resampling, loop closure or extrapolation. Every value that cannot be read from the measured rows is
returned as `available: False` with a reason. The definitions are in `DEFINITIONS` inside the module.

| Function | Purpose |
|---|---|
| `window_work(strain, stress, strain_low, strain_high, end)` | Work and mean stress over a strain window, endpoints interpolated; refused without full coverage |
| `signed_work(strain, stress, start, end)` | Trapezoidal ∫σ dε in record order (negative where strain decreases) |
| `level_crossings`, `value_at` | Where a measured sequence reaches a level; interpolation only between bracketing rows; several hits are ambiguous |
| `propose_reversals(strain, min_amplitude)` | Proposed reversal rows and cycles (start, peak, end) for the user to confirm; holds reported |
| `analyze_cycles(strain, stress, cycles, time_s, reference_stress, closure tolerances)` | Loading/unloading work, recovered energy, net cycle work ∮σ dε, loss ratio, closure, residual strain at a reference load, rests, drift |
| `compare_cycles(..., matched_strain, peak_strain_tolerance)` | Retention, softening, stress at a matched strain; unequal ranges flagged |
| `secant_modulus`, `tangent_modulus` | Secant between two strains (or from the origin); OLS tangent over ±h (ANA-OLS-01) |
| `offset_yield`, `observed_yield` | Offset-line intersection after the elastic window; first stress maximum followed by a declared drop |
| `correct_zero`, `correct_compliance`, `correct_toe` | Explicit corrections with formula; compliance refuses an extensometer signal |

Window ends and declared limits (`min_drop`, `min_amplitude`, tolerances) are compared as the decimals you typed: a row at
exactly the limit belongs to it, and a tolerance of 0 means equal.

Sign convention: `net_work = W_load + W_unload` (record order). Positive = energy dissipated (loading branch above
the unloading branch). It equals the enclosed loop area only when the closing chord does no work (same start and
end strain, or zero stress at both); otherwise the loop is reported `open` and the value is the net cycle work.

## References for the definitions (no standard compliance claimed)

- Work per volume and hysteresis: I. M. Ward, J. Sweeney, *Mechanical Properties of Solid Polymers*, 3rd ed., Wiley (2013), ch. 5 and 7.
- Stress softening between cycles (Mullins effect): J. Diani, B. Fayolle, P. Gilormini, "A review on the Mullins effect", *Eur. Polym. J.* 45 (2009) 601–612.
- Linear viscoelastic loss per cycle (πηωA² for a Kelvin–Voigt solid): J. D. Ferry, *Viscoelastic Properties of Polymers*, 3rd ed., Wiley (1980), ch. 1.
- Offset yield and secant/tangent moduli: G. E. Dieter, *Mechanical Metallurgy*, SI ed., McGraw-Hill (1988), ch. 8.
- Machine compliance δ_specimen = δ − C·F: S. R. Kalidindi, A. Abusafieh, E. El-Danaf, "Accurate characterization of machine compliance for simple compression testing", *Exp. Mech.* 37 (1997) 210–215.

The test standards for plastics (e.g. ISO 527, ASTM D638) define their own specimen, speed and evaluation rules;
this tool has not been checked against any of them and does not claim conformity.

## Validation

Closed-form synthetic tests in `tests/test_tensile_mech.py`: elastic zero loss, triangular open loop, Kelvin–Voigt
loop on nonuniform time, offset and unequal strain ranges, incomplete cycles, rest periods, matched-strain
softening, piecewise-linear secant/tangent/offset yield, multiple crossings, brittle/no-yield, corrections with zero,
negative and invalid inputs, reproducibility. No measured data; no independent scientific review yet.

License: KPA original code (no third-party code copied).
