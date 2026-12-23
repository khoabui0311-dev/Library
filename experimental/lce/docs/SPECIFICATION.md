# Scientific specification and data contract (CP1–CP6)

Exact definitions are also in the code (`DEFINITIONS` in each module) and are written into every saved record.

## How sources were checked

Publisher sites are blocked in the environment where this was written. **No paper was opened.** The table rests on search-engine summaries,
so read the original before citing any of these in a paper.

| Topic | Source | What the search summary supports |
|---|---|---|
| Actuation strain, initial-length denominator | Review, *Adv. Funct. Mater.* 2026, [10.1002/adfm.202518797](https://doi.org/10.1002/adfm.202518797) | ΔL/L₀, with the sign chosen to keep contraction or extension positive |
| Actuation strain, hot-length denominator | *Nat. Commun.* 2026, [10.1038/s41467-026-72965-w](https://doi.org/10.1038/s41467-026-72965-w) | (L_cold − L_heat)/L_heat |
| Isotropic reference λ = L/L_iso | Search results include Tajbakhsh and Terentjev, [arXiv:cond-mat/0106138](https://arxiv.org/abs/cond-mat/0106138) | λ relative to the isotropic length; which result states it was not established |
| Blocking stress at held strain in a DMA | [PMC7412247](https://pmc.ncbi.nlm.nih.gov/articles/PMC7412247/) | Stress needed to hold the strain constant while heating |
| ½ · blocking stress · free strain | *Adv. Mater. Technol.*, [10.1002/admt.71401](https://doi.org/10.1002/admt.71401) | Used there as a work density |
| Work density per cycle and volume | Madden et al., *IEEE J. Ocean. Eng.* 2004, [10.1109/JOE.2004.833135](https://doi.org/10.1109/JOE.2004.833135) | Work of one cycle divided by actuator volume |
| Fixity and recovery ratios | Shape-memory literature, e.g. [PMC14671](https://pmc.ncbi.nlm.nih.gov/articles/PMC14671/) | ε_u/ε_m and (ε_m − ε_p)/(ε_m − previous ε_p) |
| Exchangeable-bond LCE | Pei et al., *Nat. Mater.* 2014, [10.1038/nmat3812](https://doi.org/10.1038/nmat3812) | Context only; no definition taken |
| Repeatability | [VIM 2.20](https://jcgm.bipm.org/vim/en/2.20.html), [2.21](https://jcgm.bipm.org/vim/en/2.21.html) | Same procedure, operator, system, conditions and place, over a short time |
| Repeated measurements are not extra n | Lazic et al., *PLoS Biol.* 2018, [10.1371/journal.pbio.2005282](https://doi.org/10.1371/journal.pbio.2005282) | Pseudoreplication |
| Sample SD, uncorrelated propagation | JCGM 100:2008 (GUM), 4.2 and 5.1 | Not confirmed from the text; standard statistics |

Papers use both denominators, and for L_cold = 20 and L_hot = 15 mm they give 25 % and 33.3 %. Always state which one you report.

## What is convention and what you choose

| Fixed by definition | You choose (no hidden default) |
|---|---|
| Formulas below, P = VI, SD with n − 1 | Reference length: cold, hot or fixed |
| Tension and elongation positive in work | Sign shown for strain: contraction or extension |
| Rows stay in file order | Single row or temperature-window mean for the cold and hot states |
| No extrapolation, no bridging of gaps | Cycle rows, exclusions, baseline, gap limits, tolerances, windows |

Two settings have defaults, both recorded: `crossing_rule` is `unique`, and the command line proposes the hot row at the peak temperature.

## Data contract

Track schema `kpa-lce-track-1`, config `kpa-lce-config-1`, result `kpa-lce-result-1`.

| Channel | Accepted units | Stored as |
|---|---|---|
| time | s, ms, min, h | s |
| temperature | degC, °C, C, K | °C |
| length, displacement | mm, cm, m, um, µm | mm |
| strain | 1, mm/mm, % | 1 |
| force | N, mN, kN | N |
| stress | MPa, kPa, Pa, N/mm² | MPa |
| voltage, current | V, mV, kV; A, mA, µA | V; A |
| cycle_marker | 1 | whole number, 0 = no cycle |

- Refused: kg, g and gf for force, mPa, psi, °F, `m` for time, unknown units, and a unit that contradicts the one in the header.
- An empty cell is a missing value and acts as a gap. Text, NaN and infinity stop the import and name the row.
- Every column declares its origin: `measured`, `instrument_derived` or `extrapolated`. A result that uses an extrapolated column is
  marked `extrapolated`, and it is not used for efficiency or comparison.
- `length` is the absolute gauge length. A relative signal is `displacement` (with the length at zero) or `strain` (with its reference length).
- Geometry needs its configuration: `initial`, `programmed`, `cold` or `hot`. Width × thickness, diameter or area, never a mixture.
- `measurement_kind`: `free_actuation`, `constant_load`, `blocked`, `load_displacement` or `electrothermal`.
- Masked rows and excluded cycles need a reason and stay in the record.

**Evidence states.** `measured`, `derived`, `interpolated`, `declared`, `estimate`, `extrapolated`, `unavailable` (always with a reason).
The toolkit never extrapolates.
**Record status.** `complete`, `complete_with_warnings`, `partial`, `unavailable`. All records say that they are not reviewed.

## Thermal actuation

L_c, L_h and L_e are the cold-start, hot and cold-end lengths.

| Quantity | Definition |
|---|---|
| Amplitude | 100 (L_c − L_h)/L_ref, L_ref = L_c, L_h or a fixed length. Heating extension is negative and is not clamped |
| Recovery; drift | 100 (L_e − L_h)/(L_c − L_h); 100 (L_e − L_c)/L_c |
| Observed transition at fraction f | Temperature where a leg reaches L_c + f (L_h − L_c). Both legs use the heating-leg lengths |
| Thermal hysteresis; strain hysteresis | T_heating − T_cooling at one length; ε_cooling − ε_heating at one temperature |
| Hysteresis area | ∮ε dT in row order, only if the end temperature returns within your tolerance |

These describe the length change. They are not assigned to a nematic transition, a glass transition or bond exchange.
A level that is crossed several times gives no value unless you chose the first or last crossing.

## Cycles, specimens and stability

- Cycles are proposed from temperature or a marker, then confirmed by you. Numbers never change.
- Repeatability uses included cycles whose cold and hot temperatures match the baseline within your tolerance. Others are listed with the reason.
  This SD is cycle-to-cycle within one specimen.
- Between specimens, each specimen gives one mean, and n is the number of specimens. With n = 1 there is no SD.
- Stability uses either cumulative hold time or cycle count, never both on one axis. Retention is relative to the entry you name.
  An excluded entry still adds its hold time.
- Rates are mean rates between two measured entries. An estimate between entries is labelled `estimate` with its assumption. Outside the range it is refused.
- Programming: strain (L_prog − L_init)/L_init, fixity (L_fixed − L_init)/(L_prog − L_init), recovery (L_prog − L_rec)/(L_prog − L_init).
  Treatments are compared only for one material, with a warning when more than one condition differs.

## Force, stress and work

- F_net = F − F_zero. The blocking force is its maximum or mean in your time and temperature window. The preload is subtracted separately.
- Blocking stress = F_net/A, engineering, with A in the declared configuration. Without geometry only the force is reported.
- If the length changes more than your limit in the window, the test is not called blocked. If the length was not recorded, a warning says it is unchecked.
- A 1 % larger width or thickness lowers the stress by 0.99 %. Declared uncertainties are combined as uncorrelated.
- Work on the specimen ∫F dL; output work is its negative. N·mm = mJ. Heating leg, cooling leg and loop are separate.
- Work density divides by A·L of one configuration, 1 mJ/mm³ = 1000 kJ/m³. A mismatch of configurations withholds it.
- Stress–strain work: engineering with engineering gives work per reference volume; true with true gives work per current volume. You confirm the common reference.
- A loop is called hysteresis only if it closes within your tolerance.
- ½σ_bε_free or σ_bε_free is available only as an `estimate` with your written justification. It is never used as work or for efficiency.
- Tests flagged `geometry_jamming`, `specimen_failed` or `slip` give no blocking stress or work.

## Joule actuation

- Different files are aligned only with a declared clock offset and how you found it.
- P = VI per row, for DC or resolved instantaneous signals. AC RMS values are refused, because real power also needs the phase.
- Energy adds the observed intervals only and reports the coverage. `linear` or `previous` (stepped supply) is your choice.
- Response time runs from the switch-on you declare to a fraction of the change between your baseline and plateau windows.
- Efficiency needs output work from a measured force and length, and gap-free energy over the same rows. Otherwise it is unavailable.
