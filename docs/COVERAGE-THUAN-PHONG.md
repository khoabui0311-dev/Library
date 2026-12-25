# Coverage: Library vs. Thuan PHAM V3 apps and SciPlotStudio (Lê Hoài Phong)

Date: 2026-12-17. Base: `work/lib-toolbox-2` (PR #25), 9 toolbox tools.

This page compares what the two upstream sources contain with what an agent
can take from the Library today. Levels used below:

| Level | Meaning for an agent building another repo |
|---|---|
| **TOOL** | A single file in `toolbox/` that can be copied as is (see `TOOLS.json`). |
| **TOOL-partial** | A tool covers the core computation but not every feature of the source group. |
| **COMPONENT** | Tested code under `components/`, but no single-file tool yet: copying needs the dependency closure. |
| **REF** | Only the verbatim upstream code (`sources/…/modules/*.mjs` for Thuan) plus reference tests. Usable, but not reviewed, not KPA-owned, not a tool. |
| **NONE** | Nothing in the Library apart from the archived original. |

## Permission note

- **Thuan PHAM** (`sources/thuan-electrochemistry/`): on 2026-12-17 the owner
  recorded that Thuan PHAM has confirmed reuse of this code. No public license
  file exists. Tools derived from that code should say "used with the author's
  permission, confirmed to the repository owner" and must not claim an open
  license. The written confirmation itself is held by the owner, not in this
  public repository.
- **SciPlotStudio** (`sources/phong-sciplot/`, Lê Hoài Phong): MIT. Copied code
  must carry the MIT notice (as `toolbox/kpa_plot_geometry.mjs` already does).

## Summary

| Source | Groups | TOOL / TOOL-partial | COMPONENT only | REF only | NONE |
|---|---:|---:|---:|---:|---:|
| Thuan V3 catalogue (IMP…SIM, PLOT-TH) | 26 | 26 (after waves 1–9) | 0 | 0 | 0 |
| Thuan UI layer (not catalogued) | 12 areas | 12 areas (11 full, 1 partial) | 0 | 0 | 0 |
| SciPlotStudio catalogue SP01–SP38 (no SP22) | 37 | 35 (35 full) | 0 | 0 | 2 |
| SciPlotStudio features outside the catalogue | 13 | 13 (waves 8, 10, 11) | 0 | 0 | 0 |

Counts updated after wave 16; the paragraph below describes the state before wave 1, kept for the record (see
**Progress** for what each wave added).

The Library covers the **generic** layer well (text/table import, OLS, peak
area, numeric helpers, publication figure, journal preflight, overlay plot,
plot geometry, curve picking). The **domain electrochemistry** layer
(EIS circuit fitting, CV segmentation and Dunn analysis, Tafel/Cdl/RHE, GCD
cycles, RFB, piezo signal processing, simulation) exists only as Thuan's
verbatim reference modules or not at all.

Spot check done for this page: `KPA-NUMERIC-01` and Thuan's modules give the
same values for `conductivity` ↔ `Memb.sigma` (through-plane 1.0e-4 S/cm,
in-plane 1.0 S/cm on the same inputs) and `hydrogen_energy` ↔ `EC.kWhPerKg`
(53.1807 kWh/kg).

## Thuan PHAM — catalogued groups

Files: `sources/thuan-electrochemistry/original/electrochemical-analysis V3.html`
(EA) and `piezoionic-analysis-simulation V3.html` (PZ). All groups are
EXTRACTED into `sources/thuan-electrochemistry/modules/` (TH-REF-V3).

| Group | Source functions | Library today | Level | Gap / priority |
|---|---|---|---|---|
| IMP-03 | Instr.parseRows, decodeText, unitFactor | `kpa_instrument_io.mjs` (also `kpa_table_import.py`) | TOOL | Done in wave 6 (EC-Lab, Gamry, CHI, Arbin, Neware, NOVA headers, units). — |
| IMP-04 | Mpr.parse (BioLogic .mpr binary) | `kpa_instrument_io.mjs` | TOOL | Done in wave 6; checked on synthetic .mpr files only (no real EC-Lab file in the repo). — |
| IMP-05 | XLSXIO, Dunn.parseText | `kpa_instrument_io.mjs` (also `kpa_table_import.py`) | TOOL | Done in wave 6 (read in browsers, write anywhere; round trips with openpyxl). — |
| IMP-06 | Instr.startOf, hms | `kpa_instrument_io.mjs` | TOOL | Done in wave 6 (`Instr.hms`; start time in the parsed meta). — |
| EIS-01 | Memb.orient, hfIntercept, findArc, inductance | `kpa_eis.mjs` | TOOL | Done in wave 2. — |
| EIS-02 | zElem, zCircuit, parseCircuit | `kpa_eis.mjs` | TOOL | Done in wave 2. — |
| EIS-03 | fitCircuit, fitCustom, lm | `kpa_eis.mjs` | TOOL | Done in wave 2. — |
| COND-01 | Memb.sigma, geoRel | `kpa_membrane.mjs` (JS), `kpa_numeric.conductivity` (Python) | TOOL | Verified equal; wave 5. — |
| COND-02 | Memb.steps, plateaus, windowStats | `kpa_membrane.mjs` | TOOL | Done in wave 5. — |
| COND-03 | Memb.arrhenius, vtf, linfit | `kpa_membrane.mjs`; `kpa_numeric.arrhenius` (Python) | TOOL | Done in wave 5 (VTF included). — |
| CV-01 | Dunn.segments, findCycles, pickCycles | `kpa_cv.mjs` | TOOL | Done in wave 3. — |
| CV-02 | Dunn.interpBranch, buildGrid | `kpa_cv.mjs` | TOOL | Done in wave 3. — |
| CV-03 | Dunn.fitPoint, fitAll, bValue, contributions | `kpa_cv.mjs` (JS); `kpa_numeric.dunn_point` (Python, one point) | TOOL | Done in wave 3. — |
| CV-04 | Dunn.charges, trapz | `kpa_cv.mjs` (Trasatti, contributions) | TOOL | Done in wave 3. — |
| CV-05 | Kin.findPeak, peakAt | `kpa_cv.mjs`, `kpa_peak_area.py` | TOOL | Done in wave 3. — |
| CV-06 | Kin.analyze, psiOf, k0Irrev (Nicholson etc.) | `kpa_cv.mjs` | TOOL | Done in wave 3 (automatic peaks only). — |
| GCD-01 | GCD.build, refineByCurrent | `kpa_gcd.mjs` | TOOL | Done in wave 4. — |
| GCD-02 | GCD.cycleMetrics | `kpa_gcd.mjs`; `kpa_numeric.integrate_power` (Python) | TOOL | Done in wave 4. — |
| CAT-02 | EC.tafel, atCurrent, atOverpotential, cdl | `kpa_echem_basic.mjs` | TOOL | Done in wave 1. — |
| CAT-03 | EC.kWhPerKg, ErevT, cell | `kpa_echem_basic.mjs`, `kpa_numeric.hydrogen_energy` | TOOL | Done in wave 1. — |
| RFB-01 | RFB.polarization, nernst, selfDischarge | `kpa_gcd.mjs` | TOOL | Done in wave 4. — |
| SIG-01 | Piezo.lockin, fft, mainFreq | `kpa_piezo.mjs` | TOOL | Done in wave 7 (periodicResponse, fitBandpass). — |
| SIG-02 | Piezo.alignShift, noiseOf | `kpa_piezo.mjs` | TOOL | Done in wave 7 (alignLoadLog). — |
| SIG-03 | Piezo.fitResponse, PzGlobal.filt | `kpa_piezo.mjs` | TOOL | Done in wave 7 (analyzeEvents, fitWholeRecording). — |
| SIM-01 | PzSim, PzFit, Piezo.simCV | `kpa_pzsim.mjs` (wave 9), `kpa_pzsim_analysis.mjs`; Piezo.simCV in `kpa_piezo.mjs` | TOOL | — |
| PLOT-TH-01 | Charts | `kpa_overlay_plot.py` | TOOL | — |

## Thuan PHAM — UI-layer computations not in the catalogue

These functions sit in the app UI code (EA lines ~5603–12774, PZ lines
~6654–8992 and ~9342–10712). They were never extracted as modules; waves 1–9 and 15 ported them (wave 15 copies
the page lines themselves, marked VERBATIM EA/PZ with their line numbers).

| Area | Functions (file) | Priority |
|---|---|---|
| Reference electrode / iR correction | applyPotential, rheEquation, REFS, ecCurves (EA) | TOOL `kpa_echem_basic.mjs` (wave 1) |
| Performance summaries | computePerf → TOOL `kpa_cv.mjs` (wave 15: storagePerformance); stbCompute, durCompute → TOOL `kpa_echem_basic.mjs` (wave 15: stability, Electrolyzer.durability); knCompute → TOOL `kpa_cv.mjs` (wave 3); ecCompute → wave 1 | TOOL |
| Trasatti charge extrapolation (listed as "transients" before wave 15) | trFit, trCompute (EA) | TOOL `kpa_cv.mjs` (wave 3: trasatti) |
| GCD / RFB / polarization / OCV | gcdCompute, rfbCompute, polCompute, ocvCompute, pseudoOCV, sdCompute (EA) | TOOL `kpa_gcd.mjs` (wave 4; theoretical capacity given directly as Qth) |
| Cdl/ECSA and activities | cdlCompute, ecCompute (EA) | TOOL `kpa_echem_basic.mjs` (wave 1) |
| Faradaic efficiency, cell | renderFE, cellCompute (EA) | TOOL `kpa_echem_basic.mjs` (wave 15: faradaicEfficiency; Electrolyzer session with ELY, sideOf, cellCfg, cellCompute, cellM, cellCols, cellEquations; cell breakdown `EC.cell` in wave 1) |
| Membrane conductivity | mbCompute (EA) | TOOL `kpa_membrane.mjs` (wave 5) |
| EIS plotting/fit UI | drawNyq, zFit, drawBode, circ* (EA); eisFit, eisAll (PZ) | TOOL `kpa_eis.mjs` (wave 2: fit, model, Bode data, roles; drawing not ported; Piezo.eisTimes, apparent, interfaceOf and ionPair: wrapped and tested in `kpa_piezo_eis.mjs`, [PIEZO-EIS-01](PIEZO-EIS-01.md)) |
| Programs and plateaus | progSetpoints, buildProg (EA) → TOOL `kpa_membrane.mjs` (wave 15: ovenProgram); plateaus → `kpa_membrane.mjs` (wave 5, renderPlateaus only draws them); stepProgram (PZ) → TOOL `kpa_piezo.mjs` (wave 15) | TOOL |
| Workbook export | exportXlsx (EA) → TOOL `kpa_instrument_io.mjs` (wave 15: exportSheets, exportStem; XLSXIO writer since wave 6); buildWorkbook (the per-analysis sheet layouts) not ported | TOOL-partial |
| Piezo analysis | sensitivity, medTaus, pooled, lsvFit, cvRu, cvArea, cvRes, kinSummary, kinChecks, ifcAll, transportOf, estimateShift, spectrum (PZ) | TOOL `kpa_piezo.mjs` (wave 7: sensitivity, medTaus, pooled, gfOf, perOf, estimateShift, lsvFit, cvRes; kinSummary/kinChecks/ifcAll/transportOf depend on the cell form and are left to the Piezo namespace) |
| Simulation UI | compareMeasured, startMechFit, startVoltFit (PZ) | TOOL `kpa_pzsim.mjs` (wave 9: startRun, startMechFit, useMech, startVoltFit; compareMeasured, the split by mechanism and the field drawings not ported) |

## SciPlotStudio — catalogued groups

| Group | Topic | Library today | Level |
|---|---|---|---|
| SP01, SP02 | number/decimal detection, text split/decode | `kpa_numeric.py`, `kpa_table_import.py`; `kpa_sciplot_sheet.py` (wave 12: the SciPlot rules themselves, checked against the JS) | TOOL |
| SP03 | orientation detection, paste reading | `kpa_sciplot_sheet.py` (wave 12: readPasted, looksHorizontal, detectDec, sheetPaste and pasteNewBook without the UI) | TOOL |
| SP04, SP05 | XY auto-pairing, sheet editing | `kpa_sciplot_sheet.py` (wave 12: aoaToCols, autoXY, setXYPairs, xGroups, seriesFromSelection); WB components; `kpa_sciplot_project.py` (wave 16: commitEdit, Delete on a cell or columns, sheetCopy, cellText; drawing the grid and keyboard navigation are the app's) | TOOL |
| SP06 | column designations, add/delete | `kpa_sciplot_project.py` (wave 13: setDesig, addColumn, deleteColumns, transposeBook); WB-SNAPSHOT-01, WB-GRAPH-01 | TOOL |
| SP07, SP08 | explorer/tabs, new book/graph | `kpa_sciplot_project.py` (wave 13: new book/graph, rename, duplicate, delete, open/active lists; wave 16: openWin, closeWin; the explorer and tab widgets are the app's) | TOOL |
| SP09–SP12, SP21 | hit-testing, px↔data, drag, legend/text | `kpa_sciplot_studio.py` (wave 11: click boxes, legend, text and reference lines); `kpa_sciplot_project.py` (wave 14: hitAt, pxToData, hover coordinates, mouse down with each tool, drag of legend/text/fit equation/sample label); `kpa_plot_geometry.mjs`, `kpa_curve_picking.mjs` | TOOL |
| SP13–SP17 | rubber-band zoom, viewport, dialogs | `kpa_sciplot_project.py` (wave 13: axis, legend, title, text and page dialogs; wave 14: rubber-band zoom, rescale, zoom levels and render resolution, double click and context menu, sample-label dialog); the dialog widgets themselves are the app's | TOOL |
| SP18 | plot details | `kpa_sciplot_project.py` (wave 14: Plot Details session with the series, options and reference-line tabs, and the fit dialog); `kpa_overlay_plot.py` | TOOL |
| SP19 | style copy/templates | `kpa_sciplot_project.py` (wave 13: styleOf/applyStyle, copy/paste format, built-in templates; user templates passed by the app) | TOOL |
| SP20 | undo/redo/autosave | `kpa_sciplot_project.py` (wave 13: 60-step undo/redo and .sciplot.json save/load; wave 16: autosave text with the 4.5 M limit, restore, new project; the timer and storage are the app's); GI-TRANSACTION-01 | TOOL |
| SP23 | `_fit_series` (fits on series) | `kpa_sciplot_studio.py` (wave 11: linear, through origin, poly2, poly3 with SE and adjusted R²) | TOOL |
| SP24 | results to workbook | `kpa_sciplot_studio.py` returns the results table (wave 11); `kpa_sciplot_project.py` results_to_book (wave 13, the res2book button, checked against app.js) | TOOL |
| SP25, SP26 | unstack, formula columns | `kpa_sciplot_studio.py` (wave 11, Python side; the JS sheet UI is not ported) | TOOL |
| SP27 | area fill, XY plot | `kpa_overlay_plot.py`, `kpa_peak_area.py` | TOOL |
| SP28 | spectra (offset/stacked) | `kpa_sciplot_plots.py` (wave 10: sciplot.py spectra unchanged: normalise, offset, smoothing, labels, reference cards, phases, XRD/Raman/FTIR/XPS/UV-Vis/PL); `kpa_overlay_plot.py` | TOOL |
| SP29, SP30 | multi-panel figure, export | `kpa_pub_figure.py`, `kpa_journal_preflight.py` | TOOL |
| SP31, SP32 | browser download/copy image, code export | `kpa_sciplot_project.py` (wave 16: the files the export, figure, copy-image and save dialogs produce, with name, MIME type and bytes; putting them on the clipboard or disk is the app's job); `kpa_sciplot_quick.py` (wave 16: the quick-plot page's glue.py unchanged, its `_code` writes the reproducible script) | TOOL |
| SP33 | line/bar/histogram/box statistics | `kpa_sciplot_plots.py` (wave 10, all plots); `kpa_sciplot.py` (numpy-only computations) | TOOL |
| SP34 | PCA with confidence ellipse, heatmap | `kpa_sciplot_plots.py` (wave 10: PCA plot, clustered heatmap); `kpa_sciplot.py` (computations) | TOOL |
| SP35 | lsv (η@10 mA cm⁻²), tafel, cv, cdl, nyquist, RHE conversion | `kpa_sciplot_plots.py` (wave 10, Python plots and numbers); `kpa_echem_basic.mjs` (JS) | TOOL |
| SP36 | BET surface area, Tauc band gap | `kpa_sciplot.py` (bet, tauc, plot_tauc) | TOOL |
| SP37, SP38 | service worker, docs build hash | — | NONE (not needed) |

## SciPlotStudio — features outside the catalogue

All in `sources/phong-sciplot/original/sciplot/sciplot.py` unless noted; none
are in the Library.

| Feature | Priority |
|---|---|
| `scatter` with linear / poly2 / LOWESS fit | Done (wave 8): `fit_line`, `plot_scatter_fit` |
| `set_theme` (boxed, boxed-in, classic, bw, minimal) | Done (wave 8): `theme_rc`, `set_theme` (same rcParams as the original) |
| `load_table` long / wide / pairs formats | Done (wave 8): `load_table`, `series`, `pairs_to_long` |
| `volcano` plot | Done (wave 10: `kpa_sciplot_plots.py`) |
| `xrd` with phase reference sticks | Done (wave 10: `kpa_sciplot_plots.py`; reference sticks drawn, not separately tested) |
| `results()` summary table | Done (wave 10) |
| `_smooth`, `_kde`, `_gradient_bars`, `_cross` (wave 10, inside `kpa_sciplot_plots.py`); `_xps_role`, `_plot_bars`, `_plot_sciplot` (wave 11, `kpa_sciplot_studio.py`) | Done |

## Progress

- **Wave 1 (done):** `toolbox/kpa_echem_basic.mjs` (ECHEM-BASIC-01) covers CAT-02, CAT-03 and the
  RHE/iR/Cdl/activity code of the Thuan UI layer. Differences from SciPlotStudio SP35 to know when comparing
  results: SciPlotStudio uses E0 = 1.23 V for OER (Thuan 1.229 V), fits Tafel on a fixed 1–10 mA cm⁻² range
  (pass `{lo: 1, hi: 10}` to reproduce) and takes η = |E − E0| for every point; Thuan picks the most linear
  window automatically and only uses points with reaction current and positive overpotential.
- **Wave 2 (done):** `toolbox/kpa_eis.mjs` (EIS-01) covers EIS-01/02/03 and the impedance-fit code of both UIs.
  SciPlotStudio's `nyquist` is a plot only (it flips the sign of Z'' when needed); use `spectrum()` for the same data.
- **Wave 3 (done):** `toolbox/kpa_cv.mjs` (CV-01) covers CV-01 to CV-06 and the Dunn, Trasatti and kinetics
  code of the UI (automatic peaks; manual peak picking is UI-only). SciPlotStudio's `cv` is a plot only.
- **Wave 4 (done):** `toolbox/kpa_gcd.mjs` (GCD-01) covers GCD-01/02, RFB-01 and the GCD/RFB/OCV/self-discharge
  code of the UI. SciPlotStudio has no GCD analysis.
- **Wave 5 (done):** `toolbox/kpa_membrane.mjs` (MEMBRANE-01) covers COND-01/02/03 and the membrane tab
  (mbCompute). File/temperature-log readers are exported in the Memb namespace.
- **Wave 6 (done):** `toolbox/kpa_instrument_io.mjs` (INSTRUMENT-IO-01) covers IMP-03 to IMP-06 and the file
  reading of the UI (decodeText, mprSheets, tabOfSheet, instrDatasets, readFiles). Every test file is synthetic: the
  `.mpr` reader is checked against files built to the layout it decodes, not against a real EC-Lab file.
- **Wave 7 (done):** `toolbox/kpa_piezo.mjs` (PIEZO-01) covers SIG-01/02/03 and the piezo analysis UI (events,
  transient fits, sensitivity, whole-recording fit, periodic lock-in, log alignment, polarisation and multi-rate CV).
  Checked against the module's own generators only. `Piezo.eisTimes` is in the Piezo namespace.
- **Wave 8 (done):** `toolbox/kpa_sciplot.py` (SCIPLOT-01, MIT) ports the computations of SciPlotStudio without
  pandas (no new dependency) and six plots. A reference test gives the same numbers as the original `sciplot.py` when
  pandas is installed. Not ported: box/violin, heatmap drawing, volcano plot, XRD reference sticks, panels, the
  Python version of SP35 (the JS `kpa_echem_basic.mjs` covers those calculations).
- **Wave 9 (done):** `toolbox/kpa_pzsim.mjs` (PZSIM-01) covers SIM-01 and the simulation UI (runs, mechanics fit,
  voltage fit). The PNP benchmark of the app's guide is reproduced (0.985 / 0.839 mV against 0.986 / 0.835 mV, and the
  analytic hold value within 0.1 % on a refined mesh) and the 1D mechanics follows Terzaghi within 1.2 %. Not
  compared with a real recording. The split of the voltage by mechanism, the comparison with a recording and the field
  maps are in `toolbox/kpa_pzsim_analysis.mjs` (PZSIM-02, experimental; `research/pzsim-qualification/README.md`).
- **Wave 10 (done):** `toolbox/kpa_sciplot_plots.py` (SCIPLOT-PLOTS-01, MIT) is SciPlotStudio's `sciplot.py`
  unchanged, with pandas as a dependency (approved for the SciPlot tools: the owner's desktop app will be Python).
  The numbers behind every plot are checked against references computed without the module. `kpa_sciplot.py`
  stays as the numpy-only core.
- **Wave 11 (done):** `toolbox/kpa_sciplot_studio.py` (SCIPLOT-STUDIO-01, MIT) is the Python engine of SciPlot
  Studio (`docs/studio.py`, one import line changed) with SCIPLOT-PLOTS-01 embedded as a separate module; the toolbox
  generator learned to embed a Library module imported as `import <module> as <alias>`. Two upstream defects found
  and documented: the axis-label click boxes are off by the crop margin, and the reported image size can exceed the
  PNG by 1 px. The JS sheet UI (`docs/app.js`) is not ported.
- **Wave 12 (done):** `toolbox/kpa_sciplot_sheet.py` (SCIPLOT-SHEET-01, MIT) is the worksheet input of SciPlot
  Studio (`docs/app.js`: number and decimal-mark guessing, text splitting and decoding, orientation, header rows,
  column designations, series from a selection) ported to Python with no dependencies. The test runs the original
  JavaScript in Node and compares it with the port on generated inputs; upstream quirks are kept and documented
  (`1,2e-3` alone, `s.d.` and `+/- x` names). Excel reading and the sheet editing UI are not ported.
- **Wave 13 (done):** `toolbox/kpa_sciplot_project.py` (SCIPLOT-PROJECT-01, MIT) is the project model of SciPlot
  Studio (`docs/app.js`) in Python: .sciplot.json projects, import of text and .xlsx files, paste, plot from a
  selection, the graph dialogs, format and templates, samples and undo/redo, drawing through SCIPLOT-STUDIO-01. The
  test plays the same command scripts on the original app.js (in Node, screen stubbed) and on the port and compares
  the project after every step. Not ported: the window manager, the worksheet editor and the plot-details, fit and
  sample-label dialogs.
- **Wave 14 (done):** `toolbox/kpa_sciplot_project.py` (SCIPLOT-PROJECT-01) now also has the graph window of
  SciPlot Studio without the screen: zoom levels and render resolution, the click boxes of the last render, pixel to
  data coordinates, mouse down with the pointer, text, line and zoom tools, drag of the legend, text boxes, fit
  equations and sample labels, rubber-band zoom, double click and the context menu, the fit and sample-label dialogs,
  and a Plot Details session (series list, options and reference-line tabs, Apply/OK). The Node test drives the
  original app.js through the same clicks and dialog edits and compares the project and each result after every
  step. Found upstream: after Apply, the Plot Details dialog keeps editing the graph's own series and reference-line
  lists, so later edits in the same dialog change the graph without an undo step (the port keeps this).
- **Wave 15 (done):** the last five areas of Thuan's UI layer, added to the existing tools that already carry the
  modules they use: storage performance (computePerf: capacitance, capacity, Ragone) in `kpa_cv.mjs`; stability drift,
  faradaic efficiency, an electrolyzer full-cell session (nine cell types, E_rev with temperature, efficiencies,
  kWh/kg, production rate, savings against an OER reference, feed conversion) and durability in `kpa_echem_basic.mjs`;
  the oven program as a temperature log (with natural cooling read from the resistance) in `kpa_membrane.mjs`; the
  load-step program in `kpa_piezo.mjs`; the export formats (workbook, files, CSV, French CSV, zip) in
  `kpa_instrument_io.mjs`. The page's own lines are copied unchanged (18 blocks checked line by line against the HTML);
  only thin setters around them are new. The "transients" row was Trasatti, already ported in wave 3. Not ported: the
  per-analysis sheet layouts of buildWorkbook, and every drawing.
- **Wave 16 (done):** the last two SciPlot rows. `toolbox/kpa_sciplot_quick.py` (SCIPLOT-QUICK-01, MIT) is the
  quick-plot page's `docs/glue.py` unchanged but its import: table text with decimal comma to a DataFrame, one plot
  of any kind with its result rows, export, results CSV, and the reproducible script (SP32); the test runs the script
  in a separate process and gets the same numbers. `kpa_sciplot_project.py` gained the files the export, figure,
  copy-image and save-project dialogs produce (SP31), names and MIME types checked against app.js in Node. Upstream
  quirk kept: with a wide table the script adds x from the melt settings but the drawing does not. Every SciPlot and
  Thuan row is now TOOL or TOOL-partial except SP37/SP38 (service worker, docs build hash), not needed. The
  SciPlot rows left partial are completed in the same wave: worksheet cell editing, Delete and copy (commitEdit,
  sheetKey, sheetCopy, cellText), tabs (openWin, closeWin), autosave text and restore, new project, all checked step
  by step against app.js in Node; SP24 (results_to_book, wave 13) and SP28 (spectra unchanged in wave 10) were
  already complete. Every SciPlot catalogue row is now TOOL (full).

## Recommended next tools (in order)

1. **`kpa_echem_basic.py`** — RHE/iR conversion (SP35 + Thuan rheEquation/applyPotential),
   Tafel slope and η@j (CAT-02, SP35), Cdl from scan-rate series (CAT-02, SP35),
   LSV overpotential at 10 mA cm⁻².
2. **`kpa_eis.py`** — circuit-string model, LM fit, HF intercept and arc (EIS-01/02/03), Nyquist/Bode data.
3. **`kpa_cv.py`** — cycle/branch segmentation, interpolation grid, full-sweep Dunn and b-value, charge split (CV-01…04).
4. **`kpa_gcd.py`** — charge/discharge segmentation and per-cycle capacity, CE, energy (GCD-01/02).
5. **`kpa_stats_plots.py`** — line/bar/histogram/box with summaries, scatter fits (SP33 + scatter).
6. **`kpa_materials.py`** — BET area and Tauc band gap (SP36).
7. ~~**`kpa_mpr_reader.py`** — BioLogic .mpr reader (IMP-04).~~ Done in JS as `kpa_instrument_io.mjs` (wave 6).
8. Arrhenius + VTF fit, plateau detection (COND-02/03).

Each one must ship with tests against Thuan's/Phong's reference values on
synthetic data, as `tests/test_toolbox.py` already does for the existing tools.
