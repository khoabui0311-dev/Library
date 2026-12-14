# Thuan source groups — partial reference

EXTRACTED means at least one source excerpt is present, not that every listed symbol is available. DISCOVERED means indexed source identified but not yet archived. Every group is HOLD for production integration.

| ID | WP | Source symbols | Local excerpt | Acceptance requirement |
|---|---|---|---|---|
| IMP-03 | WP1 | Instr; parseRows; decodeText; unitFactor | [import_tables.js](excerpts/import_tables.js) | Explicit units, all rows accounted for, instrument fixtures and contradictory units rejected |
| IMP-04 | WP1 | Mpr.parse; modules; COLS; FLAGS | Not staged | Multiple modules; unknown columns; external calibration; binary fixture parity |
| IMP-05 | WP1 | XLSXIO; Dunn.parseText | Not staged | Multisheet; cached formulas; Unicode; archive limits |
| IMP-06 | WP1 | Instr.startOf; Instr.hms | [import_tables.js](excerpts/import_tables.js) | Ambiguous date formats, invalid dates and timezone |
| EIS-01 | WP3 | Memb.orient; windowed; inductance; hfIntercept; findArc | [orient.js](excerpts/orient.js) | Preserve acquisition order; positive frequency; partial-frequency warning; distinguish estimate and fit |
| EIS-02 | WP3 WP7 | zElem; zCircuit; circuitParams; parseCircuit; circuitText | Not staged | Analytical RC; CPE n=1; Warburg asymptotes; invalid topology and DC |
| EIS-03 | WP3 WP7 | fitCustom; fitCircuit; circuitGuess; lm; solve; invert | Not staged | RC recovery; rank deficiency; residual weighting; unknown covariance not zero |
| COND-01 | WP3 | Memb.sigma; geoRel | [conductivity.js](excerpts/conductivity.js) | Through/in-plane geometry; explicit uncertainty |
| COND-02 | WP3 | Memb.steps; plateaus; windowStats | Not staged | Slow ramp rejection; minimum hold; temperature span and drift |
| COND-03 | WP3 WP7 | Memb.arrhenius; vtf; linfit | Not staged | Known Ea; consistent likelihood and observations; VTF identifiability |
| CV-01 | WP4 | Dunn.segments; findCycles; cycleInfo; pickCycles | [cycles.js](excerpts/cycles.js) | Shared turning vertex; metadata priority; sparse cycle recovery; no silent substitution |
| CV-02 | WP4 | Dunn.makePiece; interpPiece; interpBranch; buildGrid | Not staged | Duplicate potentials; no extrapolation; explicit gap and coverage |
| CV-03 | WP4 | Dunn.fitPoint; fitAll; bValue; autoRange; linearityScore; contributions | [dunn.js](excerpts/dunn.js) | Known signed coefficients; distinct positive rates; residual not diffusion |
| CV-04 | WP4 WP7 | Dunn.charges; autoLinear; trapz; sweepIntegrals | [dunn.js](excerpts/dunn.js) | Integration coverage; valid extrapolation; qtotal>=qouter; uncertainty |
| CV-05 | WP4 WP7 | Kin.sweep; describe; findPeak; peakAt | Not staged | Gaussian/FWHM; gap rejection; individual peak limits |
| CV-06 | WP7 | Kin.analyze; psiOf; k0Irrev; modelQuasi; modelRev | Not staged | Known D and k0; regime assumptions; independent literature reference |
| GCD-01 | WP6 | GCD.build; refineByCurrent; pick | Not staged | Rest, CC-CV, variable current and metadata cycles |
| GCD-02 | WP6 | GCD.cycleMetrics; integ | [gcd_integration.js](excerpts/gcd_integration.js) | Ideal capacitance; variable I,V integral 17/6 J; switching and ESR conventions |
| CAT-02 | WP7 | EC.branch; tafel; atCurrent; atOverpotential; cdl | Not staged | Known slopes; explicit cycle/direction/range; multiple crossings |
| CAT-03 | WP9 | EC.kWhPerKg; ErevT; ErevWater; feedMol; cell; drift | [electrolyzer.js](excerpts/electrolyzer.js) | 2 V FE=1 gives 53.18 kWh/kg; FE bounds and gas reference conditions |
| RFB-01 | WP9 | RFB; self-discharge | Not staged | SOC and mass balance; CE/VE/EE; real cell fixtures |
| SIG-01 | WP9 | lockin; mainFreq; fft; lsq | [lockin.js](excerpts/lockin.js) | Harmonic amplitudes, phase, THD; zero signal and irregular samples |
| SIG-02 | WP9 | alignShift; noiseOf; interp | [alignment.js](excerpts/alignment.js) | Known shift; repeated pulses; distinguish clock offset and physical delay |
| SIG-03 | WP9 | Piezo.fitResponse; PzGlobal.filt; PzGlobal | [convolution.js](excerpts/convolution.js) | Analytical convolution; monotonic time; AICc and missing event |
| SIM-01 | WP9 | PzSim; PzFit; fitPol; simCV | Not staged | Conservation; mesh/time refinement; identifiability |
