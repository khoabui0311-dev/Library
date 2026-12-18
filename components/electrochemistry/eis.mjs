// KPA-EIS-01: impedance spectroscopy - equivalent circuits from a string (R, C, L, CPE/Q, W, Wo, Ws; series "-",
// parallel p(a,b)), complex non-linear least-squares fit with multi-start Levenberg-Marquardt and standard errors,
// high-frequency intercept, arc finder, cable inductance, membrane resistance by several methods, Bode data.
// Ported from Thuan PHAM, electrochemical-analysis V3 / piezoionic-analysis-simulation V3 (module Memb, EIS part,
// and the UI functions PRESET_ROLES and guessRoles). Used with the author's permission, confirmed to the repository
// owner; no open-source license is asserted. Block VERBATIM 1 is copied unchanged from
// sources/thuan-electrochemistry/modules/Memb.mjs (start of the module up to the geometry section); block VERBATIM 2
// is copied from piezoionic-analysis-simulation V3.html with the "Memb." prefix removed. The rest is a KPA wrapper.
//
// Data convention (as in the source): a spectrum is {f (Hz), x = Z' (ohm), y = -Z'' (ohm, positive for capacitive
// behaviour)}. Use spectrum(f, zRe, zIm) to build one from Z' and Z''. zCircuit returns [Z', Z''].

/* ---------- VERBATIM 1: Thuan PHAM, module Memb (EIS part) ---------- */
'use strict';
const RG = 8.314462618, KB = 8.617333262e-5, TK = 273.15;
const fin = Number.isFinite;
const sum = a => a.reduce((s, v) => s + v, 0);
const mean = a => (a.length ? sum(a) / a.length : NaN);
const sd = a => { if (a.length < 2) return NaN; const m = mean(a); return Math.sqrt(sum(a.map(v => (v - m) ** 2)) / (a.length - 1)); };
const median = a => { if (!a.length) return NaN; const s = a.slice().sort((p, q) => p - q), h = s.length >> 1; return s.length % 2 ? s[h] : (s[h - 1] + s[h]) / 2; };

/* ---------- equivalent circuits ----------
   RQ_Q: Rs + (Rb ‖ CPE_b) + CPE_dl   (bulk arc then the blocking-electrode spike)
   R_Q : R + CPE_dl                     (no arc in the frequency range: conductive membranes)
   an inductance L (H) in series can be added (cables) */
function cpe(Q, n, w) { const m = 1 / (Q * w ** n), th = n * Math.PI / 2; return [m * Math.cos(th), -m * Math.sin(th)]; }
function rq(R, Q, n, w) {
  const a = R * Q * w ** n, th = n * Math.PI / 2, dr = 1 + a * Math.cos(th), di = a * Math.sin(th), d = dr * dr + di * di;
  return [R * dr / d, -R * di / d];
}
/* Z (Ω) of a model at frequency f (Hz): [Z′, Z″] */
function zOf(model, p, f) {
  const w = 2 * Math.PI * f;
  let re = 0, im = 0;
  if (model === 'RQ_Q') {
    const a = rq(p.Rb, p.Qb, p.nb, w), b = cpe(p.Qdl, p.ndl, w);
    re = p.Rs + a[0] + b[0]; im = a[1] + b[1];
  } else {
    const b = cpe(p.Qdl, p.ndl, w);
    re = p.R + b[0]; im = b[1];
  }
  if (p.L) im += w * p.L;
  return [re, im];
}
/* a synthetic spectrum (examples and tests): f from fHi to fLo, ppd points per decade, relative noise */
function synth(model, p, o = {}) {
  const fHi = o.fHi ?? 1e6, fLo = o.fLo ?? 1, ppd = o.ppd ?? 10;
  let seed = o.seed ?? 1;
  const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  const gauss = () => Math.sqrt(-2 * Math.log(rnd() + 1e-12)) * Math.cos(2 * Math.PI * rnd());
  const nDec = Math.log10(fHi / fLo), n = Math.round(nDec * ppd) + 1;
  const f = [], x = [], y = [];
  for (let k = 0; k < n; k++) {
    const fk = fHi * 10 ** (-k / ppd);
    const [re, im] = zOf(model, p, fk);
    const mod = Math.hypot(re, im), e = o.noise || 0;
    f.push(fk); x.push(re + e * mod * gauss()); y.push(-im + e * mod * gauss());
  }
  return { f, x, y };
}

/* ---------- small fitting tools ---------- */
/* weighted straight line y = c + m x, with standard errors */
function linfit(x, y, w) {
  const n = x.length;
  if (n < 2) return null;
  const W = w || x.map(() => 1);
  let sw = 0, sx = 0, sy = 0;
  for (let i = 0; i < n; i++) { sw += W[i]; sx += W[i] * x[i]; sy += W[i] * y[i]; }
  const mx = sx / sw, my = sy / sw;
  let sxx = 0, sxy = 0, syy = 0;
  for (let i = 0; i < n; i++) { const dx = x[i] - mx, dy = y[i] - my; sxx += W[i] * dx * dx; sxy += W[i] * dx * dy; syy += W[i] * dy * dy; }
  if (!(sxx > 0)) return null;
  const m = sxy / sxx, c = my - m * mx;
  let ssr = 0;
  for (let i = 0; i < n; i++) ssr += W[i] * (y[i] - c - m * x[i]) ** 2;
  // relative weights: the standard errors do not depend on their scale
  const dof = n - 2, s2 = dof > 0 ? ssr / dof : NaN;
  const seM = Math.sqrt(s2 / sxx), seC = Math.sqrt(s2 * (1 / sw + mx * mx / sxx));
  return { m, c, seM, seC, r2: syy > 0 ? 1 - ssr / syy : 1, ssr, n };
}
/* algebraic (Kåsa) circle fit through points: centre (xc, yc), radius r */
function circle(xs, ys) {
  const n = xs.length;
  if (n < 3) return null;
  const mx = mean(xs), my = mean(ys);
  let suu = 0, svv = 0, suv = 0, suuu = 0, svvv = 0, suvv = 0, svuu = 0;
  for (let i = 0; i < n; i++) {
    const u = xs[i] - mx, v = ys[i] - my;
    suu += u * u; svv += v * v; suv += u * v; suuu += u ** 3; svvv += v ** 3; suvv += u * v * v; svuu += v * u * u;
  }
  const det = suu * svv - suv * suv;
  if (!(Math.abs(det) > 0)) return null;
  const a = (suuu + suvv) / 2, b = (svvv + svuu) / 2;
  const uc = (a * svv - b * suv) / det, vc = (b * suu - a * suv) / det;
  const r = Math.sqrt(uc * uc + vc * vc + (suu + svv) / n);
  let res = 0;
  for (let i = 0; i < n; i++) res += (Math.hypot(xs[i] - mx - uc, ys[i] - my - vc) - r) ** 2;
  return { xc: uc + mx, yc: vc + my, r, rms: Math.sqrt(res / n) };
}
/* Levenberg–Marquardt on a residual function; numeric Jacobian. Returns p, ssr, covariance (s² (JᵀJ)⁻¹) */
function lm(fun, p0, o = {}) {
  let p = p0.slice(), r = fun(p), ssr = sum(r.map(v => v * v)), lam = 1e-3;
  const np = p.length, iters = o.iters || 200;
  const jac = q => {
    const J = [];
    for (let k = 0; k < np; k++) {
      const h = 1e-6 * Math.max(1, Math.abs(q[k])), qq = q.slice(); qq[k] += h;
      const r2 = fun(qq);
      J.push(r2.map((v, i) => (v - r[i]) / h));
    }
    return J;    // J[k][i]
  };
  let J = jac(p);
  for (let it = 0; it < iters; it++) {
    const A = [], g = [];
    for (let a = 0; a < np; a++) {
      A.push([]);
      g.push(sum(J[a].map((v, i) => v * r[i])));
      for (let b = 0; b < np; b++) A[a].push(sum(J[a].map((v, i) => v * J[b][i])));
    }
    let improved = false;
    for (let tries = 0; tries < 12; tries++) {
      const M = A.map((row, a) => row.map((v, b) => (a === b ? v * (1 + lam) + 1e-12 : v)));
      const d = solve(M, g.map(v => -v));
      if (!d) { lam *= 10; continue; }
      const pn = p.map((v, k) => v + d[k]);
      const rn = fun(pn), sn = sum(rn.map(v => v * v));
      if (fin(sn) && sn < ssr) {
        const rel = (ssr - sn) / Math.max(ssr, 1e-300);
        p = pn; r = rn; ssr = sn; lam = Math.max(lam / 10, 1e-12); improved = true;
        if (rel < 1e-10) it = iters;
        break;
      }
      lam *= 10;
    }
    if (!improved) break;
    J = jac(p);
  }
  // covariance
  const A = [];
  for (let a = 0; a < np; a++) { A.push([]); for (let b = 0; b < np; b++) A[a].push(sum(J[a].map((v, i) => v * J[b][i]))); }
  const inv = invert(A), dof = r.length - np, s2 = dof > 0 ? ssr / dof : NaN;
  const cov = inv ? inv.map(row => row.map(v => v * s2)) : null;
  return { p, ssr, cov, n: r.length };
}
function solve(A, b) {
  const n = b.length, M = A.map((row, i) => [...row, b[i]]);
  for (let c = 0; c < n; c++) {
    let piv = c;
    for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[piv][c])) piv = r;
    if (!(Math.abs(M[piv][c]) > 1e-300)) return null;
    [M[c], M[piv]] = [M[piv], M[c]];
    for (let r = 0; r < n; r++) {
      if (r === c) continue;
      const f = M[r][c] / M[c][c];
      for (let k = c; k <= n; k++) M[r][k] -= f * M[c][k];
    }
  }
  return M.map((row, i) => row[n] / row[i]);
}
function invert(A) {
  const n = A.length, out = [];
  for (let k = 0; k < n; k++) { const e = A.map((_, i) => (i === k ? 1 : 0)); const c = solve(A, e); if (!c) return null; out.push(c); }
  return out[0].map((_, i) => out.map(col => col[i]));
}

