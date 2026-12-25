// KPA-ECHEM-BASIC-01: electrocatalysis basics (potential scale, iR, LSV metrics, Tafel, Cdl/ECSA, cell, drift).
// Ported from Thuan PHAM, electrochemical-analysis V3 (module EC and the UI functions REFS, rheEquation,
// ecCurves, cdlCompute, ecCompute, RXN). Used with the author's permission, confirmed to the repository owner;
// no open-source license is asserted. Reference electrode values also agree with SciPlotStudio (Le Hoai Phong,
// MIT) REF_ELECTRODES. The block marked VERBATIM is copied unchanged from
// sources/thuan-electrochemistry/modules/EC.mjs; everything after it is a KPA wrapper around the UI code. ecUI()
// (stability, faradaic efficiency, electrolyzer full cell and durability: stbCompute, feOf, ELY, sideOf, cellCfg,
// cellAuto, setCellType, cellCompute, cellM, cellCols, cellEquations, durCompute) holds lines of the page marked
// "VERBATIM EA a-b", unchanged (tests/echem-ui.test.mjs checks them).
//
// Units: E in V, current density j in any consistent unit (mA cm^-2 in the examples), I in A for iR,
// Ru in ohm, scan rate in V/s. Overpotentials are positive for the reaction direction `dir`
// (+1 anodic: OER and other oxidations; -1 cathodic: HER, ORR, CO2RR and other reductions).

/* ---------- VERBATIM: Thuan PHAM, EC module (electrochemical-analysis V3.html, EC 4229-) ---------- */
const F = 96485.332, Rg = 8.314462618;
function linfit(x, y) {
  let n = 0, sx = 0, sy = 0, sxx = 0, sxy = 0, syy = 0;
  for (let k = 0; k < x.length; k++) {
    const a = x[k], b = y[k];
    if (!Number.isFinite(a) || !Number.isFinite(b)) continue;
    n++; sx += a; sy += b; sxx += a * a; sxy += a * b; syy += b * b;
  }
  if (n < 2) return null;
  const cxx = sxx - sx * sx / n, cyy = syy - sy * sy / n, cxy = sxy - sx * sy / n;
  if (!(cxx > 0)) return null;
  const m = cxy / cxx;
  return { m, c: (sy - m * sx) / n, r2: cyy > 0 ? cxy * cxy / (cxx * cyy) : 1, n };
}
const interp = (xs, ys, x) => {
  if (!xs.length || x < xs[0] || x > xs[xs.length - 1]) return NaN;
  let lo = 0, hi = xs.length - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (xs[mid] <= x) lo = mid; else hi = mid; }
  const d = xs[hi] - xs[lo];
  return d > 0 ? ys[lo] + (ys[hi] - ys[lo]) * (x - xs[lo]) / d : ys[lo];
};

/* reaction branch of an LSV: dir = +1 anodic (OER, oxidations), −1 cathodic (HER, reductions).
   Points ordered from the equilibrium side outwards; jr = dir·j > 0 is the reaction current density. */
function branch(E, j, dir) {
  const pts = [];
  for (let k = 0; k < E.length; k++) if (Number.isFinite(E[k]) && Number.isFinite(j[k])) pts.push({ E: E[k], jr: dir * j[k] });
  pts.sort((a, b) => dir * (a.E - b.E));
  return pts;
}
/* potential and overpotential where the reaction current density first reaches jt */
function atCurrent(E, j, dir, jt, Eeq) {
  const p = branch(E, j, dir);
  for (let k = 1; k < p.length; k++) {
    if (p[k].jr >= jt && p[k - 1].jr < jt) {
      const f = (jt - p[k - 1].jr) / (p[k].jr - p[k - 1].jr);
      const Ex = p[k - 1].E + f * (p[k].E - p[k - 1].E);
      return { E: Ex, eta: dir * (Ex - Eeq) };
    }
  }
  return null;
}
/* reaction current density at a given overpotential */
function atOverpotential(E, j, dir, eta, Eeq) {
  const p = branch(E, j, dir);
  const xs = p.map(q => dir * (q.E - Eeq)), ys = p.map(q => q.jr);
  return interp(xs, ys, eta);
}
/* Tafel analysis: η = a + b log10(jr). Automatic window: the most linear decade below half of the highest current density. */
function tafel(E, j, dir, Eeq, opts = {}) {
  const p = branch(E, j, dir).filter(q => q.jr > 0 && dir * (q.E - Eeq) > 0);
  if (p.length < 5) return { error: 'fewer than 5 points with reaction current and positive overpotential' };
  const pts = p.map(q => ({ eta: dir * (q.E - Eeq), lj: Math.log10(q.jr) })).sort((a, b) => a.lj - b.lj);
  const ljMax = pts[pts.length - 1].lj;
  let sel, lo, hi, auto = false;
  if (opts.lo > 0 && opts.hi > opts.lo) {
    lo = Math.log10(opts.lo); hi = Math.log10(opts.hi);
    sel = pts.filter(q => q.lj >= lo && q.lj <= hi);
  } else {
    auto = true;
    const top = ljMax - Math.log10(2), bottom = Math.max(pts[0].lj, ljMax - 3.5);
    const span = top - bottom, w = Math.min(1, Math.max(0.4, span * 0.6));
    let best = null;
    for (let a = bottom; a + w <= top + 1e-9; a += 0.05) {
      const s = pts.filter(q => q.lj >= a && q.lj <= a + w);
      if (s.length < 6) continue;
      const f = linfit(s.map(q => q.lj), s.map(q => q.eta));
      if (!f || !(f.m > 0)) continue;
      if (!best || f.r2 > best.f.r2 + 1e-5) best = { f, a, s };
    }
    if (best) { sel = best.s; lo = best.a; hi = best.a + w; }
    else { sel = pts.filter(q => q.lj <= top); lo = sel.length ? sel[0].lj : pts[0].lj; hi = top; }
  }
  if (!sel || sel.length < 3) return { error: 'fewer than 3 points in the Tafel range', pts };
  const f = linfit(sel.map(q => q.lj), sel.map(q => q.eta));
  if (!f) return { error: 'the Tafel fit failed', pts };
  const b = f.m, a = f.c;
  return { b, a, j0: b > 0 ? Math.pow(10, -a / b) : NaN, r2: f.r2, lo: Math.pow(10, lo), hi: Math.pow(10, hi), n: sel.length, auto, pts, alpha: b > 0 ? 2.303 * Rg * 298.15 / (F * b) : NaN };
}
/* double-layer capacitance: half the anodic–cathodic current difference at Em against the scan rate (V/s) */
function cdl(sets, Em) {
  const pts = [];
  for (const s of sets) {
    const up = [], dn = [];
    for (let k = 1; k < s.E.length; k++) {
      const dE = s.E[k] - s.E[k - 1];
      if (dE > 0) up.push([s.E[k], s.j[k]]); else if (dE < 0) dn.push([s.E[k], s.j[k]]);
    }
    up.sort((a, b) => a[0] - b[0]); dn.sort((a, b) => a[0] - b[0]);
    const ja = interp(up.map(p => p[0]), up.map(p => p[1]), Em), jc = interp(dn.map(p => p[0]), dn.map(p => p[1]), Em);
    if (Number.isFinite(ja) && Number.isFinite(jc) && s.v > 0) pts.push({ v: s.v, dj: (ja - jc) / 2, ja, jc, label: s.label });
  }
  if (pts.length < 2) return { error: 'needs at least 2 CVs with a scan rate that cross the chosen potential', pts };
  const f = linfit(pts.map(p => p.v), pts.map(p => p.dj));
  if (!f) return { error: 'needs CVs at at least 2 different scan rates', pts };
  return { C: f.m, c0: f.c, r2: f.r2, pts };
}
/* drift of a signal with time (s): linear fit after `from` (s) */
function drift(t, y, from = 0) {
  const pts = [];
  for (let k = 0; k < t.length; k++) if (Number.isFinite(t[k]) && Number.isFinite(y[k])) pts.push([t[k], y[k]]);
  pts.sort((a, b) => a[0] - b[0]);
  if (pts.length < 3) return { error: 'needs at least 3 points' };
  const t0 = pts[0][0], tt = pts.map(p => p[0] - t0), yy = pts.map(p => p[1]);
  const T = tt[tt.length - 1];
  const idx = tt.map((x, k) => k).filter(k => tt[k] >= Math.min(from, 0.9 * T));
  const f = idx.length >= 3 ? linfit(idx.map(k => tt[k]), idx.map(k => yy[k])) : null;
  const nAvg = Math.max(1, Math.round(tt.length * 0.02));
  const mean = arr => arr.reduce((a, b) => a + b, 0) / arr.length;
  return { t: tt, y: yy, T, y0: mean(yy.slice(0, nAvg)), yEnd: mean(yy.slice(-nAvg)), rate: f ? f.m : NaN, r2: f ? f.r2 : NaN, from: Math.min(from, 0.9 * T), fit: f };
}
/* electrolyzer polarization: j in A cm⁻² (> 0), U in V. opts: hfr (Ω cm²), Erev (V), lo / hi (A cm⁻², kinetic fit range on the iR-free voltage) */
function cell(jIn, UIn, opts = {}) {
  const pts = [];
  for (let k = 0; k < jIn.length; k++) if (Number.isFinite(jIn[k]) && Number.isFinite(UIn[k]) && Math.abs(jIn[k]) > 0) pts.push({ j: Math.abs(jIn[k]), U: UIn[k] });
  /* KPA PATCH EC-S1 { */
  pts.sort((a, b) => a.j - b.j);
  // |j| is used, so one curve must have one sign: folding both branches together would mix two processes
  { const s = jIn.filter((x, k) => Number.isFinite(x) && Number.isFinite(UIn[k]) && x !== 0); if (s.some(x => x > 0) && s.some(x => x < 0)) return { error: 'the current has both signs: give one branch of the curve' }; }
  if (pts.length < 4) return { error: 'needs at least 4 points with current' };
  /* } KPA PATCH EC-S1 was: ["  pts.sort((a, b) => a.j - b.j);", "  if (pts.length < 4) return { error: 'needs at least 4 points with current' };"] */
  const hfr = opts.hfr > 0 ? opts.hfr : 0, Erev = Number.isFinite(opts.Erev) ? opts.Erev : 1.229;
  const j = pts.map(p => p.j), U = pts.map(p => p.U), Uf = pts.map(p => p.U - p.j * hfr);
  const jmax = j[j.length - 1];
  let lo = opts.lo > 0 ? opts.lo : null, hi = opts.hi > 0 ? opts.hi : null;
  if (!lo || !hi || hi <= lo) {
    // automatic: low current densities, up to 0.1 A cm⁻² or 10% of the highest; at least the first 5 points
    lo = j[0]; hi = Math.min(0.1, Math.max(j[Math.min(4, j.length - 1)], 0.1 * jmax));
    if (!(hi > lo)) hi = j[Math.min(4, j.length - 1)];
  }
  const idx = j.map((x, k) => k).filter(k => j[k] >= lo - 1e-12 && j[k] <= hi + 1e-12);
  const f = idx.length >= 3 ? linfit(idx.map(k => Math.log10(j[k])), idx.map(k => Uf[k] - Erev)) : null;
  const kin = x => (f ? f.c + f.m * Math.log10(x) : NaN);
  const parts = x => {
    const u = interp(j, U, x), uf = interp(j, Uf, x), k = Math.max(0, kin(x));
    // without a kinetic fit, everything above E_rev and the ohmic part is left in one remainder (kin = NaN)
    return { j: x, U: u, Erev, kin: k, ohm: x * hfr, mt: Number.isFinite(uf) ? Math.max(0, uf - Erev - (Number.isFinite(k) ? k : 0)) : NaN };
  };
  return { j, U, Uf, jmax, hfr, Erev, tafel: f ? { b: f.m, a: f.c, r2: f.r2, lo, hi, n: idx.length } : null, kin, parts, Uat: x => interp(j, U, x), jAt: u => { for (let k = 1; k < U.length; k++) if (U[k] >= u && U[k - 1] < u) return j[k - 1] + (j[k] - j[k - 1]) * (u - U[k - 1]) / (U[k] - U[k - 1]); return NaN; } };
}
/* energy per kg of product (n e⁻ per molecule, molar mass M in g mol⁻¹): n F U / (M FE), in kWh kg⁻¹; defaults to H₂ */
const kWhPerKg = (U, FE = 1, n = 2, M = 2.01588) => (n * F / M) * U / FE / 3600;
const ErevWater = Tc => 1.229 - 0.00085 * (Tc - 25);
/* reversible cell voltage at Tc (°C) from its 25 °C value and the thermoneutral voltage (constant ΔH and ΔS):
   dE/dT = ΔS / nF = (E_tn − E_rev) / T  →  E(T) = E25 − (E_tn − E25)(T − 25) / 298.15 */
