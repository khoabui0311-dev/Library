const PzFit = (() => {
  'use strict';
  const fin = Number.isFinite;

  /* ---------- small dense linear algebra ---------- */
  function solve(A, b) {
    const n = b.length, M = A.map((r, i) => [...r, b[i]]);
    for (let c = 0; c < n; c++) {
      let p = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
      if (!(Math.abs(M[p][c]) > 0)) return null;
      [M[c], M[p]] = [M[p], M[c]];
      for (let r = c + 1; r < n; r++) { const f = M[r][c] / M[c][c]; if (f) for (let k = c; k <= n; k++) M[r][k] -= f * M[c][k]; }
    }
    const x = new Array(n).fill(0);
    for (let r = n - 1; r >= 0; r--) { let s = M[r][n]; for (let k = r + 1; k < n; k++) s -= M[r][k] * x[k]; x[r] = s / M[r][r]; }
    return x.every(fin) ? x : null;
  }
  /* the inverse of a symmetric positive matrix, scaled by its diagonal first (columns of very different sizes) */
  function invSym(A) {
    const n = A.length, d = A.map((r, i) => (r[i] > 0 ? Math.sqrt(r[i]) : 1));
    const B = A.map((r, i) => r.map((v, j) => v / (d[i] * d[j])));
    const cols = [];
    for (let j = 0; j < n; j++) { const e = new Array(n).fill(0); e[j] = 1; const x = solve(B, e); if (!x) return null; cols.push(x); }
    return A.map((_, i) => A.map((__, j) => cols[j][i] / (d[i] * d[j])));
  }
  const gram = J => J.map(a => J.map(b => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s; }));
  /* the lag-1 autocorrelation of the residuals: correlated residuals carry less information than their number says */
  function inflation(r, p) {
    const n = r.length;
    let m = 0; for (const v of r) m += v / n;
    let c0 = 0, c1 = 0;
    for (let i = 0; i < n; i++) { c0 += (r[i] - m) ** 2; if (i) c1 += (r[i] - m) * (r[i - 1] - m); }
    const rho = c0 > 0 ? Math.max(0, Math.min(0.999, c1 / c0)) : 0;
    return { rho, f: Math.min(Math.max(1, (1 + rho) / (1 - rho)), Math.max(1, n / (p + 5))) };
  }
  /* covariance s² (JᵀJ)⁻¹ with the correlation matrix */
  function covariance(J, s2) {
    const C0 = invSym(gram(J));
    if (!C0) return null;
    const C = C0.map(r => r.map(v => v * s2)), se = C.map((r, i) => Math.sqrt(Math.max(0, r[i])));
    const corr = C.map((r, i) => r.map((v, j) => (se[i] > 0 && se[j] > 0 ? v / (se[i] * se[j]) : 0)));
    return { C, se, corr };
  }

  /* ---------- sampling ---------- */
  /* at most nmax indices, evenly spread over time and over the path of each signal (where it changes, more points) */
  function pick(t, ys, nmax, wTime = 0.5) {
    const n = t.length, ok = [];
    for (let i = 0; i < n; i++) if (fin(t[i]) && ys.every(y => fin(y[i]))) ok.push(i);
    if (ok.length <= nmax) return ok;
    const tv = ys.map(y => { let s = 0; for (let k = 1; k < ok.length; k++) s += Math.abs(y[ok[k]] - y[ok[k - 1]]); return s || 1; });
    const span = t[ok[ok.length - 1]] - t[ok[0]] || 1, s = new Float64Array(ok.length);
    for (let k = 1; k < ok.length; k++) {
      let d = wTime * (t[ok[k]] - t[ok[k - 1]]) / span;
      ys.forEach((y, j) => { d += (1 - wTime) / ys.length * Math.abs(y[ok[k]] - y[ok[k - 1]]) / tv[j]; });
      s[k] = s[k - 1] + d;
    }
    const out = [], tot = s[s.length - 1];
    let k = 0;
    for (let m = 0; m < nmax; m++) {
      const target = tot * m / (nmax - 1);
      while (k < ok.length - 1 && s[k] < target) k++;
      if (!out.length || out[out.length - 1] !== ok[k]) out.push(ok[k]);
    }
    return out;
  }
  /* the noise of a signal from its successive differences (robust: the median) */
  function noiseOf(y) {
    const d = [];
    for (let i = 1; i < y.length; i++) if (fin(y[i]) && fin(y[i - 1])) d.push(Math.abs(y[i] - y[i - 1]));
    if (!d.length) return 0;
    d.sort((a, b) => a - b);
    return 1.4826 * d[Math.floor(d.length / 2)] / Math.SQRT2;
  }
  /* Ramer–Douglas–Peucker: the points of a piecewise-linear curve within tol of the signal */
  function rdp(t, y, tol) {
    const n = t.length;
    if (n < 3) return Array.from({ length: n }, (_, i) => i);
    const keep = new Uint8Array(n);
    keep[0] = keep[n - 1] = 1;
    const stack = [[0, n - 1]];
    while (stack.length) {
      const [a, b] = stack.pop();
      const ta = t[a], ya = y[a], sl = t[b] > ta ? (y[b] - ya) / (t[b] - ta) : 0;
      let dm = 0, im = -1;
      for (let i = a + 1; i < b; i++) { const d = Math.abs(y[i] - (ya + sl * (t[i] - ta))); if (d > dm) { dm = d; im = i; } }
      if (im > 0 && dm > tol) { keep[im] = 1; stack.push([a, im], [im, b]); }
    }
    const out = [];
    for (let i = 0; i < n; i++) if (keep[i]) out.push(i);
    return out;
  }
  /* a recorded load as at most maxPts points: the baseline before the first press removed (a load held long before
     the recording has relaxed: only its changes matter); compression taken positive */
  function loadProfile(t, q, maxPts) {
    const idx = [];
    for (let i = 0; i < t.length; i++) if (fin(t[i]) && fin(q[i])) idx.push(i);
    if (idx.length < 3) return null;
    const tt = idx.map(i => t[i]), qq = idx.map(i => q[i]);
    const nb = Math.max(3, Math.min(50, Math.floor(qq.length / 50))), head = qq.slice(0, nb).sort((a, b) => a - b), base = head[Math.floor(nb / 2)];
    let lo = 0, hi = 0;
    for (let i = 0; i < qq.length; i++) { qq[i] -= base; lo = Math.min(lo, qq[i]); hi = Math.max(hi, qq[i]); }
    const flip = -lo > hi;
    if (flip) for (let i = 0; i < qq.length; i++) qq[i] = -qq[i];
    const range = Math.max(hi, -lo);
    if (!(range > 0)) return null;
    // a running median of five samples takes the noise of the load cell out without rounding the steps; the points kept
    // must follow the load, not its noise (a jump of noise would act as a fast press in the simulation)
    const qf = qq.length > 50 ? qq.map((_, i) => { const w = qq.slice(Math.max(0, i - 2), i + 3).sort((a, b) => a - b); return w[w.length >> 1]; }) : qq;
    const sig = noiseOf(qq);
    let tol = Math.max(range * 0.005, 4 * sig), k = rdp(tt, qf, tol);
    while (k.length > maxPts) { tol *= 1.4; k = rdp(tt, qf, tol); }
    return { points: k.map(i => [tt[i], qf[i]]), base, flip, range, noise: sig, tol, t: tt, q: qq };
  }
  /* the ramps between the points of a load profile: { t0, t1, k (load per second) } */
  function segments(points) {
    const out = [];
    for (let i = 1; i < points.length; i++) {
      const [t0, q0] = points[i - 1], [t1, q1] = points[i];
      if (t1 > t0 && q1 !== q0) out.push({ t0, t1, k: (q1 - q0) / (t1 - t0) });
    }
    return out;
  }

  /* ---------- the mechanics ---------- */
  /* the response to a unit load U(τ) on its snapshot times, and its integral W(τ) = ∫₀^τ U (the response to a unit ramp) */
  function unitTable(T, U) {
    const n = T.length, W = new Float64Array(n);
    W[0] = U[0] * T[0];
    for (let i = 1; i < n; i++) W[i] = W[i - 1] + 0.5 * (U[i - 1] + U[i]) * (T[i] - T[i - 1]);
    return { T: Float64Array.from(T), U: Float64Array.from(U), W, n };
  }
  /* W at τ, with p the snapshot at or before τ (T[p] ≤ τ < T[p + 1]); U log-linear between snapshots */
  function wv(R, tau, p) {
    const { T, U, W, n } = R;
    if (tau <= T[0]) return U[0] * tau;
    if (p >= n - 1) return W[n - 1] + U[n - 1] * (tau - T[n - 1]);
    const u = Math.log(tau / T[p]) / Math.log(T[p + 1] / T[p]), Ut = U[p] * (1 - u) + U[p + 1] * u;
    return W[p] + 0.5 * (U[p] + Ut) * (tau - T[p]);
  }
  /* the displacement per unit a at the times ts (sorted) for the time factor s: Σ k_j (W(s(t − t0)) − W(s(t − t1)))/s */
  function mechPredict(R, segs, ts, s) {
    const n = ts.length, out = new Float64Array(n), T = R.T, m = R.n;
    for (const g of segs) {
      let lo = 0, hi = n;
      while (lo < hi) { const mid = (lo + hi) >> 1; if (ts[mid] <= g.t0) lo = mid + 1; else hi = mid; }
      let p0 = 0, p1 = 0;
      for (let i = lo; i < n; i++) {
        const a = s * (ts[i] - g.t0);
        while (p0 < m - 1 && T[p0 + 1] <= a) p0++;
        let w = wv(R, a, p0);
        const b = s * (ts[i] - g.t1);
        if (b > 0) { while (p1 < m - 1 && T[p1 + 1] <= b) p1++; w -= wv(R, b, p1); }
        out[i] += g.k * w;
      }
    }
    for (let i = 0; i < n; i++) out[i] /= s;
    return out;
  }
  /* um ≈ a x + c by least squares */
  function lin2(x, y) {
    const n = x.length;
    let mx = 0, my = 0;
    for (let i = 0; i < n; i++) { mx += x[i] / n; my += y[i] / n; }
    let sxx = 0, sxy = 0, syy = 0;
    for (let i = 0; i < n; i++) { const dx = x[i] - mx, dy = y[i] - my; sxx += dx * dx; sxy += dx * dy; syy += dy * dy; }
    const a = sxx > 0 ? sxy / sxx : 0, c = my - a * mx;
    return { a, c, ssr: Math.max(0, syy - a * sxy), sst: syy };
  }
  /* o: { sLo, sHi } the range searched for s, or fixS: the liquid cannot leave (only a and the offset) */
  function mechFit(R, segs, ts, um, o = {}) {
    const n = ts.length;
    if (n < 8 || !segs.length) return { error: 'not enough points or no change of load' };
    const at = s => { const x = mechPredict(R, segs, ts, s), f = lin2(x, um); return { s, x, ...f }; };
    let best, edge = '', flat = false, evals = 0;
    if (o.fixS) best = at(1);
    else {
      const N = 41, l0 = Math.log(o.sLo), l1 = Math.log(o.sHi), grid = [];
      for (let k = 0; k < N; k++) { grid.push(at(Math.exp(l0 + (l1 - l0) * k / (N - 1)))); evals++; }
      let kb = 0;
      for (let k = 1; k < N; k++) if (grid[k].ssr < grid[kb].ssr) kb = k;
      const smax = Math.max(...grid.map(g => g.ssr));
      flat = !(smax > grid[kb].ssr * 1.002);
      edge = kb === 0 ? 'low' : kb === N - 1 ? 'high' : '';
      // golden section in ln s around the best point of the grid
      let a = Math.log(grid[Math.max(0, kb - 1)].s), b = Math.log(grid[Math.min(N - 1, kb + 1)].s);
      const gr = (Math.sqrt(5) - 1) / 2;
      let c = b - gr * (b - a), d = a + gr * (b - a), fc = at(Math.exp(c)), fd = at(Math.exp(d));
      best = grid[kb];
      for (let it = 0; it < 40 && b - a > 1e-4; it++) {
        if (fc.ssr < fd.ssr) { b = d; d = c; fd = fc; c = b - gr * (b - a); fc = at(Math.exp(c)); }
        else { a = c; c = d; fc = fd; d = a + gr * (b - a); fd = at(Math.exp(d)); }
        evals++;
      }
      for (const f of [fc, fd]) if (f.ssr < best.ssr) best = f;
    }
    // the covariance of (a, c, ln s)
    const r = Float64Array.from(um, (v, i) => v - best.a * best.x[i] - best.c);
    const cols = [best.x, new Float64Array(n).fill(1)];
    if (!o.fixS && !flat) {
      const h = 0.01, xp = mechPredict(R, segs, ts, best.s * Math.exp(h)), xm = mechPredict(R, segs, ts, best.s * Math.exp(-h));
      cols.push(Float64Array.from(xp, (v, i) => best.a * (v - xm[i]) / (2 * h)));
    }
    const p = cols.length, inf = inflation(r, p), s2 = best.ssr / Math.max(1, n - p);
    const cv = covariance(cols, s2 * inf.f);
    const seA = cv ? cv.se[0] : NaN, seLs = cv && p === 3 ? cv.se[2] : NaN, cAs = cv && p === 3 ? cv.C[0][2] : 0;
    // ln E = ln E₀ − ln|a|; ln k = ln k₀ + ln s + ln|a|
    const sLnE = Math.abs(seA / best.a), sLnK = p === 3 ? Math.sqrt(Math.max(0, seLs * seLs + sLnE * sLnE + 2 * cAs / best.a)) : NaN;
    return { a: best.a, c: best.c, s: best.s, ssr: best.ssr, rms: Math.sqrt(best.ssr / n), R2: best.sst > 0 ? 1 - best.ssr / best.sst : NaN, n,
      sLnE, sLnK, corr: cv && p === 3 ? cv.corr[0][2] : NaN, rho: inf.rho, infl: inf.f, edge, flat, evals, x: best.x, pred: Float64Array.from(best.x, v => best.a * v + best.c) };
  }

  /* ---------- the voltage ---------- */
  /* transformed coordinates: log for the positive parameters, scaled for the others (box: kept between lo and hi) */
  const toX = (q, v) => (q.kind === 'log' ? Math.log(v) : v / q.sc);
  const fromX = (q, x) => (q.kind === 'log' ? Math.exp(x) : q.kind === 'box' ? Math.min(q.hi, Math.max(q.lo, x * q.sc)) : x * q.sc);
  const clampX = (q, x) => (q.kind === 'box' ? Math.min(q.hi / q.sc, Math.max(q.lo / q.sc, x)) : x);
  function interp(ts, vs, t) {
    const out = new Float64Array(t.length), n = ts.length;
    let j = 0;
    for (let i = 0; i < t.length; i++) {
      const x = t[i];
      if (x <= ts[0]) { out[i] = vs[0]; continue; }
      if (x >= ts[n - 1]) { out[i] = vs[n - 1]; continue; }
      while (j < n - 2 && ts[j + 1] < x) j++;
      while (j > 0 && ts[j] > x) j--;
      const u = (x - ts[j]) / (ts[j + 1] - ts[j]);
      out[i] = vs[j] + u * (vs[j + 1] - vs[j]);
    }
    return out;
  }
  /* an orthonormal basis of the offset (and drift) columns at the times t: the projection removes them from any residual */
  function projector(t, drift) {
    const n = t.length, cols = [new Float64Array(n).fill(1)];
    if (drift) { const t0 = t[0], sp = (t[n - 1] - t0) || 1; cols.push(Float64Array.from(t, v => (v - t0) / sp)); }
    const Q = [];
    for (const c of cols) {
      const v = Float64Array.from(c);
      for (const q of Q) { let d = 0; for (let i = 0; i < n; i++) d += q[i] * v[i]; for (let i = 0; i < n; i++) v[i] -= d * q[i]; }
      let nn = 0; for (let i = 0; i < n; i++) nn += v[i] * v[i];
      nn = Math.sqrt(nn);
      if (nn > 1e-12) { for (let i = 0; i < n; i++) v[i] /= nn; Q.push(v); }
    }
    return {
      m: Q.length,
      apply: y => { const r = Float64Array.from(y); for (const q of Q) { let d = 0; for (let i = 0; i < n; i++) d += q[i] * r[i]; for (let i = 0; i < n; i++) r[i] -= d * q[i]; } return r; },
    };
  }
  const STOP = new Error('stopped');
  /* o: { params: [{ key, v0, kind 'log'|'lin'|'box', sc, lo, hi, h }], data: { t (simulation time), V }, drift,
          run: async (vals, mode) => ({ t, V }), stages: [{ mode, iters }], progress(info), stopped() } */
  async function fitVoltage(o) {
    const P = o.params, p = P.length, D = o.data, n = D.t.length, Pr = projector(D.t, o.drift);
    let runs = 0, failed = 0, lastFail = '';
    const evalX = async (x, mode, soft) => {
      if (o.stopped && o.stopped()) throw STOP;
      const vals = {};
      P.forEach((q, j) => { vals[q.key] = fromX(q, x[j]); });
      let res;
      try { res = await o.run(vals, mode); }
      catch (e) {
        if (e === STOP || !soft) throw e;
        runs++; failed++; lastFail = e.message;
        return { x: x.slice(), vals, ssr: Infinity, failed: e.message, mode };
      }
      runs++;
      const Vs = interp(res.t, res.V, D.t), r = Pr.apply(Float64Array.from(D.V, (v, i) => v - Vs[i]));
      let ssr = 0; for (const v of r) ssr += v * v;
      return { x: x.slice(), vals, Vs, r, ssr, mode };
    };
    const jac = async (c, mode, info) => {
      const cols = [];
      for (let j = 0; j < p; j++) {
        const q = P[j], x = c.x.slice();
        let h = q.h;
        if (q.kind === 'box' && clampX(q, x[j] + h) !== x[j] + h) h = -h;
        x[j] += h;
        if (o.progress) o.progress({ ...info, what: 'jac', j, runs });
        let e = await evalX(x, mode, true);
        if (e.failed) { x[j] -= 2 * h; h = -h; e = await evalX(x, mode, true); }
        if (e.failed) throw new Error(e.failed);
        cols.push(Float64Array.from(e.r, (v, i) => (v - c.r[i]) / h));
      }
      return cols;
    };
    const t0 = Date.now();
    let cur = await evalX(P.map(q => toX(q, q.v0)), o.stages[0].mode);
    const start = cur, hist = [], frozen = new Set();
    let J = null, Jat = null, last = { lam: 1e-2, step: Infinity };
    for (const [si, st] of o.stages.entries()) {
      if (cur.mode !== st.mode) cur = await evalX(cur.x, st.mode);
      if (si === o.stages.length - 1) last.startFinal = cur;
      let lam = 1e-2;
      for (let it = 0; it < st.iters; it++) {
        const info = { stage: si, mode: st.mode, it, ssr: cur.ssr };
        J = await jac(cur, st.mode, info); Jat = cur;
        // a parameter whose change by a factor e (or one scale unit) moves the sum of squares by less than 0.1 % has no
        // measurable effect on this recording: it is kept where it is
        J.forEach((c, j) => { let s = 0; for (const v of c) s += v * v; if (s < 1e-3 * cur.ssr) frozen.add(j); else frozen.delete(j); });
        const act = P.map((_, j) => j).filter(j => !frozen.has(j));
        if (!act.length) { hist.push({ stage: si, it, ssr: cur.ssr, lam, step: 0, ok: false }); break; }
        const Ja = act.map(j => J[j]), A = gram(Ja), g = Ja.map(c => { let s = 0; for (let i = 0; i < n; i++) s += c[i] * cur.r[i]; return s; });
        const dmax = Math.max(...A.map((r, i) => r[i]));
        let ok = false, rel = 0, step = 0;
        for (let tries = 0; tries < 5 && !ok; tries++) {
          const M = A.map((r, i) => r.map((v, j) => (i === j ? v + lam * Math.max(v, 1e-9 * dmax) : v)));
          const da = solve(M, g.map(v => -v));
          if (!da) { lam *= 4; continue; }
          // a trust region: at most a factor e (log) or one scale unit per parameter and per step
          const d = new Array(p).fill(0);
          act.forEach((j, k) => { d[j] = Math.max(-1, Math.min(1, da[k])); });
          const nx = cur.x.map((v, j) => clampX(P[j], v + d[j]));
          step = Math.max(...nx.map((v, j) => Math.abs(v - cur.x[j])));
          if (!(step > 1e-9)) break;
          if (o.progress) o.progress({ ...info, what: 'step', runs });
          const tr = await evalX(nx, st.mode, true);
          if (tr.ssr < cur.ssr) { rel = (cur.ssr - tr.ssr) / cur.ssr; cur = tr; ok = true; lam = Math.max(lam / 3, 1e-7); }
          else lam *= 4;
        }
        hist.push({ stage: si, it, ssr: cur.ssr, lam, step, ok });
        last = { ...last, lam, step: ok ? step : 0 };
        if (!ok || rel < 1e-4 || step < 1e-3) break;
      }
    }
    // the covariance where the fit ends (the Jacobian again if the last accepted step was not small)
    const fm = o.stages[o.stages.length - 1].mode;
    if (!J || (Jat !== cur && last.step > 0.02) || Jat.mode !== cur.mode) { J = await jac(cur, fm, { stage: o.stages.length, mode: fm, it: 0, ssr: cur.ssr, final: true }); Jat = cur; }
    const dof = Math.max(1, n - p - Pr.m), inf = inflation(cur.r, p), s2 = cur.ssr / dof;
    const norms = J.map(c => Math.sqrt(c.reduce((s, v) => s + v * v, 0)));
    J.forEach((c, j) => { if (norms[j] * norms[j] < 1e-3 * cur.ssr) frozen.add(j); else frozen.delete(j); });
    const act = P.map((_, j) => j).filter(j => !frozen.has(j));
    const cva = act.length ? covariance(act.map(j => J[j]), s2 * inf.f) : null;
    // back to all the parameters: a frozen one has no error and no correlation
    const cv = cva ? { se: P.map((_, j) => (frozen.has(j) ? NaN : cva.se[act.indexOf(j)])), corr: P.map((_, i) => P.map((__, j) => (frozen.has(i) || frozen.has(j) ? (i === j ? 1 : 0) : cva.corr[act.indexOf(i)][act.indexOf(j)]))) } : null;
    const out = P.map((q, j) => {
      const v = fromX(q, cur.x[j]), se = cv ? cv.se[j] : NaN;
      const sev = q.kind === 'log' ? v * se : se * q.sc;
      return { key: q.key, v0: q.v0, v, se: sev, rel: q.kind === 'log' ? se : v ? Math.abs(sev / v) : NaN, atBound: q.kind === 'box' && (v <= q.lo || v >= q.hi), effect: norms[j], noEffect: frozen.has(j) };
    });
    const pairs = [];
    if (cv) for (let i = 0; i < p; i++) for (let j = i + 1; j < p; j++) if (Math.abs(cv.corr[i][j]) > 0.95) pairs.push([P[i].key, P[j].key, cv.corr[i][j]]);
    let sst = 0;
    const Vp = Pr.apply(D.V);
    for (const v of Vp) sst += v * v;
    return { params: out, vals: cur.vals, x: cur.x, ssr: cur.ssr, ssr0: start.ssr, startMode: start.mode, n, dof, rms: Math.sqrt(cur.ssr / n), rms0: Math.sqrt(start.ssr / n), R2: sst > 0 ? 1 - cur.ssr / sst : NaN,
      corr: cv ? cv.corr : null, pairs, rho: inf.rho, infl: inf.f, runs, failed, lastFail, ms: Date.now() - t0, hist, Vs: cur.Vs, Vs0: start.Vs, Vd: D.V, t: D.t, Vp, resid: cur.r, resid0: start.r, mode: cur.mode };
  }
  return { solve, invSym, covariance, inflation, pick, noiseOf, rdp, loadProfile, segments, unitTable, mechPredict, mechFit, fitVoltage, projector, interp, toX, fromX, STOP };
})();
export { PzFit };
