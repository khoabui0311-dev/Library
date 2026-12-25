# Electrochemistry tools

## Reference modules (TH-REF-V3)

[Original source modules](../../sources/thuan-electrochemistry/modules/README.md) — 14 ESM modules, attributed to Thuan PHAM. Import individual modules for research and independent comparison. Every module remains HOLD for production reuse.

## ECHEM-BASIC-01

[echem-basic.mjs](echem-basic.mjs) ports Thuan PHAM's EC module (copied unchanged in the block marked VERBATIM) and the
potential-scale, iR, Cdl/ECSA and activity code of the V3 Electrocatalyst tab, with the reaction and reference-electrode
tables generated from the original HTML. Used with the author's permission, confirmed to the repository owner; no open
license is asserted. Copy-paste file: [`toolbox/kpa_echem_basic.mjs`](../../toolbox/kpa_echem_basic.mjs).
Tests: `node tests/echem-basic.test.mjs`.

## EIS-01

[eis.mjs](eis.mjs) contains the EIS part of Thuan PHAM's Memb module unchanged (circuit parser, element impedances,
multi-start Levenberg-Marquardt fit, HF intercept, arc, inductance, resistance methods), the impedance
role guessing (from the piezoionic V3 app), and small wrappers (spectrum, circuit, fitEIS, model, bode, logFreqs). Used with the author's
permission, confirmed to the repository owner. Copy-paste file: [`toolbox/kpa_eis.mjs`](../../toolbox/kpa_eis.mjs).
Tests: `node tests/eis.test.mjs`.

## CV-01

[cv.mjs](cv.mjs) contains Thuan PHAM's Dunn and Kin modules unchanged and wrappers that follow the V3 app
(prepareCurves, dunn, trasatti, kinetics). Used with the author's permission, confirmed to the repository owner.
Copy-paste file: [`toolbox/kpa_cv.mjs`](../../toolbox/kpa_cv.mjs). Tests: `node tests/cv.test.mjs`.

## GCD-01

[gcd.mjs](gcd.mjs) contains Thuan PHAM's GCD, RFB and Dunn modules unchanged and wrappers that follow the V3 app
(gcdSeries, rfbCycling, polarizationSet, pseudoOCV, ocvFit, selfDischargeSet). Used with the author's permission,
confirmed to the repository owner. Copy-paste file: [`toolbox/kpa_gcd.mjs`](../../toolbox/kpa_gcd.mjs).
Tests: `node tests/gcd.test.mjs`.

## MEMBRANE-01

[membrane.mjs](membrane.mjs) contains Thuan PHAM's Memb and Instr modules unchanged and wrappers that follow the V3
membrane tab (temperatureSeries, conductivity, membraneResistance). Used with the author's permission, confirmed to
the repository owner. Copy-paste file: [`toolbox/kpa_membrane.mjs`](../../toolbox/kpa_membrane.mjs).
Tests: `node tests/membrane.test.mjs`.

## PIEZO-01
`piezo.mjs` -> [`toolbox/kpa_piezo.mjs`](../../toolbox/kpa_piezo.mjs). Piezoionic recordings: load channel to stress or
strain, loading events, transient fits (step, relax, rd, rdp by AICc), sensitivity and median time constants, fit of a
whole recording, lock-in and band-pass fit for periodic loading, alignment of a separate load log; Butler-Volmer
polarisation fit and CV at several scan rates. VERBATIM Piezo and PzGlobal from Thuan PHAM's piezoionic V3 app (used
with permission; no open-source license asserted); wrappers follow chan, srcEvents, srcAnalysis, sensitivity, medTaus,
gfOf, perOf, estimateShift, lsvFit and cvRes. Tests: `tests/piezo.test.mjs` (101 checks) on recordings made by the
module's own generators (self-consistency, not a comparison with real recordings).

## PZSIM-01
`pzsim.mjs` -> [`toolbox/kpa_pzsim.mjs`](../../toolbox/kpa_pzsim.mjs). Simulation of a piezoionic gel cell: poroelastic
mechanics by finite elements and ions by Nernst-Planck (convection, barodiffusion, fixed charges) with thin or resolved
double layers, in 1D, axisymmetric 2D or a 3D in-plane strip; characteristic times; fit of E and permeability to a
measured displacement and of up to five parameters to a measured voltage. VERBATIM PzSim and PzFit and the simulation
UI code (DEF, CASES, MAT, engineParams, problems, FP) from Thuan PHAM's piezoionic V3 app (used with permission; no
open-source license asserted); wrappers follow startRun, startMechFit, useMech and startVoltFit. Tests:
`tests/pzsim.test.mjs` (58 checks): the guide's PNP benchmark and its analytic hold value, Terzaghi's consolidation for
the mechanics, fits recovering known parameters.

## PZSIM-02
`pzsim-analysis.mjs` -> [`toolbox/kpa_pzsim_analysis.mjs`](../../toolbox/kpa_pzsim_analysis.mjs). Works on a finished
PZSIM-01 simulation, which stays unchanged: sections of the stored fields on the solver's cells, the original's
leave-one-out split of the voltage with its remainder, a split along a path, the original's comparison with a
recording and residuals with stated choices (also for stretches without points), voltages the engine does not resolve, the size
of the electro-osmotic feedback it leaves out, conservation, finer mechanics steps, refinement over three or more levels.
Experimental: the methods need an independent review. Tests: `tests/pzsim-analysis.test.mjs`,
`tests/test_pzsim_reference.py`. How accurate the engine is, and what is not settled:
[`research/pzsim-qualification`](../../research/pzsim-qualification/README.md).

## KPA-NUMERIC-01

[core.py](core.py) is an independent Python/NumPy seed with explicit units. It is not a port or wrapper of Thuan's code.

| Function | Contract |
|---|---|
| parse_number | Explicit decimal separator; reject conflicts |
| read_table | Explicit delimiter/header count; stable column IDs, raw fields |
| integrate | Increasing coordinate; coverage and omitted intervals; partial opt-in |
| integrate_power | Signed J; piecewise linear I (A) and V (V) on increasing seconds; segment switching separately |
| conductivity | Ohm, µm and cm geometry → S/cm; no default area |
| propagate_sum | PSD covariance → standard uncertainty; unknown covariance is not zero |
| dunn_point | Positive scan rate V/s, current A; one branch/potential, at least 3 distinct rates |
| arrhenius | K, S/cm, unweighted log fit → Ea in J/mol |
| rc_impedance | Hz, Ω, F; analytic Rs+(R||C); returns complex Z |
| hydrogen_energy | V and FE fraction in (0,1] → cell-only kWh/kg H2 |

Run `python -m pytest -q tests/test_electrochemistry_core.py` from repository root. 18 tests passed locally in Python 3.13.5 / NumPy 2.3.5. This is a tested candidate, not scientific release approval. No full workflows or independent review are claimed.
