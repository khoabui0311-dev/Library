const EC = (() => {
  'use strict';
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

  /* ---------- synthetic data for the examples ---------- */
  const f1 = Rg * 298.15 / F;
  /* HER LSV on the RHE scale (V), current in mA; area cm², Ru Ω; b in V/dec, j0 in mA cm⁻² */
  function lsvHER({ A = 0.196, Ru = 5, b = 0.03, j0 = 1, jlim = 600, Cdl = 0.0, v = 0.005, Estart = 0.05, Eend = -0.45, n = 300 }) {
    const rows = [];
    for (let k = 0; k <= n; k++) {
      const Et = Estart + (Eend - Estart) * k / n;                 // true (iR-free) potential vs RHE
      let jk = j0 * (Math.exp(0.5 * Et / f1) - Math.pow(10, -Et / b));   // mA cm⁻², cathodic Tafel slope b
      jk = jk / (1 + Math.abs(jk) / jlim);
      const jt = jk - Cdl * v * 1000;                              // capacitive current on the cathodic sweep
      const I = jt * A;                                            // mA
      rows.push([+(Et + I * 1e-3 * Ru).toFixed(6), +I.toFixed(6)]);
    }
    return rows;
  }
  /* CV in a non-faradaic window: current in mA for a capacitance Cdl (mF cm⁻²) at scan rate v (mV/s) */
  function cvCdl({ A = 0.196, Cdl = 2, v = 20, E1 = 0.1, E2 = 0.2, n = 100, R = 0.02 }) {
    const rows = [], ic = Cdl * 1e-3 * v * 1e-3 * A * 1000;          // mA
    for (let k = 0; k <= n; k++) { const E = E1 + (E2 - E1) * k / n; rows.push([+E.toFixed(5), +(ic * (1 - Math.exp(-k / 6)) + R * (E - 0.15)).toFixed(6)]); }
    for (let k = 1; k <= n; k++) { const E = E2 - (E2 - E1) * k / n; rows.push([+E.toFixed(5), +(-ic * (1 - Math.exp(-k / 6)) + R * (E - 0.15)).toFixed(6)]); }
    return rows;
  }
  /* chronopotentiometry (h, V vs RHE) */
  function chronoE({ hours = 24, n = 289, E0 = -0.08, rate = -0.002, breakIn = -0.01, tau = 2 }) {
    const rows = [];
    for (let k = 0; k < n; k++) { const t = hours * k / (n - 1); rows.push([+t.toFixed(4), +(E0 + rate * t + breakIn * (1 - Math.exp(-t / tau)) + 0.0006 * Math.sin(k * 1.7)).toFixed(5)]); }
    return rows;
  }
  /* electrolyzer polarization: j in A cm⁻², U in V */
  function cellCurve({ Erev = 1.182, b = 0.06, j0 = 1e-6, hfr = 0.1, jl = 4, jlo = 0.01, jhi = 3, n = 30 }) {
    const rows = [];
    for (let k = 1; k <= n; k++) { const j = jlo * Math.pow(jhi / jlo, (k - 1) / (n - 1)); rows.push([+j.toPrecision(5), +cellU({ Erev, b, j0, hfr, jl }, j).toFixed(5)]); }
    return rows;
  }
  const cellU = ({ Erev, b, j0, hfr, jl }, j) => Erev + b * Math.log10(j / j0) + hfr * j - 0.03 * Math.log(1 - j / jl);
  /* durability at constant current: h, V */
  function durability({ hours = 500, n = 501, U0 = 1.75, rate = 10e-6, breakIn = 0.02, tau = 20 }) {
    const rows = [];
    for (let k = 0; k < n; k++) { const t = hours * k / (n - 1); rows.push([+t.toFixed(3), +(U0 + breakIn * (1 - Math.exp(-t / tau)) + rate * t + 0.0008 * Math.sin(k * 2.3)).toFixed(5)]); }
    return rows;
  }
  return { F, Rg, linfit, interp, branch, atCurrent, atOverpotential, tafel, cdl, drift, cell, kWhPerKg, ErevWater, ErevT, feedMol, lsvHER, cvCdl, chronoE, cellCurve, cellU, durability };
})();
export { EC };
