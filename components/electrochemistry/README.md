# Electrochemistry tools

## Reference modules (TH-REF-V3)

[Original source modules](../../sources/thuan-electrochemistry/modules/README.md) — 14 ESM modules, attributed to Thuan PHAM. Import individual modules for research and independent comparison. Every module remains HOLD for production reuse.

## ECHEM-BASIC-01

[echem-basic.mjs](echem-basic.mjs) ports Thuan PHAM's EC module (copied unchanged in the block marked VERBATIM) and the
potential-scale, iR, Cdl/ECSA and activity code of the V3 Electrocatalyst tab, with the reaction and reference-electrode
tables generated from the original HTML. Used with the author's permission, confirmed to the repository owner; no open
license is asserted. Copy-paste file: [`toolbox/kpa_echem_basic.mjs`](../../toolbox/kpa_echem_basic.mjs).
Tests: `node tests/echem-basic.test.mjs`.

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