const ErevT = (E25, Etn, Tc) => (Number.isFinite(Etn) && Number.isFinite(Tc) ? E25 - (Etn - E25) * (Tc - 25) / 298.15 : E25);
/* molar flow of a feed: gas in sccm (0 °C, 1 atm), liquid in mL min⁻¹ at c mol L⁻¹; mol s⁻¹ */
const feedMol = (flow, conc, gas) => (gas ? flow / (22414 * 60) : flow * 1e-3 * conc / 60);
/* ---------- end VERBATIM ---------- */

/* E_rev at T_C (°C) with its conditions: ErevT, but nothing outside them. E25 and Etn (V) are the 25 °C values for liquid
   water and gases at 1 bar, taken with constant ΔH and ΔS, so 0 to 100 °C. -> {valid, E (V, NaN when not valid), E25, T_C,
   corrected, reason, basis}. Without Etn only 25 °C is known: E is NaN elsewhere and E25 stays available. */
function reversibleVoltage(E25, Etn, T_C) {
  const out = { valid: false, E: NaN, E25, T_C, corrected: false, reason: null, basis: 'liquid water, gases at 1 bar, constant ΔH and ΔS from their 25 °C values' };
  if (!Number.isFinite(E25) || !Number.isFinite(T_C)) return { ...out, reason: 'E25 and the temperature must be numbers' };
  if (T_C < 0 || T_C > 100) return { ...out, reason: `${T_C} °C is outside 0 to 100 °C, where the tabulated voltages for liquid water hold; give the reversible voltage of your cell` };
  if (T_C === 25) return { ...out, valid: true, E: E25 };
  if (!Number.isFinite(Etn)) return { ...out, reason: `E_tn is not known, so the 25 °C value cannot be corrected to ${T_C} °C` };
  return { ...out, valid: true, E: ErevT(E25, Etn, T_C), corrected: true };
}

/* Reference electrodes: [key, name, short label, E vs SHE at 25 °C (V)] (Thuan V3 REFS; same values in SciPlotStudio). */
const REFERENCE_ELECTRODES = Object.freeze([
  ['rhe', 'RHE', 'RHE', null],
  ['she', 'SHE / NHE', 'SHE', 0],
  ['agcl_sat', 'Ag/AgCl (saturated KCl)', 'Ag/AgCl, sat. KCl', 0.197],
  ['agcl_3m', 'Ag/AgCl (3 M KCl)', 'Ag/AgCl, 3 M KCl', 0.210],
  ['sce', 'SCE (saturated KCl)', 'SCE', 0.241],
  ['hgo', 'Hg/HgO (1 M KOH or NaOH)', 'Hg/HgO', 0.098],
  ['mse', 'Hg/Hg₂SO₄ (saturated K₂SO₄)', 'Hg/Hg₂SO₄', 0.640],
].map(r => Object.freeze(r)));

/* Equilibrium potentials (V vs RHE, 25 °C), electrons n, thermoneutral potential Etn, molar mass M (g/mol),
   generated unchanged from the RXN table of electrochemical-analysis V3.html; noEly: true marks the products the app
   does not offer for electrolyzers. */