/* ---------- spectra ---------- */
/* a copy ordered from high to low frequency (or, without frequencies, with −Z″ growing towards the end) */
function orient(s) {
  const n = s.x.length;
  let idx = [...Array(n).keys()];
  if (s.f && s.f.length === n && s.f.every(fin)) idx.sort((a, b) => s.f[b] - s.f[a]);
  else {
    const k = Math.max(1, Math.floor(n / 5));
    const a = mean(s.y.slice(0, k)), b = mean(s.y.slice(n - k));
    if (a > b) idx.reverse();
  }
  const pick = arr => (arr ? idx.map(i => arr[i]) : null);
  return { f: s.f && s.f.length === n ? pick(s.f) : null, x: pick(s.x), y: pick(s.y) };
}
/* points inside an optional frequency window */
function windowed(s, fmin, fmax) {
  if (!s.f || (!(fmin > 0) && !(fmax > 0))) return s;
  const keep = s.f.map(f => (!(fmin > 0) || f >= fmin) && (!(fmax > 0) || f <= fmax));
  return { f: s.f.filter((_, i) => keep[i]), x: s.x.filter((_, i) => keep[i]), y: s.y.filter((_, i) => keep[i]) };
}
/* series inductance of the cables, from the highest-frequency points where −Z″ < 0 (L ≈ Z″ / ω) */
function inductance(s) {
  if (!s.f || !(s.y[0] < 0)) return 0;
  const L = [];
  for (let i = 0; i < Math.min(3, s.x.length) && s.y[i] < 0; i++) L.push(-s.y[i] / (2 * Math.PI * s.f[i]));
  return L.length ? median(L) : 0;
}
/* the high-frequency intercept: Z′ where −Z″ crosses zero (after removing the cable inductance), or the line
   through the first capacitive points extrapolated to −Z″ = 0 */
function hfIntercept(s0) {
  const L = inductance(s0);
  const s = L > 0 ? { ...s0, y: s0.y.map((v, i) => v + 2 * Math.PI * s0.f[i] * L) } : s0;
  const { x, y } = s, n = x.length;
  for (let i = 1; i < n && i < n * 0.6; i++) {
    if (y[i - 1] <= 0 && y[i] > 0) { const t = -y[i - 1] / (y[i] - y[i - 1]); return { R: x[i - 1] + t * (x[i] - x[i - 1]), how: L > 0 ? 'zero crossing of −Z″ after removing the cable inductance' : 'zero crossing of −Z″', i0: i, L }; }
  }
  let i0 = 0;
  while (i0 < n && !(y[i0] > 0)) i0++;
  const k = Math.min(n - i0, 4);
  if (k < 2) return { R: x[Math.max(0, i0 - 1)] ?? NaN, how: 'last point', i0, L };
  const xs = x.slice(i0, i0 + k), ys = y.slice(i0, i0 + k);
  const F = linfit(ys, xs);
  let R = F ? F.c : xs[0];
  // never past the first point by more than its own −Z″ (a near-flat line extrapolates wildly)
  if (!fin(R) || Math.abs(R - xs[0]) > Math.max(ys[0], 1e-12) * 3) R = xs[0];
  return { R, how: L > 0 ? 'extrapolated from the first points, cable inductance removed' : 'extrapolated from the first points', i0, L };
}
/* the bulk arc: −Z″ goes through a maximum (or starts high, when the top of the arc lies above the highest
   frequency) and then a minimum, the cusp, before the low-frequency spike */
function findArc(s) {
  const { x, y } = s, n = x.length;
  if (n < 8) return null;
  const ys = y.map((v, i) => median(y.slice(Math.max(0, i - 1), Math.min(n, i + 2))));
  let i0 = 0;
  while (i0 < n && !(ys[i0] > 0)) i0++;
  for (let p = i0; p < n - 3; p++) {
    const left = p === i0 || (ys[p] >= ys[p - 1] && (p - 2 < i0 || ys[p] >= ys[p - 2]));
    if (!(left && ys[p] >= ys[p + 1] && ys[p] >= ys[p + 2])) continue;
    // the cusp: lowest −Z″ after the peak, before −Z″ rises above the peak again
    let c = p;
    for (let k = p + 1; k < n; k++) { if (ys[k] < ys[c]) c = k; if (ys[k] > ys[p] * 1.05 && k > c + 1) break; }
    if (c === p || c >= n - 1) continue;
    const depth = (ys[p] - ys[c]) / ys[p];
    if (depth < 0.03 || c - i0 < 4) continue;
    // the arc's own points: from the start to the cusp, leaving out its bottom near the cusp (mixed with the spike)
    const cut = ys[c] + 0.25 * (Math.max(...ys.slice(i0, c + 1)) - ys[c]);
    let e = c;
    while (e > p + 1 && ys[e] < cut) e--;
    return { i0, peak: p, cusp: c, end: Math.max(e, i0 + 3), partial: p === i0 };
  }
  return null;
}
/* membrane resistance of one spectrum.
   opt.method: auto | hf | arc | min | spike | fit;  opt.take: total (R_s + R_b) | diam (R_b only)
   returns { R, Rs, Rb, used, note, arc (circle), line (spike), fit (model, params), cusp (index) } */
