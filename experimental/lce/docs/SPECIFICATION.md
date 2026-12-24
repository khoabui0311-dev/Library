# Scientific specification and data contract (CP1–CP6)

Exact definitions are also in the code (`DEFINITIONS` in each module) and are written into every saved record.

## How sources were checked

**Read in the original:** Tajbakhsh and Terentjev (arXiv version) and VIM 2.20 and 2.21. **Not opened:** all the others. Publisher sites are blocked here and
PMC asks for a human check, so those rows rest on search-engine summaries. Read the original before citing them in a paper.

| Topic | Source | What the text or the search summary supports |
|---|---|---|
| Actuation strain, initial-length denominator | Review, *Adv. Funct. Mater.* 2026, [10.1002/adfm.202518797](https://doi.org/10.1002/adfm.202518797) | ΔL/L₀, with the sign chosen to keep contraction or extension positive |
| Actuation strain, hot-length denominator | *Nat. Commun.* 2026, [10.1038/s41467-026-72965-w](https://doi.org/10.1038/s41467-026-72965-w) | (L_cold − L_heat)/L_heat |
| Isotropic reference λ = L/L_iso | Tajbakhsh and Terentjev 2001, [arXiv:cond-mat/0106138v3](https://arxiv.org/abs/cond-mat/0106138) | **Read.** λ = L/L₀ with L₀ the length of the same sample in the isotropic phase; elongation on cooling |
| Blocking stress at held strain in a DMA | [PMC7412247](https://pmc.ncbi.nlm.nih.gov/articles/PMC7412247/) | Stress needed to hold the strain constant while heating |
| ½ · blocking stress · free strain | *Adv. Mater. Technol.*, [10.1002/admt.71401](https://doi.org/10.1002/admt.71401) | Used there as a work density |
| Work density per cycle and volume | Madden et al., *IEEE J. Ocean. Eng.* 2004, [10.1109/JOE.2004.833135](https://doi.org/10.1109/JOE.2004.833135) | Work of one cycle divided by actuator volume |
| Fixity and recovery ratios | Shape-memory literature, e.g. [PMC14671](https://pmc.ncbi.nlm.nih.gov/articles/PMC14671/) | ε_u/ε_m and (ε_m − ε_p)/(ε_m − previous ε_p) |
| Exchangeable-bond LCE | Pei et al., *Nat. Mater.* 2014, [10.1038/nmat3812](https://doi.org/10.1038/nmat3812) | Context only; no definition taken |
| Repeatability | [VIM 2.20](https://jcgm.bipm.org/vim/en/2.20.html), [2.21](https://jcgm.bipm.org/vim/en/2.21.html) | **Read.** Same procedure, operators, system, conditions and place; replicates on the same or similar objects over a short time |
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

Settings with a default, always recorded: `crossing_rule` is `unique`, and `count_from_c` is halfway between the cold and hot thresholds.
The hot row and the cold-end row have no default. A warning without your tolerance uses 10 % for rates and durations, 1 °C for stability conditions,
2 °C for a hot row below the peak, 2 % for a reference length and 1 % for a length change after the chosen row.

## Data contract

Track schema `kpa-lce-track-1`, config `kpa-lce-config-1`, result `kpa-lce-result-2`. Results of version 0.1.0 must be analyzed again.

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

- Refused in the config: kg, g and gf for force, mPa, psi, °F, `m` for time and unknown units.
- A header that names another unit stops the import, also for units that are not converted here: `Force (g)`, `Temp (°F)`, `Stress (psi)`, `Force (V)`.
  Different spellings of one unit are equal (`℃`, `deg C`, `N/mm²` = `MPa`). Nothing is converted because of a header.
- A header without a clear unit (`Force`, `Temp (sample)`, `Stress (mpa)`) needs `unit_basis` in that column: how you know the unit. It is kept in the record.
  It cannot override a contradiction. The rules are in `kpa_lce/headers.py`.
- A header with a possible scale factor needs `unit_basis` too: `Force (10^-3 N)`, `Force ×10⁻³ N`, `Force (N) x1000`, `Time (10^3 s)`, `Force k N`.
  The factor is never applied. You state in `unit` what the numbers in the file are in: the plain unit or the scaled one (`N` or `mN` for `10^-3 N`; also `kN`,
  because an axis label such as `Force x10^3 / N` can mean either direction). Any other unit is still a contradiction. The record keeps the header, your unit,
  your statement and `unit_from: owner`.
- Inside the bracket of the unit only known describing words (`corrected`, `raw`, `oven` …) and a channel or sample number may stand. Any other word or number asks.
- Outside, a number may be part of the name: `Channel 2`, `Force_1`, `Sample 1000`, `L0`, `S100`, `Pt100`, `2024-11-05`, `at 120 °C`. It asks beside a sign (× * / ^ x), as a decimal,
  as 100, 1000 …, and next to the unit from 10 up. So `Force 10 (N)`, `Temp 10 (°C)` and `Load Cell 500 N (N)` ask; `Channel 10 (N)` does not.
- A power or factor in words asks too, with any number, before or after the word: `10 exp -3`, `10 EE -3`, `exp(-3)`, `10 to the power of 3`; `factor 10`, `scale: 10`, `gain 20`,
  `10 times`, `multiplied by 5`, `divided by 10`, `10-fold`, `per 10`, `tenths`. So `Scale 1 (N)`, `Force_2_scaled (N)` and `Exp-2 Force (N)` ask, and `(N, exp 2)` inside the bracket.
  `Exp 2 Force (N)`, `Force exp 2 (N)` and `Channel 2 gain (N)` are names.
- A scaling word without a number outside the bracket, such as `Force scaled (N)`, does not ask: it states no factor, and `Scale (N)` or `Times (s)` are ordinary names. `(N, scaled)` asks.
- Not recognised as a factor; check these yourself:
  - glued to a word: `Forcee-3 (N)`, `Forcekilo (N)`, `Force10 (N)`, `Forcex10 (N)`; also `Force_10 (N)`
  - at the start: `10 Force (N)`, `E3 Force (N)`, `micro Force (N)`, `per 10 Force (N)`
  - a small number after a word that is not known as a scaling word, or in another language: `Force (N) ratio 10`; `Force (N) exp 3` is read as experiment 3
  - a second unit outside the bracket of the unit: `Force mN (N)`, `Force (N) in mN` are read as `N`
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

| Largest change | The amplitude formula with the length furthest from L_c between the cycle start and the chosen cold end |
| Recovery at dwell end | Recovery and drift with the last length of the cold dwell |
| Heating rate | (T_peak − T_start)/(time to the first row at the peak) |

**Thermal lag.** If the specimen follows the sensor late, the peak temperature and the largest contraction are different rows. You choose the hot row:
`peak`, `hold-end`, `shortest` or `longest` in a window you give, or a row by hand. You choose the cold end: `first-return`, `dwell-end`, or a row by hand.
Each result names the rule behind each row; a row you change in the proposal is marked `manual`. The largest change and the recovery at the end of the dwell
are always reported beside your choice, with a warning when they differ.

These describe the length change. They are not assigned to a nematic transition, a glass transition or bond exchange.
A level that is crossed several times gives no value unless you chose the first or last crossing.

## Cycles, specimens and stability

- Cycles are proposed from temperature or a marker, then confirmed by you. Numbers never change.
- Every excursion that reaches `count_from_c` gets a number. One that starts before the file, does not return to cold, or misses the hot threshold is listed as
  excluded with the reason. You can bring it back with a reason, except when it has no cold start. Smaller excursions are counted in a note.
- A gap in the numbers, a changed row, and a warm excursion that no listed cycle covers give a warning.
- Repeatability uses included cycles whose cold, hot-row and peak temperatures, and heating rate if you give `rate_tolerance_pct`, match the baseline. Others are listed with the reason.
  This SD is cycle-to-cycle within one specimen.
- Between specimens, each specimen gives one mean, and n is the number of specimens. With n = 1 there is no SD. Specimens cut from one `sample_id` are counted
  as such, and mean and SD with each sample counted once are given too.
- A comparison checks every value it uses. The conditions are those of that cycle: hot-row, cold and peak temperature, heating rate, time to the hot row, and your
  declared conditions. Definition, measurement kind, area state, statistic, load, state rule and row rules must be equal. Otherwise it stops. You can choose one
  with `reference_basis`, or accept a difference by name and with a reason in `accept_basis_differences`.
- One recording under two specimen names is refused: same values, or the same rows of the same column. Two columns of one file, or different rows, are allowed.
- Every value that is not used is listed in `excluded_values` with the reason.
- Stability uses either cumulative hold time or cycle count, never both on one axis. Retention is relative to the entry you name.
  An excluded entry still adds its hold time. An entry whose cycle had other temperatures than the baseline gives a warning, or no retention if you set `condition_tolerance_c`.
- Rates are mean rates between two measured entries. An estimate between entries is labelled `estimate` with its assumption. Outside the range it is refused.
- Programming: strain (L_prog − L_init)/L_init, fixity (L_fixed − L_init)/(L_prog − L_init), recovery (L_prog − L_rec)/(L_prog − L_init).
  Treatments are compared only for one material, with a warning when more than one condition differs.

## Force, stress and work

- F_net = F − F_zero. The blocking force is its maximum or mean in your time and temperature window. The preload is subtracted separately.
- Blocking stress = F_net/A, engineering, with A in the declared configuration. Without geometry only the force is reported.
- If the length changes more than your limit in the window, or since the first preload row or `held_from_row`, the test is not called blocked. If the length was not recorded, a warning says it is unchecked.
- A 1 % larger width or thickness lowers the stress by 0.99 %. Declared uncertainties are combined as uncorrelated.
- Work on the specimen ∫F dL; output work is its negative. N·mm = mJ. Heating leg, cooling leg and loop are separate.
- Work density divides by A·L of one configuration, 1 mJ/mm³ = 1000 kJ/m³. A mismatch of configurations withholds it. The reference length is compared with the
  measured length and with `gauge_length_mm`.
- Stress–strain work: engineering with engineering gives work per reference volume; true with true gives work per current volume. You confirm the common reference.
- A loop is called hysteresis only if it closes within your tolerance. Its positive sign means net mechanical work absorbed. With heat supplied, that is not a
  dissipation measurement.
- ½σ_bε_free or σ_bε_free is available only as an `estimate` with your written justification. It is never used as work or for efficiency.
- Tests flagged `geometry_jamming`, `specimen_failed` or `slip` give no blocking stress or work.

## Joule actuation

- Different files are aligned only with a declared clock offset and how you found it.
- Voltage and current keep the rows of their own file. Energy is ∫V·I dt over your window on the recorded times of both together. Main-file rows are never
  used to sample them, so pulses between main rows count.
- You say what happens between two rows of a signal, for both or for each: `linear` (sampled while it varies) or `previous` (held until the next row, for a stepped
  supply or a log of changes). For 25 W pulses of 0.1 s with rows every 0.01 s, the edges make a difference of 3 % (24.2 and 25.0 J).
  The energy under the other rule is always given, with a warning above 5 %.
- Not observed, so not counted: before the first and after the last row, empty cells, steps above the gap limit of that file, and with `linear` a step of one file that
  spans more than two rows of the other. With `previous` such a step counts by your declaration; the energy is then `declared` and gives no efficiency.
- The coverage refers to the whole window you declared.
- DC or resolved instantaneous signals only. AC RMS values are refused, because real power also needs the phase. An AC signal that is declared as DC, or pulses
  shorter than the sampling interval, cannot be detected.
- Other channels of a second file are interpolated to the main rows (`interpolated`), with a warning when that skips rows.
- An extra file that names another specimen or experiment is refused. Without a name, the record says that it is assumed to belong to the test.
- Response time runs from the switch-on you declare to a fraction of the change between your baseline and plateau windows.
- Efficiency needs output work from a measured force and length, and gap-free energy over the same rows. Otherwise it is unavailable. Above 100 % gives a warning.