const REACTIONS = Object.freeze(
{"HER":{"name":"Hydrogen evolution (HER)","dir":-1,"products":[{"key":"H2","label":"H₂","Eeq":0,"n":2,"Etn":0,"M":2.016,"equation":"2 H⁺ + 2 e⁻ → H₂","feed":null}]},"OER":{"name":"Oxygen evolution (OER)","dir":1,"products":[{"key":"O2","label":"O₂","Eeq":1.229,"n":4,"Etn":1.481,"M":31.998,"equation":"2 H₂O → O₂ + 4 H⁺ + 4 e⁻","feed":{"name":"H₂O","M":18.015,"nu":2,"ph":"water"}}]},"ORR":{"name":"Oxygen reduction (ORR)","dir":-1,"products":[{"key":"H2O","label":"H₂O (4 e⁻)","Eeq":1.229,"n":4,"Etn":null,"M":null,"equation":null,"feed":null,"noEly":true},{"key":"H2O2","label":"H₂O₂ (2 e⁻)","Eeq":0.7,"n":2,"Etn":0.991,"M":34.014,"equation":"O₂ + 2 H⁺ + 2 e⁻ → H₂O₂","feed":{"name":"O₂","M":31.998,"nu":1,"ph":"gas"}}]},"CO2RR":{"name":"CO₂ reduction (CO2RR)","dir":-1,"products":[{"key":"CO","label":"CO","Eeq":-0.1,"n":2,"Etn":0.015,"M":28.01,"equation":"CO₂ + 2 H⁺ + 2 e⁻ → CO + H₂O","feed":{"name":"CO₂","M":44.009,"nu":1,"ph":"gas"}},{"key":"HCOOH","label":"HCOOH / formate","Eeq":-0.12,"n":2,"Etn":0.165,"M":46.025,"equation":"CO₂ + 2 H⁺ + 2 e⁻ → HCOOH","feed":{"name":"CO₂","M":44.009,"nu":1,"ph":"gas"}},{"key":"CH3OH","label":"CH₃OH","Eeq":0.03,"n":6,"Etn":0.226,"M":32.042,"equation":"CO₂ + 6 H⁺ + 6 e⁻ → CH₃OH + H₂O","feed":{"name":"CO₂","M":44.009,"nu":1,"ph":"gas"}},{"key":"CH4","label":"CH₄","Eeq":0.17,"n":8,"Etn":0.328,"M":16.043,"equation":"CO₂ + 8 H⁺ + 8 e⁻ → CH₄ + 2 H₂O","feed":{"name":"CO₂","M":44.009,"nu":1,"ph":"gas"}},{"key":"C2H4","label":"C₂H₄","Eeq":0.08,"n":12,"Etn":0.262,"M":28.054,"equation":"2 CO₂ + 12 H⁺ + 12 e⁻ → C₂H₄ + 4 H₂O","feed":{"name":"CO₂","M":44.009,"nu":2,"ph":"gas"}},{"key":"C2H5OH","label":"C₂H₅OH","Eeq":0.09,"n":12,"Etn":0.301,"M":46.069,"equation":"2 CO₂ + 12 H⁺ + 12 e⁻ → C₂H₅OH + 3 H₂O","feed":{"name":"CO₂","M":44.009,"nu":2,"ph":"gas"}},{"key":"CH3COOH","label":"CH₃COOH / acetate","Eeq":0.11,"n":8,"Etn":0.349,"M":60.052,"equation":"2 CO₂ + 8 H⁺ + 8 e⁻ → CH₃COOH + 2 H₂O","feed":{"name":"CO₂","M":44.009,"nu":2,"ph":"gas"}},{"key":"C3H7OH","label":"n-C₃H₇OH","Eeq":0.1,"n":18,"Etn":0.317,"M":60.096,"equation":"3 CO₂ + 18 H⁺ + 18 e⁻ → C₃H₇OH + 5 H₂O","feed":{"name":"CO₂","M":44.009,"nu":3,"ph":"gas"}},{"key":"H2","label":"H₂ (competing HER)","Eeq":0,"n":2,"Etn":null,"M":null,"equation":null,"feed":null,"noEly":true}]},"AOR":{"name":"Ammonia oxidation (AOR)","dir":1,"products":[{"key":"N2","label":"N₂","Eeq":0.06,"n":6,"Etn":0.159,"M":28.014,"equation":"2 NH₃ + 6 OH⁻ → N₂ + 6 H₂O + 6 e⁻","feed":{"name":"NH₃","M":17.031,"nu":2,"ph":"liq"}},{"key":"N2O","label":"N₂O","Eeq":0.48,"n":8,"Etn":null,"M":44.013,"equation":"2 NH₃ + 8 OH⁻ → N₂O + 7 H₂O + 8 e⁻","feed":{"name":"NH₃","M":17.031,"nu":2,"ph":"liq"}},{"key":"NO2-","label":"NO₂⁻","Eeq":0.66,"n":6,"Etn":null,"M":46.006,"equation":"NH₃ + 7 OH⁻ → NO₂⁻ + 5 H₂O + 6 e⁻","feed":{"name":"NH₃","M":17.031,"nu":1,"ph":"liq"}},{"key":"NO3-","label":"NO₃⁻","Eeq":0.69,"n":8,"Etn":null,"M":62.004,"equation":"NH₃ + 9 OH⁻ → NO₃⁻ + 6 H₂O + 8 e⁻","feed":{"name":"NH₃","M":17.031,"nu":1,"ph":"liq"}}]},"NO3RR":{"name":"Nitrate reduction (NO3RR)","dir":-1,"products":[{"key":"NH3","label":"NH₃","Eeq":0.69,"n":8,"Etn":null,"M":17.031,"equation":"NO₃⁻ + 6 H₂O + 8 e⁻ → NH₃ + 9 OH⁻","feed":{"name":"NO₃⁻","M":62.004,"nu":1,"ph":"liq"}},{"key":"NO2-","label":"NO₂⁻","Eeq":0.84,"n":2,"Etn":null,"M":46.006,"equation":"NO₃⁻ + H₂O + 2 e⁻ → NO₂⁻ + 2 OH⁻","feed":{"name":"NO₃⁻","M":62.004,"nu":1,"ph":"liq"}},{"key":"N2","label":"N₂","Eeq":1.08,"n":10,"Etn":null,"M":28.014,"equation":"2 NO₃⁻ + 6 H₂O + 10 e⁻ → N₂ + 12 OH⁻","feed":{"name":"NO₃⁻","M":62.004,"nu":2,"ph":"liq"}},{"key":"H2","label":"H₂ (competing HER)","Eeq":0,"n":2,"Etn":null,"M":null,"equation":null,"feed":null,"noEly":true}]},"UOR":{"name":"Urea oxidation (UOR)","dir":1,"products":[{"key":"N2","label":"N₂ + CO₂","Eeq":0.37,"n":6,"Etn":null,"M":28.014,"equation":"CO(NH₂)₂ + 6 OH⁻ → N₂ + CO₂ + 5 H₂O + 6 e⁻","feed":{"name":"urea","M":60.056,"nu":1,"ph":"liq"}}]},"MOR":{"name":"Methanol oxidation (MOR)","dir":1,"products":[{"key":"CO2","label":"CO₂","Eeq":0.03,"n":6,"Etn":0.226,"M":44.009,"equation":"CH₃OH + H₂O → CO₂ + 6 H⁺ + 6 e⁻","feed":{"name":"CH₃OH","M":32.042,"nu":1,"ph":"liq"}},{"key":"HCOO-","label":"Formate","Eeq":-0.05,"n":4,"Etn":null,"M":45.017,"equation":"CH₃OH + 5 OH⁻ → HCOO⁻ + 4 H₂O + 4 e⁻","feed":{"name":"CH₃OH","M":32.042,"nu":1,"ph":"liq"}}]},"HzOR":{"name":"Hydrazine oxidation (HzOR)","dir":1,"products":[{"key":"N2","label":"N₂","Eeq":-0.33,"n":4,"Etn":-0.089,"M":28.014,"equation":"N₂H₄ + 4 OH⁻ → N₂ + 4 H₂O + 4 e⁻","feed":{"name":"N₂H₄","M":32.045,"nu":1,"ph":"liq"}}]},"ox":{"name":"Other oxidation (anodic)","dir":1,"products":[]},"red":{"name":"Other reduction (cathodic)","dir":-1,"products":[]}});

function refPotential(ref) {
  if (Number.isFinite(ref)) return ref;
  const r = REFERENCE_ELECTRODES.find(x => x[0] === ref);
  if (!r) throw new TypeError(`unknown reference electrode "${ref}"; use one of ${REFERENCE_ELECTRODES.map(x => x[0]).join(', ')} or a number (V vs SHE)`);
  return r[3];
}
/* offset added to E(vs ref) to get E(vs RHE): E_ref(vs SHE) + 0.0591 pH (25 °C, as in both sources) */
function rheOffset(ref, pH) {
  const v = refPotential(ref);
  if (v === null) return 0;
  if (!Number.isFinite(pH)) throw new TypeError('pH is required to convert to RHE');
  return v + 0.0591 * pH;
}
function toRHE(E, ref, pH) {
  const off = rheOffset(ref, pH);
  return Array.isArray(E) || ArrayBuffer.isView(E) ? Array.from(E, x => x + off) : E + off;
}
/* the conversion written out with the user's numbers (format of Thuan V3 rheEquation) */
function rheEquation(ref, pH, plain = false) {
  const v = refPotential(ref);
  if (v === null || !Number.isFinite(pH)) return null;
  const r = REFERENCE_ELECTRODES.find(x => x[0] === ref);
  const name = r ? r[2] : 'ref.';
  const off = v + 0.0591 * pH, x = plain ? 'x' : '×';
  return `E(vs RHE) = E(vs ${name}) + ${v.toFixed(3)} V + 0.0591 V ${x} ${pH} = E(vs ${name}) ${off >= 0 ? '+' : '−'} ${Math.abs(off).toFixed(3)} V`;
}
/* ohmic-drop correction E − comp·I·Ru (Thuan V3 ecCurves; SciPlotStudio _echem with comp = 1). I in A, Ru in ohm. */
function iRCorrect(E, I, Ru, comp = 1) {
  if (!(Number.isFinite(Ru) && Ru >= 0) || !(comp >= 0 && comp <= 1)) throw new TypeError('Ru must be finite and >= 0, and comp in [0, 1]');
  if (E.length !== I.length) throw new TypeError('E and I must have the same length');
  // a point without a current cannot be corrected: NaN, never the uncorrected potential (review of #27, L1)
  return Array.from(E, (e, k) => (Number.isFinite(I[k]) ? e - I[k] * Ru * comp : NaN));
}
/* roughness factor and ECSA from Cdl (Thuan V3 cdlCompute). Cdl in mF cm⁻² of geometric area (from cdl() with j in
   mA cm⁻² and v in V/s); Cs = specific capacitance in mF cm⁻² (default 0.040, i.e. 40 µF cm⁻²); area in cm². */
function ecsa(Cdl, { Cs = 0.040, area = null } = {}) {
  if (!(Cs > 0)) throw new TypeError('Cs must be > 0');
  // a negative Cdl comes from a reversed sweep or sign convention (review of #27, L3)
  if (!(Number.isFinite(Cdl) && Cdl > 0)) throw new TypeError(`Cdl must be finite and > 0 (got ${Cdl}): check the sweep direction and the current sign`);
  return { RF: Cdl / Cs, ECSA: area > 0 ? Cdl * area / Cs : NaN };
}
/* activity metrics at one overpotential (Thuan V3 ecCompute). jEta in mA cm⁻² (geometric); load in mg cm⁻²;
   RF from ecsa(); n electrons; sites in nmol cm⁻². Returns mass activity (A g⁻¹), specific activity (mA per cm² ECSA),
   TOF (s⁻¹). */
function activity(jEta, { load = null, RF = null, n = null, sites = null } = {}) {
  return {
    massAct: load > 0 && Number.isFinite(jEta) ? jEta / load : NaN,
    specAct: RF > 0 && Number.isFinite(jEta) ? jEta / RF : NaN,
    tof: sites > 0 && n > 0 && Number.isFinite(jEta) ? (jEta * 1e-3) / (n * F * sites * 1e-9) : NaN,
  };
}
/* reaction by key (and product key): {name, dir, Eeq, n, product} */
function reaction(key, product) {
  const r = REACTIONS[key];
  if (!r) throw new TypeError(`unknown reaction "${key}"; use one of ${Object.keys(REACTIONS).join(', ')}`);
  const p = product ? r.products.find(x => x.key === product) : r.products[0];
  if (product && !p) throw new TypeError(`unknown product "${product}" for ${key}`);
  return { name: r.name, dir: r.dir, Eeq: p ? p.Eeq : null, n: p ? p.n : null, product: p || null };
}
/* one polarization curve, as the Electrocatalyst tab of Thuan V3 does it: potentials at target current densities,
   current density at an overpotential, and a Tafel analysis. E already on the RHE scale and iR-corrected. */
