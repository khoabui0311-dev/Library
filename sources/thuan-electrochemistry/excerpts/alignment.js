// Reference excerpt from piezoionic-analysis-simulation V3.html; Piezo.alignShift (dtOf, interp, fin, mean, sd, fft, sumsq are required source dependencies).
// Transcribed from indexed passages; original file bytes unavailable.
function alignShift(tv, V, tm, M, opt = {}) {
    const span = Math.max(tv[tv.length - 1] - tv[0], tm[tm.length - 1] - tm[0]);
    const maxLag = opt.maxLag || span * 0.5;
    const dt = Math.max(dtOf(tv), dtOf(tm), (span + 2 * maxLag) / 60000);
    const t0 = Math.min(tv[0], tm[0]) - maxLag, t1 = Math.max(tv[tv.length - 1], tm[tm.length - 1]) + maxLag;
    const N = 1 << Math.ceil(Math.log2((t1 - t0) / dt + 1));
    const env = (t, y) => {
      const g = new Float64Array(N);
      const k = Math.max(1, Math.round(0.5 / dt));
      for (let i = 0; i < N; i++) {
        const x = t0 + i * dt;
        const a = interp(t, y, x - dt * k), b = interp(t, y, x + dt * k);
        g[i] = fin(a) && fin(b) ? Math.abs(b - a) : 0;
      }
      const m = mean(g), s = sd(g) || 1;
      for (let i = 0; i < N; i++) g[i] = g[i] ? (g[i] - m) / s : 0;
      return g;
    };
    const gv = env(tv, V), gm = env(tm, M);
    const ar = Float64Array.from(gv), ai = new Float64Array(N), br = Float64Array.from(gm), bi = new Float64Array(N);
    fft(ar, ai); fft(br, bi);
    // corr[k] = Σ gv[i + k] gm[i]: conj(B)·A, inverse by conj trick
    const cr = new Float64Array(N), ci = new Float64Array(N);
    for (let k = 0; k < N; k++) { cr[k] = ar[k] * br[k] + ai[k] * bi[k]; ci[k] = -(ai[k] * br[k] - ar[k] * bi[k]); }
    fft(cr, ci);
    let best = 0, bv = -Infinity;
    const L = Math.round(maxLag / dt);
    for (let lag = -L; lag <= L; lag++) { const v = cr[(lag + N) % N] / N; if (v > bv) { bv = v; best = lag; } }
    const norm = Math.sqrt(sumsq(gv) * sumsq(gm)) || 1;
    return { shift: best * dt, corr: bv / norm, dt };
}
