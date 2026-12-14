const RFB = (() => {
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
    const m = cxy / cxx, c = (sy - m * sx) / n;
    return { m, c, r2: cyy > 0 ? cxy * cxy / (cxx * cyy) : 1, n };
  }
  const interp = (xs, ys, x) => {
    if (!xs.length || x < xs[0] || x > xs[xs.length - 1]) return NaN;
    let lo = 0, hi = xs.length - 1;
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (xs[mid] <= x) lo = mid; else hi = mid; }
    const d = xs[hi] - xs[lo];
    return d > 0 ? ys[lo] + (ys[hi] - ys[lo]) * (x - xs[lo]) / d : ys[lo];
  };

  /* Polarization curve. j in A cm⁻² (either sign convention), V in V.
     opts: hfr (Ω cm²), lo / hi (A cm⁻², range of the linear fit on the discharge branch). */
  function polarization(jIn, VIn, opts = {}) {
    const pts = [];
    for (let k = 0; k < jIn.length; k++) if (Number.isFinite(jIn[k]) && Number.isFinite(VIn[k])) pts.push({ j: jIn[k], V: VIn[k] });
    if (pts.length < 4) return { error: 'needs at least 4 points' };
    // sign convention: the voltage falls on discharge
    const all = linfit(pts.map(p => p.j), pts.map(p => p.V));
    const s = !all || all.m <= 0 ? 1 : -1;
    const P0 = pts.map(p => ({ j: s * p.j, V: p.V }));
    // open-circuit voltage: zero-current points, or the intercept of the points nearest to zero current
    const zero = P0.filter(p => Math.abs(p.j) < 1e-7);
    let OCV, ocvSrc;
    if (zero.length) { OCV = zero.reduce((a, p) => a + p.V, 0) / zero.length; ocvSrc = 'measured at zero current'; }
    else {
      const near = P0.slice().sort((a, b) => Math.abs(a.j) - Math.abs(b.j)).slice(0, 4);
      const f = linfit(near.map(p => p.j), near.map(p => p.V));
      OCV = f ? f.c : near[0].V; ocvSrc = 'extrapolated to zero current';
    }
    const dis = P0.filter(p => p.j > 1e-7).sort((a, b) => a.j - b.j);
    const ch = P0.filter(p => p.j < -1e-7).map(p => ({ j: -p.j, V: p.V })).sort((a, b) => a.j - b.j);
    if (dis.length < 3) return { error: 'the discharge branch has fewer than 3 points', OCV, s };
    const jmax = dis[dis.length - 1].j;
    // power density on discharge
    const P = dis.map(p => p.j * p.V);
    let kPk = 0;
    P.forEach((x, k) => { if (x > P[kPk]) kPk = k; });
    const Pmax = P[kPk], jPk = dis[kPk].j, VPk = dis[kPk].V, peakAtEnd = kPk === dis.length - 1;
    // linear (ohmic-like) region
    const fitBranch = (br, lo0, hi0, up) => {
      const jm = br[br.length - 1].j;
      let lo = Number.isFinite(lo0) ? lo0 : 0.2 * jm, hi = Number.isFinite(hi0) ? hi0 : 0.6 * jm;
      let sel = br.filter(p => p.j >= lo - 1e-12 && p.j <= hi + 1e-12);
      if (sel.length < 3) { sel = br.slice(Math.floor(br.length * 0.2), Math.max(Math.floor(br.length * 0.2) + 3, Math.ceil(br.length * 0.6))); lo = sel[0].j; hi = sel[sel.length - 1].j; }
      const f = linfit(sel.map(p => p.j), sel.map(p => p.V));
      return f ? { ASR: up ? f.m : -f.m, V0: f.c, r2: f.r2, lo, hi, n: sel.length } : null;
    };
    const lin = fitBranch(dis, opts.lo, opts.hi);
    if (!lin) return { error: 'the linear region could not be fitted', OCV, s };
    // mass-transport onset: first point above the fitted range that falls clearly below the line
    let jMT = null;
    for (const p of dis) {
      if (p.j <= lin.hi) continue;
      const dev = (lin.V0 - lin.ASR * p.j) - p.V;
      if (dev > Math.max(0.02, 0.1 * (OCV - p.V))) { jMT = p.j; break; }
    }
    // losses at the power peak
    const hfr = opts.hfr > 0 ? opts.hfr : null;
    const etaTot = OCV - VPk, etaAct = Math.max(0, OCV - lin.V0);
    const eta = hfr
      ? { tot: etaTot, ohm: jPk * hfr, lin: jPk * Math.max(0, lin.ASR - hfr), act: etaAct }
      : { tot: etaTot, ohm: NaN, lin: jPk * lin.ASR, act: etaAct };
    eta.mt = Math.max(0, etaTot - (hfr ? eta.ohm : 0) - eta.lin - eta.act);
    // charge branch and voltage efficiency at equal current density
    let chg = null, VE = [];
    if (ch.length >= 3) {
      chg = fitBranch(ch, opts.lo, opts.hi, true);
      const jx = dis.map(p => p.j), vx = dis.map(p => p.V), jc = ch.map(p => p.j), vc = ch.map(p => p.V);
      const top = Math.min(jx[jx.length - 1], jc[jc.length - 1]);
      const grid = [...new Set([...jx, ...jc])].filter(x => x <= top).sort((a, b) => a - b);
      VE = grid.map(x => { const a = interp(jx, vx, x), b = interp(jc, vc, x); return { j: x, VE: a > 0 && b > 0 ? 100 * a / b : NaN }; }).filter(p => Number.isFinite(p.VE));
    }
    const irFree = hfr ? dis.map(p => ({ j: p.j, V: p.V + p.j * hfr })) : null;
    return { s, OCV, ocvSrc, dis, ch, P, Pmax, jPk, VPk, peakAtEnd, jmax, Vmin: dis[dis.length - 1].V, lin, jMT, hfr, eta, chg, VE, irFree };
  }

  /* Nernst fit of the open-circuit voltage: E = E0 + m ln(s/(1−s)), s = SOC (0–1).
     For a full cell with both electrolytes at the same SOC, m = 2RT/(nF). offset: search a SOC offset (pseudo-OCV). */
  function nernst(socIn, VIn, opts = {}) {
    const T = opts.T || 298.15, lo = opts.lo ?? 0.1, hi = opts.hi ?? 0.9;
    const run = s0 => {
      const x = [], y = [];
      for (let k = 0; k < socIn.length; k++) {
        const s = socIn[k] + s0;
        if (!(s > lo && s < hi) || !Number.isFinite(VIn[k])) continue;
        x.push(Math.log(s / (1 - s))); y.push(VIn[k]);
      }
      const f = linfit(x, y);
      if (!f || f.n < 4) return null;
      let ss = 0;
      for (let k = 0; k < x.length; k++) { const r = y[k] - (f.c + f.m * x[k]); ss += r * r; }
      return { ...f, s0, rms: Math.sqrt(ss / x.length) };
    };
    let best = null;
    if (opts.offset) {
      const smax = Math.max(0, 1 - socIn.reduce((m, v) => (v > m ? v : m), -Infinity));
      for (let k = 0; k <= 60; k++) { const r = run(smax * k / 60); if (r && (!best || r.rms < best.rms)) best = r; }
    } else best = run(0);
    if (!best) return { error: `needs at least 4 points between ${+(lo * 100).toFixed(1)} and ${+(hi * 100).toFixed(1)}% SOC` };
    if (!(best.m > 0)) return { error: 'the OCV falls as the SOC rises (negative Nernst slope): the SOC column is probably a depth of discharge, or the potential is that of the other side' };
    const m = best.m, f = Rg * T / F;
    return { E0: best.c, m, r2: best.r2, rms: best.rms, s0: best.s0, n: best.n, nFull: m > 0 ? 2 * f / m : NaN, nHalf: m > 0 ? f / m : NaN, ideal: 2 * f };
  }

  /* Self-discharge at open circuit: t in s, V in V. Knee = first crossing of the mid-point between the early plateau and the final voltage. */
  function selfDischarge(tIn, VIn) {
    const pts = [];
    for (let k = 0; k < tIn.length; k++) if (Number.isFinite(tIn[k]) && Number.isFinite(VIn[k])) pts.push([tIn[k], VIn[k]]);
    pts.sort((a, b) => a[0] - b[0]);
    if (pts.length < 5) return { error: 'needs at least 5 points' };
    const t = pts.map(p => p[0] - pts[0][0]), V = pts.map(p => p[1]);
    const T = t[t.length - 1];
    if (!(T > 0)) return { error: 'the time column does not increase' };
    const Vref = interp(t, V, 0.05 * T), Vend = V[V.length - 1];
    let knee = null;
    if (Vend < 0.5 * Vref || Vref - Vend > 0.3) {
      const mid = (Vref + Vend) / 2;
      for (let k = 1; k < V.length; k++) if (t[k] >= 0.05 * T && V[k] <= mid && V[k - 1] > mid) { knee = t[k - 1] + (t[k] - t[k - 1]) * (V[k - 1] - mid) / (V[k - 1] - V[k]); break; }
    }
    const tEndFit = knee ? 0.8 * knee : T, tStart = 0.05 * (knee || T);
    const sel = t.map((x, k) => k).filter(k => t[k] >= tStart && t[k] <= tEndFit);
    const f = sel.length >= 3 ? linfit(sel.map(k => t[k]), sel.map(k => V[k])) : null;
    return { V0: V[0], Vref, Vend, T, knee, rate: f ? f.m : NaN, r2: f ? f.r2 : NaN, fit: [tStart, tEndFit], t, V };
  }

  /* ---------- synthetic data for the examples ---------- */
  const f1 = Rg * 298.15 / F;
  /* flow cell cycling: A cm², C mol/L, vol mL, j list in mA cm⁻², time-based fade kDay (fraction per day), crossover current Ix (A) */
  function cyclingRun({ A = 5, C = 0.5, vol = 10, n = 1, E0 = 1.2, asr = 1.2, j0 = 0.05, jL = 1.2, jmA = 100, ncyc = 3, kDay = 0, Ix = 0.002, Vhi = 1.6, Vlo = 0.8, npts = 150 }) {
    const Qth = n * F * C * vol / 1000, I = jmA * 1e-3 * A, j = I / A, Rc = asr / A;
    const t = [], V = [];
    let y = 0.02, time = 0, Q = Qth;
    const volt = (sg, yy) => {
      const re = sg > 0 ? 1 - yy : yy;           // reactant fraction: discharged form on charge, charged form on discharge
      const x = j / (jL * Math.max(re, 1e-9));
      const mt = x < 1 ? -2 * f1 * Math.log(1 - x) : 5;
      return E0 + 2 * f1 * Math.log(Math.max(yy, 1e-9) / Math.max(1 - yy, 1e-9)) + sg * (I * Rc + 2 * f1 * Math.asinh(j / (2 * j0)) + mt);
    };
    t.push(0); V.push(+volt(1, y).toFixed(5));
    const steps = [];
    const run = sg => {
      const t0 = time, dtRec = Q / I / npts, sub = 20, dt = dtRec / sub;
      let done = false;
      for (let g = 0; g < 50 * npts && !done; g++) {
        for (let k = 0; k < sub && !done; k++) {
          const Qn = Qth * Math.exp(-kDay * (time + dt) / 86400);
          Q = Qn;
          y += (sg * I - Ix) * dt / Q;
          y = Math.min(Math.max(y, 1e-6), 1 - 1e-6);
          time += dt;
          const v = volt(sg, y);
          done = sg > 0 ? v >= Vhi : v <= Vlo;
        }
        t.push(+time.toFixed(3)); V.push(+volt(sg, y).toFixed(5));
      }
      return time - t0;
    };
    for (let c = 0; c < ncyc; c++) { const tch = run(1), tdis = run(-1); steps.push({ tch, tdis, tEnd: time }); }
    return { t, V, steps, Qth, I };
  }
  /* polarization curve at a given SOC; returns current densities (mA cm⁻²) and cell voltages; charge branch as negative current */
  function polCurve({ soc = 0.5, E0 = 1.2, asr = 0.8, j0 = 0.03, jL = 1.6, jmaxFrac = 0.97, npts = 30, charge = false }) {
    const ocv = E0 + 2 * f1 * Math.log(soc / (1 - soc));
    const out = [];
    const branch = sg => {
      const lim = jL * (sg > 0 ? 1 - soc : soc);
      for (let k = 0; k <= npts; k++) {
        const j = lim * jmaxFrac * k / npts;
        const mt = -2 * f1 * Math.log(1 - j / lim);
        const v = ocv + sg * (j * asr + 2 * f1 * Math.asinh(j / (2 * j0)) + mt);
        if (sg < 0 && v <= 0.05) break;
        out.push([sg > 0 ? -j * 1000 : j * 1000, +v.toFixed(5)]);
      }
    };
    branch(-1);
    if (charge) branch(1);
    return { ocv, pts: out.sort((a, b) => a[0] - b[0]) };
  }
  /* open-circuit decay of a charged cell by crossover */
  function sdCurve({ E0 = 1.2, y0 = 0.95, Qth = 482.4, Ix = 0.002, hours = 80, npts = 400 }) {
    const out = [];
    for (let k = 0; k <= npts; k++) {
      const ts = hours * 3600 * k / npts;
      const y = Math.max(y0 - Ix * ts / Qth, 2e-5);
      const v = Math.max(0.05, E0 + 2 * f1 * Math.log(y / (1 - y)) - (y <= 2e-5 ? 0.6 * Math.min(1, (ts - y0 * Qth / Ix) / 7200) : 0));
      out.push([+(ts / 3600).toFixed(4), +v.toFixed(5)]);
    }
    return out;
  }
  return { F, Rg, linfit, interp, polarization, nernst, selfDischarge, cyclingRun, polCurve, sdCurve };
})();
export { RFB };