function polarization(E, j, { dir, Eeq, targets = [10], eta = 0.3, tafelRange = {} } = {}) {
  if (dir !== 1 && dir !== -1) throw new TypeError('dir must be +1 (anodic) or -1 (cathodic)');
  if (!Number.isFinite(Eeq)) throw new TypeError('Eeq (V vs RHE) is required');
  if (E.length !== j.length) throw new TypeError('E and j must have the same length');
  // the reaction current must flow in the direction of the reaction: with the opposite sign convention it is
  // negative, and is refused (NaN with a warning) rather than reported (review of #27, L4)
  const jEta = atOverpotential(E, j, dir, eta, Eeq), warnings = [];
  if (Number.isFinite(jEta) && jEta < 0) warnings.push(`the reaction current at η = ${eta} V is negative (${jEta.toPrecision(3)}): check the current sign convention and dir`);
  const lo = tafelRange && Number.isFinite(tafelRange.lo) && Number.isFinite(tafelRange.hi) && tafelRange.lo >= tafelRange.hi;
  if (lo) warnings.push(`tafelRange lo (${tafelRange.lo}) is not below hi (${tafelRange.hi}): the automatic window was used`);
  return {
    at: targets.map(t => ({ j: t, ...(atCurrent(E, j, dir, t, Eeq) || { E: NaN, eta: NaN }) })),
    jAtEta: Number.isFinite(jEta) && jEta < 0 ? NaN : jEta,
    tafel: tafel(E, j, dir, Eeq, tafelRange),
    warnings,
  };
}


/* ---------- Thuan V3 UI layer: stability, durability, faradaic efficiency and electrolyzer (full cell) ----------
   ecUI() holds a fresh state S and the UI functions of electrochemical-analysis V3.html working on it. Each block
   marked "VERBATIM EA a-b" is lines a-b of that file, unchanged (tests/echem-ui.test.mjs checks it); the small
   adapters between them (EC, Dunn.toNum, Charts.fmtNum) give those functions the names they use in the page. */
function ecUI() {
  const S = {};
  const EC = { F, drift, cell, kWhPerKg, ErevT, reversibleVoltage, feedMol };
  const Dunn = (() => {
/* VERBATIM Dunn.mjs 5-14 */
  const NUM_RE = /^[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+-]?\d+)?$/;
  function toNum(c) {
    if (c === null || c === undefined) return null;
    if (typeof c === 'number') return Number.isFinite(c) ? c : null;
    if (typeof c !== 'string') return null;
    const s = c.trim().replace(/[−‒–]/g, '-').replace(/[\s  ]/g, '');
    if (!s || !NUM_RE.test(s)) return null;
    const v = parseFloat(s.replace(',', '.'));
    return Number.isFinite(v) ? v : null;
  }
/* end VERBATIM */
    return { toNum };
  })();
  const Charts = (() => {
/* VERBATIM EA 5310-5316 */
  function fmtNum(v, sig = 4) {
    if (!Number.isFinite(v)) return '–';
    if (v === 0) return '0';
    const a = Math.abs(v);
    if (a < 1e-3 || a >= 1e5) return v.toExponential(sig - 1).replace('-', '−');
    return (+v.toPrecision(sig)).toString().replace('-', '−');
  }
/* end VERBATIM */
    return { fmtNum };
  })();
/* VERBATIM EA 5608-5608 */
  const fmt = Charts.fmtNum;
/* end VERBATIM */
/* VERBATIM EA 8335-8335 */
  const auxSrc = d => (d.sheet ? `${d.file} › ${d.sheet}` : d.file);
/* end VERBATIM */
/* VERBATIM EA 8948-8954 */
  S.ec = { area: null, load: null, Ru: null, comp: 100, sweep: 'auto', rxn: 'HER', prod: 'H2', prodName: '', n: 2, Eeq: 0, targets: '10, 100', etaT: 300, tlo: null, thi: null, sites: null, example: false };
  S.cdl = { ds: [], ui: 'mA', uv: 'V', E: null, cs: 40, forId: null, msgs: [], example: false };
  S.stb = { ds: [], kind: 'E', ut: 'h', uy: 'V', from: 0, msgs: [], example: false };
  S.fe = { rows: [{ prod: 'H₂', n: 2, amt: null, q: null }] };
  S.cell = { ds: [], ux: 'A cm⁻²', uv: 'V', area: null, type: 'water', auto: true, catR: 'HER', catP: 'H2', catName: '', anR: 'OER', anP: 'O2', anName: '', target: 'cat', feC: 100, feA: 100, n: 2, M: 2.016,
    Erev: 1.229, Etn: 1.481, T: null, fdC: { flow: null, conc: null }, fdA: { flow: null, conc: null }, ref: '', Uref: null, jT: '1, 2', uT: '1.8, 2.0', lo: null, hi: null, msgs: [], example: false };
  S.dur = { ds: [], ut: 'h', uv: 'V', from: 0, msgs: [], example: false };
/* end VERBATIM */
/* VERBATIM EA 8960-8994 */
  const fd = (name, M, nu, ph) => ({ name, M, nu, ph });
  const CO2f = nu => fd('CO₂', 44.009, nu, 'gas'), NH3f = nu => fd('NH₃', 17.031, nu, 'liq'), NO3f = nu => fd('NO₃⁻', 62.004, nu, 'liq');
  const RXN = {
    HER: { name: 'Hydrogen evolution (HER)', dir: -1, products: [['H2', 'H₂', 0, 2, { Etn: 0, M: 2.016, eq: '2 H⁺ + 2 e⁻ → H₂' }]] },
    OER: { name: 'Oxygen evolution (OER)', dir: 1, products: [['O2', 'O₂', 1.229, 4, { Etn: 1.481, M: 31.998, feed: fd('H₂O', 18.015, 2, 'water'), eq: '2 H₂O → O₂ + 4 H⁺ + 4 e⁻' }]] },
    ORR: { name: 'Oxygen reduction (ORR)', dir: -1, products: [['H2O', 'H₂O (4 e⁻)', 1.229, 4, { noEly: true }], ['H2O2', 'H₂O₂ (2 e⁻)', 0.70, 2, { Etn: 0.991, M: 34.014, feed: fd('O₂', 31.998, 1, 'gas'), eq: 'O₂ + 2 H⁺ + 2 e⁻ → H₂O₂' }]] },
    CO2RR: { name: 'CO₂ reduction (CO2RR)', dir: -1, products: [
      ['CO', 'CO', -0.10, 2, { Etn: 0.015, M: 28.010, feed: CO2f(1), eq: 'CO₂ + 2 H⁺ + 2 e⁻ → CO + H₂O' }],
      ['HCOOH', 'HCOOH / formate', -0.12, 2, { Etn: 0.165, M: 46.025, feed: CO2f(1), eq: 'CO₂ + 2 H⁺ + 2 e⁻ → HCOOH' }],
      ['CH3OH', 'CH₃OH', 0.03, 6, { Etn: 0.226, M: 32.042, feed: CO2f(1), eq: 'CO₂ + 6 H⁺ + 6 e⁻ → CH₃OH + H₂O' }],
      ['CH4', 'CH₄', 0.17, 8, { Etn: 0.328, M: 16.043, feed: CO2f(1), eq: 'CO₂ + 8 H⁺ + 8 e⁻ → CH₄ + 2 H₂O' }],
      ['C2H4', 'C₂H₄', 0.08, 12, { Etn: 0.262, M: 28.054, feed: CO2f(2), eq: '2 CO₂ + 12 H⁺ + 12 e⁻ → C₂H₄ + 4 H₂O' }],
      ['C2H5OH', 'C₂H₅OH', 0.09, 12, { Etn: 0.301, M: 46.069, feed: CO2f(2), eq: '2 CO₂ + 12 H⁺ + 12 e⁻ → C₂H₅OH + 3 H₂O' }],
      ['CH3COOH', 'CH₃COOH / acetate', 0.11, 8, { Etn: 0.349, M: 60.052, feed: CO2f(2), eq: '2 CO₂ + 8 H⁺ + 8 e⁻ → CH₃COOH + 2 H₂O' }],
      ['C3H7OH', 'n-C₃H₇OH', 0.10, 18, { Etn: 0.317, M: 60.096, feed: CO2f(3), eq: '3 CO₂ + 18 H⁺ + 18 e⁻ → C₃H₇OH + 5 H₂O' }],
      ['H2', 'H₂ (competing HER)', 0, 2, { noEly: true }]] },
    AOR: { name: 'Ammonia oxidation (AOR)', dir: 1, products: [
      ['N2', 'N₂', 0.06, 6, { Etn: 0.159, M: 28.014, feed: NH3f(2), eq: '2 NH₃ + 6 OH⁻ → N₂ + 6 H₂O + 6 e⁻' }],
      ['N2O', 'N₂O', 0.48, 8, { Etn: null, M: 44.013, feed: NH3f(2), eq: '2 NH₃ + 8 OH⁻ → N₂O + 7 H₂O + 8 e⁻' }],
      ['NO2-', 'NO₂⁻', 0.66, 6, { Etn: null, M: 46.006, feed: NH3f(1), eq: 'NH₃ + 7 OH⁻ → NO₂⁻ + 5 H₂O + 6 e⁻' }],
      ['NO3-', 'NO₃⁻', 0.69, 8, { Etn: null, M: 62.004, feed: NH3f(1), eq: 'NH₃ + 9 OH⁻ → NO₃⁻ + 6 H₂O + 8 e⁻' }]] },
    NO3RR: { name: 'Nitrate reduction (NO3RR)', dir: -1, products: [
      ['NH3', 'NH₃', 0.69, 8, { Etn: null, M: 17.031, feed: NO3f(1), eq: 'NO₃⁻ + 6 H₂O + 8 e⁻ → NH₃ + 9 OH⁻' }],
      ['NO2-', 'NO₂⁻', 0.84, 2, { Etn: null, M: 46.006, feed: NO3f(1), eq: 'NO₃⁻ + H₂O + 2 e⁻ → NO₂⁻ + 2 OH⁻' }],
      ['N2', 'N₂', 1.08, 10, { Etn: null, M: 28.014, feed: NO3f(2), eq: '2 NO₃⁻ + 6 H₂O + 10 e⁻ → N₂ + 12 OH⁻' }],
      ['H2', 'H₂ (competing HER)', 0, 2, { noEly: true }]] },
    UOR: { name: 'Urea oxidation (UOR)', dir: 1, products: [['N2', 'N₂ + CO₂', 0.37, 6, { Etn: null, M: 28.014, feed: fd('urea', 60.056, 1, 'liq'), eq: 'CO(NH₂)₂ + 6 OH⁻ → N₂ + CO₂ + 5 H₂O + 6 e⁻' }]] },
    MOR: { name: 'Methanol oxidation (MOR)', dir: 1, products: [
      ['CO2', 'CO₂', 0.03, 6, { Etn: 0.226, M: 44.009, feed: fd('CH₃OH', 32.042, 1, 'liq'), eq: 'CH₃OH + H₂O → CO₂ + 6 H⁺ + 6 e⁻' }],
      ['HCOO-', 'Formate', -0.05, 4, { Etn: null, M: 45.017, feed: fd('CH₃OH', 32.042, 1, 'liq'), eq: 'CH₃OH + 5 OH⁻ → HCOO⁻ + 4 H₂O + 4 e⁻' }]] },
    HzOR: { name: 'Hydrazine oxidation (HzOR)', dir: 1, products: [['N2', 'N₂', -0.33, 4, { Etn: -0.089, M: 28.014, feed: fd('N₂H₄', 32.045, 1, 'liq'), eq: 'N₂H₄ + 4 OH⁻ → N₂ + 4 H₂O + 4 e⁻' }]] },
    ox: { name: 'Other oxidation (anodic)', dir: 1, products: [] },
    red: { name: 'Other reduction (cathodic)', dir: -1, products: [] },
  };
  const CUSTOM = ['custom', 'Other product (type it)', null, null];
