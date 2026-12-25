// Fix round 4 (docs/FIX-ROUND-4.md): F-PM-2, B1 of the #68 review and the app guards of the Electrochemistry suite that the Library lacked.
// All fixtures synthetic. The mutation test at the end restores each old behaviour and expects the matching check to fail.
import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const DIR = new URL('../components/electrochemistry/', import.meta.url), BOX = new URL('../toolbox/', import.meta.url);
const near = (a, b, tol, m = '') => assert.ok(Math.abs(a - b) <= tol * Math.abs(b), `${m} ${a} vs ${b}`);
const nf = 96485.33212 / (8.314462618 * 298.15);
const F = JSON.parse(readFileSync(new URL('./piezo-bv-fpm2.json', import.meta.url), 'utf8'));
const cases = Object.entries(F).filter(([k]) => k[0] !== '_');

/* ---------- PIEZO: F-PM-2 ---------- */
// Three-electrode cell, alpha 0.5: U = I R + (2 RT/nF) asinh(I / 2 j0). Written here, not taken from the module.
const bv = (span, ratio, noise, seed) => {
  let a = seed; const u01 = () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const g = () => Math.sqrt(-2 * Math.log(u01() + 1e-300)) * Math.cos(2 * Math.PI * u01());
  const j0 = 1 / (nf * ratio * 10), U = [], I = [];
  for (let k = 0; k <= 40; k++) { const i = (k - 20) * span / 20 / (10 * (1 + ratio)); U.push(10 * i + 2 / nf * Math.asinh(i / (2 * j0))); I.push(i * (1 + noise * g())); }
  return { U, I, j0 };
};
const fpm2 = P => {
  assert.equal(cases.length, 5);
  for (const [k, c] of cases) {
    assert.ok(Math.abs(c.badR / c.R - 1) > 0.05, k + ': the old R was wrong');
    const r = P.polarizationFit(c.U, c.I, { cfg: 'three', lim: false });
    assert.ok(Number.isNaN(r.j0), `${k}: j0 ${r.j0}`);
    assert.ok(r.warnings.includes('j0-undetermined') && r.warnings.includes('linear-regime'));
    assert.match(r.notes['j0-undetermined'], /only the sum of R/);
    near(r.R, c.R, 0.01, k + ' R'); near(r.Rfit, c.badR, 1e-3, k + ' the unconstrained R stays available');
    assert.ok(r.j0Fit > 0 && r.etaMax * nf < 1);
  }
};
// Review of #68, B1: pure resistors (0.4 % of i plus 0.1 % of the largest i) that still got a finite j0 without any
// warning, because the ohmic reference inherited the interpolated Eeq. Same draws as in the review.
const resistors = (seed, n) => {
  let a = seed; const u = () => { a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const g = () => Math.sqrt(-2 * Math.log(u() + 1e-300)) * Math.cos(2 * Math.PI * u());
  return () => { const R = 10 ** (3 * u()), s = 10 ** (-2 + 1.7 * u()), U = [], I = [];
    for (let k = 0; k < n; k++) { const v = s * (2 * k / (n - 1) - 1); U.push(v); I.push(v / R * (1 + 0.004 * g()) + 0.001 * s / R * g()); } return { R, U, I }; };
};
// weighted chi2 of a line with its own intercept, from the normal equations
const lineFit = (U, I) => {
  const m = Math.max(...I.map(Math.abs)), w = I.map(i => (0.005 * Math.abs(i) + 0.001 * m) ** -2), S = f => U.reduce((s, u, k) => s + w[k] * f(u, I[k]), 0);
  const a = S(() => 1), b = S(u => u), d = S(u => u * u), e = S((u, i) => i), h = S((u, i) => u * i), G = (a * h - b * e) / (a * d - b * b), c = (e - G * b) / a;
  return { R: 1 / G, chi2: S((u, i) => (G * u + c - i) ** 2), of: f => S((u, i) => (f(u) - i) ** 2) };
};
const b1Cases = P => {
  for (const [n, seed, draw, opt] of [[101, 31, 74, { lim: false }], [249, 32, 18, { lim: false }], [249, 32, 29, { lim: false }], [201, 93, 7, {}]]) {
    const next = resistors(seed, n); let c; for (let d = 0; d <= draw; d++) c = next();
    const r = P.polarizationFit(c.U, c.I, { cfg: 'three', ...opt }), L = lineFit(c.U, c.I), m = `n ${n} seed ${seed} draw ${draw}`;
    assert.ok(L.chi2 < L.of(r.I), m + ': the line fits better than the kinetic model');
    assert.ok(Number.isNaN(r.j0) && r.status !== 'ok' && r.se === null, `${m}: j0 ${r.j0}`);
    near(r.R, L.R, 1e-9, m + ' R is that of the line'); near(r.R, c.R, 0.005, m);
    assert.ok(r.warnings.includes('j0-undetermined')); assert.match(r.notes['j0-undetermined'], /straight line.*unconstrained fit, not results/);
    assert.ok(r.j0Fit > 0 && ['j0Fit', 'Rfit', 'alpha', 'p', 'I'].every(k => r.unconstrained.includes(k) && k in r));
  }
};
const nullDraws = P => {
  for (const [n, N, opt] of [[21, 10, {}], [101, 2, {}], [201, 4, { lim: false }], [249, 3, { lim: false }]]) for (let d = 0, next = resistors(1000 + n, n); d < N; d++) {
    const c = next(), r = P.polarizationFit(c.U, c.I, { cfg: 'three', ...opt }); assert.ok(Number.isNaN(r.j0), `n ${n} draw ${d}: ${r.j0}`); near(r.R, c.R, 0.01, `n ${n} draw ${d}`);
  }
};
const bvControls = P => {
  for (const ratio of [1, 3]) for (const seed of [1, 2, 3]) {       // overpotential well above RT/nF: kept
    const c = bv(0.1, ratio, 0.005, seed), r = P.polarizationFit(c.U, c.I, { cfg: 'three', lim: false });
    near(r.j0, c.j0, 0.3, `Rct/R ${ratio} seed ${seed}`); assert.ok(!r.warnings.includes('j0-undetermined'));
  }
  for (const [o, span, noise] of [[{ R: 10 }, 0.03, 0.005], [{ alpha: 0.5 }, 0.05, 0.0002]]) {                   // R or alpha given: the fit statistic alone decides
    const c = bv(span, 1, noise, 7), r = P.polarizationFit(c.U, c.I, { cfg: 'three', lim: false, ...o });
    assert.ok(r.etaMax * nf < 1, 'the control is in the linear regime'); near(r.j0, c.j0, 0.1, 'given ' + JSON.stringify(o));
  }
  for (const opt of [{ lim: false }, {}]) {                           // dense data, also with the default limiting current
    const c = bv(0.1, 3, 0.005, 5), r = P.polarizationFit(c.U, c.I, { cfg: 'three', ...opt });
    near(r.j0, c.j0, 0.1, 'Rct/R 3 ' + JSON.stringify(opt)); assert.equal(r.unconstrained, undefined); assert.ok(r.dChi2Inf > 500);
  }
  // the documented cost: noise-free data below RT/nF with alpha and R both fitted; the exact value stays in j0Fit
  const c = bv(0.04, 1, 0, 1), r = P.polarizationFit(c.U, c.I, { cfg: 'three', lim: false });
  assert.ok(Number.isNaN(r.j0)); near(r.j0Fit, c.j0, 1e-3, 'j0Fit');
  near(r.R, 20, 0.01, 'R is R + Rct');
};

/* ---------- MEMBRANE ---------- */
const w = f => 2 * Math.PI * f, freqs = (hi, lo, n) => Array.from({ length: Math.floor(Math.log10(hi / lo) * n) + 1 }, (_, k) => hi / 10 ** (k / n));
const arc = (Rs, R, C) => { const f = freqs(1e6, 1, 10); return { f, x: f.map(q => Rs + R / (1 + (w(q) * R * C) ** 2)), y: f.map(q => w(q) * R * R * C / (1 + (w(q) * R * C) ** 2)) }; };
const replaced = M => {
  const r = M.membraneResistance(arc(5, 100, 1e-6), { method: 'arc' });
  assert.equal(r.used, 'hf'); near(r.R, 5, 1e-3); assert.equal(r.flagged, true); assert.match(r.warning, /method 'arc' was not possible/);
  const f = freqs(1e5, 1, 10), cap = { f, x: f.map(() => 20), y: f.map(q => 1 / (w(q) * 1e-5)) };
  assert.equal(M.membraneResistance(cap, { method: 'arc' }).flagged, true);
  for (const method of ['auto', 'hf', 'spike']) { const c = M.membraneResistance(cap, { method }); near(c.R, 20, 1e-6, method); assert.equal(c.flagged, false, method + ': not replaced, not flagged'); }
};
const units = M => {
  const z = h => { const s = M.Memb.fromTable(['freq/Hz', h, h.replace(/^(Zreal|Re\(Z\))/, m => (m === 'Zreal' ? '-Zimag' : '-Im(Z)'))], [[100, 1, 1], [10, 1, 2], [1, 1, 3]]).spectra[0]; return [s.x[0], s.y[0]]; };
  for (const [h, k] of [['Zreal_kohm', 1e3], ['Zreal_ohm', 1], ['Zreal', 1], ['Re(Z)/Ohm', 1], ['Re(Z)/kOhm', 1e3], ['Re(Z) (mΩ)', 1e-3], ['Re(Z) (MΩ)', 1e6]]) assert.deepEqual(z(h), [k, k], h);
  for (const h of ['Re(Z)/Ohm.cm2', 'Re(Z) (Ω cm²)', 'Re(Z) (Ω·cm2)', 'Re(Z) (kOhm*cm^2)', 'Zreal_ohm_cm2', 'Re(Z) (Ohm m)']) assert.throws(() => z(h), /not ohm/, h);
  const p = h => M.Memb.fromTable([h], [[2]]).points[0].R;
  assert.equal(p('R (Ohm)'), 2); assert.equal(p('R_ohm'), 2); assert.equal(p('R / kOhm'), 2000); assert.throws(() => p('R (Ω cm²)'), /not ohm/);
};

/* ---------- CV ---------- */
const cvs = shift => [2, 5, 10, 20, 50, 100].map(v => {
  const E = [], I = [], s = shift * Math.log10(v / 2), q = v / 1e3;
  for (const [a, b, d] of [[0, 1, 1], [1, 0, -1], [0, 1, 1]]) for (let k = 0; k <= 200; k++) { const e = a + (b - a) * k / 200; E.push(e); I.push(d * (0.3 * Math.sqrt(q) * Math.exp(-(((e - 0.5 - d * s) / 0.06) ** 2)) + 0.002 * q)); }
  return { v, E, I, label: 's' + v };
});
const dunnConfirmed = C => {
  const all = [0, 1, 2, 3, 4, 5], run = (shift, r2thr) => C.dunn(C.prepareCurves(cvs(shift)), { r2thr, selection: all });
  const bad = run(0.03, 0.98);
  assert.ok(bad.score < 0.95); assert.equal(bad.confirmed, false); assert.ok(bad.warnings.some(x => /below r2thr/.test(x)));
  assert.equal(run(0.03, 0.9).confirmed, true); const good = run(0, 0.98); assert.equal(good.confirmed, true); assert.deepEqual(good.warnings, []);
};

/* ---------- GCD ---------- */
const fluxN = G => {
  const t = [], V = []; for (let k = 0; k < 1500; k++) { const x = k * 100, s = 0.9 - 0.003 * x / 482.4; t.push(x); V.push(s > 1e-5 ? 1.26 + 0.05139 * Math.log(s / (1 - s)) : 0.1); }
  const r = o => G.selfDischargeSet([{ t, V }], { soc0: 90, Qth: 482.4, ...o }).res[0].r, none = r({ area: 5 });
  assert.ok(Number.isNaN(none.flux)); assert.match(none.warnings[0], /electrons per ion/);
  for (const n of [1, 2]) { const q = r({ area: 5, n }); near(q.flux, q.Ix / (n * 96485.33212 * 5), 1e-7); assert.equal(q.warnings, undefined); assert.equal(q.Ix, none.Ix); }
  assert.equal(r({}).warnings, undefined, 'no area: no flux was asked for');
};

const CHECKS = { 'piezo.mjs': { fpm2, b1Cases, nullDraws, bvControls }, 'membrane.mjs': { replaced, units }, 'cv.mjs': { dunnConfirmed }, 'gcd.mjs': { fluxN } };
const BOXFILE = { 'piezo.mjs': 'kpa_piezo.mjs', 'membrane.mjs': 'kpa_membrane.mjs', 'cv.mjs': 'kpa_cv.mjs', 'gcd.mjs': 'kpa_gcd.mjs' };
for (const [file, set] of Object.entries(CHECKS)) for (const [name, check] of Object.entries(set)) {
  if (name !== 'nullDraws') test(`${file}: ${name}`, async () => check(await import(new URL(file, DIR))));
  test(`${BOXFILE[file]}: ${name}`, async () => check(await import(new URL(BOXFILE[file], BOX))));
}

// [file, check, new text, old text]: with the old text back, the check must fail
const MUTANTS = [
  ['piezo.mjs', 'bvControls', 'if (!resolved || sumOnly) {', 'if (!resolved) {'],
  ['piezo.mjs', 'b1Cases', 'if (!beats(line) || line.ss < inf.ss) Object', 'if (false) Object'],
  ['piezo.mjs', 'b1Cases', 'vm = wsum(v => v) / W0, im = wsum((v, i) => i) / W0', 'vm = 0, im = 0'],
  ['piezo.mjs', 'bvControls', 'sumOnly = r.fitR && linear', 'sumOnly = linear'],
  ['piezo.mjs', 'bvControls', 'const linear = r.fitA && etaMax', 'const linear = etaMax'],
  ['membrane.mjs', 'replaced', "['arc', 'spike', 'fit'].includes(o.method) && out.used !== o.method", 'false'],
  ['membrane.mjs', 'replaced', "['arc', 'spike', 'fit'].includes(o.method) && out.used !== o.method", 'out.used !== o.method'],
  ['membrane.mjs', 'units', '(?:^|[\\s([/_])([A-Za-zµμ]*)(?:Ω', '(?:^|[\\s([/])([A-Za-zµμ]*)(?:Ω'],
  ['membrane.mjs', 'units', "throw new RangeError('resistance times area or length", "void new RangeError('resistance times area or length"],
  ['cv.mjs', 'dunnConfirmed', 'rates >= minPts && score >= r2thr', 'rates >= minPts'],
  ['gcd.mjs', 'fluxN', 'A && opts.n > 0 ? r.Ix / (opts.n * RFB.F * A) : NaN', 'A ? r.Ix / ((opts.n || 1) * RFB.F * A) : NaN'],
];
test('each old behaviour, put back, fails its check', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'kpa-round4-'));
  try {
    for (const [k, [file, name, now, old]] of MUTANTS.entries()) {
      // the toolbox file is self-contained, so the changed copy can stand alone
      const s = readFileSync(new URL(BOXFILE[file], BOX), 'utf8');
      assert.equal(s.split(now).length, 2, `mutant ${k}: text found once`);
      const p = join(dir, `m${k}.mjs`); writeFileSync(p, s.replace(now, () => old));
      const mod = await import(pathToFileURL(p));
      assert.throws(() => CHECKS[file][name](mod), assert.AssertionError, `mutant ${k} (${file} ${name}) survived`);
    }
  } finally { rmSync(dir, { recursive: true, force: true }); }
});
