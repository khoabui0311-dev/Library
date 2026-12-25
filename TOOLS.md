# Tools you can copy — start here

**Purpose of this repository:** a toolbox of tested code. When an agent builds a new app, it copies the
tool it needs from here into the new repository and uses it directly, without developing and testing it
again. Nothing here needs to run inside this Library repository for you to use it.

## How to take a tool

1. Find the tool you need in the table below (or in [`TOOLS.json`](TOOLS.json), the machine-readable index).
2. **Copy that one file** from `toolbox/` into your repository, e.g. `src/kpa_ols.py`.
   Raw download: `https://raw.githubusercontent.com/khoabui0311-dev/Library/main/toolbox/kpa_ols.py`
3. Install the packages listed under *Requires* in the file's header (usually `numpy`, sometimes `scipy`).
4. Import and call it, e.g. `from kpa_ols import fit_xy` (Python) or `import {nearestCurve} from './kpa_curve_picking.mjs'` (JavaScript).
   The header has the API, an example, limits, license and sources.
5. **Keep the header.** It records where the copy came from and, for tools adapted from open-source code,
   carries the upstream license text that must stay with the copy.

Each file is self-contained (it does not import anything else from this Library) and is copied as is:
do not edit the copy; if something must change, fix it here and copy the regenerated file again.
Keep the header: it records the source blobs the copy came from.

## Available tools

