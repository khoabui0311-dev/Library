const PzGlobal = (() => {
  'use strict';
  const fin = Number.isFinite;

  /* z_i = ∫_{t0}^{t_i} e^{−(t_i − s)/τ} dX(s), X linear between samples */
  function filt(t, X, tau, out) {
    const n = t.length, z = out || new Float64Array(n);
    z[0] = 0;
    for (let i = 1; i < n; i++) {
      const dt = t[i] - t[i - 1], dX = X[i] - X[i - 1];
      if (!(dt > 0)) { z[i] = z[i - 1] + dX; continue; }
      const r = dt / tau, e = Math.exp(-r);
      z[i] = z[i - 1] * e + dX * (r > 1e-8 ? (1 - e) / r : 1 - r / 2);
    }
    return z;
  }
  /* weighted least squares on the columns (sampled at idx); returns coefficients, ssr, the normal matrix inverse */
  function lsq(cols, y, idx) {
    const k = cols.length, A = Array.from({ length: k }, () => new Float64Array(k)), b = new Float64Array(k);
    for (const i of idx) {
      for (let a = 0; a < k; a++) { const xa = cols[a][i]; b[a] += xa * y[i]; for (let c = a; c < k; c++) A[a][c] += xa * cols[c][i]; }
    }
    for (let a = 0; a < k; a++) for (let c = 0; c < a; c++) A[a][c] = A[c][a];
    // scale the columns for the inversion
    const s = Array.from({ length: k }, (_, a) => (A[a][a] > 0 ? 1 / Math.sqrt(A[a][a]) : 1));
    const M = A.map((r, a) => Array.from(r, (v, c) => v * s[a] * s[c]));
    const inv = invert(M);
    if (!inv) return null;
    const Ai = inv.map((r, a) => r.map((v, c) => v * s[a] * s[c]));
    const p = Ai.map(r => r.reduce((acc, v, j) => acc + v * b[j], 0));
    let ssr = 0;
    for (const i of idx) { let f = 0; for (let a = 0; a < k; a++) f += p[a] * cols[a][i]; ssr += (y[i] - f) ** 2; }
    return { p, ssr, Ai };
  }
  function invert(A) {
    const n = A.length, M = A.map((r, i) => [...r, ...Array.from({ length: n }, (_, j) => (i === j ? 1 : 0))]);
    for (let c = 0; c < n; c++) {
      let p = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
      if (!(Math.abs(M[p][c]) > 1e-12)) return null;
      [M[c], M[p]] = [M[p], M[c]];
      const d = M[c][c];
      for (let j = 0; j < 2 * n; j++) M[c][j] /= d;
      for (let r = 0; r < n; r++) if (r !== c) { const f = M[r][c]; if (f) for (let j = 0; j < 2 * n; j++) M[r][j] -= f * M[c][j]; }
    }
    return M.map(r => r.slice(n));
  }
  function nelder(f, x0, step, iters = 300) {
    const n = x0.length;
    let S = [x0.slice()];
    for (let i = 0; i < n; i++) { const x = x0.slice(); x[i] += step[i]; S.push(x); }
    let F = S.map(f);
    for (let it = 0; it < iters; it++) {
      const ord = F.map((v, i) => i).sort((a, b) => F[a] - F[b]);
      S = ord.map(i => S[i]); F = ord.map(i => F[i]);
      if (Math.abs(F[n] - F[0]) <= 1e-10 * Math.abs(F[0]) + 1e-300 && it > 20) break;
      const c = Array.from({ length: n }, (_, j) => S.slice(0, n).reduce((s, x) => s + x[j], 0) / n);
      const at = k => c.map((v, j) => v + k * (S[n][j] - v));
      const xr = at(-1), fr = f(xr);
      if (fr < F[0]) { const xe = at(-2), fe = f(xe); if (fe < fr) { S[n] = xe; F[n] = fe; } else { S[n] = xr; F[n] = fr; } continue; }
      if (fr < F[n - 1]) { S[n] = xr; F[n] = fr; continue; }
      const xc = fr < F[n] ? at(-0.5) : at(0.5), fc = f(xc);
      if (fc < Math.min(fr, F[n])) { S[n] = xc; F[n] = fc; continue; }
      for (let i = 1; i <= n; i++) { S[i] = S[i].map((v, j) => S[0][j] + 0.5 * (v - S[0][j])); F[i] = f(S[i]); }
    }
    let b = 0;
    for (let i = 1; i <= n; i++) if (F[i] < F[b]) b = i;
    return { x: S[b], f: F[b] };
  }
  const NPAR = { rd: 2, rdp: 2, rd2: 3 };
  /* the peak of a step response a(e^{−t/τd} − e^{−t/τr}) + b(1 − e^{−t/τr}) (+ a2 term), and when it happens */
  function stepPeak(P) {
    const g = t => P.a * (Math.exp(-t / P.taud) - Math.exp(-t / P.taur)) + (P.b || 0) * (1 - Math.exp(-t / P.taur)) + (P.a2 ? P.a2 * (Math.exp(-t / P.taud2) - Math.exp(-t / P.taur)) : 0);
    const hi = 10 * Math.max(P.taud, P.taud2 || 0, P.taur);
    let best = 0, tb = 0;
    for (let k = 1; k <= 600; k++) { const t = P.taur * 1e-2 * Math.pow(hi / (P.taur * 1e-2), k / 600), v = g(t); if (Math.abs(v) > Math.abs(best)) { best = v; tb = t; } }
    return { v: best, t: tb, end: g(1e3 * hi) };
  }

  /* t (s), V (V), X (load, any unit; null to build it from the events), o: { events: [{ ts, R, dX }], perEvent, models,
     drift: 0 | 1 | 2, maxPts } */
  function fitRecording(t, V, X, o = {}) {
    const n = t.length;
    if (n < 20) return { error: 'too few points' };
    const t0 = t[0], span = t[n - 1] - t0;
    let dtm = span / (n - 1);
    // the load: measured (lightly smoothed, from its first value) or rebuilt from the events
    let Xc;
    if (X) {
      Xc = new Float64Array(n);
      let last = 0;
      for (let i = 0; i < n; i++) { const v = X[i]; Xc[i] = fin(v) ? v : last; if (fin(v)) last = v; }
      const w = 2, sm = new Float64Array(n);
      for (let i = 0; i < n; i++) { let s = 0, m = 0; for (let j = Math.max(0, i - w); j <= Math.min(n - 1, i + w); j++) { s += Xc[j]; m++; } sm[i] = s / m; }
      const x0 = sm[0];
      for (let i = 0; i < n; i++) Xc[i] = sm[i] - x0;
    } else {
      const ev = (o.events || []).filter(e => fin(e.dX));
      if (!ev.length) return { error: 'no load and no load change in the events' };
      Xc = new Float64Array(n);
      for (const e of ev) { const R = Math.max(e.R || 0, dtm); for (let i = 0; i < n; i++) { const u = (t[i] - e.ts) / R; Xc[i] += e.dX * (u <= 0 ? 0 : u >= 1 ? 1 : u); } }
    }
    let xr = 0;
    for (let i = 0; i < n; i++) xr = Math.max(xr, Math.abs(Xc[i]));
    if (!(xr > 0)) return { error: 'the load does not change' };
    // the loads of each event (per-event amplitudes): the load changes from the start of the event to the next one
    const evs = (o.events || []).filter(e => fin(e.ts)).sort((a, b) => a.ts - b.ts);
    const per = !!o.perEvent && evs.length >= 2;
    let parts = null;
    if (per) {
      // boundaries a little before each event start; the pieces add up to the whole load
      const bnd = evs.map((e, k) => (k ? e.ts - Math.min(1, 0.25 * (e.ts - evs[k - 1].ts)) : -Infinity));
      const first = v => { let i = 0; while (i < n && t[i] < v) i++; return i; };
      parts = evs.map((e, k) => {
        const ia = first(bnd[k]), ib = k + 1 < evs.length ? first(bnd[k + 1]) : n, base = ia > 0 ? Xc[ia - 1] : 0;
        const Xk = new Float64Array(n);
        for (let i = ia; i < n; i++) Xk[i] = (i < ib ? Xc[i] : Xc[ib - 1]) - base;
        return Xk;
      });
    }
    // the points of the least squares
    const drift = o.drift === undefined ? 1 : o.drift;
    /* a working grid: every point up to maxPts, else every st-th point (the load is linear between kept points) */
    function grid(st) {
      const keep = [];
      for (let i = 0; i < n; i += st) keep.push(i);
      if (keep[keep.length - 1] !== n - 1) keep.push(n - 1);
      const sub = a => Float64Array.from(keep, i => a[i]);
      const tg = sub(t), tn = Float64Array.from(tg, v => (v - t0) / span - 0.5);
      const baseCols = [new Float64Array(tg.length).fill(1)];
      if (drift >= 1) baseCols.push(tn);
      if (drift >= 2) baseCols.push(Float64Array.from(tn, v => v * v - 1 / 12));
      return { keep, t: tg, V: sub(V), X: sub(Xc), parts: parts ? parts.map(sub) : null, baseCols, zc: new Map() };
    }
    const maxPts = o.maxPts || 6000, W = grid(Math.max(1, Math.ceil(n / maxPts)));
    const idx = [];
    for (let i = 0; i < W.t.length; i++) if (fin(W.V[i])) idx.push(i);
    const tauLo = Math.max(2 * dtm, 1e-4), tauHi = 3 * span;
    const clampT = v => Math.min(tauHi, Math.max(tauLo, v));
    const zOf = (Gd, Xs, key, tau) => { const k = `${key}|${tau.toPrecision(7)}`; let z = Gd.zc.get(k); if (!z) { z = filt(Gd.t, Xs, tau); if (Gd.zc.size > 400) Gd.zc.clear(); Gd.zc.set(k, z); } return z; };
    function cols(model, taus, Gd = W) {
      const [tr, td, td2] = taus, cs = [], names = [];
      const Xc = Gd.X, baseCols = Gd.baseCols, zOfG = (Xs, key, tau) => zOf(Gd, Xs, key, tau);
      const sources = per ? Gd.parts.map((Xk, k) => [Xk, `e${k}`]) : [[Xc, 'all']];
      for (const [Xs, key] of sources) {
        const zr = zOfG(Xs, key, tr), zd = zOfG(Xs, key, td);
        cs.push(Float64Array.from(zd, (v, i) => v - zr[i])); names.push(per ? `a_${key}` : 'a');
        if (model === 'rd2') { const zd2 = zOfG(Xs, key, td2); cs.push(Float64Array.from(zd2, (v, i) => v - zr[i])); names.push(per ? `a2_${key}` : 'a2'); }
      }
      if (model === 'rdp') { const zr = zOfG(Xc, 'all', tr); cs.push(Float64Array.from(Xc, (v, i) => v - zr[i])); names.push('b'); }
      return { cs: [...cs, ...baseCols], names: [...names, ...baseCols.map((_, k) => `c${k}`)] };
    }
    const tausOf = (model, th) => { const v = th.map(x => clampT(Math.exp(x))).sort((a, b) => a - b); return v; };
    function ssrOf(model, th) {
      const taus = tausOf(model, th);
      for (let k = 1; k < taus.length; k++) if (taus[k] / taus[k - 1] < 1.02) return Infinity;
      const c = cols(model, taus), r = lsq(c.cs, W.V, idx);
      if (!r) return Infinity;
      // two decays: both of the same sign (else it is one rise–decay with a distorted rise)
      if (model === 'rd2' && !per && r.p[0] * r.p[1] < 0) return Infinity;
      return r.ssr;
    }
    const models = o.models || ['rd', 'rdp', 'rd2'];
    const out = {};
    let bestRd = null;
    for (const model of models) {
      const np = NPAR[model];
      // a grid for the start
      const G = 9, lo = Math.log(tauLo), hi = Math.log(tauHi);
      let start = null, fs = Infinity;
      if (np === 2) {
        for (let a = 0; a < G; a++) for (let b = a + 1; b < G + 2; b++) {
          const th = [lo + (hi - lo) * (a + 0.5) / (G + 1), lo + (hi - lo) * (b + 0.5) / (G + 2)];
          const f = ssrOf(model, th);
          if (f < fs) { fs = f; start = th; }
        }
      } else {
        const base = bestRd ? [Math.log(bestRd.taur), Math.log(bestRd.taud)] : [lo + (hi - lo) * 0.2, lo + (hi - lo) * 0.5];
        for (let b = 0; b < G; b++) {
          const th = [base[0], base[1], lo + (hi - lo) * (b + 0.5) / G];
          const f = ssrOf(model, th);
          if (f < fs) { fs = f; start = th; }
        }
      }
      if (!start) { out[model] = { error: 'no fit' }; continue; }
      const nm = nelder(th => ssrOf(model, th), start, start.map(() => 0.4), 400);
      const nm2 = nelder(th => ssrOf(model, th), nm.x, nm.x.map(() => 0.1), 300);
      const th = nm2.f <= nm.f ? nm2.x : nm.x;
      const taus = tausOf(model, th), c = cols(model, taus), r = lsq(c.cs, W.V, idx);
      if (!r) { out[model] = { error: 'singular' }; continue; }
      const m = idx.length, k = c.cs.length + np;
      const aicc = m * Math.log(r.ssr / m) + 2 * k + (m - k - 1 > 0 ? 2 * k * (k + 1) / (m - k - 1) : Infinity);
      const P = { taur: taus[0], taud: taus[1] };
      if (model === 'rd2') P.taud2 = taus[2];
      c.names.forEach((nm_, j) => { P[nm_] = r.p[j]; });
      // standard errors: the Jacobian in (ln τ, linear coefficients) on the sampled points
      const fAt = (tauv) => { const cc = cols(model, tauv); return idx.map(i => cc.cs.reduce((s, col, j) => s + r.p[j] * col[i], 0)); };
      const f0 = fAt(taus), J = [];
      for (let q = 0; q < np; q++) { const tv = taus.slice(), h = 1e-4; tv[q] *= Math.exp(h); const f1 = fAt(tv); J.push(f1.map((v, i) => (v - f0[i]) / h)); }
      c.cs.forEach(col => J.push(idx.map(i => col[i])));
      const kk = J.length, A = Array.from({ length: kk }, (_, a) => Array.from({ length: kk }, (_, b) => J[a].reduce((s, v, i) => s + v * J[b][i], 0)));
      const sA = A.map((row, a) => (row[a] > 0 ? 1 / Math.sqrt(row[a]) : 1));
      const inv = invert(A.map((row, a) => row.map((v, b) => v * sA[a] * sA[b])));
      const s2 = r.ssr / Math.max(1, m - k), se = {};
      if (inv) {
        ['taur', 'taud', 'taud2'].slice(0, np).forEach((nm_, q) => { se[nm_] = P[nm_] * Math.sqrt(Math.max(0, inv[q][q] * sA[q] * sA[q] * s2)); });
        c.names.forEach((nm_, j) => { const q = np + j; se[nm_] = Math.sqrt(Math.max(0, inv[q][q] * sA[q] * sA[q] * s2)); });
      }
      let sv = 0, mv = 0;
      for (const i of idx) mv += W.V[i];
      mv /= m;
      for (const i of idx) sv += (W.V[i] - mv) ** 2;
      out[model] = { model, P, se, ssr: r.ssr, rms: Math.sqrt(r.ssr / m), r2: 1 - r.ssr / sv, aicc, n: m, k, cols: c, taus, p: r.p };
      if (model === 'rd') bestRd = P;
    }
    const ok = Object.values(out).filter(x => !x.error);
    if (!ok.length) return { error: 'no model could be fitted' };
    const amin = Math.min(...ok.map(x => x.aicc)), wsum = ok.reduce((s, x) => s + Math.exp(-(x.aicc - amin) / 2), 0);
    ok.forEach(x => { x.dAicc = x.aicc - amin; x.weight = Math.exp(-x.dAicc / 2) / wsum; });
    const want = o.model && out[o.model] && !out[o.model].error ? out[o.model] : ok.reduce((a, b) => (b.aicc < a.aicc ? b : a));
    // the fitted curve at every point, the baseline, and the response of each event
    const fit = new Float64Array(n), base = new Float64Array(n);
    const full = cols(want.model, want.taus, grid(1));
    full.cs.forEach((col, j) => { const pj = want.p[j], isBase = want.cols.names[j].startsWith('c'); for (let i = 0; i < n; i++) { fit[i] += pj * col[i]; if (isBase) base[i] += pj * col[i]; } });
    const P = want.P;
    const shared = { taur: P.taur, taud: P.taud, taud2: P.taud2 };
    let amps = null, pk;
    if (per) {
      amps = evs.map((e, k) => {
        const a = P[`a_e${k}`], a2 = P[`a2_e${k}`] || 0, pkk = stepPeak({ ...shared, a, a2, b: P.b || 0 });
        return { ts: e.ts, dX: e.dX, a, sea: want.se[`a_e${k}`], peakPerLoad: pkk.v, peak: fin(e.dX) ? pkk.v * e.dX : NaN };
      });
      const usable = amps.filter(x => fin(x.dX) && Math.abs(x.dX) > 0);
      const num = usable.reduce((s, x) => s + x.peak * x.dX, 0), den = usable.reduce((s, x) => s + x.dX * x.dX, 0);
      pk = { v: den > 0 ? num / den : NaN, t: stepPeak({ ...shared, a: 1, b: 0 }).t };
    } else pk = stepPeak({ ...shared, a: P.a, a2: P.a2 || 0, b: P.b || 0 });
    return {
      model: want.model, P, se: want.se, r2: want.r2, rms: want.rms, n: want.n, aicc: want.aicc, perEvent: per,
      cmp: ok.map(x => ({ model: x.model, aicc: x.aicc, dAicc: x.dAicc, weight: x.weight, r2: x.r2, rms: x.rms, P: x.P, se: x.se })),
      fit, base, X: Xc, amps, peakPerLoad: pk.v, tPeak: pk.t, sustainedPerLoad: P.b || 0, idx,
    };
  }
  return { filt, fitRecording, stepPeak, nelder };
})();
export { PzGlobal };
