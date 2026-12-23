# Inventory, reuse and architecture (CP0)

Library reference `a5b8d44fab4405d8740739d12459e3a679ffaa41`. Host reference (read-only) VitriFit
`4338d906aeef3bde4b0a269a039f1cb22b4c2870`.

## Library tools

| Need | Library tool | Decision |
|---|---|---|
| CSV and XLSX import, row IDs, SHA-256, decimal sign | WB-IMPORT-01 `kpa_table_import` | **Used unmodified.** Its limits apply: 16 MiB and 1,000,000 cells per file |
| Canonical JSON digest | WB-IMPORT-01 `digest` | **Used unmodified** |
| Straight-line fits | ANA-OLS-01 `kpa_ols` | **Used unmodified** for the cycle trend and hold slope |
| ∫VI dt | KPA-NUMERIC-01 `integrate_power` | **Used unmodified** for linear V and I, on each run between gaps. Held signals use the same formula written here, because they jump |
| Quick plots | KPA-OVERLAY-01 `kpa_overlay_plot` | **Used unmodified** by `render`. No new renderer |
| ∫F dL, ∫σ dε | KPA-NUMERIC-01 `integrate` | Not usable: it needs strictly increasing x, and actuation paths reverse |
| Mean and SD | SCIPLOT-01 `summary` | Not used: it drops missing values silently and gives SD 0 for n = 1. Here n = 1 has no SD |
| Publication figures | PUB-FIGURE-01, SciPlot Studio, Figure Studio | Left to the host. This tool exports series and a render spec |
| Peak, TGA, DSC, FTIR, rheology, relaxation, electrochemistry | – | Not needed |

The tools are loaded from `toolbox/` at run time. `kpa_lce/pins.json` holds their git blob IDs and every record says whether they match.

## Work in progress, read but not copied

| Pull request | Overlap | Decision |
|---|---|---|
| #64 MECH-TENSILE-01 `79ed2fe` | Signed work, loops, level crossings | Not accepted, so not imported or copied. A 6-line path integral was written here. It agrees with #64 `signed_work` on 200 random paths (difference 0). Replace it if #64 is accepted |
| #63 DMA-PROTO-01 `84dc187` | Gap-aware lookup, isothermal holds | Not accepted, not imported. Same principle: no value across a gap |

## VitriFit 2.0

| Host module | What it has | Relation |
|---|---|---|
| `vitrifit2/actuation.py` | Length cycles from endpoints, cold and hot reference, drift, retention, saved reports, up to 500 cycles | Same formulas; agreement checked by `reference/compare_host.py`. New here: transition temperatures, hysteresis, windows, gaps, SD, matched conditions |
| `vitrifit2/actuation_stability.py` | Cumulative hold series over saved reports | Same retention definition. New here: rates, threshold brackets, labelled estimates, free choice of baseline |
| `vitrifit2/actuation_comparison.py` | Up to 10 cycles, work at a confirmed constant load | Same values. New here: work from a measured force, zero, reversal, configuration check |
| `vitrifit_dma/tensile.py` | Stress, strain, modulus, toughness | Stays the owner of tensile tests |
| `vitrifit2/numeric_dataset.py` (Workbook) | Stable columns, units, saved datasets of up to 100,000 rows | Future data source, see [HOST-INTEGRATION](HOST-INTEGRATION.md) |
| – | Blocking force and stress, Joule power and energy, efficiency | Not found in the host actuation modules; new here |

## Architecture

```
file → contract.build_track → Track (canonical units, NaN = missing, row IDs)
                                 │
 cycles.propose → owner confirms ┤
                                 ├─ actuation · cycles.repeatability · stability
                                 ├─ mechanics (blocking, work, labelled estimate)
                                 └─ electro (alignment, energy, response, efficiency)
                                          ↓
                       pipeline.analyze → record.save / reopen / check
                                          ↓
                                  compare · figure series
```

The analysis modules take arrays and plain dictionaries and return plain dictionaries. They read no files and know no UI.

All code sits in `experimental/lce/`, outside `components/`, `toolbox/`, `tests/` and `TOOLS.json`. The toolbox generator does not
see it, and the Library CI does not run its tests.