| ID | Status | File | Use it for | Requires |
|---|---|---|---|---|
| WB-IMPORT-01 | usable | [`toolbox/kpa_table_import.py`](toolbox/kpa_table_import.py) | Numeric CSV/XLSX columns with explicit decimal separator and units, stable row IDs, source hash | numpy; openpyxl for XLSX |
| ANA-OLS-01 | usable | [`toolbox/kpa_ols.py`](toolbox/kpa_ols.py) | Straight-line least squares: slope, intercept, SEs, R², residuals, warnings | numpy, scipy |
| RHEO-01 | experimental | [`toolbox/kpa_rheology.py`](toolbox/kpa_rheology.py) | Oscillatory shear sweeps, LVR and measured crossover brackets · [conditions and limits](components/materials-analysis/rheology/) | numpy |
| ANA-PEAK-AREA-01 | usable | [`toolbox/kpa_peak_area.py`](toolbox/kpa_peak_area.py) | Baseline-corrected peak position/height/FWHM and signed area on one measured window | numpy |
| TGA-CORE-01 | experimental | [`toolbox/kpa_tga.py`](toolbox/kpa_tga.py) | TGA in exact arithmetic: declared mass basis, T5/T10/T50, residue, raw or smoothed dm/dT and dm/dt, supplied DTG, two onset definitions, mass-loss steps | none (Academic and Research License; in header) |
| DSC-CORE-01 | experimental | [`toolbox/kpa_dsc.py`](toolbox/kpa_dsc.py) | DSC from explicit selections: Tg midpoint, onset/endset by manual or inflection tangent, apparent ΔCp, melting and crystallization peaks, enthalpy, thermal cycles | numpy (Academic and Research License; in header) |
| KPA-NUMERIC-01 | usable | [`toolbox/kpa_numeric.py`](toolbox/kpa_numeric.py) | Strict number parsing, integration, conductivity, Arrhenius, Dunn, RC impedance, energy | numpy |
| PUB-FIGURE-01 | experimental | [`toolbox/kpa_pub_figure.py`](toolbox/kpa_pub_figure.py) | Matplotlib figure at exact mm size (journal column), publication style, multi-panel mosaic, exact-size export | matplotlib |
| PUB-PREFLIGHT-01 | experimental | [`toolbox/kpa_journal_preflight.py`](toolbox/kpa_journal_preflight.py) | Check a figure and its PNG/TIFF against journal rules (width, depth, text size, line width, DPI); ACS profiles | matplotlib, pillow |
| KPA-OVERLAY-01 | experimental | [`toolbox/kpa_overlay_plot.py`](toolbox/kpa_overlay_plot.py) | Quick overlay of several XY curves exported to PNG/SVG/PDF/TIFF, keeping order and NaN gaps | numpy, matplotlib |
| FTIR-CORE-01 | experimental | [`toolbox/kpa_ftir.py`](toolbox/kpa_ftir.py) | FTIR bands from explicit selections: position, height, baseline-corrected area, ratios to a reference band, normalization, T/A conversion and before/after comparison | none |
| GI-GEOMETRY-01 | experimental | [`toolbox/kpa_plot_geometry.mjs`](toolbox/kpa_plot_geometry.mjs) | JS: pixel <-> data on linear/log axes, hit boxes, drag threshold for interactive plots | none (MIT notice inside) |
| GI-PICK-01 | experimental | [`toolbox/kpa_curve_picking.mjs`](toolbox/kpa_curve_picking.mjs) | JS: nearest curve point/segment to the mouse, with source row ID | none (Zlib notice inside) |
| ECHEM-BASIC-01 | usable | [`toolbox/kpa_echem_basic.mjs`](toolbox/kpa_echem_basic.mjs) | JS: RHE conversion, iR correction, η at j (η@10), Tafel slope/j0, Cdl → RF/ECSA, mass/specific activity, TOF, electrolyzer breakdown, kWh/kg; stability drift, faradaic efficiency, electrolyzer full-cell session (9 cell types, efficiency, savings, conversion) and durability | none (Thuan PHAM code, used with permission; see header) |
| EIS-01 | usable | [`toolbox/kpa_eis.mjs`](toolbox/kpa_eis.mjs) | JS: equivalent circuit from a string, impedance, circuit fit with errors, HF intercept, arc, membrane resistance, Bode | none (Thuan PHAM code, used with permission; see header) |
| CV-01 | usable | [`toolbox/kpa_cv.mjs`](toolbox/kpa_cv.mjs) | JS: CV cycles/sweeps, Dunn k1/k2 and contributions, b-value, Trasatti, peaks and kinetic models (Randles-Ševčík, Nicholson, Laviron...), storage performance (capacitance, capacity, Ragone) | none (Thuan PHAM code, used with permission; see header) |
| GCD-01 | usable | [`toolbox/kpa_gcd.mjs`](toolbox/kpa_gcd.mjs) | JS: charge-discharge cycles, capacitance/capacity, energy, CE/EE/VE, ESR, retention, flow-cell utilization and fade, polarization ASR, OCV Nernst fit, self-discharge | none (Thuan PHAM code, used with permission; see header) |
| MEMBRANE-01 | usable | [`toolbox/kpa_membrane.mjs`](toolbox/kpa_membrane.mjs) | JS: membrane conductivity from impedance, geometry uncertainty, temperature plateaus, Arrhenius vs VTF (AICc), oven program as a temperature log | none (Thuan PHAM code, used with permission; see header) |
| INSTRUMENT-IO-01 | usable | [`toolbox/kpa_instrument_io.mjs`](toolbox/kpa_instrument_io.mjs) | JS: read BioLogic .mpr, EC-Lab/Gamry/CHI/Arbin/Neware/NOVA text exports and .xlsx; column roles and SI units; CV split by scan rate, cycling by current; write .xlsx/CSV, export as one workbook, files or (French) CSV in a .zip | none (Thuan PHAM code, used with permission; see header; .mpr checked on synthetic files only) |
| PIEZO-01 | usable | [`toolbox/kpa_piezo.mjs`](toolbox/kpa_piezo.mjs) | JS: piezoionic transients (events, rise-decay fits by AICc, sensitivity, time constants), whole-recording fit, lock-in and band-pass, load-log alignment; Butler-Volmer and multi-rate CV; load-step programs | none (Thuan PHAM code, used with permission; see header) |
| PIEZO-EIS-01 | experimental | [`toolbox/kpa_piezo_eis.mjs`](toolbox/kpa_piezo_eis.mjs) | JS: piezoionic cell from a circuit fit of its impedance: CPE capacitance, interface/charging/voltmeter times, σ, r_ct, D from a Warburg element, D from transients, D₊ and D₋ of a 1:1 salt; refuses what the fit does not determine | – |
| DMA-PROTO-01 | experimental | [`toolbox/kpa_dma_protocols.py`](toolbox/kpa_dma_protocols.py) | DMA protocols: value at a chosen x without crossing gaps, isothermal-hold retention/changes/observed slope/drift, Arrhenius line of ln f against 1/T across frequencies | numpy, scipy |
| SCIPLOT-01 | usable | [`toolbox/kpa_sciplot.py`](toolbox/kpa_sciplot.py) | Python: mean ± SD/SE/CI95, fits with CI band, PCA + ellipses, KDE, heatmap clustering, volcano classes, stacked spectra, BET area, Tauc gap, tables (long/wide/pairs), themes; bar/hist/scatter/PCA/spectra/Tauc plots | numpy, scipy, matplotlib (MIT, SciPlotStudio by Lê Hoài Phong; license in header) |
| PZSIM-01 | usable | [`toolbox/kpa_pzsim.mjs`](toolbox/kpa_pzsim.mjs) | JS: piezoionic cell simulation (poroelastic FE + Nernst-Planck, thin or resolved double layers; 1D, 2D axisymmetric, 3D strip), characteristic times, fit of E and permeability to displacement, fit of up to five parameters to voltage | none (Thuan PHAM code, used with permission; see header) |
| PZSIM-02 | experimental | [`toolbox/kpa_pzsim_analysis.mjs`](toolbox/kpa_pzsim_analysis.mjs) | JS: what a PZSIM-01 simulation says and how far to trust it: field maps on the solver's cells, voltage contributions, residuals against a measurement, conservation, refinement over three or more levels; [qualification](research/pzsim-qualification/README.md) |
| SCIPLOT-PLOTS-01 | usable | [`toolbox/kpa_sciplot_plots.py`](toolbox/kpa_sciplot_plots.py) | Python: SciPlotStudio plots unchanged (scatter/line/PCA/volcano/bar/hist/box-violin/heatmap, spectra/XRD, LSV/Tafel/CV/Cdl/Nyquist, BET, Tauc), panels, themes, export, CLI | numpy, pandas, matplotlib, scipy (MIT, SciPlotStudio by Lê Hoài Phong; license in header) |
| SCIPLOT-STUDIO-01 | usable | [`toolbox/kpa_sciplot_studio.py`](toolbox/kpa_sciplot_studio.py) | Python: SciPlot Studio engine for an app: workbooks, formula columns, unstack, graphs from JSON (20 kinds, fits, 2nd axis, columns/stack) rendered to PNG with clickable boxes, vector export, lettered panels | numpy, pandas, matplotlib, scipy (MIT, SciPlotStudio by Lê Hoài Phong; license in header) |
| SCIPLOT-QUICK-01 | usable | [`toolbox/kpa_sciplot_quick.py`](toolbox/kpa_sciplot_quick.py) | Python: SciPlot quick-plot page without the browser: read CSV/TSV text (decimal comma), draw any SciPlot kind from form options (wide tables melted), results rows and CSV, export PNG/PDF/SVG/TIFF, and the reproducible Python script of the figure | numpy, pandas, matplotlib, scipy (MIT, SciPlotStudio by Lê Hoài Phong; license in header) |
| SCIPLOT-SHEET-01 | usable | [`toolbox/kpa_sciplot_sheet.py`](toolbox/kpa_sciplot_sheet.py) | Python: SciPlot Studio worksheet input: pasted text or text files to columns, decimal comma/thousands guess, horizontal data, header rows, X/Y/yEr/L designations, Windows-1258 files, series from selection; checked against the original JS in Node | none (MIT, SciPlotStudio by Lê Hoài Phong; license in header) |
| SCIPLOT-PROJECT-01 | usable | [`toolbox/kpa_sciplot_project.py`](toolbox/kpa_sciplot_project.py) | Python: SciPlot Studio project model for a desktop app: .sciplot.json projects, import (text, .xlsx), paste, plot from a selection, axis/legend/text/page dialogs, format and templates, samples, undo/redo, graph window (click, drag, rubber zoom, context menu) and the fit, sample-label and Plot Details dialogs, files to save (export, panel, copy image, project), cell editing, tabs and autosave; checked step by step against the original app.js in Node | none (openpyxl optional) (MIT, SciPlotStudio by Lê Hoài Phong; license in header) |
| REL-FIT-01 | experimental | [`toolbox/kpa_rel_fit.py`](toolbox/kpa_rel_fit.py) | Fit Maxwell, single or dual KWW and two-Maxwell Prony curves with retained loading time. | numpy, scipy |
| REL-CROSS-01 | experimental | [`toolbox/kpa_rel_crossings.py`](toolbox/kpa_rel_crossings.py) | Determine observed intervals and bounded fitted threshold roots with original row masks. | numpy, scipy |
| REL-KIN-01 | experimental | [`toolbox/kpa_rel_kinetics.py`](toolbox/kpa_rel_kinetics.py) | Select eligible observations and fit Arrhenius, VFT and observed interval windows. | numpy, scipy |
| REL-TTS-01 | experimental | [`toolbox/kpa_rel_tts.py`](toolbox/kpa_rel_tts.py) | Shift fitted curves by tau ratios and measure pairwise overlap without bridging excluded rows. | numpy |
| REL-SPECTRUM-01 | experimental | [`toolbox/kpa_rel_spectrum.py`](toolbox/kpa_rel_spectrum.py) | Invert positive moduli with the v2 augmented NNLS fixed-alpha relaxation spectrum. | numpy, scipy |
| MECH-TENSILE-01 | experimental | [`toolbox/kpa_tensile_mech.py`](toolbox/kpa_tensile_mech.py) | Cyclic tensile loops (work, net cycle work, residual strain, retention), secant/tangent modulus, offset/observed yield, explicit zero/compliance/toe corrections · [definitions and limits](components/materials-analysis/mechanics/) | numpy, scipy |

[Stress relaxation API, source and limitations](components/materials-analysis/relaxation/README.md) · Academic and Research License.

**usable** = in CI, the file is copied alone into an empty folder and its example runs; it matches the current
component code; the component's tests pass. It does **not** mean independently validated for every scientific
use: read *Limits* and *Validation* in each file.

**experimental** = the same checks pass (the file runs alone, its example and the component's tests pass), but the
component is not independently reviewed for production use; the copy starts with an `EXPERIMENTAL:` line saying what
is missing. Check its output in your app before relying on it.

## For Library maintainers: adding a tool

1. Write the tool as pure function(s) on plain Python/NumPy data in `components/` (no UI, graph or workbook
   binding needed to call it). Other Library modules are imported with `from <module> import <names>` at top level.
2. Add a `TOOLS.json` entry (`file` under `toolbox/`, runnable `example` that asserts known answers and prints `ok ...`)
   and a row in the table above.
3. Run `python tools/build_toolbox.py` to generate the single file, then `tools/run_tests.sh`.
   CI fails if `toolbox/` is out of date or a copied file does not run on its own.
4. One PR per tool; the owner merges.