function resistance(spec, opt = {}) {
  const s0 = orient(spec), s = windowed(s0, opt.fmin, opt.fmax);
  const n = s.x.length;
  if (n < 3) return { R: NaN, used: null, note: 'too few points' };
  const take = opt.take === 'diam' ? 'diam' : 'total';
  const hf = hfIntercept(s), arc = findArc(s);
  let circ = null;
  if (arc) {
    const ax = s.x.slice(arc.i0, arc.end + 1), ay = s.y.slice(arc.i0, arc.end + 1);
    circ = circle(ax, ay);
    if (circ) {
      const d2 = circ.r * circ.r - circ.yc * circ.yc;
      if (d2 > 0) { circ.lo = Math.max(0, circ.xc - Math.sqrt(d2)); circ.hi = circ.xc + Math.sqrt(d2); }
      else { circ.lo = Math.min(...ax); circ.hi = s.x[arc.cusp]; }
      // a fit that does not match the arc is not used
      if (!(circ.hi > circ.lo) || circ.rms > 0.15 * circ.r) circ = null;
    }
  }
  const fromArc = () => {
    const Rs = circ.lo, Rt = circ.hi;
    return { R: take === 'diam' ? Rt - Rs : Rt, Rs, Rb: Rt - Rs, used: 'arc', note: take === 'diam' ? 'arc diameter (R_b)' : 'arc, low-frequency end (R_s + R_b)' };
  };
  const spike = () => {
    const st = arc ? arc.cusp : hf.i0, pts = n - st;
    const a = st + Math.floor(pts * 0.4);
    const xs = s.x.slice(a), ys = s.y.slice(a);
    const L = xs.length >= 3 ? linfit(ys, xs) : null;
    return L ? { R: L.c, line: { c: L.c, m: L.m, from: a }, used: 'spike', note: 'low-frequency line extrapolated to −Z″ = 0' } : null;
  };
  let out;
  const m = opt.method || 'auto';
  if (m === 'hf') out = circ ? { R: circ.lo, Rs: circ.lo, used: 'hf', note: 'high-frequency end of the arc (R_s)' } : { R: hf.R, Rs: hf.R, used: 'hf', note: `high-frequency intercept (${hf.how})` };
  else if (m === 'arc') out = circ ? fromArc() : { R: hf.R, Rs: hf.R, used: 'hf', note: 'no arc found: high-frequency intercept used' };
  else if (m === 'min') {
    const c = arc ? arc.cusp : s.y.reduce((b, v, i) => (v > 0 && v < s.y[b] ? i : b), Math.max(0, hf.i0));
    out = { R: s.x[c], used: 'min', note: 'Z′ at the minimum of −Z″' };
  } else if (m === 'spike') out = spike() || { R: hf.R, used: 'hf', note: 'no low-frequency line: high-frequency intercept used' };
  else if (m === 'fit' && opt.circuit) {
    // the user's own circuit
    const F = fitCustom(s, opt.circuit.tree, opt.circuit);
    out = F.error ? { R: hf.R, Rs: hf.R, used: 'hf', note: `${F.error}; high-frequency intercept used` }
      : { R: F.R, used: 'fit', fit: { model: 'custom', tree: opt.circuit.tree, p: F.P, se: F.se, chi: F.chi, prm: F.prm, rk: F.rk, free: F.free, Rse: F.Rse }, note: `${circuitText(opt.circuit.tree)} fit, residual ${(F.chi * 100).toFixed(2)}% of |Z|` };
  } else if (m === 'fit') out = fitCircuit(s, circ, hf, take);
  else if (circ) {
    // automatic: the circuit fit when it matches the spectrum and agrees with the arc, else the arc
    const a = fromArc(), F = s.f ? fitCircuit(s, circ, hf, take) : null;
    out = F && F.fit && F.fit.chi < 0.05 && Math.abs(F.R - a.R) < 0.25 * Math.abs(a.R) ? { ...F, used: 'fit', note: `${F.note}; arc estimate ${a.R.toPrecision(4)} Ω` } : a;
  } else if ((hf.L > 0 || /extrapolated/.test(hf.how)) && s.f) {
    // an inductive tail, or a capacitive line that does not reach −Z″ = 0 within the frequency range: R + CPE (+ L)
    // fitted on the high-frequency part, kept when it matches the intercept
    const lim = 5 * Math.max(Math.abs(hf.R), 1e-9), keep = s.y.map(v => v < lim);
    let sh = { f: s.f.filter((_, i) => keep[i]), x: s.x.filter((_, i) => keep[i]), y: s.y.filter((_, i) => keep[i]) };
    if (sh.x.length < 6) sh = { f: s.f.slice(0, Math.min(n, 12)), x: s.x.slice(0, Math.min(n, 12)), y: s.y.slice(0, Math.min(n, 12)) };
    const F = sh.x.length >= 6 ? fitCircuit(sh, null, hf, take) : null;
    out = F && F.fit && F.fit.chi < 0.02 && Math.abs(F.R - hf.R) < 0.15 * Math.abs(hf.R)
      ? { ...F, note: `${F.note} on the high-frequency points; intercept ${hf.R.toPrecision(4)} Ω` }
      : { R: hf.R, Rs: hf.R, used: 'hf', note: `high-frequency intercept (${hf.how})` };
  } else out = { R: hf.R, Rs: hf.R, used: 'hf', note: `high-frequency intercept (${hf.how})` };
  if (opt.blank > 0 && fin(out.R)) out.R -= opt.blank;
  return { ...out, arc: circ, arcIdx: arc, hf: hf.R, s, nPts: n };
}
/* complex non-linear least squares (modulus weighting) on R_s + (R_b ‖ CPE) + CPE, or R + CPE without an arc */
function fitCircuit(s, circ, hf, take) {
  if (!s.f) return { R: circ ? (take === 'diam' ? circ.hi - circ.lo : circ.hi) : hf.R, used: circ ? 'arc' : 'hf', note: 'no frequencies in the file: the circuit cannot be fitted; graphical value used' };
  const f = s.f, X = s.x, Y = s.y, n = f.length;
  const lastW = 2 * Math.PI * f[n - 1];
  const ndl0 = 0.85, yl = Math.max(Y[n - 1], 1e-12);
  const Qdl0 = Math.sin(ndl0 * Math.PI / 2) / (lastW ** ndl0 * yl);
  let model, p0, names;
  if (circ) {
    const Rs = Math.max(circ.lo, 1e-6), Rb = Math.max(circ.hi - circ.lo, 1e-6);
    // the apex of the arc: the highest −Z″ between its ends
    let ia = 0, best = -Infinity;
    for (let i = 0; i < n; i++) if (X[i] >= circ.lo && X[i] <= circ.hi && Y[i] > best) { best = Y[i]; ia = i; }
    const nb = 0.9, wa = 2 * Math.PI * f[ia];
    model = 'RQ_Q'; names = ['Rs', 'Rb', 'Qb', 'nb', 'Qdl', 'ndl'];
    p0 = [Math.log(Rs), Math.log(Rb), Math.log(1 / (Rb * wa ** nb)), nb, Math.log(Qdl0), ndl0];
  } else {
    model = 'R_Q'; names = ['R', 'Qdl', 'ndl'];
    p0 = [Math.log(Math.max(hf.R, 1e-6)), Math.log(Qdl0), ndl0];
  }
  const withL = hf.L > 0;
  if (withL) { p0.push(Math.log(hf.L)); names.push('L'); }
  const unpack = q => {
    const clampN = v => Math.min(1, Math.max(0.3, v));
    const p = model === 'RQ_Q' ? { Rs: Math.exp(q[0]), Rb: Math.exp(q[1]), Qb: Math.exp(q[2]), nb: clampN(q[3]), Qdl: Math.exp(q[4]), ndl: clampN(q[5]) }
      : { R: Math.exp(q[0]), Qdl: Math.exp(q[1]), ndl: clampN(q[2]) };
    if (withL) p.L = Math.exp(q[q.length - 1]);
    return p;
  };
  const fun = q => {
    const p = unpack(q), r = [];
    for (let i = 0; i < n; i++) { const z = zOf(model, p, f[i]), m = Math.hypot(X[i], Y[i]) || 1; r.push((z[0] - X[i]) / m, (-z[1] - Y[i]) / m); }
    return r;
  };
  const res = lm(fun, p0, { iters: 300 });
  const p = unpack(res.p);
  const se = res.cov ? res.cov.map((row, i) => Math.sqrt(Math.abs(row[i]))) : null;
  const rel = k => (se ? se[k] : NaN);          // relative error of a log-parameter
  const R = model === 'RQ_Q' ? (take === 'diam' ? p.Rb : p.Rs + p.Rb) : p.R;
  const chi = Math.sqrt(res.ssr / res.n);
  return {
    R, Rs: model === 'RQ_Q' ? p.Rs : undefined, Rb: model === 'RQ_Q' ? p.Rb : p.R, used: 'fit',
    fit: { model, p, names, relErrR: model === 'RQ_Q' ? Math.hypot(rel(0) * p.Rs, rel(1) * p.Rb) / (p.Rs + p.Rb) : rel(0), chi },
    note: `${model === 'RQ_Q' ? 'R_s + (R_b ‖ CPE) + CPE' : 'R + CPE'}${withL ? ' + L' : ''} fit, residual ${(chi * 100).toFixed(2)}% of |Z|`,
  };
}

