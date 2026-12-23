# VitriFit integration plan

A specification only. Nothing in VitriFit was changed. Reference: `4338d906aeef3bde4b0a269a039f1cb22b4c2870`.

## Decide first

1. **Row rules under thermal lag.** VitriFit's `propose_cycles` takes the last row above the hot threshold and the first row back at the cold threshold. On a ramp
   without a dwell that hot row is below the peak: with a 100 °C threshold on a synthetic 30 → 120 → 30 °C ramp it proposes 102 °C. VitriFit warns when the row is more
   than 2 °C below the maximum, and the user can edit it. Decide whether the host offers the choices of this toolkit for both rows, and whether it shows the largest
   contraction and the recovery at the end of the cold dwell beside the chosen rows.
2. **One owner per number.** Contraction, drift, retention and constant-load work exist in both codes with the same formulas. Keep one implementation:
   either the host calls this package, or this package drops those parts.
3. **#64 and #63.** If they are accepted, their signed-work and gap-aware lookup functions replace the small ones here.

## Interfaces

| Host part | Contract |
|---|---|
| Workbook (`vitrifit2/numeric_dataset.py`) | A saved dataset with its ID and SHA-256 becomes a `Track`: column → channel, unit and origin, all chosen by the user. Missing cells become `None`. No second importer |
| Material card (material → batch → sample → specimen) | `specimen_id`, `sample_id` and `material_class` come from the card, never typed twice. Programming history belongs to the specimen; conditions to the measurement |
| Saved records | One new additive table with the config, result JSON, source dataset ID and hash, and `record_sha256`, protected against update and delete like `v2_actuation_reports`. Old actuation reports stay readable and are not migrated |
| Stale state | The rules of `record.check`: source, config, cycle selection, code or Library tool changed |
| Figure Studio | `figures.json` plus series. The host renders. It must keep `segment` breaks and `connect: false`, show excluded cycles as excluded, and never refit after a style change |
| Method selection | The settings of [SPECIFICATION](SPECIFICATION.md), shown before the calculation. Required choices start empty |
| Package | Vendored single files with pins, as the host already does. Needs an accepted Library tool first |

Proposed routes, all under `/api/lce`: `POST /track`, `POST /cycles/propose`, `POST /preview`, `POST /records`, `GET /records/{id}`, `GET /records/{id}/status`, `POST /compare`.
`preview` returns a digest and `records` accepts only that digest, as the host's actuation reports do now.

## Screens

```
LCE actuation ─ specimen IPN-3 · film B · 5.0 × 0.40 mm (cold)
┌ 1 Data ┬ 2 Cycles ┬ 3 Method ┬ 4 Result ┬ 5 Compare ┐
│ Dataset  run-12 (saved, 12,040 rows)                  │
│ Column            Quantity      Unit     Origin       │
│ Temp (degC)       temperature   degC     measured     │
│ L (mm)            length        mm       measured     │
│ 3 empty cells kept as gaps                            │
└───────────────────────────────────────────────────────┘

┌ 2 Cycles ─────────────────────────────────────────────┐
│ [ T and L against time; cycles shaded; rows draggable ]│
│  #   start    hot     end     use  reason              │
│  1   r-2      r-31    r-61    no   conditioning        │
│  2   r-61     r-91    r-121   yes                      │
│ 11   r-601    r-631   r-661   no   grip slipped        │
│ Hot row: peak ▾   Cold end: first return ▾             │
│ Proposed from thresholds 30.5 / 100 °C      [Confirm]  │
└───────────────────────────────────────────────────────┘

┌ 4 Result ─────────────────────────────────────────────┐
│ Contraction, cold reference   29.4 ± 0.35 %            │
│   18 cycles of one specimen (cycle-to-cycle SD)        │
│ Output work density           unavailable              │
│   The area is for the programmed state, not cold       │
│ Current ● · experimental, not reviewed     [Save]      │
└───────────────────────────────────────────────────────┘
```

## Stages

| Stage | Work | Accepted when |
|---|---|---|
| A | Independent scientific review of the definitions; owner tests real files (see [QUALIFICATION](QUALIFICATION.md)) | Reviewer signs the specification; differences on real files are explained |
| B | Move to `components/materials-analysis/lce/`, add `TOOLS.json` entry, tests in Library CI | CI passes and the single file runs alone. Needs approval to change the toolbox |
| C | Read-only host adapter: Workbook dataset → preview | Same numbers as the command line on the same data; old reports unchanged |
| D | Saved records, stale state, backup and restore | Round trip, damaged and stale records covered by host tests |
| E | Screens and Figure Studio | The owner completes one real cycle, blocking and Joule analysis on Windows |
| F | Retire duplicate calculations | Owner decision after comparing old and new values |

Thermal cycles go first, then blocking and work, then Joule. Each stage is its own draft pull request.
