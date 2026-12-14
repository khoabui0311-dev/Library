// Reference excerpt from piezoionic-analysis-simulation V3.html; lsq, invert, lockin (fin and mean supplied by harness).
// Transcribed from indexed passages; original file bytes unavailable.
function lsq(X, y, w) {
    const k = X.length, n = y.length;
    const A = Array.from({ length: k }, () => new Float64Array(k)), b = new Float64Array(k);
    for (let i = 0; i < n; i++) {
      const wi = w ? w[i] : 1;
      if (!fin(y[i]) || !(wi > 0)) continue;
      for (let a = 0; a < k; a++) { const xa = X[a][i] * wi; b[a] += xa * y[i]; for (let c = a; c < k; c++) A[a][c] += xa * X[c][i]; }
    }
    for (let a = 0; a < k; a++) for (let c = 0; c < a; c++) A[a][c] = A[c][a];
    const inv = invert(A.map(r => Array.from(r)));
    if (!inv) return null;
    const p = inv.map(r => r.reduce((s, v, j) => s + v * b[j], 0));
    let ssr = 0, m = 0;
    for (let i = 0; i < n; i++) { const wi = w ? w[i] : 1; if (!fin(y[i]) || !(wi > 0)) continue; let f = 0; for (let a = 0; a < k; a++) f += p[a] * X[a][i]; ssr += wi * (y[i] - f) ** 2; m++; }
    const s2 = m > k ? ssr / (m - k) : NaN;
    return { p, cov: inv.map(r => r.map(v => v * s2)), ssr, n: m };
  }
  function invert(A) {
    const n = A.length, M = A.map((r, i) => [...r, ...Array.from({ length: n }, (_, j) => (i === j ? 1 : 0))]);
    for (let c = 0; c < n; c++) {
      let p = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
      if (!(Math.abs(M[p][c]) > 1e-300)) return null;
      [M[c], M[p]] = [M[p], M[c]];
      const d = M[c][c];
      for (let j = 0; j < 2 * n; j++) M[c][j] /= d;
      for (let r = 0; r < n; r++) if (r !== c) { const f = M[r][c]; if (f) for (let j = 0; j < 2 * n; j++) M[r][j] -= f * M[c][j]; }
    }
    return M.map(r => r.slice(n));
}
function lockin(t, y, f, ta, tb) {
    const idx = [];
    for (let i = 0; i < t.length; i++) if (t[i] >= ta && t[i] <= tb && fin(y[i])) idx.push(i);
    if (idx.length < 12) return null;
    const tm = (ta + tb) / 2, w = 2 * Math.PI * f;
    const tx = idx.map(i => t[i] - tm), yy = idx.map(i => y[i]);
    const X = [tx.map(() => 1), tx.map(v => v / (tb - ta)), tx.map(v => (v / (tb - ta)) ** 2)];
    for (const h of [1, 2, 3]) { X.push(tx.map(v => Math.sin(h * w * v))); X.push(tx.map(v => Math.cos(h * w * v))); }
    const L = lsq(X, yy);
    if (!L) return null;
    const amp = h => Math.hypot(L.p[1 + 2 * h], L.p[2 + 2 * h]);
    // a sin(ωt) + b cos(ωt) = R sin(ωt + φ), φ = atan2(b, a), on the clock centred at tm
    const ph = Math.atan2(L.p[4], L.p[3]);
    const se = Math.sqrt(Math.abs(L.cov[3][3] + L.cov[4][4]) / 2);
    const my = mean(yy);
    let ss = 0;
    for (const v of yy) ss += (v - my) ** 2;
    return { amp: amp(1), phase: ph, seAmp: se, h2: amp(2), h3: amp(3), thd: Math.hypot(amp(2), amp(3)) / amp(1), r2: ss > 0 ? 1 - L.ssr / ss : NaN, p: L.p, tm, n: idx.length,
      base: tt => { const s2 = (tt - tm) / (tb - ta); return L.p[0] + L.p[1] * s2 + L.p[2] * s2 * s2; },
      at: tt => { const v = tt - tm, s = v / (tb - ta); let o = L.p[0] + L.p[1] * s + L.p[2] * s * s; for (const h of [1, 2, 3]) o += L.p[1 + 2 * h] * Math.sin(h * w * v) + L.p[2 + 2 * h] * Math.cos(h * w * v); return o; } };
  }