/* ---------- custom equivalent circuits ----------
   A circuit is a tree: { t: 's', c: [...] } (series), { t: 'p', c: [...] } (parallel) or an element { t: 'e', k, u }
   with k one of R, C, L, CPE, W (semi-infinite Warburg), Wo (finite-space, open), Ws (finite-length, short) and u
   a unique id. Written as elements joined by '-' (series) and p(a, b, …) (parallel), e.g. L1-R1-p(R2,CPE1)-CPE2;
   elements are named by type and order of appearance. */
const EL = {
  R: { pars: [['', 'Ω']], name: 'resistor' },
  C: { pars: [['', 'F']], name: 'capacitor' },
  L: { pars: [['', 'H']], name: 'inductor' },
  CPE: { pars: [['Q', 'F s^(n−1)'], ['n', '']], name: 'constant-phase element' },
  W: { pars: [['', 'Ω s^−½']], name: 'Warburg (semi-infinite)' },
  Wo: { pars: [['R', 'Ω'], ['τ', 's']], name: 'Warburg, finite space (open)' },
  Ws: { pars: [['R', 'Ω'], ['τ', 's']], name: 'Warburg, finite length (short)' },
};
let uidN = 0;
const leaf = k => ({ t: 'e', k, u: ++uidN });
/* flattens series in series and parallel in parallel, drops empty and single-child groups */
function normCircuit(n) {
  if (!n) return null;
  if (n.t === 'e') return n;
  let c = n.c.map(normCircuit).filter(Boolean);
  c = c.flatMap(x => (x.t === n.t ? x.c : [x]));
  if (!c.length) return null;
  if (c.length === 1) return c[0];
  return { t: n.t, c };
}
function circuitLeaves(tree) {
  const out = [], cnt = {};
  const walk = n => { if (!n) return; if (n.t === 'e') { cnt[n.k] = (cnt[n.k] || 0) + 1; out.push({ el: n, name: `${n.k}${cnt[n.k]}` }); } else n.c.forEach(walk); };
  walk(tree);
  return out;
}
const nameMap = tree => new Map(circuitLeaves(tree).map(l => [l.el.u, l.name]));
function circuitText(tree, names) {
  const nm = names || nameMap(tree);
  const w = n => (!n ? '' : n.t === 'e' ? nm.get(n.u) : n.t === 's' ? n.c.map(w).join('-') : `p(${n.c.map(w).join(',')})`);
  return w(tree);
}
function parseCircuit(str) {
  const s = String(str || '').replace(/\s+/g, '').replace(/\+/g, '-').replace(/[‖|]{1,2}/g, ',');
  let i = 0;
  const err = m => { throw new Error(m); };
  const elem = () => {
    const m = /^(CPE|Wo|Ws|Q|R|C|L|W)\d*/i.exec(s.slice(i));
    if (!m) err(`unexpected “${s.slice(i, i + 6) || 'end'}” at position ${i + 1}`);
    i += m[0].length;
    const k = m[1].toUpperCase() === 'Q' ? 'CPE' : m[1].length === 2 && m[1][0].toUpperCase() === 'W' ? 'W' + m[1][1].toLowerCase() : m[1].toUpperCase();
    return leaf(k);
  };
  const term = () => {
    if (/^p\(/i.test(s.slice(i))) {
      i += 2;
      const c = [series()];
      while (s[i] === ',') { i++; c.push(series()); }
      if (s[i] !== ')') err(`“)” expected at position ${i + 1}`);
      i++;
      if (c.length < 2) err('a parallel group p(…) needs at least two branches');
      return { t: 'p', c };
    }
    if (s[i] === '(') {
      // (a, b) or (a || b) is a parallel group too; (a-b) only groups
      i++;
      const c = [series()];
      while (s[i] === ',') { i++; c.push(series()); }
      if (s[i] !== ')') err(`“)” expected at position ${i + 1}`);
      i++;
      return c.length > 1 ? { t: 'p', c } : c[0];
    }
    return elem();
  };
  const series = () => { const c = [term()]; while (s[i] === '-') { i++; c.push(term()); } return { t: 's', c }; };
  try {
    if (!s) err('the circuit is empty');
    const tree = series();
    if (i < s.length) err(`unexpected “${s.slice(i, i + 6)}” at position ${i + 1}`);
    return { tree: normCircuit(tree) };
  } catch (e) { return { error: e.message }; }
}
/* the parameters of a circuit, in order: { key, u (element id), el (type), sym, unit, n (true for a CPE exponent) } */
function circuitParams(tree) {
  const out = [];
  circuitLeaves(tree).forEach(({ el, name }) => EL[el.k].pars.forEach(([sym, unit], j) => out.push({ key: sym ? `${name}.${sym}` : name, u: el.u, j, name, el: el.k, sym, unit, n: el.k === 'CPE' && j === 1 })));
  return out;
}
/* complex helpers on [re, im] */
const cadd = (a, b) => [a[0] + b[0], a[1] + b[1]];
const cmul = (a, b) => [a[0] * b[0] - a[1] * b[1], a[0] * b[1] + a[1] * b[0]];
const cinv = a => { const d = a[0] * a[0] + a[1] * a[1]; return [a[0] / d, -a[1] / d]; };
function ctanh(z) {
  const x = z[0], y = z[1];
  if (Math.abs(x) > 20) return [Math.sign(x), 0];
  const d = Math.cosh(2 * x) + Math.cos(2 * y);
  return [Math.sinh(2 * x) / d, Math.sin(2 * y) / d];
}
/* Z of one element at angular frequency w; v = its parameter values */
function zElem(k, v, w) {
  switch (k) {
    case 'R': return [v[0], 0];
    case 'C': return [0, -1 / (w * v[0])];
    case 'L': return [0, w * v[0]];
    case 'CPE': return cpe(v[0], v[1], w);
    case 'W': { const a = v[0] / Math.sqrt(w); return [a, -a]; }
    default: {                               // Wo, Ws: R coth|tanh(√(jωτ)) / √(jωτ)
      const r = Math.sqrt(w * v[1] / 2), z = [r, r], t = ctanh(z);
      const f = k === 'Ws' ? t : cinv(t);
      return cmul([v[0], 0], cmul(f, cinv(z)));
    }
  }
}
/* Z (Ω) of a circuit at f (Hz): [Z′, Z″]; P maps the parameter keys of circuitParams to values */
function zCircuit(tree, P, f, prm) {
  const w = 2 * Math.PI * f, ps = prm || circuitParams(tree), byU = new Map();
  ps.forEach(p => { if (!byU.has(p.u)) byU.set(p.u, []); byU.get(p.u)[p.j] = P[p.key]; });
  const z = n => {
    if (n.t === 'e') return zElem(n.k, byU.get(n.u), w);
    if (n.t === 's') return n.c.map(z).reduce(cadd, [0, 0]);
    return cinv(n.c.map(c => cinv(z(c))).reduce(cadd, [0, 0]));
  };
  return z(tree);
}
/* starting values from the spectrum: series R from the high-frequency intercept, parallel R from the arcs, their
   capacitances from characteristic frequencies spread over the range, series capacitances from the low end */
function circuitGuess(s, tree, prm) {
  const n = s.x.length, f = s.f, hf = hfIntercept(s), arc = findArc(s);
  let circ = null;
  if (arc) { circ = circle(s.x.slice(arc.i0, arc.end + 1), s.y.slice(arc.i0, arc.end + 1)); if (circ) { const d2 = circ.r * circ.r - circ.yc * circ.yc; if (d2 > 0) { circ.lo = Math.max(0, circ.xc - Math.sqrt(d2)); circ.hi = circ.xc + Math.sqrt(d2); } else circ = null; } }
  const zmax = Math.max(...s.x.map((x, i) => Math.hypot(x, s.y[i]))), fhi = f[0], flo = f[n - 1], wlo = 2 * Math.PI * flo, ylo = Math.max(s.y[n - 1], zmax * 1e-3);
  const Rhf = Math.max(circ ? circ.lo : hf.R, zmax * 1e-6), xlo = Math.max(...s.x);
  const pblocks = tree.t === 'p' ? [tree] : tree.t === 's' ? tree.c.filter(c => c.t === 'p') : [];
  const P = {};
  const inPar = new Map();            // element id → index of its parallel block (top level)
  pblocks.forEach((b, i) => { const walk = x => { if (x.t === 'e') inPar.set(x.u, i); else x.c.forEach(walk); }; walk(b); });
  const np = pblocks.length;
  // the arcs of the spectrum: maxima of −Z″ (characteristic frequencies) and the minima between them (their ends)
  const ys = s.y.map((v, i) => median(s.y.slice(Math.max(0, i - 1), Math.min(n, i + 2))));
  const peaks = [], mins = [];
  for (let i = 0; i < n - 1; i++) if (ys[i] > 0 && (i === 0 ? ys[0] > ys[1] : ys[i] > ys[i - 1] && ys[i] >= ys[i + 1])) peaks.push(i);
  peaks.forEach((pk, j) => { const to = j + 1 < peaks.length ? peaks[j + 1] : n; let m = pk; for (let i = pk; i < to; i++) if (ys[i] < ys[m]) m = i; mins.push(m); });
  const fc = i => (i < peaks.length ? f[peaks[i]] : fhi * (flo / fhi) ** ((i + 1) / (np + 1)));
  const Rpar = i => {
    if (i < peaks.length && mins[i] > peaks[i]) return Math.max(s.x[mins[i]] - (i === 0 ? Rhf : s.x[mins[i - 1]]), Rhf * 0.1, zmax * 1e-4);
    if (i === 0 && circ) return circ.hi - circ.lo;
    return Math.max((xlo - Rhf) / Math.max(np, 1) / 2, Rhf);
  };
  let topR = 0;
  prm.forEach(p => {
    const i = inPar.get(p.u), par = i !== undefined, w = 2 * Math.PI * fc(i ?? 0);
    let v;
    switch (p.el) {
      case 'R': v = par ? Rpar(i) : topR++ === 0 ? Rhf : Rhf * 0.5; break;
      case 'L': v = hf.L > 0 ? hf.L : zmax * 1e-3 / (2 * Math.PI * fhi); break;
      case 'C': v = par ? 1 / (Rpar(i) * w) : 1 / (wlo * ylo); break;
      case 'CPE': if (p.j === 1) v = par ? 0.9 : 0.85; else { const nn = par ? 0.9 : 0.85; v = par ? 1 / (Rpar(i) * w ** nn) : Math.sin(nn * Math.PI / 2) / (wlo ** nn * ylo); } break;
      case 'W': v = ylo * Math.sqrt(wlo); break;
      default: v = p.j === 0 ? Math.max((xlo - Rhf) / 2, Rhf) : 1 / (2 * Math.PI * flo); break;
    }
    P[p.key] = fin(v) && v > 0 ? v : 1;
  });
  return P;
}
/* complex non-linear least squares of a custom circuit (modulus weighting). opt: { fixed: {key: value}, use: [element
   ids whose resistance makes the membrane R], init: {key: value} (e.g. the previous spectrum), starts } */
function fitCustom(s0, tree, opt = {}) {
  const s = orient(s0);
  if (!s.f) return { error: 'no frequencies in the file: a circuit cannot be fitted' };
  const prm = circuitParams(tree), fixed = opt.fixed || {};
  const free = prm.filter(p => !(fin(fixed[p.key]) && fixed[p.key] > 0 && (!p.n || fixed[p.key] <= 1)));
  const n = s.x.length;
  if (n < free.length + 2) return { error: `too few points (${n}) for ${free.length} free parameters` };
  const W = s.f.map(f => 2 * Math.PI * f), mod = s.x.map((x, i) => Math.hypot(x, s.y[i]) || 1);
  const toQ = (p, v) => (p.n ? v : Math.log(v)), fromQ = (p, q) => (p.n ? Math.min(1, Math.max(0.3, q)) : Math.exp(q));
  const values = q => { const P = { ...fixed }; free.forEach((p, k) => { P[p.key] = fromQ(p, q[k]); }); return P; };
  const fun = q => {
    const P = values(q), r = [];
    for (let i = 0; i < n; i++) { const z = zCircuit(tree, P, s.f[i], prm); r.push((z[0] - s.x[i]) / mod[i], (-z[1] - s.y[i]) / mod[i]); }
    return r.map(v => (fin(v) ? v : 1e6));
  };
  const guess = circuitGuess(s, tree, prm);
  const starts = [];
  if (opt.init && free.every(p => fin(opt.init[p.key]) && opt.init[p.key] > 0)) starts.push(free.map(p => toQ(p, opt.init[p.key])));
  starts.push(free.map(p => toQ(p, guess[p.key])));
  let seed = 7;
  const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  const extra = opt.starts ?? (8 + 4 * free.length);
  for (let k = 0; k < extra; k++) starts.push(free.map(p => (p.n ? 0.6 + 0.4 * rnd() : Math.log(guess[p.key]) + (rnd() * 2 - 1) * Math.log(30))));
  let best = null, hits = 0;
  const warm = starts.length > extra + 1;
  for (let k = 0; k < starts.length; k++) {
    const res = lm(fun, starts[k], { iters: k < 2 ? 300 : 150 });
    if (!best || res.ssr < best.ssr * (1 - 1e-4)) { best = res; hits = 1; } else if (res.ssr <= best.ssr * (1 + 1e-4)) hits++;
    const chi = Math.sqrt(best.ssr / best.n);
    // a warm start as good as the previous spectrum's fit, or a fit that already matches the data, is kept
    if (k === 0 && warm && (chi < 0.005 || (opt.initChi > 0 && chi <= opt.initChi * 1.5))) break;
    if (k < 2 && chi < 0.005) break;
    // several starts ending at the same minimum: it is the best one found
    if (hits >= 3) break;
  }
  const P = values(best.p), se = {};
  // covariance without the parameters the data do not determine (a resistance that went to zero, for example):
  // they are reported without an error and do not spoil the others
  const r0 = fun(best.p), J = best.p.map((q, k) => { const h = 1e-6 * Math.max(1, Math.abs(q)), qq = best.p.slice(); qq[k] += h; return fun(qq).map((v, i) => (v - r0[i]) / h); });
  const norms = J.map(col => Math.sqrt(sum(col.map(v => v * v)))), big = Math.max(...norms);
  const keep = free.map((_, k) => k).filter(k => norms[k] > big * 1e-7);
  const A = keep.map(a => keep.map(b => sum(J[a].map((v, i) => v * J[b][i]))));
  const inv = keep.length ? invert(A) : null, dof = r0.length - keep.length, s2 = dof > 0 ? best.ssr / dof : NaN;
  const cov = free.map(() => free.map(() => NaN));
  if (inv) keep.forEach((a, ia) => keep.forEach((b, ib) => { cov[a][b] = inv[ia][ib] * s2; }));
  best.cov = cov;
  free.forEach((p, k) => { const c = Math.sqrt(Math.abs(cov[k][k])); se[p.key] = fin(c) ? (p.n ? c : P[p.key] * c) : NaN; });
  // the membrane resistance: the sum of the chosen resistances, with its standard error from the covariance
  const use = new Set(opt.use || prm.filter(p => p.el === 'R').map(p => p.u));
  const rk = prm.filter(p => use.has(p.u) && (p.el === 'R' || ((p.el === 'Wo' || p.el === 'Ws') && p.j === 0)));
  const R = sum(rk.map(p => P[p.key]));
  let v = 0;
  rk.forEach(a => rk.forEach(b => {
    const ia = free.indexOf(a), ib = free.indexOf(b);
    if (ia >= 0 && ib >= 0 && fin(best.cov[ia][ib])) v += P[a.key] * P[b.key] * best.cov[ia][ib];
  }));
  const chi = Math.sqrt(best.ssr / best.n);
  return { R, Rse: Math.sqrt(Math.max(v, 0)), P, se, chi, prm, rk: rk.map(p => p.key), free: free.map(p => p.key), q: P };
}
/* ---------- end VERBATIM 1 ---------- */

/* ---------- VERBATIM 2: Thuan PHAM, piezoionic V3 UI (impedance roles), "Memb." prefix removed ---------- */
const PRESET_ROLES = { 'R1-p(R2,CPE1)': { Rb: 'R1', Rp: 'R2', Q: 'CPE1' }, 'R1-CPE1': { Rb: 'R1', Rp: '', Q: 'CPE1' }, 'R1-p(R2,CPE1)-p(R3,CPE2)': { Rb: 'R1', Rp: 'R3', Q: 'CPE2' }, 'L1-R1-p(R2,CPE1)': { Rb: 'R1', Rp: 'R2', Q: 'CPE1' }, 'R1-p(R2-W1,CPE1)': { Rb: 'R1', Rp: 'R2', Q: 'CPE1' } };
function guessRoles(tree) {
  const out = { Rb: '', Rp: '', Q: '' };
  const names = new Map(circuitLeaves(tree).map(l => [l.el.u, l.name]));
  const top = tree.t === 's' ? tree.c : [tree];
  const r0 = top.find(n => n.t === 'e' && n.k === 'R');
  if (r0) out.Rb = names.get(r0.u);
  for (const n of top) {
    if (n.t !== 'p') continue;
    const q = n.c.find(c => c.t === 'e' && (c.k === 'CPE' || c.k === 'C'));
    const r = n.c.map(c => (c.t === 'e' && c.k === 'R' ? c : c.t === 's' ? c.c.find(x => x.t === 'e' && x.k === 'R') : null)).find(Boolean);
    if (q && r) { out.Rp = names.get(r.u); out.Q = names.get(q.u); }
  }
  if (!out.Q) { const q = circuitLeaves(tree).find(l => l.el.k === 'CPE' || l.el.k === 'C'); if (q) out.Q = q.name; }
  return out;
}
/* ---------- end VERBATIM 2 ---------- */

/* a spectrum in the source convention from Z' and Z'' (ohm). Numbers or numeric text; rows with a non-finite value or
   f ≤ 0 are dropped and listed: {f, x, y, kept (source indices), dropped (source indices)} */
function spectrum(f, zRe, zIm) {
  if (f.length !== zRe.length || f.length !== zIm.length) throw new TypeError('f, zRe and zIm must have the same length');
  const num = v => (typeof v === 'number' ? v : typeof v === 'string' && v.trim() !== '' ? Number(v) : NaN);
  const F = [...f].map(num), X = [...zRe].map(num), Y = [...zIm].map(num);
  const keep = [...F.keys()].filter(i => fin(F[i]) && F[i] > 0 && fin(X[i]) && fin(Y[i]));
  const dropped = [...F.keys()].filter(i => !keep.includes(i));
  return { f: keep.map(i => F[i]), x: keep.map(i => X[i]), y: keep.map(i => -Y[i]), kept: keep, dropped };
}
/* parse a circuit string or throw with the parser's message */
function circuit(text) {
  const r = parseCircuit(text);
  if (r.error) throw new SyntaxError(`circuit "${text}": ${r.error}`);
  return { tree: r.tree, text: circuitText(r.tree), params: circuitParams(r.tree).map(p => ({ key: p.key, unit: p.unit, element: p.el })) };
}

/* ---------- KPA checks around fitCustom (review of EIS-01, docs/REVIEW-BACKLOG.md on branch work/lib-review-backlog @ 1038bb4c) ---------- */
/* a spectrum object given directly: equal lengths, finite values, f > 0 */
function checkSpectrum(s) {
  if (!s || !Array.isArray(s.x) || !Array.isArray(s.y)) return 'a spectrum needs f, x (Z′) and y (−Z″) arrays';
  const n = s.x.length;
  if (s.y.length !== n || (s.f && s.f.length !== n)) return `f, x and y must have the same length (${s.f ? s.f.length : '-'}, ${n}, ${s.y.length})`;
  const bad = [];
  for (let i = 0; i < n; i++) if (!fin(s.x[i]) || !fin(s.y[i]) || (s.f && !(fin(s.f[i]) && s.f[i] > 0))) bad.push(i);
  return bad.length ? `point(s) ${bad.slice(0, 5).join(', ')}${bad.length > 5 ? '…' : ''} not finite (or f ≤ 0)` : null;
}
/* the noise of a spectrum relative to |Z|, from second differences along frequency (robust: median, Z′ and −Z″
   separately, combined as the rms the fit residual chi is) */
function noiseFloor(s) {
  const n = s.x.length, dx = [], dy = [];
  for (let i = 1; i < n - 1; i++) {
    const m = Math.hypot(s.x[i], s.y[i]) || 1;
    dx.push(((s.x[i - 1] - 2 * s.x[i] + s.x[i + 1]) / m) ** 2); dy.push(((s.y[i - 1] - 2 * s.y[i] + s.y[i + 1]) / m) ** 2);
  }
  return dx.length ? Math.sqrt((median(dx) + median(dy)) / 2 / 6 / 0.4549) : NaN;
}
/* eigen-decomposition of a symmetric matrix (Jacobi rotations): {val, vec (columns)} */
function symEig(A0) {
  const n = A0.length, A = A0.map(r => r.slice()), V = A.map((_, i) => A.map((_, j) => (i === j ? 1 : 0)));
  for (let sweep = 0; sweep < 100; sweep++) {
    let off = 0;
    for (let p = 0; p < n; p++) for (let q = p + 1; q < n; q++) off += A[p][q] ** 2;
    if (off < 1e-30 * (1 + A.reduce((t, r, i) => t + r[i] ** 2, 0))) break;
    for (let p = 0; p < n; p++) for (let q = p + 1; q < n; q++) {
      if (A[p][q] === 0) continue;
      const th = (A[q][q] - A[p][p]) / (2 * A[p][q]), t = Math.sign(th || 1) / (Math.abs(th) + Math.sqrt(th * th + 1));
      const c = 1 / Math.sqrt(t * t + 1), sn = t * c;
      for (let k = 0; k < n; k++) { const a = A[k][p], b = A[k][q]; A[k][p] = c * a - sn * b; A[k][q] = sn * a + c * b; }
      for (let k = 0; k < n; k++) { const a = A[p][k], b = A[q][k]; A[p][k] = c * a - sn * b; A[q][k] = sn * a + c * b; }
      for (let k = 0; k < n; k++) { const a = V[k][p], b = V[k][q]; V[k][p] = c * a - sn * b; V[k][q] = sn * a + c * b; }
    }
  }
  return { val: A.map((r, i) => r[i]), vec: V };
}
/* standard error of the sum of the chosen resistances that does not need every parameter to be determined: the
   Jacobian of the residuals in log-parameters, its pseudo-inverse (eigenvalues below 1e-10 of the largest are the
   directions the data do not fix), the sum estimable only if it has no component along those directions.
   -> {Rse, rank, estimable} */
function rankAwareRse(s, tree, prm, P, freeKeys, rkKeys) {
  const so = orient(s), n = so.x.length, mod = so.x.map((x, i) => Math.hypot(x, so.y[i]) || 1);
  const res = Q => { const r = []; for (let i = 0; i < n; i++) { const z = zCircuit(tree, Q, so.f[i], prm); r.push((z[0] - so.x[i]) / mod[i], (-z[1] - so.y[i]) / mod[i]); } return r; };
  const isN = k => prm.find(p => p.key === k).n;
  const r0 = res(P), ssr = sum(r0.map(v => v * v));
  // columns: d r / d ln p (d r / d n for exponents), central differences
  const J = freeKeys.map(k => {
    const h = 1e-6, up = { ...P }, dn = { ...P };
    if (isN(k)) { up[k] = P[k] + h; dn[k] = P[k] - h; } else { up[k] = P[k] * Math.exp(h); dn[k] = P[k] * Math.exp(-h); }
    const a = res(up), b = res(dn);
    return a.map((v, i) => (v - b[i]) / (2 * h));
  });
  const A = J.map(a => J.map(b => sum(a.map((v, i) => v * b[i]))));
  const g = freeKeys.map(k => (rkKeys.includes(k) ? P[k] : 0));       // d R / d ln p
  const { val, vec } = symEig(A), top = Math.max(...val.map(Math.abs));
  const live = val.map(v => v > top * 1e-10);
  const rank = live.filter(Boolean).length, gn = Math.hypot(...g) || 1;
  let v = 0, estimable = true;
  val.forEach((lam, k) => {
    const c = sum(g.map((gi, i) => gi * vec[i][k]));
    if (live[k]) v += c * c / lam; else if (Math.abs(c) > 1e-6 * gn) estimable = false;
  });
  const dof = 2 * n - rank;
  return { Rse: estimable && dof > 0 ? Math.sqrt(ssr / dof * v) : NaN, rank, estimable };
}

/* fit a circuit (string or parsed tree) to a spectrum. opt as fitCustom: {fixed: {key: value}, init: {key: value},
   use: [element names such as 'R2', 'Wo1' whose resistances make R], starts}.
   Returns {P, se, chi (rms residual / |Z|), R (sum of the chosen resistances), Rse, free, circuit, roles, converged,
   flagged, warnings, noise, restarts} or {error}.
   Checks added to the source fit (review of EIS-01):
   - the spectrum, the circuit string, `fixed` and `use` are validated ({error}, never a TypeError);
   - a fit is not converged when its residual is more than 3× the noise of the data (at least 0.002 of |Z|), a
     resistance collapsed to 0 or a CPE exponent sits at its lower bound 0.3. It is then restarted from the source's
     own starting values taken on the spectrum without its small high-frequency −Z″ peaks (below 5 % and 20 % of the
     largest), and the best fit is kept; if it still fails, converged is false and flagged is true;
   - when the source covariance leaves a chosen resistance without an error (parameters the data do not determine
     one by one, e.g. R1-R2 in series), Rse comes from a rank-aware covariance: finite when the sum is determined,
     NaN (flagged) otherwise. The rank is checked on every fit (fix round 3): a finite source error is replaced when
     the Jacobian is rank-deficient. An estimated Rse is never reported as 0;
   - with every parameter fixed, the model is evaluated on at least one point: P = fixed, se = {}, Rse = null
     (RseFrom says it was not estimated), chi of the data. */
function fitEIS(s, circ, opt = {}) {
  let c;
  if (typeof circ === 'string') { const r = parseCircuit(circ); if (r.error) return { error: `circuit "${circ}": ${r.error}` }; c = { tree: r.tree, text: circuitText(r.tree) }; }
  else c = { tree: circ, text: circuitText(circ) };
  const bad = checkSpectrum(s);
  if (bad) return { error: bad };
  if (!s.f) return { error: 'no frequencies: a circuit cannot be fitted' };
  const prm = circuitParams(c.tree), keys = prm.map(p => p.key);
  const fixed = opt.fixed || {};
  for (const [k, v] of Object.entries(fixed)) {
    const p = prm.find(q => q.key === k);
    if (!p) return { error: `fixed: unknown parameter ${k} (parameters: ${keys.join(', ')})` };
    if (!(fin(v) && v > 0 && (!p.n || v <= 1))) return { error: `fixed: ${k} = ${v} is not allowed (${p.n ? '0 < n ≤ 1' : 'a positive value'})` };
  }
  let useIds;
  if (opt.use != null) {
    const names = new Map(prm.map(p => [p.name, p.u]));
    useIds = [];
    for (const u of opt.use) {
      if (typeof u === 'number' && prm.some(p => p.u === u)) useIds.push(u);
      else if (names.has(String(u).replace(/\.R$/, ''))) useIds.push(names.get(String(u).replace(/\.R$/, '')));
      else return { error: `use: unknown element ${u} (elements: ${[...names.keys()].join(', ')})` };
    }
  }
  const o = { ...opt, ...(useIds ? { use: useIds } : {}) };
  const so = orient(s), floor = noiseFloor(so), zmax = Math.max(...so.x.map((x, i) => Math.hypot(x, so.y[i])));
  const roles = PRESET_ROLES[c.text] || guessRoles(c.tree);
  const freeKeys = prm.filter(p => !(p.key in fixed)).map(p => p.key);
  const useSet = new Set(useIds || prm.filter(p => p.el === 'R').map(p => p.u));
  const rkKeys = prm.filter(p => useSet.has(p.u) && (p.el === 'R' || ((p.el === 'Wo' || p.el === 'Ws') && p.j === 0))).map(p => p.key);
  if (!freeKeys.length) {
    // fix round 3 (#43 finding 8): an evaluation needs data; its Rse is not an estimate (null, not 0)
    if (!so.x.length) return { error: 'no data points: the fixed model cannot be evaluated' };
    const P = { ...fixed }, mod = so.x.map((x, i) => Math.hypot(x, so.y[i]) || 1), r = [];
    so.f.forEach((f, i) => { const z = zCircuit(c.tree, P, f, prm); r.push((z[0] - so.x[i]) / mod[i], (-z[1] - so.y[i]) / mod[i]); });
    return { R: sum(rkKeys.map(k => P[k])), Rse: null, RseFrom: 'not estimated: every parameter fixed', P, se: {}, chi: Math.sqrt(sum(r.map(v => v * v)) / r.length), prm, rk: rkKeys, free: [], q: P,
      circuit: c.text, tree: c.tree, roles, converged: true, flagged: false, warnings: ['every parameter fixed: the model is evaluated, not fitted'], noise: floor, restarts: 0 };
  }
  const limit = 3 * Math.max(fin(floor) ? floor : 0, 0.002);
  const problems = F => {
    const w = [];
    if (!(F.chi <= limit)) w.push(`residual ${(F.chi * 100).toPrecision(3)} % of |Z|, above 3× the noise of the data (${(limit / 3 * 100).toPrecision(2)} %)`);
    for (const k of F.free) {
      const p = prm.find(q => q.key === k);
      if (p.n && F.P[k] <= 0.3 + 1e-9) w.push(`${k} at its lower bound 0.3`);
      if (p.el === 'R' && !(F.P[k] > 1e-9 * zmax)) w.push(`${k} collapsed to 0`);
    }
    return w;
  };
  let F = fitCustom(s, c.tree, o);
  if (F.error) return F;
  let pr = problems(F), restarts = 0;
  if (pr.length) {
    const ym = Math.max(...so.y);
    for (const frac of [0.05, 0.2]) {
      const g = circuitGuess({ ...so, y: so.y.map(v => (v >= frac * ym ? v : 0)) }, c.tree, prm);
      const G = fitCustom(s, c.tree, { ...o, init: g });
      restarts++;
      if (!G.error && G.chi < F.chi) F = G;
      pr = problems(F);
      if (!pr.length) break;
    }
  }
  const warnings = [...pr];
  const undetermined = F.free.filter(k => !fin(F.se[k]));
  if (undetermined.length) warnings.push(`not determined by the data one by one: ${undetermined.join(', ')}`);
  let Rse = F.Rse, RseFrom = 'covariance';
  // fix round 3 (#43 finding 3): the rank of the Jacobian is checked on every fit, not only when the source left a
  // standard error empty: a near-singular covariance can give finite (even zero) diagonal entries for parameters the
  // data determine only as a sum (R1-R2 in series with noisy data)
  if (rkKeys.some(k => F.free.includes(k))) {
    const ra = rankAwareRse(s, c.tree, prm, F.P, F.free, rkKeys);
    if (ra.rank < F.free.length || !ra.estimable || !fin(Rse) || !(Rse > 0)) {
      Rse = ra.Rse; RseFrom = 'rank-aware covariance';
      if (ra.rank < F.free.length && !undetermined.length) warnings.push(`the data determine ${ra.rank} of the ${F.free.length} free parameters (rank-deficient Jacobian)`);
      if (!ra.estimable) warnings.push('the chosen resistance sum is not determined by the data: Rse unavailable');
    }
  }
  const converged = !pr.length;
  return { ...F, Rse, RseFrom, circuit: c.text, tree: c.tree, roles, converged, flagged: !converged || !fin(Rse), warnings, noise: floor, restarts };
}
/* model impedance on a frequency list: {f, re, im (Z''), mod, phase (deg, of Z; negative for capacitive)} */
function model(circ, P, freqs) {
  const tree = typeof circ === 'string' ? circuit(circ).tree : circ, prm = circuitParams(tree);
  for (const p of prm) if (!(fin(P[p.key]))) throw new TypeError(`missing parameter ${p.key}`);
  for (const f of freqs) if (!(fin(f) && f > 0)) throw new TypeError(`frequencies must be finite and > 0 (got ${f})`);
  const re = [], im = [];
  for (const f of freqs) { const z = zCircuit(tree, P, f, prm); re.push(z[0]); im.push(z[1]); }
  return { f: [...freqs], re, im, mod: re.map((r, i) => Math.hypot(r, im[i])), phase: re.map((r, i) => Math.atan2(im[i], r) * 180 / Math.PI) };
}
/* Bode data of a measured spectrum in the source convention: |Z| and phase (deg, of Z) */
function bode(s) {
  return { f: [...s.f], mod: s.x.map((x, i) => Math.hypot(x, s.y[i])), phase: s.x.map((x, i) => Math.atan2(-s.y[i], x) * 180 / Math.PI) };
}
/* log-spaced frequencies from fHi down to fLo, ppd points per decade (instrument order) */
function logFreqs(fHi, fLo, ppd = 10) {
  if (!(fHi > fLo && fLo > 0 && ppd > 0)) throw new TypeError('need fHi > fLo > 0 and ppd > 0');
  const n = Math.round(Math.log10(fHi / fLo) * ppd) + 1;
  return Array.from({ length: n }, (_, k) => fHi * 10 ** (-k / ppd));
}

export {
  EL, leaf, normCircuit, circuitLeaves, circuitText, parseCircuit, circuitParams, zElem, zCircuit, circuitGuess, fitCustom,
  zOf, synth, linfit, circle, lm, solve, invert, orient, windowed, inductance, hfIntercept, findArc, resistance, fitCircuit,
  PRESET_ROLES, guessRoles, spectrum, circuit, fitEIS, model, bode, logFreqs, mean, sd, median, noiseFloor, rankAwareRse,
};
