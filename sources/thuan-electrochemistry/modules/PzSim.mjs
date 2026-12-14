const PzSim = (() => {
  'use strict';
  const FC = 96485.33212, RG = 8.314462618, EPS0 = 8.8541878128e-12;
  const fin = Number.isFinite;

  /* ---------- banded LU with partial pivoting (the layout of LAPACK dgbtf2, column-major) ---------- */
  class Band {
    constructor(n, kl, ku) {
      this.n = n; this.kl = kl; this.ku = ku; this.kv = kl + ku; this.ld = 2 * kl + ku + 1;
      this.a = new Float64Array(this.ld * n); this.piv = new Int32Array(n);
    }
    at(i, j) { return j * this.ld + this.kv + i - j; }
    add(i, j, v) { this.a[j * this.ld + this.kv + i - j] += v; }
    set(i, j, v) { this.a[j * this.ld + this.kv + i - j] = v; }
    get(i, j) { const d = i - j; return d > this.kl || -d > this.ku ? 0 : this.a[j * this.ld + this.kv + d]; }
    zeroRow(i) { for (let j = Math.max(0, i - this.kl); j <= Math.min(this.n - 1, i + this.ku); j++) this.a[this.at(i, j)] = 0; }
    zeroCol(j) { for (let i = Math.max(0, j - this.ku); i <= Math.min(this.n - 1, j + this.kl); i++) this.a[this.at(i, j)] = 0; }
    factor() {
      const { n, kl, ld, kv, a, piv } = this;
      let ju = 0;
      for (let j = 0; j < n; j++) {
        const km = Math.min(kl, n - 1 - j), cj = j * ld + kv;
        let jp = 0, mx = Math.abs(a[cj]);
        for (let k = 1; k <= km; k++) { const v = Math.abs(a[cj + k]); if (v > mx) { mx = v; jp = k; } }
        piv[j] = j + jp;
        if (mx === 0) { a[cj] = 1e-300; continue; }
        ju = Math.max(ju, Math.min(j + this.ku + jp, n - 1));
        if (jp) for (let c = j; c <= ju; c++) { const p1 = c * ld + kv + j - c, p2 = p1 + jp, t = a[p1]; a[p1] = a[p2]; a[p2] = t; }
        if (km > 0) {
          const inv = 1 / a[cj];
          for (let k = 1; k <= km; k++) a[cj + k] *= inv;
          for (let c = j + 1; c <= ju; c++) {
            const pc = c * ld + kv + j - c, v = a[pc];
            if (v !== 0) for (let k = 1; k <= km; k++) a[pc + k] -= a[cj + k] * v;
          }
        }
      }
      return this;
    }
    solve(b) {
      const { n, kl, ld, kv, a, piv } = this;
      for (let j = 0; j < n; j++) {
        const km = Math.min(kl, n - 1 - j), p = piv[j];
        if (p !== j) { const t = b[j]; b[j] = b[p]; b[p] = t; }
        const v = b[j];
        if (v !== 0) { const cj = j * ld + kv; for (let k = 1; k <= km; k++) b[j + k] -= a[cj + k] * v; }
      }
      for (let j = n - 1; j >= 0; j--) {
        const cj = j * ld + kv;
        b[j] /= a[cj];
        const v = b[j];
        if (v !== 0) for (let i = Math.max(0, j - kv); i < j; i++) b[i] -= a[cj + i - j] * v;
      }
      return b;
    }
  }

  /* ---------- symmetric banded LDLᵀ without pivoting (symmetric quasi-definite matrices: [K −G; −Gᵀ −C] with K and C
     positive definite factor for any ordering of the unknowns); lower band stored by columns ---------- */
  class SymBand {
    constructor(n, b) { this.n = n; this.b = b; this.w = b + 1; this.a = new Float64Array(this.w * n); }
    add(i, j, v) { if (i < j) { const t = i; i = j; j = t; } this.a[j * this.w + i - j] += v; }
    zeroRowCol(d) {
      const { n, b, w, a } = this;
      for (let i = d; i <= Math.min(n - 1, d + b); i++) a[d * w + i - d] = 0;
      for (let j = Math.max(0, d - b); j < d; j++) a[j * w + d - j] = 0;
      a[d * w] = 1;
    }
    factor() {
      const { n, b, w, a } = this;
      const col = new Float64Array(w);
      for (let j = 0; j < n; j++) {
        const cj = j * w, dj = a[cj], m = Math.min(b, n - 1 - j);
        if (!(Math.abs(dj) > 0)) throw new Error('zero pivot');
        for (let r = 1; r <= m; r++) col[r] = a[cj + r];
        for (let r = 1; r <= m; r++) {
          const v = col[r];
          if (v === 0) continue;
          const f = v / dj, k = j + r, ck = k * w;
          for (let q = r; q <= m; q++) a[ck + q - r] -= col[q] * f;
        }
        for (let r = 1; r <= m; r++) a[cj + r] = col[r] / dj;
      }
      return this;
    }
    solve(x) {
      const { n, b, w, a } = this;
      for (let j = 0; j < n; j++) { const v = x[j]; if (v !== 0) { const cj = j * w, m = Math.min(b, n - 1 - j); for (let r = 1; r <= m; r++) x[j + r] -= a[cj + r] * v; } }
      for (let j = 0; j < n; j++) x[j] /= a[j * w];
      for (let j = n - 1; j >= 0; j--) { const cj = j * w, m = Math.min(b, n - 1 - j); let v = x[j]; for (let r = 1; r <= m; r++) v -= a[cj + r] * x[j + r]; x[j] = v; }
      return x;
    }
  }

  /* ---------- the mesh ---------- */
  /* n cells over L, finer at both ends (first and last cells ≈ h1) by a symmetric geometric grading */
  function grading(L, n, h1) {
    const e = [0];
    if (!(h1 > 0) || h1 * n >= L * 0.999 || n < 4) { for (let k = 1; k <= n; k++) e.push(L * k / n); return Float64Array.from(e); }
    const half = Math.floor(n / 2), odd = n % 2;
    const total = g => { let s = 0; for (let k = 0; k < half; k++) s += 2 * h1 * Math.pow(g, k); if (odd) s += h1 * Math.pow(g, half); return s; };
    let lo = 1, hi = 2;
    while (total(hi) < L) hi *= 2;
    for (let it = 0; it < 200; it++) { const m = (lo + hi) / 2; if (total(m) < L) lo = m; else hi = m; }
    const g = (lo + hi) / 2, side = [];
    for (let k = 0; k < half; k++) side.push(h1 * Math.pow(g, k));
    const all = [...side, ...(odd ? [h1 * Math.pow(g, half)] : []), ...side.slice().reverse()];
    const sc = L / all.reduce((a, b) => a + b, 0);
    let z = 0;
    for (const s of all) { z += s * sc; e.push(z); }
    e[e.length - 1] = L;
    return Float64Array.from(e);
  }
  /* cells (i, j): r in [r_i, r_i+1], z in [z_j, z_j+1]; the shorter direction is the fast index (narrow bands) */
  function makeGrid(o) {
    const nr = o.nr, nz = o.nz, R = o.R, L = o.L;
    const r = new Float64Array(nr + 1);
    for (let i = 0; i <= nr; i++) r[i] = R * i / nr;
    const z = grading(L, nz, o.h1);
    const zf = nz <= nr, N = nr * nz;
    const cell = zf ? (i, j) => i * nz + j : (i, j) => j * nr + i;
    const node = zf ? (i, j) => i * (nz + 1) + j : (i, j) => j * (nr + 1) + i;
    const ci = new Int32Array(N), cj = new Int32Array(N), vol = new Float64Array(N);
    const rc = new Float64Array(nr), zc = new Float64Array(nz);
    for (let i = 0; i < nr; i++) rc[i] = (r[i] + r[i + 1]) / 2;
    for (let j = 0; j < nz; j++) zc[j] = (z[j] + z[j + 1]) / 2;
    for (let i = 0; i < nr; i++) for (let j = 0; j < nz; j++) {
      const k = cell(i, j);
      ci[k] = i; cj[k] = j; vol[k] = Math.PI * (r[i + 1] * r[i + 1] - r[i] * r[i]) * (z[j + 1] - z[j]);
    }
    // internal faces
    const fP = [], fQ = [], fA = [], fD = [];
    for (let i = 0; i < nr; i++) for (let j = 0; j < nz; j++) {
      if (i + 1 < nr) { fP.push(cell(i, j)); fQ.push(cell(i + 1, j)); fA.push(2 * Math.PI * r[i + 1] * (z[j + 1] - z[j])); fD.push(rc[i + 1] - rc[i]); }
      if (j + 1 < nz) { fP.push(cell(i, j)); fQ.push(cell(i, j + 1)); fA.push(Math.PI * (r[i + 1] * r[i + 1] - r[i] * r[i])); fD.push(zc[j + 1] - zc[j]); }
    }
    // boundary faces: side (r = R), top (z = L), bottom (z = 0); the axis carries no area
    const bP = [], bA = [], bH = [], bK = [], bR = [];
    for (let j = 0; j < nz; j++) { bP.push(cell(nr - 1, j)); bA.push(2 * Math.PI * R * (z[j + 1] - z[j])); bH.push(R - rc[nr - 1]); bK.push('side'); bR.push(R); }
    for (let i = 0; i < nr; i++) {
      const A = Math.PI * (r[i + 1] * r[i + 1] - r[i] * r[i]);
      bP.push(cell(i, nz - 1)); bA.push(A); bH.push(L - zc[nz - 1]); bK.push('top'); bR.push(rc[i]);
      bP.push(cell(i, 0)); bA.push(A); bH.push(zc[0]); bK.push('bottom'); bR.push(rc[i]);
    }
    const nb = Array.from({ length: N }, () => []);
    for (let f = 0; f < fP.length; f++) { nb[fP[f]].push(fQ[f]); nb[fQ[f]].push(fP[f]); }
    const color = new Int32Array(N);
    for (let k = 0; k < N; k++) color[k] = (ci[k] + 3 * cj[k]) % 5;
    return { nr, nz, R, L, r, z, rc, zc, zf, N, cell, node, ci, cj, vol, nf: zf ? nz : nr,
      fP: Int32Array.from(fP), fQ: Int32Array.from(fQ), fA: Float64Array.from(fA), fD: Float64Array.from(fD),
      bP: Int32Array.from(bP), bA: Float64Array.from(bA), bH: Float64Array.from(bH), bK, bR: Float64Array.from(bR), nb, color };
  }

  /* edges of n cells over [0, L], uniform between the break points (each segment gets cells in proportion, at least one) */
  function edgesPW(L, n, breaks) {
    const pts = [0, ...breaks.filter(b => b > 1e-9 * L && b < L * (1 - 1e-9)).sort((a, b) => a - b), L];
    const seg = [];
    for (let k = 1; k < pts.length; k++) seg.push(pts[k] - pts[k - 1]);
    const cnt = seg.map(l => Math.max(1, Math.round(n * l / L)));
    let tot = cnt.reduce((a, b) => a + b, 0);
    while (tot > n) { let k = 0; for (let q = 1; q < cnt.length; q++) if (cnt[q] / seg[q] > cnt[k] / seg[k]) k = q; if (cnt[k] <= 1) break; cnt[k]--; tot--; }
    while (tot < n) { let k = 0; for (let q = 1; q < cnt.length; q++) if (seg[q] / cnt[q] > seg[k] / cnt[k]) k = q; cnt[k]++; tot++; }
    const e = [0];
    for (let k = 0; k < seg.length; k++) for (let q = 1; q <= cnt[k]; q++) e.push(pts[k] + seg[k] * q / cnt[k]);
    e[e.length - 1] = L;
    return Float64Array.from(e);
  }
  /* the in-plane strip: cells (i, j, k) with x in [x_i, x_i+1] along the strip, y in [y_j, y_j+1] across the half-width
     (y = 0 is the symmetry plane), z in [z_k, z_k+1] through the thickness; x is the slow index */
  function makeGrid3(o) {
    const nx = o.nx, ny = o.ny, nz = o.nz, Lx = o.Lx, Wh = o.W / 2, H = o.H;
    const x = edgesPW(Lx, nx, o.xBreaks || []), y = edgesPW(Wh, ny, []), z = edgesPW(H, nz, []);
    const N = nx * ny * nz;
    const cell = (i, j, k) => (i * ny + j) * nz + k, node = (i, j, k) => (i * (ny + 1) + j) * (nz + 1) + k;
    const ci = new Int32Array(N), cj = new Int32Array(N), ck = new Int32Array(N), vol = new Float64Array(N);
    const mid = e => Float64Array.from({ length: e.length - 1 }, (_, q) => (e[q] + e[q + 1]) / 2);
    const xc = mid(x), yc = mid(y), zc = mid(z);
    for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) for (let k = 0; k < nz; k++) {
      const c = cell(i, j, k);
      ci[c] = i; cj[c] = j; ck[c] = k; vol[c] = (x[i + 1] - x[i]) * (y[j + 1] - y[j]) * (z[k + 1] - z[k]);
    }
    const fP = [], fQ = [], fA = [], fD = [];
    for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) for (let k = 0; k < nz; k++) {
      const dx = x[i + 1] - x[i], dy = y[j + 1] - y[j], dz = z[k + 1] - z[k], c = cell(i, j, k);
      if (i + 1 < nx) { fP.push(c); fQ.push(cell(i + 1, j, k)); fA.push(dy * dz); fD.push(xc[i + 1] - xc[i]); }
      if (j + 1 < ny) { fP.push(c); fQ.push(cell(i, j + 1, k)); fA.push(dx * dz); fD.push(yc[j + 1] - yc[j]); }
      if (k + 1 < nz) { fP.push(c); fQ.push(cell(i, j, k + 1)); fA.push(dx * dy); fD.push(zc[k + 1] - zc[k]); }
    }
    // boundary faces (the symmetry plane y = 0 carries no flux): top, bottom, side (y = W/2), end0 (x = 0), end1 (x = Lx)
    const bP = [], bA = [], bH = [], bK = [], bX = [], bY = [], bZ = [];
    const addB = (c, A, h, kind, X, Y, Z) => { bP.push(c); bA.push(A); bH.push(h); bK.push(kind); bX.push(X); bY.push(Y); bZ.push(Z); };
    for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) {
      const A = (x[i + 1] - x[i]) * (y[j + 1] - y[j]);
      addB(cell(i, j, nz - 1), A, H - zc[nz - 1], 'top', xc[i], yc[j], H);
      addB(cell(i, j, 0), A, zc[0], 'bottom', xc[i], yc[j], 0);
    }
    for (let i = 0; i < nx; i++) for (let k = 0; k < nz; k++) addB(cell(i, ny - 1, k), (x[i + 1] - x[i]) * (z[k + 1] - z[k]), Wh - yc[ny - 1], 'side', xc[i], Wh, zc[k]);
    for (let j = 0; j < ny; j++) for (let k = 0; k < nz; k++) {
      const A = (y[j + 1] - y[j]) * (z[k + 1] - z[k]);
      addB(cell(0, j, k), A, xc[0], 'end0', 0, yc[j], zc[k]);
      addB(cell(nx - 1, j, k), A, Lx - xc[nx - 1], 'end1', Lx, yc[j], zc[k]);
    }
    const nb = Array.from({ length: N }, () => []);
    for (let f = 0; f < fP.length; f++) { nb[fP[f]].push(fQ[f]); nb[fQ[f]].push(fP[f]); }
    const color = new Int32Array(N);
    for (let c = 0; c < N; c++) color[c] = (ci[c] + 2 * cj[c] + 3 * ck[c]) % 7;
    return { mode: '3d', nx, ny, nz, nr: nx, Lx, W: o.W, H, L: H, R: Lx, x, y, z, xc, yc, zc, N, cell, node, ci, cj, ck, vol, nf: ny * nz, ncolor: 7,
      fP: Int32Array.from(fP), fQ: Int32Array.from(fQ), fA: Float64Array.from(fA), fD: Float64Array.from(fD),
      bP: Int32Array.from(bP), bA: Float64Array.from(bA), bH: Float64Array.from(bH), bK, bX: Float64Array.from(bX), bY: Float64Array.from(bY), bZ: Float64Array.from(bZ), nb, color };
  }

  /* ---------- mechanics: response of the gel to a unit load step (1 Pa on the platen) ---------- */
  /* m: { E, nu, k (m⁴ N⁻¹ s⁻¹), a (platen radius), bonded (bottom), confined (1D), drain: { side, free, top, bottom },
     Ret, Reb (electrode radii), tmin, tmax }. Generator: yields progress in [0, 1]; the result is in .result */
  function* mechUnit(G, m, out) {
    const { nr, nz, r, z, node } = G;
    const lam = m.E * m.nu / ((1 + m.nu) * (1 - 2 * m.nu)), mu = m.E / (2 * (1 + m.nu)), HA = lam + 2 * mu;
    const nN = (nr + 1) * (nz + 1), n = 3 * nN;
    const nf = G.zf ? nz + 1 : nr + 1, bw = 3 * (nf + 1) + 2;
    const gp = [-1 / Math.sqrt(3), 1 / Math.sqrt(3)], xi = [-1, 1, 1, -1], eta = [-1, -1, 1, 1];
    const D = [[HA, lam, lam, 0], [lam, HA, lam, 0], [lam, lam, HA, 0], [0, 0, 0, mu]];
    const els = [];
    for (let i = 0; i < nr; i++) for (let j = 0; j < nz; j++) {
      const dr = r[i + 1] - r[i], dz = z[j + 1] - z[j];
      const nd = [node(i, j), node(i + 1, j), node(i + 1, j + 1), node(i, j + 1)];
      const Ke = new Float64Array(64), Ge = new Float64Array(32), He = new Float64Array(16), Se = new Float64Array(16), divc = new Float64Array(8);
      for (const gx of gp) for (const gy of gp) {
        const rg = r[i] + (1 + gx) / 2 * dr, w = rg * dr * dz / 4;
        const N = [], Nr = [], Nz = [];
        for (let a = 0; a < 4; a++) { N[a] = (1 + xi[a] * gx) * (1 + eta[a] * gy) / 4; Nr[a] = xi[a] * (1 + eta[a] * gy) / 2 / dr; Nz[a] = eta[a] * (1 + xi[a] * gx) / 2 / dz; }
        const B = [new Float64Array(8), new Float64Array(8), new Float64Array(8), new Float64Array(8)];
        for (let a = 0; a < 4; a++) { B[0][2 * a] = Nr[a]; B[1][2 * a + 1] = Nz[a]; B[2][2 * a] = N[a] / rg; B[3][2 * a] = Nz[a]; B[3][2 * a + 1] = Nr[a]; }
        for (let p = 0; p < 8; p++) for (let q = 0; q < 8; q++) {
          let s = 0;
          for (let x = 0; x < 4; x++) { const bx = B[x][p]; if (bx) for (let y = 0; y < 4; y++) s += bx * D[x][y] * B[y][q]; }
          Ke[p * 8 + q] += s * w;
        }
        for (let a = 0; a < 4; a++) for (let b = 0; b < 4; b++) {
          Ge[(2 * a) * 4 + b] += (Nr[a] + N[a] / rg) * N[b] * w;
          Ge[(2 * a + 1) * 4 + b] += Nz[a] * N[b] * w;
          He[a * 4 + b] += (Nr[a] * Nr[b] + Nz[a] * Nz[b]) * w;
          Se[a * 4 + b] += (dr * dr * Nr[a] * Nr[b] + dz * dz * Nz[a] * Nz[b]) * w / (4 * HA);   // stabilisation h²/(4 H_A), per direction
        }
      }
      const rm = r[i] + dr / 2;
      for (let a = 0; a < 4; a++) { divc[2 * a] = xi[a] / 2 / dr + 0.25 / rm; divc[2 * a + 1] = eta[a] / 2 / dz; }
      els.push({ i, j, nd, Ke, Ge, He, Se, divc });
    }
    // boundary conditions
    const fixed = new Uint8Array(n), eps = 1e-12 * G.R;
    const drained = (i, j) => {
      const dr_ = m.drain || {};
      if (i === nr && dr_.side) return true;
      if (j === nz) { const onE = r[i] <= m.Ret + eps; if (onE ? dr_.top : dr_.free) return true; }
      if (j === 0) { const onE = r[i] <= m.Reb + eps; if (onE ? dr_.bottom : dr_.free) return true; }
      return false;
    };
    for (let i = 0; i <= nr; i++) for (let j = 0; j <= nz; j++) {
      const d = 3 * node(i, j);
      if (i === 0 || m.confined) fixed[d] = 1;
      if (j === 0) { fixed[d + 1] = 1; if (m.bonded) fixed[d] = 1; }
      if (drained(i, j)) fixed[d + 2] = 1;
    }
    // unit traction on the platen (compressive)
    const Fext = new Float64Array(n);
    for (let i = 0; i < nr; i++) {
      const lo = r[i], hi = Math.min(r[i + 1], m.a);
      if (!(hi > lo)) continue;
      const dr = r[i + 1] - r[i];
      for (const g of gp) {
        const rg = (lo + hi) / 2 + g * (hi - lo) / 2, wg = (hi - lo) / 2;
        Fext[3 * node(i, nz) + 1] -= (r[i + 1] - rg) / dr * rg * wg;
        Fext[3 * node(i + 1, nz) + 1] -= (rg - r[i]) / dr * rg * wg;
      }
    }
    for (let d = 0; d < n; d++) if (fixed[d]) Fext[d] = 0;
    /* scaled unknowns: u = L ũ, p = H_A p̃, and the momentum rows multiplied by L/H_A, so that every block is of
       the order of the element volume (graded meshes with thin cells stay well conditioned) */
    const Ls = G.L, Hs = HA;
    const assemble = dt => {
      const A = new Band(n, bw, bw), cuu = Ls * Ls / Hs, cup = Ls, cpu = Ls, cpp = Hs;
      for (const e of els) {
        const { nd, Ke, Ge, He, Se } = e, kd = dt * m.k;
        for (let p = 0; p < 8; p++) {
          const row = 3 * nd[p >> 1] + (p & 1);
          for (let q = 0; q < 8; q++) A.add(row, 3 * nd[q >> 1] + (q & 1), Ke[p * 8 + q] * cuu);
          for (let b = 0; b < 4; b++) { A.add(row, 3 * nd[b] + 2, -Ge[p * 4 + b] * cup); A.add(3 * nd[b] + 2, row, Ge[p * 4 + b] * cpu); }
        }
        for (let b = 0; b < 4; b++) for (let c = 0; c < 4; c++) A.add(3 * nd[b] + 2, 3 * nd[c] + 2, (kd * He[b * 4 + c] + Se[b * 4 + c]) * cpp);
      }
      for (let d = 0; d < n; d++) if (fixed[d]) { A.zeroRow(d); A.zeroCol(d); A.set(d, d, 1); }
      return A.factor();
    };
    const X = new Float64Array(n), rhs = new Float64Array(n);
    const N = G.N, snaps = { t: [], p: [], ev: [], uz: [], uzm: [] };
    // the mean displacement under the load, with the weights of its nodal forces (what a rigid platen would follow)
    const lw = [];
    let lws = 0;
    for (let d = 0; d < n; d++) if (Fext[d]) { lw.push([d, Fext[d]]); lws += Fext[d]; }
    const record = t => {
      const pc = new Float64Array(N), ev = new Float64Array(N);
      let um = 0;
      for (const [d, w] of lw) um += w * X[d];
      snaps.uzm.push(lws ? um / lws : NaN);
      for (const e of els) {
        const k = G.cell(e.i, e.j);
        let s = 0, d = 0;
        for (let a = 0; a < 4; a++) { s += X[3 * e.nd[a] + 2]; d += e.divc[2 * a] * X[3 * e.nd[a]] + e.divc[2 * a + 1] * X[3 * e.nd[a] + 1]; }
        pc[k] = s / 4; ev[k] = d;
      }
      snaps.t.push(t); snaps.p.push(pc); snaps.ev.push(ev); snaps.uz.push(X[3 * node(0, nz) + 1]);
    };
    // time levels: 8 steps of tmin, 8 of 2 tmin, 8 of 4 tmin… until tmax
    const tmin = m.tmin, tmax = Math.max(m.tmax, tmin * 16), SPL = 8;
    const levels = Math.max(1, Math.ceil(Math.log2(tmax / (SPL * tmin) + 1)));
    let t = 0;
    for (let lv = 0; lv < levels; lv++) {
      const dt = tmin * Math.pow(2, lv), A = assemble(dt);
      for (let s = 0; s < SPL; s++) {
        for (let d = 0; d < n; d++) rhs[d] = (d % 3 === 2) ? 0 : Fext[d] * Ls / Hs;
        for (const e of els) for (let b = 0; b < 4; b++) {
          let v = 0;
          for (let p = 0; p < 8; p++) v += e.Ge[p * 4 + b] * X[3 * e.nd[p >> 1] + (p & 1)];
          for (let c = 0; c < 4; c++) v += e.Se[b * 4 + c] * X[3 * e.nd[c] + 2];
          rhs[3 * e.nd[b] + 2] += v;
        }
        for (let d = 0; d < n; d++) if (fixed[d]) rhs[d] = 0;
        A.solve(rhs);
        for (let d = 0; d < n; d++) X[d] = rhs[d] * ((d % 3 === 2) ? Hs : Ls);
        t += dt;
        record(t);
      }
      yield (lv + 1) / levels;
    }
    out.result = { t: Float64Array.from(snaps.t), p: snaps.p, ev: snaps.ev, uz: Float64Array.from(snaps.uz), uzm: Float64Array.from(snaps.uzm), HA, mu, lam };
  }
  /* the in-plane strip (3D, half of it): response to a unit pressure step (1 Pa) on a disc of radius a centred at
     (x0, 0) on the top face. m: { E, nu, k, a, x0, bonded, eType 'pads'|'ends', padL, drain: { side, free, top, bottom },
     tmin, tmax }. Hexahedral Q1–Q1 elements, the same stabilisation and scaling as the axisymmetric case; the system
     [K −G; −Gᵀ −C] is symmetric quasi-definite and factored by a banded LDLᵀ. */
  function* mechUnit3(G, m, out) {
    const { nx, ny, nz, x, y, z, node } = G;
    const lam = m.E * m.nu / ((1 + m.nu) * (1 - 2 * m.nu)), mu = m.E / (2 * (1 + m.nu)), HA = lam + 2 * mu;
    const nN = (nx + 1) * (ny + 1) * (nz + 1), n = 4 * nN;
    const bw = 4 * ((ny + 1) * (nz + 1) + (nz + 1) + 1) + 3;
    const XI = [-1, 1, 1, -1, -1, 1, 1, -1], ETA = [-1, -1, 1, 1, -1, -1, 1, 1], ZE = [-1, -1, -1, -1, 1, 1, 1, 1];
    const gp = [-1 / Math.sqrt(3), 1 / Math.sqrt(3)];
    const cache = new Map();
    function elMats(dx, dy, dz) {
      const key = `${dx.toPrecision(10)},${dy.toPrecision(10)},${dz.toPrecision(10)}`;
      if (cache.has(key)) return cache.get(key);
      const Ke = new Float64Array(576), Ge = new Float64Array(192), He = new Float64Array(64), Se = new Float64Array(64), Me = new Float64Array(64);
      const hh = [dx * dx, dy * dy, dz * dz], w = dx * dy * dz / 8;
      for (const g1 of gp) for (const g2 of gp) for (const g3 of gp) {
        const N = new Float64Array(8), dN = [new Float64Array(8), new Float64Array(8), new Float64Array(8)];
        for (let q = 0; q < 8; q++) {
          const a1 = 1 + XI[q] * g1, a2 = 1 + ETA[q] * g2, a3 = 1 + ZE[q] * g3;
          N[q] = a1 * a2 * a3 / 8;
          dN[0][q] = XI[q] * a2 * a3 / 4 / dx; dN[1][q] = ETA[q] * a1 * a3 / 4 / dy; dN[2][q] = ZE[q] * a1 * a2 / 4 / dz;
        }
        for (let A = 0; A < 8; A++) for (let B = 0; B < 8; B++) {
          const gg = dN[0][A] * dN[0][B] + dN[1][A] * dN[1][B] + dN[2][A] * dN[2][B];
          for (let c = 0; c < 3; c++) for (let d = 0; d < 3; d++) {
            let v = lam * dN[c][A] * dN[d][B] + mu * dN[d][A] * dN[c][B];
            if (c === d) v += mu * gg;
            Ke[(3 * A + c) * 24 + 3 * B + d] += v * w;
          }
          for (let c = 0; c < 3; c++) Ge[(3 * A + c) * 8 + B] += dN[c][A] * N[B] * w;
          He[A * 8 + B] += gg * w;
          Se[A * 8 + B] += (hh[0] * dN[0][A] * dN[0][B] + hh[1] * dN[1][A] * dN[1][B] + hh[2] * dN[2][A] * dN[2][B]) * w / (4 * HA);
          Me[A * 8 + B] += N[A] * N[B] * w;
        }
      }
      const divc = new Float64Array(24);
      for (let q = 0; q < 8; q++) { divc[3 * q] = XI[q] / (4 * dx); divc[3 * q + 1] = ETA[q] / (4 * dy); divc[3 * q + 2] = ZE[q] / (4 * dz); }
      const r = { Ke, Ge, He, Se, Me, divc };
      cache.set(key, r);
      return r;
    }
    const els = [];
    for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) for (let k = 0; k < nz; k++) {
      const nd = [node(i, j, k), node(i + 1, j, k), node(i + 1, j + 1, k), node(i, j + 1, k), node(i, j, k + 1), node(i + 1, j, k + 1), node(i + 1, j + 1, k + 1), node(i, j + 1, k + 1)];
      els.push({ i, j, k, nd, ...elMats(x[i + 1] - x[i], y[j + 1] - y[j], z[k + 1] - z[k]) });
    }
    // boundary conditions
    const dr_ = m.drain || {}, ends = m.eType === 'ends', Lx = G.Lx, tol = 1e-9 * Lx;
    const inDisc = (X, Y) => (X - m.x0) * (X - m.x0) + Y * Y <= m.a * m.a * (1 + 1e-9);
    const fixed = new Uint8Array(n);
    for (let i = 0; i <= nx; i++) for (let j = 0; j <= ny; j++) for (let k = 0; k <= nz; k++) {
      const d = 4 * node(i, j, k), X = x[i], Y = y[j];
      if (k === 0) { fixed[d + 2] = 1; if (m.bonded) fixed[d] = fixed[d + 1] = 1; }
      if (j === 0) fixed[d + 1] = 1;
      if (ends && (i === 0 || i === nx)) fixed[d] = 1;
      let drained = false;
      if (k === nz && (inDisc(X, Y) ? dr_.top : dr_.free)) drained = true;
      if (j === ny && dr_.side) drained = true;
      if ((i === 0 || i === nx) && (ends ? dr_.bottom : dr_.side)) drained = true;
      if (k === 0 && !ends && dr_.bottom && (X <= m.padL + tol || X >= Lx - m.padL - tol)) drained = true;
      if (drained) fixed[d + 3] = 1;
    }
    let iC = 0;
    for (let i = 0; i <= nx; i++) if (Math.abs(x[i] - m.x0) < Math.abs(x[iC] - m.x0)) iC = i;
    if (!m.bonded && !ends) fixed[4 * node(iC, 0, 0)] = 1;          // no rigid sliding along the strip
    // unit pressure on the disc (compressive), integrated on a 6 × 6 grid of points per top face
    const Fext = new Float64Array(n), NS = 6;
    for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) {
      const dx = x[i + 1] - x[i], dy = y[j + 1] - y[j];
      if (x[i] > m.x0 + m.a || x[i + 1] < m.x0 - m.a || y[j] > m.a) continue;
      const fn = [node(i, j, nz), node(i + 1, j, nz), node(i + 1, j + 1, nz), node(i, j + 1, nz)];
      for (let u = 0; u < NS; u++) for (let v = 0; v < NS; v++) {
        const s = (u + 0.5) / NS, t = (v + 0.5) / NS, X = x[i] + s * dx, Y = y[j] + t * dy;
        if (!inDisc(X, Y)) continue;
        const wq = dx * dy / (NS * NS), Nq = [(1 - s) * (1 - t), s * (1 - t), s * t, (1 - s) * t];
        for (let q = 0; q < 4; q++) Fext[4 * fn[q] + 2] -= Nq[q] * wq;
      }
    }
    for (let d = 0; d < n; d++) if (fixed[d]) Fext[d] = 0;
    const Ls = G.H, Hs = HA, reg = 1e-8;
    const assemble = dt => {
      const A = new SymBand(n, bw), cuu = Ls * Ls / Hs, kd = dt * m.k;
      for (const e of els) {
        const { nd, Ke, Ge, He, Se, Me } = e;
        for (let p = 0; p < 24; p++) {
          const row = 4 * nd[(p / 3) | 0] + p % 3;
          for (let q = 0; q < 24; q++) { const col = 4 * nd[(q / 3) | 0] + q % 3; if (row >= col) A.add(row, col, Ke[p * 24 + q] * cuu); }
          for (let b = 0; b < 8; b++) A.add(row, 4 * nd[b] + 3, -Ge[p * 8 + b] * Ls);
        }
        for (let b = 0; b < 8; b++) for (let c = 0; c < 8; c++) {
          const r = 4 * nd[b] + 3, col = 4 * nd[c] + 3;
          if (r >= col) A.add(r, col, -(kd * He[b * 8 + c] + Se[b * 8 + c]) * Hs - reg * Me[b * 8 + c]);      // reg: a slight compressibility
        }
      }
      for (let d = 0; d < n; d++) if (fixed[d]) A.zeroRowCol(d);
      return A.factor();
    };
    const X = new Float64Array(n), rhs = new Float64Array(n);
    const N = G.N, snaps = { t: [], p: [], ev: [], uz: [], uzm: [] };
    let jC = 0;
    const nC = node(iC, jC, nz);
    const lw = [];
    let lws = 0;
    for (let d = 0; d < n; d++) if (Fext[d]) { lw.push([d, Fext[d]]); lws += Fext[d]; }
    const record = t => {
      const pc = new Float64Array(N), ev = new Float64Array(N);
      let um = 0;
      for (const [d, w] of lw) um += w * X[d];
      snaps.uzm.push(lws ? um / lws : NaN);
      for (const e of els) {
        const c = G.cell(e.i, e.j, e.k);
        let s = 0, d = 0;
        for (let q = 0; q < 8; q++) { const o = 4 * e.nd[q]; s += X[o + 3]; d += e.divc[3 * q] * X[o] + e.divc[3 * q + 1] * X[o + 1] + e.divc[3 * q + 2] * X[o + 2]; }
        pc[c] = s / 8; ev[c] = d;
      }
      snaps.t.push(t); snaps.p.push(pc); snaps.ev.push(ev); snaps.uz.push(X[4 * nC + 2]);
    };
    const tmin = m.tmin, tmax = Math.max(m.tmax, tmin * 16), SPL = 8;
    const levels = Math.max(1, Math.ceil(Math.log2(tmax / (SPL * tmin) + 1)));
    let t = 0;
    yield 0.02;
    for (let lv = 0; lv < levels; lv++) {
      const dt = tmin * Math.pow(2, lv), A = assemble(dt);
      for (let s = 0; s < SPL; s++) {
        for (let d = 0; d < n; d++) rhs[d] = (d % 4 === 3) ? 0 : Fext[d] * Ls / Hs;
        for (const e of els) for (let b = 0; b < 8; b++) {
          let v = 0;
          for (let p = 0; p < 24; p++) v += e.Ge[p * 8 + b] * X[4 * e.nd[(p / 3) | 0] + p % 3];
          for (let c = 0; c < 8; c++) v += e.Se[b * 8 + c] * X[4 * e.nd[c] + 3];
          rhs[4 * e.nd[b] + 3] -= v;
        }
        for (let d = 0; d < n; d++) if (fixed[d]) rhs[d] = 0;
        A.solve(rhs);
        for (let d = 0; d < n; d++) X[d] = rhs[d] * ((d % 4 === 3) ? Hs : Ls);
        t += dt;
        record(t);
      }
      yield (lv + 1) / levels;
    }
    out.result = { t: Float64Array.from(snaps.t), p: snaps.p, ev: snaps.ev, uz: Float64Array.from(snaps.uz), uzm: Float64Array.from(snaps.uzm), HA, mu, lam };
  }
  /* the unit response at time τ after the step: log-linear interpolation between snapshots */
  function unitAt(M, tau, key, k) {
    const T = M.t, n = T.length;
    if (tau <= T[0]) return M[key][0][k];
    if (tau >= T[n - 1]) return M[key][n - 1][k];
    let lo = 0, hi = n - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (T[m] <= tau) lo = m; else hi = m; }
    const u = Math.log(tau / T[lo]) / Math.log(T[hi] / T[lo]);
    return M[key][lo][k] * (1 - u) + M[key][hi][k] * u;
  }
  function unitWeights(M, tau) {
    const T = M.t, n = T.length;
    if (tau <= T[0]) return [0, 0, 1];
    if (tau >= T[n - 1]) return [n - 1, n - 1, 1];
    let lo = 0, hi = n - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (T[m] <= tau) lo = m; else hi = m; }
    return [lo, hi, 1 - Math.log(tau / T[lo]) / Math.log(T[hi] / T[lo])];
  }

  /* ---------- loading programme ---------- */
  /* load: { levels: [q (Pa)…], rest0, ramp, hold, rest } → piecewise-linear q(t), phases, superposition steps;
     or { kind: 'profile', points: [[t (s), q (Pa)]…] }: any piecewise-linear load (as recorded) */
  function programme(ld) {
    if (ld.kind === 'profile') return profileProg(ld.points);
    const ramp = Math.max(ld.ramp || 0, 1e-9), K = 16;
    const pts = [[0, 0]], phases = [], steps = [];
    let t = 0;
    const flat = d => { if (d > 0) { phases.push({ t0: t, t1: t + d, ramp: false }); t += d; } };
    const rampTo = (qa, qb) => {
      phases.push({ t0: t, t1: t + ramp, ramp: true });
      for (let k = 0; k < K; k++) steps.push({ t: t + (k + 0.5) * ramp / K, dq: (qb - qa) / K });
      pts.push([t, qa], [t + ramp, qb]);
      t += ramp;
    };
    flat(ld.rest0 || 0);
    for (const q of ld.levels) { rampTo(0, q); flat(ld.hold); rampTo(q, 0); flat(ld.rest); }
    pts.push([t, 0]);
    const qAt = tt => {
      for (let k = pts.length - 1; k > 0; k--) if (tt >= pts[k - 1][0]) { const [t0, q0] = pts[k - 1], [t1, q1] = pts[k]; return t1 > t0 ? q0 + (q1 - q0) * Math.min(1, (tt - t0) / (t1 - t0)) : q1; }
      return 0;
    };
    return { phases, steps, tEnd: t, qAt, ramp, K };
  }
  function profileProg(points) {
    const P = (points || []).filter(q => fin(q[0]) && fin(q[1])).sort((x, y) => x[0] - y[0]);
    if (!P.length || P[0][0] > 0) P.unshift([0, 0]);
    // merged points closer than 1 µs; a jump becomes a 1 ms ramp
    const pts = [P[0]];
    for (let k = 1; k < P.length; k++) {
      const [t, q] = P[k], [tl, ql] = pts[pts.length - 1];
      if (t - tl < 1e-6) { if (q !== ql) pts.push([tl + 1e-3, q]); } else pts.push([t, q]);
    }
    const phases = [], steps = [], K = 16, ramps = [];
    for (let k = 1; k < pts.length; k++) {
      const [t0, q0] = pts[k - 1], [t1, q1] = pts[k];
      if (!(t1 > t0)) continue;
      const ramp = q1 !== q0;
      // a flat stretch after a flat stretch is one phase
      const last = phases[phases.length - 1];
      if (!ramp && last && !last.ramp) last.t1 = t1; else phases.push({ t0, t1, ramp, rate: Math.abs(q1 - q0) / (t1 - t0) });
      if (ramp) { ramps.push([t1 - t0, Math.abs(q1 - q0) / (t1 - t0)]); for (let j = 0; j < K; j++) steps.push({ t: t0 + (j + 0.5) * (t1 - t0) / K, dq: (q1 - q0) / K }); }
    }
    // a slow change of a measured load (a relaxation while the load is held) is stepped in time as a hold: what
    // follows a press is fast; the presses alone set the ramp time
    const rmax = Math.max(0, ...ramps.map(r => r[1]));
    for (const ph of phases) if (ph.ramp && ph.rate < 0.05 * rmax) ph.slow = true;
    const fastR = ramps.filter(r => r[1] >= 0.05 * rmax).map(r => r[0]);
    const tEnd = pts[pts.length - 1][0];
    const qAt = tt => {
      for (let k = pts.length - 1; k > 0; k--) if (tt >= pts[k - 1][0]) { const [t0, q0] = pts[k - 1], [t1, q1] = pts[k]; return t1 > t0 ? q0 + (q1 - q0) * Math.min(1, (tt - t0) / (t1 - t0)) : q1; }
      return pts[0][1];
    };
    fastR.sort((x, y) => x - y);
    const ramp = fastR.length ? fastR[Math.floor(fastR.length / 2)] : Math.max(tEnd / 100, 1e-6);
    return { phases, steps, tEnd, qAt, ramp, K, points: pts };
  }
  /* the time steps of the ions: uniform in the ramps, growing geometrically in the holds and rests */
  function schedule(prog, o = {}) {
    const ts = [];
    const nr = o.rampSteps || 12, grow = o.grow || 1.2;
    for (const ph of prog.phases) {
      const T = ph.t1 - ph.t0;
      if (ph.ramp && !ph.slow) { for (let k = 1; k <= nr; k++) ts.push(ph.t0 + T * k / nr); continue; }
      let dt = Math.min(T / 30, Math.max(prog.ramp / 8, T * 1e-4)), t = ph.t0;
      const cap = T / (o.flatMin || 30);
      while (t + dt < ph.t1 - 1e-9 * T) { t += dt; ts.push(t); dt = Math.min(dt * grow, cap); }
      ts.push(ph.t1);
    }
    return ts;
  }

  /* ---------- characteristic scales ---------- */
  function scales(P) {
    const g = P.geom, io = P.ions, el = P.elec, me = P.mech;
    const T = io.T || 298.15, VT = RG * T / FC;
    const lam = me.E * me.nu / ((1 + me.nu) * (1 - 2 * me.nu)), mu = me.E / (2 * (1 + me.nu)), HA = lam + 2 * mu;
    const cv = me.k * HA;
    const one = g.mode === '1d';
    const dr = g.drain || {};
    const three = g.mode === '3d';
    const Dmb = 2 * io.Dp * io.Dm / (io.Dp + io.Dm);
    const sigma = FC * FC * io.phi0 * io.c0 * (io.Dp + io.Dm) / (RG * T);   // neutral gel, both ions at c0
    const lamD = Math.sqrt((el.epsr || 15) * EPS0 * RG * T / (2 * FC * FC * io.c0 * io.phi0));   // in the gel: the space charge is F φ Σ z c
    let ell, Lc, tCharge;
    if (three) {
      // in-plane: the liquid leaves around the indenter (top surface), at the free edges or through porous electrodes
      const ends = g.eType === 'ends', padL = ends ? 0 : Math.min(g.padL, g.Lx * 0.45), x0 = g.x0;
      const paths = [];
      if (dr.free || dr.top) paths.push(Math.min(g.a, g.H));
      if (dr.side) paths.push(Math.max(g.a, Math.min(g.W / 2, ends ? Infinity : Math.min(x0, g.Lx - x0))));
      if (dr.bottom) paths.push(Math.max(g.a, Math.min(Math.abs(x0 - padL), Math.abs(g.Lx - padL - x0))));
      ell = paths.length ? Math.min(...paths) : NaN;
      Lc = g.Lx - 2 * padL;                          // the gap between the electrodes
      const Ae = ends ? g.W * g.H : g.W * padL;
      tCharge = el.Cdl > 0 ? el.Cdl * Ae * Lc / (2 * sigma * g.W * g.H) : NaN;
    } else {
      ell = one ? (dr.top && dr.bottom ? g.L / 2 : dr.top || dr.bottom ? g.L : NaN) : (dr.side ? Math.min(g.R, Math.max(g.a, g.L)) : dr.free ? g.L : NaN);
      Lc = g.L;
      tCharge = el.Cdl > 0 ? el.Cdl * g.L / (2 * sigma) : NaN;
    }
    return { HA, cv, ell, tPoro: ell > 0 && cv > 0 ? ell * ell / cv : NaN, tDiff: Lc * Lc / (Math.PI * Math.PI * Dmb), Dmb, sigma, Lc,
      tCharge, tLeak: el.rp > 0 && fin(el.rp) && el.Cdl > 0 ? el.rp * el.Cdl : NaN,
      lamD, ratio: Lc / lamD, VT };
  }

  /* ---------- the simulation ---------- */
  const bern = x => { const a = Math.abs(x); if (a < 1e-5) return 1 - x / 2 + x * x / 12; if (x > 700) return x * Math.exp(-x); return x / Math.expm1(x); };
  /* Scharfetter–Gummel flux from P to Q (per unit area): drift velocity v (m/s, along P→Q), conc. cP, cQ */
  const sg = (phD, D, d, v, cP, cQ) => { const pe = v * d / D; return phD / d * (bern(-pe) * cP - bern(pe) * cQ); };

  /* P: { geom: { mode '1d'|'2d', R, L, a, Ret, Reb, nr, nz, bonded, drain: { side, free, top, bottom } },
          mech: { E, nu, k }, load: { kind 'cycles'|'gradient', levels (Pa), rest0, ramp, hold, rest },
          ions: { c0 (mol m⁻³), cF (mol m⁻³ of liquid), zF (−1, 0, 1), Dp, Dm, Op, Om (m³ mol⁻¹), hp, hm, phi0, T },
          coupling: { flow, baro, compact },
          elec: { model 'thin'|'pnp', Cdl (F m⁻²), rp (Ω m², Infinity: blocking), sc (V per decade), scIon '+'|'−',
                  sp (V Pa⁻¹), kC (Pa⁻¹), U0 (V), pSide 'both'|'top' (the electrodes whose sp and kC act), Rin (Ω),
                  epsr, ratio (L/λ_D used by pnp) }, num: { rampSteps, grow } } */
  function create(P) {
    const g = P.geom, io = P.ions, el = P.elec, cp = P.coupling || {};
    const pnp = el.model === 'pnp', one = g.mode === '1d', three = g.mode === '3d';
    if (three && pnp) throw new Error('the in-plane cell is computed with thin double layers only');
    if (three && P.load.kind === 'gradient') throw new Error('the in-plane cell is loaded by the indenter only');
    const T = io.T || 298.15, VT = RG * T / FC, c0 = io.c0;
    const sc0 = scales(P);
    const lamUse = pnp ? g.L / (el.ratio || 20) : sc0.lamD;
    const eps = pnp ? lamUse * lamUse * 2 * FC * FC * c0 * io.phi0 / (RG * T) : (el.epsr || 15) * EPS0;
    const R = g.R, Ret = one ? R : Math.min(g.Ret ?? R, R), Reb = one ? R : Math.min(g.Reb ?? R, R), a = one ? R : Math.min(g.a ?? R, R);
    const padL = three && g.eType !== 'ends' ? Math.min(g.padL, g.Lx * 0.45) : 0;
    const G = three ? makeGrid3({ Lx: g.Lx, W: g.W, H: g.H, nx: g.nx, ny: g.ny, nz: g.nz, xBreaks: padL ? [padL, g.Lx - padL] : [] })
      : makeGrid({ R, L: g.L, nr: one ? 1 : g.nr, nz: g.nz, h1: pnp ? lamUse / 3 : 0 });
    const N = G.N, m = pnp ? 3 : 2, nX = m * N;
    const drain = three ? { side: !!(g.drain && g.drain.side), free: !!(g.drain && g.drain.free), top: !!(g.drain && g.drain.top), bottom: !!(g.drain && g.drain.bottom) } : one ? { side: false, free: false, top: !!(g.drain && g.drain.top), bottom: !!(g.drain && g.drain.bottom) } : { side: !!(g.drain && g.drain.side), free: !!(g.drain && g.drain.free), top: !!(g.drain && g.drain.top), bottom: !!(g.drain && g.drain.bottom) };
    const prog = programme(P.load);
    const gradient = P.load.kind === 'gradient';
    const needMech = !gradient && (cp.flow || cp.baro || cp.compact);
    const kD = cp.flow && !gradient ? P.mech.k : 0;
    // ions: the co-ion (same sign as the fixed charge, or the anion in a neutral gel) and the counter-ion
    const zF = io.cF > 0 ? (io.zF || 0) : 0, cF0 = zF ? io.cF / c0 : 0;
    const zco = zF > 0 ? 1 : -1, zct = -zco;
    const ionOf = z => (z > 0 ? { D: io.Dp, O: cp.baro ? io.Op : 0, h: cp.flow ? io.hp : 1 } : { D: io.Dm, O: cp.baro ? io.Om : 0, h: cp.flow ? io.hm : 1 });
    const CO = ionOf(zco), CT = ionOf(zct), PL = ionOf(1), MI = ionOf(-1);
    const phi0 = io.phi0, Cdl = el.Cdl, invRp = fin(el.rp) && el.rp > 0 ? 1 / el.rp : 0;
    const sc = invRp ? (el.sc || 0) : 0, sp = invRp ? (el.sp || 0) : 0, Rin = el.Rin > 0 ? el.Rin : Infinity;
    const kC = el.kC || 0, U0 = el.U0 || 0;      // C_dl = C₀(1 + k_C p); potential across the double layer at rest from zero charge
    const pTop = el.pSide === 'top';             // the pressure acts on the pressed (top) electrode only
    // boundary faces: electrode (1 top, 2 bottom), drained (liquid can leave)
    const nB = G.bP.length, bE = new Int8Array(nB), bDr = new Uint8Array(nB);
    if (three) {
      // in-plane: the right electrode (x = Lx side) floats at V, the left one is the reference; V = right − left
      const ends = g.eType === 'ends', tol = 1e-9 * g.Lx, a3 = g.a, x0 = g.x0;
      for (let b = 0; b < nB; b++) {
        const k = G.bK[b], X = G.bX[b], Y = G.bY[b];
        if (ends) { if (k === 'end1') bE[b] = 1; if (k === 'end0') bE[b] = 2; }
        else if (k === 'bottom') { if (X >= g.Lx - padL - tol) bE[b] = 1; else if (X <= padL + tol) bE[b] = 2; }
        if (bE[b]) bDr[b] = drain.bottom ? 1 : 0;
        else if (k === 'top') bDr[b] = ((X - x0) * (X - x0) + Y * Y <= a3 * a3 ? drain.top : drain.free) ? 1 : 0;
        else if (k === 'side' || k === 'end0' || k === 'end1') bDr[b] = drain.side ? 1 : 0;
      }
    }
    for (let b = 0; b < nB && !three; b++) {
      const k = G.bK[b], rr = G.bR[b];
      if (k === 'top' && rr < Ret) bE[b] = 1;
      if (k === 'bottom' && rr < Reb) bE[b] = 2;
      if (k === 'side') bDr[b] = drain.side ? 1 : 0;
      else if (bE[b]) bDr[b] = (bE[b] === 1 ? drain.top : drain.bottom) ? 1 : 0;
      else bDr[b] = drain.free ? 1 : 0;
      if (one && k === 'side') bDr[b] = 0;
    }
    const topB = [], topCells = [];
    for (let b = 0; b < nB; b++) if (bE[b] === 1) { topB.push(b); topCells.push(G.bP[b]); }
    const volTop = topCells.reduce((s, k) => s + G.vol[k], 0);
    // colours for the Jacobian
    const byColor = Array.from({ length: G.ncolor || 5 }, () => []);
    for (let k = 0; k < N; k++) byColor[G.color[k]].push(k);
    const stencil = Array.from({ length: N }, (_, k) => [k, ...G.nb[k]]);
    const kb = m * G.nf + m - 1;

    // state
    const st = { t: 0, x: new Float64Array(nX), V: 0, Q: 0, xdl: new Float64Array(nB), phi: new Float64Array(N).fill(phi0), p: new Float64Array(N) };
    const cct0 = 1 + cF0;
    const cp0 = zco > 0 ? 1 : cct0, cm0 = zco > 0 ? cct0 : 1;
    for (let k = 0; k < N; k++) {
      if (pnp) { st.x[3 * k] = cp0; st.x[3 * k + 1] = cm0; }
      else st.x[2 * k] = 1;
    }
    if (P.init) P.init(st, G, { cp0, cm0, zco });            // tests: an initial profile
    const out = { t: [0], V: [0], q: [0], snaps: [Float32Array.from(st.x)], phiSnaps: [Float32Array.from(st.phi)], xdl: [Float32Array.from(st.xdl)], iters: [0] };

    // mechanics
    // P.mechM: the response to a unit load computed beforehand for this mesh and these properties (the fits run the
    // ions many times with the same mechanics)
    let M = needMech && P.mechM ? P.mechM : null;
    const mechJob = { result: null };
    const tminM = Math.min(prog.ramp / (2 * prog.K), prog.tEnd / 1e5);
    const mechArgs = (tmin, tmax) => (three ? { E: P.mech.E, nu: P.mech.nu, k: P.mech.k, a: g.a, x0: g.x0, bonded: !!g.bonded, eType: g.eType, padL, drain, tmin, tmax }
      : { E: P.mech.E, nu: P.mech.nu, k: P.mech.k, a, bonded: !!g.bonded, confined: one, drain, Ret, Reb, tmin, tmax });
    const mechGen = !needMech || M ? null : three ? mechUnit3(G, mechArgs(tminM, prog.tEnd * 1.05), mechJob) : mechUnit(G, mechArgs(tminM, prog.tEnd * 1.05), mechJob);

    const pBuf = new Float64Array(N), eBuf = new Float64Array(N);
    function mechAt(t, P_, E_) {
      P_.fill(0); E_.fill(0);
      if (gradient) { const q = prog.qAt(t), z0 = G.zc[0], z1 = G.zc[G.nz - 1]; for (let k = 0; k < N; k++) P_[k] = q * (z1 - G.zc[G.cj[k]]) / (z1 - z0); return; }
      if (!M) return;
      for (const s of prog.steps) {
        const tau = t - s.t;
        if (tau <= 0) continue;
        const [lo, hi, u] = unitWeights(M, tau), pl = M.p[lo], ph = M.p[hi], el_ = M.ev[lo], eh = M.ev[hi];
        for (let k = 0; k < N; k++) { P_[k] += s.dq * (pl[k] * u + ph[k] * (1 - u)); E_[k] += s.dq * (el_[k] * u + eh[k] * (1 - u)); }
      }
    }
    // the fixed data of one time step: pressure, liquid fraction, Darcy fluxes, fixed charge
    function stepData(t, dt) {
      mechAt(t, pBuf, eBuf);
      const p = Float64Array.from(pBuf), phi = new Float64Array(N), cf = new Float64Array(N), divw = new Float64Array(N);
      const nF = G.fP.length, wI = new Float64Array(nF), dpI = new Float64Array(nF), wB = new Float64Array(nB);
      for (let f = 0; f < nF; f++) {
        const P_ = G.fP[f], Q = G.fQ[f], dp = p[Q] - p[P_];
        dpI[f] = cp.baro || gradient ? dp : 0;
        if (kD) { wI[f] = -kD * dp / G.fD[f]; divw[P_] += wI[f] * G.fA[f]; divw[Q] -= wI[f] * G.fA[f]; }
      }
      if (kD) for (let b = 0; b < nB; b++) if (bDr[b]) { const P_ = G.bP[b]; wB[b] = kD * p[P_] / G.bH[b]; divw[P_] += wB[b] * G.bA[b]; }
      // the liquid fraction: the liquid balance of each cell when the liquid flows (it then conserves the ions exactly),
      // else the volumetric strain of the network; the fixed charges stay with the network
      for (let k = 0; k < N; k++) {
        phi[k] = kD ? st.phi[k] - dt * divw[k] / G.vol[k] : cp.compact && !gradient ? 1 - (1 - phi0) / (1 + eBuf[k]) : phi0;
        cf[k] = cF0 * phi0 / phi[k];
      }
      return { t, dt, p, pn: st.p, phi, cf, divw, wI, dpI, wB, phin: st.phi, xn: st.x, xdl: st.xdl, Qt: st.Q - dt * st.V * VT / Rin, gs: FC * c0 * volTop / dt, qs: Math.max(1e-30, eps * VT * topB.reduce((s, b) => s + G.bA[b] / G.bH[b], 0)) };
    }
    /* the current density (A m⁻²) from the gel into an electrode, thin double layers */
    function elecJ(b, x, Vt, S) {
      const P_ = G.bP[b], aa = x[2 * P_], bb = aa + S.cf[P_];
      const cpl = zco > 0 ? aa : bb, cmi = zco > 0 ? bb : aa;
      const sig = FC * FC * S.phi[P_] * c0 * (io.Dp * cpl + io.Dm * cmi) / (RG * T), gh = sig / G.bH[b];
      // the charge on the solution side is C(p)(x − U0) with x = ψ − φ_metal; its change over the step plus the leak
      const pOn = !pTop || bE[b] === 1, kCb = pOn ? kC : 0;
      const C1 = Cdl * (1 + kCb * S.p[P_]), Cn = Cdl * (1 + kCb * S.pn[P_]);
      const y = C1 / S.dt + invRp;
      let Ec = 0;
      if (sc) { const cs = el.scIon === '+' ? cpl : cmi, cs0 = el.scIon === '+' ? cp0 : cm0; Ec += sc * Math.log10(Math.max(cs, 1e-12) / cs0); }
      if (sp && pOn) Ec += sp * S.p[P_];
      const bt = (C1 * U0 + Cn * (S.xdl[b] - U0)) / S.dt - Ec * invRp;
      const Vm = bE[b] === 1 ? Vt * VT : 0;
      return { j: (gh * y * (x[2 * P_ + 1] * VT - Vm) - gh * bt) / (gh + y), gh, y, bt, Vm };
    }
    function residEN(x, Vt, R_, S) {
      R_.fill(0);
      const { phi, cf, wI, dpI } = S, nF = G.fP.length, RT = RG * T;
      for (let f = 0; f < nF; f++) {
        const P_ = G.fP[f], Q = G.fQ[f], A = G.fA[f], d = G.fD[f], phf = 0.5 * (phi[P_] + phi[Q]);
        const aP = x[2 * P_], aQ = x[2 * Q], dps = x[2 * Q + 1] - x[2 * P_ + 1], dpr = dpI[f] / RT, w = wI[f];
        const vco = CO.h * w / phf - CO.D * (zco * dps + CO.O * dpr) / d, vct = CT.h * w / phf - CT.D * (zct * dps + CT.O * dpr) / d;
        const Nco = sg(phf * CO.D, CO.D, d, vco, aP, aQ), Nct = sg(phf * CT.D, CT.D, d, vct, aP + cf[P_], aQ + cf[Q]);
        R_[2 * P_] += Nco * A; R_[2 * Q] -= Nco * A;
        const cu = (zco * Nco + zct * Nct) * A;
        R_[2 * P_ + 1] += cu; R_[2 * Q + 1] -= cu;
      }
      let Itop = 0;
      for (let b = 0; b < nB; b++) {
        const P_ = G.bP[b], A = G.bA[b];
        if (S.wB[b]) { const wo = S.wB[b]; R_[2 * P_] += CO.h * wo * (wo > 0 ? x[2 * P_] : 1) * A; }
        if (bE[b]) {
          const { j } = elecJ(b, x, Vt, S), jt = j / (FC * c0);
          R_[2 * P_ + 1] += jt * A; R_[2 * P_] += zco * jt * A / 2;
          if (bE[b] === 1) Itop += j * A;
        }
      }
      for (let k = 0; k < N; k++) {
        const s = S.dt / G.vol[k];
        R_[2 * k] = phi[k] * x[2 * k] - S.phin[k] * S.xn[2 * k] + s * R_[2 * k];
        R_[2 * k + 1] = s * R_[2 * k + 1];
      }
      return (Itop - Vt * VT / Rin) / S.gs;
    }
    function gEN(x, Vt, S) { let I = 0; for (const b of topB) I += elecJ(b, x, Vt, S).j * G.bA[b]; return (I - Vt * VT / Rin) / S.gs; }
    const lam2 = eps * RG * T / (FC * FC * c0);
    function residPNP(x, Vt, R_, S) {
      R_.fill(0);
      const { phi, cf, wI, dpI } = S, nF = G.fP.length, RT = RG * T;
      for (let f = 0; f < nF; f++) {
        const P_ = G.fP[f], Q = G.fQ[f], A = G.fA[f], d = G.fD[f], phf = 0.5 * (phi[P_] + phi[Q]);
        const dps = x[3 * Q + 2] - x[3 * P_ + 2], dpr = dpI[f] / RT, w = wI[f];
        const vp = PL.h * w / phf - PL.D * (dps + PL.O * dpr) / d, vm = MI.h * w / phf - MI.D * (-dps + MI.O * dpr) / d;
        const Np = sg(phf * PL.D, PL.D, d, vp, x[3 * P_], x[3 * Q]), Nm = sg(phf * MI.D, MI.D, d, vm, x[3 * P_ + 1], x[3 * Q + 1]);
        R_[3 * P_] += Np * A; R_[3 * Q] -= Np * A; R_[3 * P_ + 1] += Nm * A; R_[3 * Q + 1] -= Nm * A;
        const pf = lam2 * A * (x[3 * P_ + 2] - x[3 * Q + 2]) / d;
        R_[3 * P_ + 2] += pf; R_[3 * Q + 2] -= pf;
      }
      let Q = 0;
      for (let b = 0; b < nB; b++) {
        const P_ = G.bP[b], A = G.bA[b];
        if (S.wB[b]) { const wo = S.wB[b], ic = zco > 0 ? 0 : 1, Nn = CO.h * wo * (wo > 0 ? x[3 * P_ + ic] : 1) * A; R_[3 * P_] += Nn; R_[3 * P_ + 1] += Nn; }   // neutral salt leaves with the liquid
        if (bE[b]) {
          const Vm = bE[b] === 1 ? Vt : 0;
          R_[3 * P_ + 2] += lam2 * A * (x[3 * P_ + 2] - Vm) / G.bH[b];
          if (bE[b] === 1) Q += eps * A * (Vm - x[3 * P_ + 2]) * VT / G.bH[b];
        }
      }
      for (let k = 0; k < N; k++) {
        const s = S.dt / G.vol[k], c1 = x[3 * k], c2 = x[3 * k + 1];
        R_[3 * k] = phi[k] * c1 - S.phin[k] * S.xn[3 * k] + s * R_[3 * k];
        R_[3 * k + 1] = phi[k] * c2 - S.phin[k] * S.xn[3 * k + 1] + s * R_[3 * k + 1];
        R_[3 * k + 2] = R_[3 * k + 2] / G.vol[k] - phi[k] * (c1 - c2 + zF * cf[k]);
      }
      return (Q - S.Qt) / S.qs;
    }
    function gPNP(x, Vt, S) { let Q = 0; for (const b of topB) { const P_ = G.bP[b]; Q += eps * G.bA[b] * (Vt - x[3 * P_ + 2]) * VT / G.bH[b]; } return (Q - S.Qt) / S.qs; }
    const resid = pnp ? residPNP : residEN, gOnly = pnp ? gPNP : gEN;
    const isC = i => (i % m) !== m - 1;            // concentration slots; the last slot of each cell is ψ
    const hOf = (i, v) => (isC(i) ? 1e-7 * Math.max(Math.abs(v), 1e-4) : 1e-7 * Math.max(Math.abs(v), 1));

    /* Newton on one step; returns the number of iterations, or −1 */
    const F0 = new Float64Array(nX), F1 = new Float64Array(nX), xp = new Float64Array(nX), bcol = new Float64Array(nX), XF = new Float64Array(nX);
    /* the factored Jacobian is kept while it still converges quickly (a chord iteration): it is rebuilt when the step
       changes by more than 30 %, when an iteration gains less than a factor 4, or after 6 iterations with it */
    let jc = null;
    function newton(S) {
      const x = Float64Array.from(st.x);
      let Vt = st.V, J = jc && Math.abs(S.dt / jc.dt - 1) < 0.3 ? jc.J : null, uses = 0, prev = Infinity;
      for (let it = 1; it <= 30; it++) {
        const g0 = resid(x, Vt, F0, S);
        if (!J) {
        J = new Band(nX, kb, kb); uses = 0;
        for (let col = 0; col < byColor.length; col++) for (let s = 0; s < m; s++) {
          const cells = byColor[col];
          if (!cells.length) continue;
          xp.set(x);
          for (const k of cells) { const i = m * k + s; xp[i] += hOf(i, x[i]); }
          resid(xp, Vt, F1, S);
          for (const k of cells) {
            const i = m * k + s, h = xp[i] - x[i];
            for (const q of stencil[k]) for (let e = 0; e < m; e++) { const r = m * q + e, v = (F1[r] - F0[r]) / h; if (v !== 0) J.add(r, i, v); }
          }
        }
        J.factor(); jc = { J, dt: S.dt };
        }
        uses++;
        const hV = 1e-7 * Math.max(1, Math.abs(Vt));
        const gV = resid(x, Vt + hV, F1, S);
        for (let r = 0; r < nX; r++) bcol[r] = (F1[r] - F0[r]) / hV;
        const dg = (gV - g0) / hV;
        const crow = [];
        for (const k of topCells) for (let s = 0; s < m; s++) {
          const i = m * k + s, old = x[i], h = hOf(i, old);
          x[i] = old + h; const gp = gOnly(x, Vt, S); x[i] = old;
          const v = (gp - g0) / h;
          if (v !== 0) crow.push([i, v]);
        }
        XF.set(F0); J.solve(XF); J.solve(bcol);
        let cXF = 0, cXB = 0;
        for (const [i, v] of crow) { cXF += v * XF[i]; cXB += v * bcol[i]; }
        const den = dg - cXB;
        const dV = Math.abs(den) > 0 ? (-g0 + cXF) / den : 0;
        let lamb = 1, err = Math.abs(dV);
        for (let i = 0; i < nX; i++) {
          const dx = -XF[i] - bcol[i] * dV;
          if (!fin(dx)) { jc = null; return -1; }
          if (isC(i)) { if (x[i] + dx < 0.2 * x[i]) lamb = Math.min(lamb, 0.8 * x[i] / -dx); err = Math.max(err, Math.abs(dx) / Math.max(x[i], 1e-6)); }
          else { if (Math.abs(dx) > 3) lamb = Math.min(lamb, 3 / Math.abs(dx)); err = Math.max(err, Math.abs(dx)); }
          XF[i] = dx;
        }
        if (Math.abs(dV) > 3) lamb = Math.min(lamb, 3 / Math.abs(dV));
        for (let i = 0; i < nX; i++) x[i] += lamb * XF[i];
        Vt += lamb * dV;
        if (lamb === 1 && err < 1e-10) { S.x = x; S.V = Vt; return it; }
        if (lamb < 1 || err > 0.25 * prev || uses >= 6) J = null;          // rebuild the Jacobian at the next iteration
        prev = err;
      }
      jc = null;
      return -1;
    }
    function accept(S) {
      st.x = S.x; st.V = S.V; st.t = S.t; st.phi = S.phi; st.p = S.p;
      if (pnp) st.Q = S.Qt;
      else {
        const nx = new Float64Array(nB);
        for (let b = 0; b < nB; b++) if (bE[b]) { const E = elecJ(b, S.x, S.V, S); nx[b] = (E.gh * (S.x[2 * G.bP[b] + 1] * VT - E.Vm) + E.bt) / (E.gh + E.y); }
        st.xdl = nx;
      }
      out.t.push(S.t); out.V.push(st.V * VT); out.q.push(prog.qAt(S.t)); out.snaps.push(Float32Array.from(st.x)); out.phiSnaps.push(Float32Array.from(st.phi)); out.xdl.push(Float32Array.from(st.xdl)); out.iters.push(S.iters);
    }
    const times = schedule(prog, P.num || {});
    let ti = 0, stage = mechGen ? 'mech' : 'ions', mechProg = 0, failed = null;
    /* run for about budget ms; returns { done, frac } */
    function run(budget = 30) {
      const t0 = Date.now();
      while (Date.now() - t0 < budget) {
        if (stage === 'mech') {
          const r = mechGen.next();
          if (r.done) { M = mechJob.result; stage = 'ions'; } else mechProg = r.value;
          continue;
        }
        if (stage !== 'ions') break;
        if (ti >= times.length) { stage = 'done'; break; }
        let target = times[ti], tries = 0;
        while (true) {
          const dt = target - st.t, S = stepData(target, dt);
          const it = newton(S);
          if (it > 0) { S.iters = it; accept(S); break; }
          if (++tries > 12) { failed = `the solver did not converge at t = ${target.toPrecision(4)} s`; stage = 'failed'; break; }
          target = st.t + dt / 4;                 // a shorter step, then the scheduled one again
        }
        if (stage === 'failed') break;
        if (st.t >= times[ti] - 1e-12 * Math.max(1, times[ti])) ti++;
      }
      const fm = mechGen ? 0.25 : 0;
      const frac = stage === 'mech' ? fm * mechProg : stage === 'done' ? 1 : fm + (1 - fm) * (ti / times.length);
      return { done: stage === 'done' || stage === 'failed', frac, stage, failed };
    }
    /* the fields of a stored step: concentrations (mol m⁻³), potential (V), pressure (Pa), liquid fraction, space charge (C m⁻³) */
    function fields(s) {
      const x = out.snaps[s], t = out.t[s], cpl = new Float64Array(N), cmi = new Float64Array(N), psi = new Float64Array(N), rho = new Float64Array(N);
      const p = new Float64Array(N), e = new Float64Array(N);
      mechAt(t, p, e);
      const phi = Float64Array.from(out.phiSnaps[s]);
      for (let k = 0; k < N; k++) {
        const cf = cF0 * phi0 / phi[k];
        if (pnp) { cpl[k] = x[3 * k] * c0; cmi[k] = x[3 * k + 1] * c0; psi[k] = x[3 * k + 2] * VT; }
        else { const aa = x[2 * k], bb = aa + cf; cpl[k] = (zco > 0 ? aa : bb) * c0; cmi[k] = (zco > 0 ? bb : aa) * c0; psi[k] = x[2 * k + 1] * VT; }
        rho[k] = FC * phi[k] * (cpl[k] - cmi[k] + zF * cf * c0);
      }
      return { t, cp: cpl, cm: cmi, psi, p, phi, rho, ev: e, V: out.V[s], q: out.q[s] };
    }
    /* the mechanics alone over a chosen range of times (the fits: from undrained to drained), as a generator */
    function unitRange(tmin, tmax) {
      const job = { result: null };
      return { job, gen: three ? mechUnit3(G, mechArgs(tmin, tmax), job) : mechUnit(G, mechArgs(tmin, tmax), job) };
    }
    return { P, G, prog, times, out, run, fields, scales: { ...sc0, lamUse, eps }, st, mech: () => M, unitRange, needMech, pnp, m, zco, cF0, c0, uzAt: t => { if (!M) return NaN; let u = 0; for (const s of prog.steps) { const tau = t - s.t; if (tau > 0) { const [lo, hi, w] = unitWeights(M, tau); u += s.dq * (M.uz[lo] * w + M.uz[hi] * (1 - w)); } } return u; } };
  }

  /* a response to a unit load computed with (E₀, k₀) gives the one of (E, k) at the same Poisson's ratio: displacements
     and strains scale as E₀/E, the pressure does not change, and the time scales as 1/(k E) (the consolidation
     coefficient) */
  function rescaleUnit(M, E0, k0, E, k) {
    const ft = (k0 * E0) / (k * E), fu = E0 / E;
    const sc = arr => arr.map(a => { const b = new Float64Array(a.length); for (let i = 0; i < a.length; i++) b[i] = a[i] * fu; return b; });
    return { ...M, t: Float64Array.from(M.t, v => v * ft), ev: fu === 1 ? M.ev : sc(M.ev), uz: Float64Array.from(M.uz, v => v * fu), uzm: M.uzm ? Float64Array.from(M.uzm, v => v * fu) : M.uzm, HA: M.HA / fu, mu: M.mu / fu, lam: M.lam / fu };
  }
  return { Band, SymBand, grading, makeGrid, makeGrid3, edgesPW, mechUnit, mechUnit3, unitAt, unitWeights, rescaleUnit, programme, profileProg, schedule, scales, create, FC, RG, EPS0, bern };
})();
export { PzSim };