/* end VERBATIM */
/* VERBATIM EA 9009-9009 */
  const listNum = txt => String(txt || '').split(/[;,\s]+/).map(x => Dunn.toNum(x)).filter(x => x !== null && x > 0);
/* end VERBATIM */
/* VERBATIM EA 9294-9303 */
  const TUe = { s: 1, min: 60, h: 3600 };
  function stbCompute() {
    if (!S.stb.ds.length) return { error: 'Load a chronopotentiometry or chronoamperometry file, or the example.' };
    const inc = S.stb.ds.filter(d => d.include);
    if (!inc.length) return { error: 'Tick at least one test.' };
    const tf = TUe[S.stb.ut] || 1, E = S.stb.kind === 'E';
    const fy = E ? (S.stb.uy === 'mV' ? 1e-3 : 1) : 1;
    const res = inc.map(d => ({ d, r: EC.drift(d.x.map(x => x * tf), d.y.map(y => y * fy), (S.stb.from || 0) * 3600) })).filter(x => !x.r.error);
    return { res, E };
  }
/* end VERBATIM */
/* VERBATIM EA 9354-9354 */
  const feOf = r => (r.n > 0 && r.amt > 0 && r.q > 0 ? 100 * r.n * EC.F * r.amt * 1e-6 / r.q : NaN);
