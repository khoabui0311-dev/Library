// KPA-ECHEM-BASIC-01: electrocatalysis basics (potential scale, iR, LSV metrics, Tafel, Cdl/ECSA, cell, drift).
// Ported from Thuan PHAM, electrochemical-analysis V3 (module EC and the UI functions REFS, rheEquation,
// ecCurves, cdlCompute, ecCompute, RXN). Used with the author's permission, confirmed to the repository owner;
// no open-source license is asserted. Reference electrode values also agree with SciPlotStudio (Le Hoai Phong,
// MIT) REF_ELECTRODES. The block marked VERBATIM is copied unchanged from
// sources/thuan-electrochemistry/modules/EC.mjs; everything after it is a KPA wrapper around the UI code.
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
  pts.sort((a, b) => a.j - b.j);
  if (pts.length < 4) return { error: 'needs at least 4 points with current' };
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
   generated unchanged from the RXN table of electrochemical-analysis V3.html. */
const REACTIONS = Object.freeze(
{"HER":{"name":"Hydrogen evolution (HER)","dir":-1,"products":[{"key":"H2","label":"H₂","Eeq":0,"n":2,"Etn":0,"M":2.016,"equation":"2 H⁺ + 2 e⁻ → H₂","feed":null}]},"OER":{"name":"Oxygen evolution (OER)","dir":1,"products":[{"key":"O2","label":"O₂","Eeq":1.229,"n":4,"Etn":1.481,"M":31.998,"equation":"2 H₂O → O₂ + 4 H⁺ + 4 e⁻","feed":{"name":"H₂O","M":18.015,"nu":2,"ph":"water"}}]},"ORR":{"name":"Oxygen reduction (ORR)","dir":-1,"products":[{"key":"H2O","label":"H₂O (4 e⁻)","Eeq":1.229,"n":4,"Etn":null,"M":null,"equation":null,"feed":null},{"key":"H2O2","label":"H₂O₂ (2 e⁻)","Eeq":0.7,"n":2,"Etn":0.991,"M":34.014,"equation":"O₂ + 2 H⁺ + 2 e⁻ → H₂O₂","feed":{"name":"O₂","M":31.998,"nu":1,"ph":"gas"}}]},"CO2RR":{"name":"CO₂ reduction (CO2RR)","dir":-1,"products":[{"key":"CO","label":"CO","Eeq":-0.1,"n":2,"Etn":0.015,"M":28.01,"equation":"CO₂ + 2 H⁺ + 2 e⁻ → CO + H₂O","feed":{"name":"CO₂","M":44.009,"nu":1,"ph":"gas"}},{"key":"HCOOH","label":"HCOOH / formate","Eeq":-0.12,"n":2,"Etn":0.165,"M":46.025,"equation":"CO₂ + 2 H⁺ + 2 e⁻ → HCOOH","feed":{"name":"CO₂","M":44.009,"nu":1,"ph":"gas"}},{"key":"CH3OH","label":"CH₃OH","Eeq":0.03,"n":6,"Etn":0.226,"M":32.042,"equation":"CO₂ + 6 H⁺ + 6 e⁻ → CH₃OH + H₂O","feed":{"name":"CO₂","M":44.009,"nu":1,"ph":"gas"}},{"key":"CH4","label":"CH₄","Eeq":0.17,"n":8,"Etn":0.328,"M":16.043,"equation":"CO₂ + 8 H⁺ + 8 e⁻ → CH₄ + 2 H₂O","feed":{"name":"CO₂","M":44.009,"nu":1,"ph":"gas"}},{"key":"C2H4","label":"C₂H₄","Eeq":0.08,"n":12,"Etn":0.262,"M":28.054,"equation":"2 CO₂ + 12 H⁺ + 12 e⁻ → C₂H₄ + 4 H₂O","feed":{"name":"CO₂","M":44.009,"nu":2,"ph":"gas"}},{"key":"C2H5OH","label":"C₂H₅OH","Eeq":0.09,"n":12,"Etn":0.301,"M":46.069,"equation":"2 CO₂ + 12 H⁺ + 12 e⁻ → C₂H₅OH + 3 H₂O","feed":{"name":"CO₂","M":44.009,"nu":2,"ph":"gas"}},{"key":"CH3COOH","label":"CH₃COOH / acetate","Eeq":0.11,"n":8,"Etn":0.349,"M":60.052,"equation":"2 CO₂ + 8 H⁺ + 8 e⁻ → CH₃COOH + 2 H₂O","feed":{"name":"CO₂","M":44.009,"nu":2,"ph":"gas"}},{"key":"C3H7OH","label":"n-C₃H₇OH","Eeq":0.1,"n":18,"Etn":0.317,"M":60.096,"equation":"3 CO₂ + 18 H⁺ + 18 e⁻ → C₃H₇OH + 5 H₂O","feed":{"name":"CO₂","M":44.009,"nu":3,"ph":"gas"}},{"key":"H2","label":"H₂ (competing HER)","Eeq":0,"n":2,"Etn":null,"M":null,"equation":null,"feed":null}]},"AOR":{"name":"Ammonia oxidation (AOR)","dir":1,"products":[{"key":"N2","label":"N₂","Eeq":0.06,"n":6,"Etn":0.159,"M":28.014,"equation":"2 NH₃ + 6 OH⁻ → N₂ + 6 H₂O + 6 e⁻","feed":{"name":"NH₃","M":17.031,"nu":2,"ph":"liq"}},{"key":"N2O","label":"N₂O","Eeq":0.48,"n":8,"Etn":null,"M":44.013,"equation":"2 NH₃ + 8 OH⁻ → N₂O + 7 H₂O + 8 e⁻","feed":{"name":"NH₃","M":17.031,"nu":2,"ph":"liq"}},{"key":"NO2-","label":"NO₂⁻","Eeq":0.66,"n":6,"Etn":null,"M":46.006,"equation":"NH₃ + 7 OH⁻ → NO₂⁻ + 5 H₂O + 6 e⁻","feed":{"name":"NH₃","M":17.031,"nu":1,"ph":"liq"}},{"key":"NO3-","label":"NO₃⁻","Eeq":0.69,"n":8,"Etn":null,"M":62.004,"equation":"NH₃ + 9 OH⁻ → NO₃⁻ + 6 H₂O + 8 e⁻","feed":{"name":"NH₃","M":17.031,"nu":1,"ph":"liq"}}]},"NO3RR":{"name":"Nitrate reduction (NO3RR)","dir":-1,"products":[{"key":"NH3","label":"NH₃","Eeq":0.69,"n":8,"Etn":null,"M":17.031,"equation":"NO₃⁻ + 6 H₂O + 8 e⁻ → NH₃ + 9 OH⁻","feed":{"name":"NO₃⁻","M":62.004,"nu":1,"ph":"liq"}},{"key":"NO2-","label":"NO₂⁻","Eeq":0.84,"n":2,"Etn":null,"M":46.006,"equation":"NO₃⁻ + H₂O + 2 e⁻ → NO₂⁻ + 2 OH⁻","feed":{"name":"NO₃⁻","M":62.004,"nu":1,"ph":"liq"}},{"key":"N2","label":"N₂","Eeq":1.08,"n":10,"Etn":null,"M":28.014,"equation":"2 NO₃⁻ + 6 H₂O + 10 e⁻ → N₂ + 12 OH⁻","feed":{"name":"NO₃⁻","M":62.004,"nu":2,"ph":"liq"}},{"key":"H2","label":"H₂ (competing HER)","Eeq":0,"n":2,"Etn":null,"M":null,"equation":null,"feed":null}]},"UOR":{"name":"Urea oxidation (UOR)","dir":1,"products":[{"key":"N2","label":"N₂ + CO₂","Eeq":0.37,"n":6,"Etn":null,"M":28.014,"equation":"CO(NH₂)₂ + 6 OH⁻ → N₂ + CO₂ + 5 H₂O + 6 e⁻","feed":{"name":"urea","M":60.056,"nu":1,"ph":"liq"}}]},"MOR":{"name":"Methanol oxidation (MOR)","dir":1,"products":[{"key":"CO2","label":"CO₂","Eeq":0.03,"n":6,"Etn":0.226,"M":44.009,"equation":"CH₃OH + H₂O → CO₂ + 6 H⁺ + 6 e⁻","feed":{"name":"CH₃OH","M":32.042,"nu":1,"ph":"liq"}},{"key":"HCOO-","label":"Formate","Eeq":-0.05,"n":4,"Etn":null,"M":45.017,"equation":"CH₃OH + 5 OH⁻ → HCOO⁻ + 4 H₂O + 4 e⁻","feed":{"name":"CH₃OH","M":32.042,"nu":1,"ph":"liq"}}]},"HzOR":{"name":"Hydrazine oxidation (HzOR)","dir":1,"products":[{"key":"N2","label":"N₂","Eeq":-0.33,"n":4,"Etn":-0.089,"M":28.014,"equation":"N₂H₄ + 4 OH⁻ → N₂ + 4 H₂O + 4 e⁻","feed":{"name":"N₂H₄","M":32.045,"nu":1,"ph":"liq"}}]},"ox":{"name":"Other oxidation (anodic)","dir":1,"products":[]},"red":{"name":"Other reduction (cathodic)","dir":-1,"products":[]}});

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
  if (!(Ru >= 0) || !(comp >= 0 && comp <= 1)) throw new TypeError('Ru must be >= 0 and comp in [0, 1]');
  if (E.length !== I.length) throw new TypeError('E and I must have the same length');
  return Array.from(E, (e, k) => e - (Number.isFinite(I[k]) ? I[k] * Ru * comp : 0));
}
/* roughness factor and ECSA from Cdl (Thuan V3 cdlCompute). Cdl in mF cm⁻² of geometric area (from cdl() with j in
   mA cm⁻² and v in V/s); Cs = specific capacitance in mF cm⁻² (default 0.040, i.e. 40 µF cm⁻²); area in cm². */
function ecsa(Cdl, { Cs = 0.040, area = null } = {}) {
  if (!(Cs > 0)) throw new TypeError('Cs must be > 0');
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
  return {
    at: targets.map(t => ({ j: t, ...(atCurrent(E, j, dir, t, Eeq) || { E: NaN, eta: NaN }) })),
    jAtEta: atOverpotential(E, j, dir, eta, Eeq),
    tafel: tafel(E, j, dir, Eeq, tafelRange),
  };
}

export {
  F, Rg, linfit, interp, branch, atCurrent, atOverpotential, tafel, cdl, drift, cell, kWhPerKg, ErevWater, ErevT, feedMol,
  REFERENCE_ELECTRODES, REACTIONS, refPotential, rheOffset, toRHE, rheEquation, iRCorrect, ecsa, activity, reaction, polarization,
};
