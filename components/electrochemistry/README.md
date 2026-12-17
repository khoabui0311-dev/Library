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