/* end VERBATIM */
/* VERBATIM EA 9369-9497 */
  const CELL_UX = { 'A cm⁻²': [1, false], 'mA cm⁻²': [1e-3, false], A: [1, true], mA: [1e-3, true] };
  /* electrolyzer types: cathode and anode half-reactions [reaction, default product], the side whose product the energy is counted for,
     report targets, and a synthetic example (Tafel slope b in V dec⁻¹, j0 and j in A cm⁻², HFR in Ω cm², fe = FE of the target in %;
     cat / an = feed [flow, concentration]; ref = the same cell with an OER anode) */
  const REFX = { Erev: 1.229, b: 0.1, j0: 1e-7, hfr: 0.4 };
  const ELY = {
    water: { name: 'Water electrolyzer', pair: 'HER ‖ OER', cat: ['HER', 'H2'], an: ['OER', 'O2'], target: 'cat', jT: '1, 2', uT: '1.8, 2.0',
      hint: 'H₂ and O₂ from water (PEM, AEM or alkaline). Efficiency on the higher heating value of H₂ (E_tn = 1.481 V) and on the Gibbs energy (E_rev = 1.229 V at 25 °C); 8.9 kg of water per kg of H₂.',
      ex: { T: 80, jlo: 0.01, jhi: 3, jl: 4, curves: [['PEM 60 °C', { Erev: 1.199, b: 0.065, j0: 5e-7, hfr: 0.12 }], ['PEM 80 °C', { b: 0.06, j0: 1e-6, hfr: 0.1 }]],
        note: 'Synthetic PEM water electrolyzer at 60 and 80 °C (Tafel slope 65 and 60 mV dec⁻¹, HFR 0.12 and 0.10 Ω cm²), analysed at 80 °C' } },
    ammonia: { name: 'Ammonia electrolyzer', pair: 'HER ‖ AOR', cat: ['HER', 'H2'], an: ['AOR', 'N2'], target: 'cat', jT: '0.05, 0.1', uT: '0.4, 0.5',
      hint: 'H₂ from ammonia: 2 NH₃ → N₂ + 3 H₂ needs 0.06 V instead of 1.23 V. Compare with the same cell on an OER anode for the electricity saved; NH₃ use per kg of H₂ and its conversion from the anolyte feed.',
      ex: { area: 5, an: [2, 1], jlo: 0.002, jhi: 0.25, jl: 0.35, curves: [['Pt–Ir/C anode', { b: 0.09, j0: 2e-5, hfr: 0.4 }], ['NiCu anode', { b: 0.12, j0: 5e-6, hfr: 0.4 }]], ref: ['Water electrolysis, same cell', REFX],
        note: 'Synthetic alkaline ammonia electrolyzer, 5 cm², 1 M NH₃ anolyte at 2 mL min⁻¹, two anodes, and the same cell on an OER anode as the water-electrolysis reference' } },
    urea: { name: 'Urea electrolyzer', pair: 'HER ‖ UOR', cat: ['HER', 'H2'], an: ['UOR', 'N2'], target: 'cat', jT: '0.05, 0.1', uT: '1.1, 1.2',
      hint: 'H₂ from urea (or urine-derived streams): CO(NH₂)₂ + H₂O → N₂ + CO₂ + 3 H₂ at 0.37 V. Compare with an OER anode for the saving; urea use per kg of H₂ and its conversion from the anolyte feed.',
      ex: { area: 5, an: [2, 0.33], jlo: 0.002, jhi: 0.25, jl: 0.35, curves: [['NiMo anode', { b: 0.09, j0: 1e-9, hfr: 0.4 }], ['Ni(OH)₂ anode', { b: 0.1, j0: 1e-9, hfr: 0.4 }]], ref: ['Water electrolysis, same cell', REFX],
        note: 'Synthetic urea electrolyzer, 5 cm², 0.33 M urea in KOH at 2 mL min⁻¹, two anodes, and the same cell on an OER anode as reference' } },
    methanol: { name: 'Methanol electrolyzer', pair: 'HER ‖ MOR', cat: ['HER', 'H2'], an: ['MOR', 'CO2'], target: 'cat', jT: '0.1, 0.2', uT: '0.5, 0.6',
      hint: 'H₂ from methanol, with CO₂ (reforming, E_rev ≈ 0.03 V) or formate (value-added anode product, E_rev ≈ −0.05 V at pH 14) at the anode: choose the anode product; its production rate is reported too. Compare with an OER anode for the saving.',
      ex: { area: 5, an: [2, 1], jlo: 0.002, jhi: 0.3, jl: 0.4, curves: [['PtRu/C anode', { b: 0.12, j0: 1e-5, hfr: 0.3 }], ['Pt/C anode', { b: 0.14, j0: 3e-6, hfr: 0.3 }]], ref: ['Water electrolysis, same cell', { ...REFX, hfr: 0.3 }],
        note: 'Synthetic methanol electrolyzer, 5 cm², 1 M methanol anolyte at 2 mL min⁻¹, two anodes, and the same cell on an OER anode as reference' } },
    hydrazine: { name: 'Hydrazine electrolyzer', pair: 'HER ‖ HzOR', cat: ['HER', 'H2'], an: ['HzOR', 'N2'], target: 'cat', jT: '0.1, 0.2', uT: '0.2, 0.3',
      hint: 'H₂ from hydrazine: N₂H₄ → N₂ + 2 H₂ is spontaneous (E_rev = −0.33 V), so an energy efficiency on E_rev is not defined; the saving against an OER anode and kWh per kg of H₂ are the figures of merit.',
      ex: { area: 5, an: [2, 0.5], jlo: 0.01, jhi: 0.4, jl: 0.5, curves: [['Ni₃N anode', { b: 0.08, j0: 2e-7, hfr: 0.3 }], ['CoP anode', { b: 0.1, j0: 2e-7, hfr: 0.3 }]], ref: ['Water electrolysis, same cell', { ...REFX, hfr: 0.3 }],
        note: 'Synthetic hydrazine electrolyzer, 5 cm², 0.5 M N₂H₄ anolyte at 2 mL min⁻¹, two anodes, and the same cell on an OER anode as reference' } },
    co2: { name: 'CO₂ electrolyzer', pair: 'CO2RR ‖ OER', cat: ['CO2RR', 'CO'], an: ['OER', 'O2'], target: 'cat', jT: '0.1, 0.2', uT: '2.4, 2.5',
      hint: 'A CO₂ reduction product with O₂ at the anode. Full-cell energy efficiency E_rev × FE / U (E_rev = 1.229 V − E_eq of the product), energy per kg of product, partial current density and single-pass conversion of CO₂ from the gas feed. Give the FE of each curve in the table.',
      ex: { area: 5, cat: [20], jlo: 0.005, jhi: 0.4, jl: 0.5, curves: [['Ag GDE', { b: 0.2, j0: 1e-6, hfr: 0.25, fe: 95 }], ['Au GDE', { b: 0.22, j0: 1e-6, hfr: 0.3, fe: 85 }]],
        note: 'Synthetic zero-gap CO₂-to-CO electrolyzer, 5 cm², 20 sccm CO₂, two cathodes (FE of CO 95 and 85%)' } },
    nitrate: { name: 'Nitrate-to-ammonia electrolyzer', pair: 'NO3RR ‖ OER', cat: ['NO3RR', 'NH3'], an: ['OER', 'O2'], target: 'cat', jT: '0.1, 0.2', uT: '1.7, 1.8',
      hint: 'NH₃ from nitrate with O₂ at the anode (E_rev = 1.229 − 0.69 = 0.54 V, pH 14). NH₃ yield in mmol and mg h⁻¹ cm⁻², partial current density, energy per kg of NH₃ and nitrate conversion from the catholyte feed.',
      ex: { area: 5, cat: [5, 0.1], jlo: 0.005, jhi: 0.4, jl: 0.5, curves: [['Cu cathode', { b: 0.18, j0: 1e-7, hfr: 0.3, fe: 90 }], ['Co cathode', { b: 0.16, j0: 1e-7, hfr: 0.3, fe: 95 }]],
        note: 'Synthetic nitrate-to-ammonia electrolyzer, 5 cm², 0.1 M NO₃⁻ catholyte at 5 mL min⁻¹, two cathodes (FE of NH₃ 90 and 95%)' } },
    h2o2: { name: 'H₂O₂ electrolyzer', pair: '2e⁻ ORR ‖ OER', cat: ['ORR', 'H2O2'], an: ['OER', 'O2'], target: 'cat', jT: '0.05, 0.1', uT: '1.3, 1.4',
      hint: 'H₂O₂ from 2-electron O₂ reduction with O₂ evolution at the anode (net H₂O + ½ O₂ → H₂O₂, E_rev = 0.53 V). Production rate, energy per kg of H₂O₂ and O₂ conversion from the gas feed.',
      ex: { area: 5, cat: [20], jlo: 0.005, jhi: 0.3, jl: 0.4, curves: [['Carbon black GDE', { b: 0.15, j0: 1e-6, hfr: 0.25, fe: 85 }], ['Co–N–C GDE', { b: 0.14, j0: 1e-6, hfr: 0.25, fe: 92 }]],
        note: 'Synthetic H₂O₂ electrolyzer, 5 cm², 20 sccm O₂, two gas-diffusion cathodes (FE of H₂O₂ 85 and 92%)' } },
    custom: { name: 'Other pair (choose both electrodes)', pair: '', cat: null, an: null, target: 'cat', jT: '0.1, 0.2', uT: '',
      hint: 'Any cathode with any anode from the lists, for paired electrolysis (CO2RR ‖ MOR, NO3RR ‖ AOR…), or “Other” with a typed product: then type E_rev, the electrons per molecule and the molar mass.',
      ex: { area: 5, jlo: 0.005, jhi: 0.5, jl: 0.7, curves: [['Cell A', { b: 0.12, j0: 1e-6, hfr: 0.2 }], ['Cell B', { b: 0.14, j0: 1e-6, hfr: 0.25 }]],
        note: 'Synthetic polarization curves built on the reversible voltage of the chosen pair' } },
  };
  const ELY_OF = { HER: 'water', OER: 'water', CO2RR: 'co2', AOR: 'ammonia', NO3RR: 'nitrate', UOR: 'urea', MOR: 'methanol', HzOR: 'hydrazine' };
  const elyProds = r => [...(RXN[r] || RXN.HER).products.filter(p => !(p[4] && p[4].noEly)), CUSTOM];
  /* one electrode of the cell: reaction, product and its data */
  function sideOf(s) {
    const cat = s === 'cat', R = cat ? S.cell.catR : S.cell.anR, list = elyProds(R);
    const p = list.find(x => x[0] === (cat ? S.cell.catP : S.cell.anP)) || list[0], x = p[4] || {}, custom = p[0] === 'custom';
    return { s, R, key: p[0], custom, side: cat ? 'cathode' : 'anode', name: custom ? ((cat ? S.cell.catName : S.cell.anName) || (cat ? 'cathode product' : 'anode product')) : p[1].replace(/ \(.*\)$/, ''),
      Eeq: p[2], n: p[3], Etn: Number.isFinite(x.Etn) ? x.Etn : null, M: x.M || null, feed: x.feed || null, eq: x.eq || '', fe: (cat ? S.cell.feC : S.cell.feA) / 100 };
  }
  function cellCfg() {
    const c = sideOf('cat'), a = sideOf('an'), tg = S.cell.target === 'an' ? a : c, water = c.R === 'HER' && a.R === 'OER';
    return { c, a, tg, oth: tg === a ? c : a, n: S.cell.n > 0 ? S.cell.n : tg.n, M: S.cell.M > 0 ? S.cell.M : tg.M, Erev: S.cell.Erev, Etn: Number.isFinite(S.cell.Etn) ? S.cell.Etn : null,
      water, hybrid: a.R !== 'OER', E25: Number.isFinite(a.Eeq) && Number.isFinite(c.Eeq) ? a.Eeq - c.Eeq : null };
  }
  /* E_rev, E_tn, n and M from the two half-reactions; full = false only refreshes E_rev (new temperature or E_tn) */
  function cellAuto(full = true) {
    const c = sideOf('cat'), a = sideOf('an'), tg = S.cell.target === 'an' ? a : c;
    if (full) { S.cell.Etn = Number.isFinite(a.Etn) && Number.isFinite(c.Etn) ? +(a.Etn - c.Etn).toFixed(3) : null; S.cell.n = tg.n; S.cell.M = tg.M; }
    /* KPA PATCH EC-S2 { */
    if (Number.isFinite(a.Eeq) && Number.isFinite(c.Eeq)) {
      // outside 0 to 100 °C nothing is filled in; without E_tn the 25 °C value stays and cellEquations says so
      const v = EC.reversibleVoltage(a.Eeq - c.Eeq, S.cell.Etn, Number.isFinite(S.cell.T) ? S.cell.T : 25);
      S.cell.Erev = v.valid ? +v.E.toFixed(4) : S.cell.T >= 0 && S.cell.T <= 100 ? +v.E25.toFixed(4) : null;
    }
    /* } KPA PATCH EC-S2 was: ["    if (Number.isFinite(a.Eeq) && Number.isFinite(c.Eeq)) S.cell.Erev = +EC.ErevT(a.Eeq - c.Eeq, S.cell.Etn, S.cell.T).toFixed(4);"] */
    else if (full) S.cell.Erev = null;          // a product without a tabulated E_eq: E_rev has to be typed
  }
  const clearCurveFE = () => S.cell.ds.forEach(d => { d.fe = null; });   // per-curve FE values belong to the counted product
  function setCellType(key, opt = {}) {
    const t = ELY[key] || ELY.water;
    clearCurveFE();
    S.cell.type = ELY[key] ? key : 'water';
    if (t.cat) { S.cell.catR = t.cat[0]; S.cell.catP = opt.catP || t.cat[1]; S.cell.anR = t.an[0]; S.cell.anP = opt.anP || t.an[1]; S.cell.target = t.target; }
    S.cell.jT = t.jT; S.cell.uT = t.uT; S.cell.feC = 100; S.cell.feA = 100;
    S.cell.fdC = { flow: null, conc: null }; S.cell.fdA = { flow: null, conc: null }; S.cell.ref = ''; S.cell.Uref = null;
    cellAuto();
    if (S.cell.example) loadCellExample(true);
    else if (S.dur.example) loadDurExample();
  }
  /* until the user picks a type, the full cell follows the reaction of the catalyst tab */
  function syncCellType() {
    if (!S.cell.auto) return;
    const k = S.ec.rxn === 'ORR' ? (S.ec.prod === 'H2O2' ? 'h2o2' : null) : ELY_OF[S.ec.rxn];
    if (!k) return;
    const t = ELY[k], ok = elyProds(S.ec.rxn).some(p => p[0] === S.ec.prod && p[0] !== 'custom'), opt = {};
    if (ok && t.cat[0] === S.ec.rxn) opt.catP = S.ec.prod;
    if (ok && t.an[0] === S.ec.rxn) opt.anP = S.ec.prod;
    if (k === S.cell.type && (!opt.catP || opt.catP === S.cell.catP) && (!opt.anP || opt.anP === S.cell.anP)) return;
    setCellType(k, opt);
  }
  function cellCompute() {
    if (!S.cell.ds.length) return { error: 'Load electrolyzer polarization curves, or the example.' };
    const g = cellCfg();
    const refId = g.hybrid && S.cell.ref && S.cell.ref !== 'const' ? +S.cell.ref : null;
    const inc = S.cell.ds.filter(d => d.include && d.id !== refId);
    if (!inc.length) return { error: 'Tick at least one curve in the table (the reference curve is only compared with).' };
    const [f, perCurrent] = CELL_UX[S.cell.ux] || [1, false];
    const A = S.cell.area > 0 ? S.cell.area : null;
    if (perCurrent && !A) return { error: 'The current column holds currents: enter the cell active area.' };
    if (!Number.isFinite(S.cell.Erev)) return { error: 'Type the reversible voltage of this electrolyzer (a product is not in the lists).' };
    const fv = S.cell.uv === 'mV' ? 1e-3 : 1;
    const run = d => EC.cell(d.x.map(x => x * f / (perCurrent ? A : 1)), d.y.map(v => v * fv), { hfr: d.hfr, Erev: S.cell.Erev, lo: S.cell.lo, hi: S.cell.hi });
    const res = inc.map(d => ({ d, r: run(d), fe: (d.fe > 0 ? Math.min(d.fe, 100) : 100 * g.tg.fe) / 100 }));
    let ref = null;
    if (g.hybrid && S.cell.ref === 'const' && S.cell.Uref > 0) ref = { name: `${fmt(S.cell.Uref)} V`, Uat: () => S.cell.Uref, konst: true };
    else if (refId !== null) { const d = S.cell.ds.find(x => x.id === refId), r = d ? run(d) : null; if (r && !r.error) ref = { name: cellName(d), Uat: r.Uat, r, d }; }
    return { res, ok: res.filter(x => !x.r.error), jT: listNum(S.cell.jT), uT: listNum(S.cell.uT), g, ref, A, refId };
  }
  /* figures of merit of the chosen electrolyzer; x = a curve result (its FE applies to the target product) */
  function cellM(o) {
    const g = o.g, F = EC.F, side = s => (s === 'cat' ? g.c : g.a);
    const feS = (x, s) => (s === g.tg.s ? x.fe : side(s).fe);
    return {
      kwh: (U, fe) => (g.M > 0 && g.n > 0 ? EC.kWhPerKg(U, fe, g.n, g.M) : NaN),
      rate: (j, fe) => (g.n > 0 ? j * fe / (g.n * F) * 3.6e6 : NaN),                       // mmol h⁻¹ cm⁻², j in A cm⁻²
      rateSide: (x, s, j) => { const sd = side(s); return sd.n > 0 ? j * feS(x, s) / (sd.n * F) * 3.6e6 : NaN; },
      effG: (U, fe) => (g.Erev > 0 ? 100 * g.Erev * fe / U : NaN),
      effH: (U, fe) => (g.Etn > 0 ? 100 * g.Etn * fe / U : NaN),
      feeds: [g.c, g.a].filter(sd => sd.feed && sd.feed.nu > 0 && (sd.feed.ph !== 'water' || g.water)),   // water use only where it is the net reactant
      perKg: (x, sd) => (g.M > 0 && g.n > 0 && sd.n > 0 ? (sd.feed.nu * feS(x, sd.s) / sd.n * sd.feed.M) / (x.fe / g.n * g.M) : NaN),
      spc: (x, sd, j) => {
        const f = sd.feed, q = sd.s === 'cat' ? S.cell.fdC : S.cell.fdA;
        if (!o.A || !(q.flow > 0) || f.ph === 'water' || (f.ph === 'liq' && !(q.conc > 0)) || !(sd.n > 0)) return NaN;
        return 100 * (j * o.A * feS(x, sd.s) / (sd.n * F)) * f.nu / EC.feedMol(q.flow, q.conc, f.ph === 'gas');
      },
      save: (x, j) => { if (!o.ref) return NaN; const u = x.r.Uat(j), ur = o.ref.Uat(j); return Number.isFinite(u) && ur > 0 ? 100 * (1 - u / ur) : NaN; },
    };
  }
  const cellName = d => d.name || `${auxSrc(d)}${d.nPairs > 1 ? ', pair ' + d.pair : ''}`;
  const setvIn = (id, v) => { const e = $(id); if (document.activeElement !== e) e.value = v ?? ''; };
  const f3 = v => v.toFixed(3).replace('-', '−'), fS = v => (v < 0 ? `(${f3(v)})` : f3(v));
  const fKwh = v => (Number.isFinite(v) ? (v >= 100 ? v.toFixed(0) : v >= 10 ? v.toFixed(1) : v.toFixed(2)) : '–');
/* end VERBATIM */
/* VERBATIM EA 9678-9717 */
  /* the type-dependent columns at the first target current density; plain = numbers for the workbook */
  function cellCols(o, m, j1, plain) {
    const g = o.g, tgN = g.tg.name, at = plain ? ` at ${j1} A/cm2` : ` at ${fmt(j1)}`, v = (x, d) => (plain ? (Number.isFinite(x) ? x : null) : numTxt(x, d)), U = x => x.r.Uat(j1);
    const cols = [];
    if (o.ref) cols.push([`ΔU vs reference${at} (mV)`, x => v((o.ref.Uat(j1) - U(x)) * 1000, 0)], [`Saving vs reference${at} (%)`, x => v(m.save(x, j1), 1)]);
    const eG = [`ε Gibbs${at} (%)`, x => v(m.effG(U(x), x.fe), 1)], eH = [`ε ${g.water ? 'HHV' : 'enthalpy'}${at} (%)`, x => v(m.effH(U(x), x.fe), 1)];
    (g.water ? [eH, eG] : [eG, eH]).forEach(c => { if (c === eG ? g.Erev > 0 : g.Etn > 0) cols.push(c); });
    if (g.M > 0 && g.n > 0) {
      cols.push([`kWh kg⁻¹ ${tgN}${at}`.replace('kWh kg⁻¹', plain ? 'kWh/kg' : 'kWh kg⁻¹'), x => v(m.kwh(U(x), x.fe), 2)]);
      cols.push([`${tgN}${at} (${plain ? 'mmol/h/cm2' : 'mmol h⁻¹ cm⁻²'})`, x => v(m.rate(j1, x.fe), 4)], [`${tgN}${at} (${plain ? 'mg/h/cm2' : 'mg h⁻¹ cm⁻²'})`, x => v(m.rate(j1, x.fe) * g.M, 3)]);
      if (g.oth.n > 0) cols.push([`${g.oth.name}${at} (${plain ? 'mmol/h/cm2' : 'mmol h⁻¹ cm⁻²'})`, x => v(m.rateSide(x, g.oth.s, j1), 4)]);
    }
    m.feeds.forEach(sd => {
      cols.push([`${sd.feed.name} per kg ${tgN} (kg)`, x => v(m.perKg(x, sd), 3)]);
      if (sd.feed.ph !== 'water') cols.push([`${sd.feed.name} single-pass conversion${at} (%)`, x => v(m.spc(x, sd, j1), 2)]);
    });
    cols.push([`Kinetic${at} (mV)`, x => v(x.r.parts(j1).kin * 1000, 0)], [`Ohmic${at} (mV)`, x => v(x.r.parts(j1).ohm * 1000, 0)], [`Mass transport${at} (mV)`, x => v(x.r.parts(j1).mt * 1000, 0)]);
    return cols;
  }
  function cellEquations(plain) {
    const x = plain ? 'x' : '×', g = cellCfg(), L = [];
    if (g.c.eq) L.push(`Cathode: ${g.c.eq} (E_eq = ${f3(g.c.Eeq)} V vs RHE)`);
    if (g.a.eq) L.push(`Anode: ${g.a.eq} (E_eq = ${f3(g.a.Eeq)} V vs RHE)`);
    /* KPA PATCH EC-S3 { */
    const rv = g.E25 !== null && Number.isFinite(S.cell.T) ? EC.reversibleVoltage(g.E25, g.Etn, S.cell.T) : null;
    if (g.E25 !== null) L.push(`E_rev = E_eq,anode − E_eq,cathode = ${f3(g.E25)} V at 25 °C${rv && !rv.valid ? `; not corrected: ${rv.reason}` : Number.isFinite(S.cell.T) && g.Etn !== null ? `; E_rev(T) = E_rev − (E_tn − E_rev)(T − 25) / 298.15 = ${f3(EC.ErevT(g.E25, g.Etn, S.cell.T))} V at ${S.cell.T} °C` : ''}`);
    /* } KPA PATCH EC-S3 was: ["    if (g.E25 !== null) L.push(`E_rev = E_eq,anode − E_eq,cathode = ${f3(g.E25)} V at 25 °C${Number.isFinite(S.cell.T) && g.Etn !== null ? `; E_rev(T) = E_rev − (E_tn − E_rev)(T − 25) / 298.15 = ${f3(EC.ErevT(g.E25, g.Etn, S.cell.T))} V at ${S.cell.T} °C` : ''}`);"] */
    L.push(`U = E_rev + η_kinetic + j ${x} HFR + η_mass transport`, `η_kinetic = a + b log10 j, fitted on U − j ${x} HFR − E_rev at low current density`);
    if (g.water) L.push(`Energy efficiency = 1.481 V ${x} FE / U (HHV) or E_rev ${x} FE / U (Gibbs)`);
    else if (g.Erev > 0) L.push(`Energy efficiency = E_rev ${x} FE / U (Gibbs)${g.Etn > 0 ? ` or E_tn ${x} FE / U (enthalpy, E_tn = ${f3(g.Etn)} V)` : ''}`);
    if (g.M > 0 && g.n > 0) L.push(`Energy = n F U / (M ${x} FE) = ${EC.kWhPerKg(1, 1, g.n, g.M).toFixed(2)} kWh kg⁻¹ per volt for ${g.tg.name} at FE = 100%; production rate = j ${x} FE / (n F); partial current density = j ${x} FE`);
    const fs = [g.c, g.a].filter(sd => sd.feed && sd.feed.nu > 0 && (sd.feed.ph !== 'water' || g.water));
    fs.forEach(sd => L.push(`${sd.feed.name} used = ${fmt(sd.feed.nu)} per ${sd.name} (${fmt(sd.n)} e⁻)${sd.feed.ph !== 'water' ? `; single-pass conversion = (j A FE / n F) ${x} ${fmt(sd.feed.nu)} / feed, ${sd.feed.ph === 'gas' ? 'feed (mol s⁻¹) = sccm / (22 414 × 60)' : 'feed (mol s⁻¹) = flow (L s⁻¹) × concentration'}` : ''}`));
    if (g.hybrid) L.push('Saving = 1 − U / U_ref at the same current density (U_ref: the same cathode with an OER anode)');
    return plain ? L.map(l => l.replace(/⁻¹/g, '-1').replace(/⁻/g, '-').replace(/₂/g, '2').replace(/₃/g, '3').replace(/₄/g, '4').replace(/⁺/g, '+')) : L;
  }
  function durCompute() {
    if (!S.dur.ds.length) return { error: 'Load a durability test (time, cell voltage), or the example.' };
    const inc = S.dur.ds.filter(d => d.include);
    if (!inc.length) return { error: 'Tick at least one test.' };
    const tf = TUe[S.dur.ut] || 1, fv = S.dur.uv === 'mV' ? 1e-3 : 1;
    return { res: inc.map(d => ({ d, r: EC.drift(d.x.map(x => x * tf), d.y.map(v => v * fv), (S.dur.from || 0) * 3600) })).filter(x => !x.r.error) };
  }
/* end VERBATIM */
  return { S, RXN, ELY, ELY_OF, CELL_UX, TUe, feOf, stbCompute, durCompute, elyProds, sideOf, cellCfg, cellAuto, setCellType, clearCurveFE,
    cellCompute, cellM, cellCols, cellEquations, cellName, fKwh, toNum: Dunn.toNum };
}

/* Stability test (stbCompute): tests [{x: time, y: potential or current, include=true}];
   opts {kind='E'|'I', ut='s'|'min'|'h', uy='V'|'mV'|current unit, from=0 (h)} -> {res: [{d, r: EC.drift result}], E} | {error} */
const TIME_UNITS = ['s', 'min', 'h'], VOLT_UNITS = ['V', 'mV'];
/* review #41 UI-02: the page reads an unknown unit as the default one (the input box shows it); in an API that is
   silent, so a unit outside the list is refused */
function checkUnit(what, v, list) {
  if (v !== undefined && !list.includes(v)) throw new RangeError(`${what}: one of ${list.join(', ')} (got ${JSON.stringify(v)})`);
}
function stability(tests, opts = {}) {
  checkUnit('time unit ut', opts.ut, TIME_UNITS);
  const U = ecUI();
  // fix round 3 (R44-18): the potential unit of an E trace is checked too (kV used to read as V)
  if ((opts.kind ?? U.S.stb.kind) === 'E') checkUnit('potential unit uy', opts.uy, VOLT_UNITS);
  Object.assign(U.S.stb, opts, { ds: tests.map((d, i) => ({ include: true, ...d, id: i + 1 })) });
  return U.stbCompute();
}

/* Faradaic efficiency (feOf and the totals of renderFE): rows [{prod, n, amt (µmol), q (C)}]
   -> {rows: [{...row, fe (%), share (% of the total)}], total (%), note} */
function faradaicEfficiency(rows) {
  const { feOf } = ecUI();
  const fe = rows.map(r => feOf(r)), total = fe.reduce((a, v) => a + (Number.isFinite(v) ? v : 0), 0);
  return {
    rows: rows.map((r, k) => ({ ...r, fe: fe[k], share: Number.isFinite(fe[k]) && total > 0 ? 100 * fe[k] / total : NaN })),
    total,
    note: total > 102 ? 'above 100%: check the amounts or the charge' : total > 0 && total < 95 ? 'the rest went to unquantified products or losses' : '',
  };
}

/* Electrolyzer (full cell) session: the state and the edits of the "Full cell" and "Durability" cards, as the page
   applies them (each setter does what the matching input does), then analyze() / durability(). Curves: polarization
   curves {x: current (density), y: cell voltage, hfr (ohm cm2), fe (% of the counted product), name, include=true}. */
class Electrolyzer {
  constructor(type = 'water') {
    this.ui = ecUI();
    this.S = this.ui.S;
    this.cell = this.S.cell;
    this._id = 1;
    if (type !== 'water') this.setType(type);
  }
  _num(v) { return typeof v === 'number' ? (Number.isFinite(v) ? v : null) : this.ui.toNum(v); }
  setType(key) { this.cell.auto = false; this.ui.setCellType(key); return this; }
  setReaction(side, R) {
    const kR = side + 'R', kP = side + 'P';
    this.cell.auto = false; this.cell[kR] = R; this.cell[kP] = this.ui.elyProds(R)[0][0]; this.cell.ref = '';
    if (this.cell.target === side) this.ui.clearCurveFE();
    this.ui.cellAuto(); return this;
  }
  setProduct(side, P) {
    this.cell.auto = false; this.cell[side + 'P'] = P;
    if (this.cell.target === side) this.ui.clearCurveFE();
    this.ui.cellAuto(); return this;
  }
  setProductName(side, name) { this.cell[side + 'Name'] = String(name).trim(); this.cell.auto = false; return this; }
  setFE(side, v) {
    const f = this._num(v);
    // review #41 UI-02: the page puts 100 % back for a value outside (0, 100]; here that is refused
    if (!(f > 0 && f <= 100)) throw new RangeError(`faradaic efficiency: a number in (0, 100] % (got ${JSON.stringify(v)})`);
    this.cell[side === 'cat' ? 'feC' : 'feA'] = f; this.cell.auto = false; return this;
  }
  setFeed(side, { flow, conc } = {}) {
    const k = side === 'cat' ? 'fdC' : 'fdA';
    if (flow !== undefined) { const v = this._num(flow); this.cell[k] = { ...this.cell[k], flow: v > 0 ? v : null }; }
    if (conc !== undefined) { const v = this._num(conc); this.cell[k] = { ...this.cell[k], conc: v > 0 ? v : null }; }
    this.cell.auto = false; return this;
  }
  setTarget(side) { this.cell.target = side; this.ui.clearCurveFE(); const tg = this.ui.sideOf(side); this.cell.n = tg.n; this.cell.M = tg.M; this.cell.auto = false; return this; }
  setN(v) { v = this._num(v); this.cell.n = v > 0 ? v : null; this.cell.auto = false; return this; }
  setM(v) { v = this._num(v); this.cell.M = v > 0 ? v : null; this.cell.auto = false; return this; }
  setErev(v) { v = this._num(v); if (v !== null) this.cell.Erev = v; this.cell.auto = false; return this; }
  setEtn(v) { this.cell.Etn = this._num(v); this.ui.cellAuto(false); this.cell.auto = false; return this; }
  setTemperature(T) { this.cell.T = this._num(T); this.ui.cellAuto(false); this.cell.auto = false; return this; }
  setReference(ref) { this.cell.ref = ref === null || ref === undefined ? '' : String(ref); this.cell.auto = false; return this; }
  setUref(v) { v = this._num(v); this.cell.Uref = v > 0 ? v : null; this.cell.auto = false; return this; }
  setArea(v) { v = this._num(v); this.cell.area = v && v > 0 ? v : null; return this; }
  setRange(lo, hi) { for (const [k, x] of [['lo', lo], ['hi', hi]]) { const v = this._num(x); this.cell[k] = v && v > 0 ? v : null; } return this; }
  setTargets({ j, U } = {}) {
    if (j !== undefined) this.cell.jT = Array.isArray(j) ? j.join(', ') : String(j);
    if (U !== undefined) this.cell.uT = Array.isArray(U) ? U.join(', ') : String(U);
    return this;
  }
  setUnits({ x, v } = {}) {
    if (x !== undefined) { if (!this.ui.CELL_UX[x]) throw new RangeError(`current unit: one of ${Object.keys(this.ui.CELL_UX).join(', ')}`); this.cell.ux = x; }
    if (v !== undefined) { checkUnit('voltage unit', v, VOLT_UNITS); this.cell.uv = v; }
    return this;
  }
  addCurve({ x, y, hfr = null, fe = null, name = '', include = true, file = 'curve' }) {
    const h = this._num(hfr), f = this._num(fe);
    // review #41 UI-02: a curve FE outside (0, 100] used to fall back to the electrode FE; a bad HFR to none
    if (fe !== null && fe !== undefined && !(f > 0 && f <= 100)) throw new RangeError(`curve faradaic efficiency: a number in (0, 100] % (got ${JSON.stringify(fe)})`);
    // fix round 3 (R44-18): a failed conversion gives null, and null >= 0 is true
    if (hfr !== null && hfr !== undefined && !(h !== null && Number.isFinite(h) && h >= 0)) throw new RangeError(`curve HFR: a number >= 0 ohm cm2 (got ${JSON.stringify(hfr)})`);
    const id = this._id++;
    this.cell.ds.push({ id, file, sheet: null, pair: id, nPairs: 1, x: [...x], y: [...y], name: String(name).trim(), include, hfr: h > 0 ? h : null, fe: f > 0 && f <= 100 ? f : null });
    this.cell.auto = false;
    return id;
  }
  config() { return this.ui.cellCfg(); }
  /* cellCompute + cellM + cellCols(plain) + cellEquations(plain): curve results (EC.cell: Uat, jAt, parts, tafel...),
     figures of merit as functions, and the workbook table at the first target current density. */
  analyze() {
    const o = this.ui.cellCompute();
    if (o.error) return o;
    const m = this.ui.cellM(o), j1 = o.jT[0], cols = j1 ? this.ui.cellCols(o, m, j1, true) : [];
    return { ...o, merits: m, j1: j1 ?? null, columns: cols.map(c => c[0]), table: o.ok.map(x => ({ name: this.ui.cellName(x.d), values: cols.map(c => c[1](x)) })), equations: this.ui.cellEquations(true) };
  }
  /* Durability (durCompute): tests [{x: time, y: cell voltage}]; opts {ut, uv, from (h)}; energy per kg of the
     counted product at the start and the end, at its FE, as the durability card shows it. */
  durability(tests, opts = {}) {
    checkUnit('time unit ut', opts.ut, TIME_UNITS); checkUnit('voltage unit uv', opts.uv, VOLT_UNITS);
    Object.assign(this.S.dur, opts, { ds: tests.map((d, i) => ({ include: true, ...d, id: i + 1 })) });
    const o = this.ui.durCompute();
    if (o.error) return o;
    const g = this.ui.cellCfg(), ek = U => (g.M > 0 && g.n > 0 ? kWhPerKg(U, g.tg.fe, g.n, g.M) : NaN);
    return { ...o, res: o.res.map(x => ({ ...x, kWhStart: ek(x.r.y0), kWhEnd: ek(x.r.yEnd) })) };
  }
}

export {
  F, Rg, linfit, interp, branch, atCurrent, atOverpotential, tafel, cdl, drift, cell, kWhPerKg, ErevWater, ErevT, reversibleVoltage, feedMol,
  REFERENCE_ELECTRODES, REACTIONS, refPotential, rheOffset, toRHE, rheEquation, iRCorrect, ecsa, activity, reaction, polarization,
  ecUI, stability, faradaicEfficiency, Electrolyzer,
};
