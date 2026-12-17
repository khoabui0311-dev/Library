// KPA-EIS-01 tests: fidelity to Thuan PHAM's Memb module and piezo UI roles, analytic impedances,
// and parameter recovery from synthetic spectra.
import { readFileSync } from 'node:fs';
import * as T from '../components/electrochemistry/eis.mjs';
import { Memb } from '../sources/thuan-electrochemistry/modules/Memb.mjs';

const ROOT = new URL('../', import.meta.url);
const read = p => readFileSync(new URL(p, ROOT), 'utf8');
let count = 0;
const ok = (c, m) => { if (!c) throw Error(m); count++; };
const rel = (a, b, tol, m) => ok(Number.isFinite(a) && Math.abs(a - b) <= tol * Math.abs(b), `${m}: ${a} vs ${b} (rel ${tol})`);
const same = (a, b, m) => ok(JSON.stringify(a) === JSON.stringify(b), `${m}`);
const rejects = (fn, m) => { let t = false; try { fn(); } catch { t = true; } ok(t, m); };
const tool = read('components/electrochemistry/eis.mjs');
const between = (a, b) => tool.slice(tool.indexOf('\n', tool.indexOf(a)) + 1, tool.indexOf(b));

// 1. Verbatim blocks.
{
  const mod = read('sources/thuan-electrochemistry/modules/Memb.mjs').split('\n');
  const g = mod.findIndex(l => l.includes('---------- geometry ----------'));
  same(between('/* ---------- VERBATIM 1', '/* ---------- end VERBATIM 1'), mod.slice(2, g - 1).map(l => l.replace(/^  /, '')).join('\n') + '\n', 'verbatim 1 = Memb EIS part');
  const html = read('sources/thuan-electrochemistry/original/piezoionic-analysis-simulation V3.html').split('\n');
  const a = html.findIndex(l => l.startsWith('  const PRESET_ROLES = ')), b = html.findIndex(l => l.startsWith('  function guessRoles'));
  const e = html.findIndex((l, i) => i > b && l === '  }');
  const want = [html[a], ...html.slice(b, e + 1)].map(l => l.replace(/^  /, '').replace(/Memb\./g, '')).join('\n') + '\n';
  same(between('/* ---------- VERBATIM 2', '/* ---------- end VERBATIM 2'), want, 'verbatim 2 = piezo UI roles');
}
// 2. Analytic impedances.
{
  const w = f => 2 * Math.PI * f;
  const rc = T.model('R1-p(R2,C1)', { R1: 5, R2: 100, C1: 1e-4 }, [1, 15.9154943, 1e4]);
  for (let k = 0; k < 3; k++) {
    const f = rc.f[k], d = 1 + (w(f) * 100 * 1e-4) ** 2;
    rel(rc.re[k], 5 + 100 / d, 1e-12, `R||C real ${f}`); rel(rc.im[k], -100 * w(f) * 100 * 1e-4 / d, 1e-12, `R||C imag ${f}`);
  }
  rel(rc.phase[1], -Math.atan2(50, 55) * 180 / Math.PI, 1e-6, 'phase at the corner frequency');
  const W = T.model('W1', { W1: 10 }, [1]);
  rel(W.re[0], 10 / Math.sqrt(w(1)), 1e-12, 'Warburg real'); rel(W.im[0], -10 / Math.sqrt(w(1)), 1e-12, 'Warburg imag');
  const lo = T.model('Ws1', { 'Ws1.R': 20, 'Ws1.τ': 1 }, [1e-4]); rel(lo.re[0], 20, 1e-3, 'Ws -> R at low f');
  const op = T.model('Wo1', { 'Wo1.R': 20, 'Wo1.τ': 1 }, [1e-4]); ok(op.im[0] < -100, 'Wo capacitive at low f');
  const L = T.model('L1', { L1: 1e-6 }, [1e5]); rel(L.im[0], w(1e5) * 1e-6, 1e-12, 'inductor');
  const q = T.model('CPE1', { 'CPE1.Q': 1e-3, 'CPE1.n': 1 }, [10]), c = T.model('C1', { C1: 1e-3 }, [10]);
  rel(q.im[0], c.im[0], 1e-12, 'CPE with n=1 is a capacitor');
  rejects(() => T.model('R1-C1', { R1: 1 }, [1]), 'missing parameter');
  rejects(() => T.circuit('R1-p(R2'), 'syntax error');
  same(T.circuit('R1 + (R2 || Q1)').text, 'R1-p(R2,CPE1)', 'alternate syntax');
}
// 3. Same results as Thuan's module.
{
  const s = Memb.synth('RQ_Q', { Rs: 10, Rb: 200, Qb: 1e-8, nb: 0.9, Qdl: 1e-5, ndl: 0.85 }, { noise: 0.005, seed: 3 });
  const tree = T.parseCircuit('R1-p(R2,CPE1)-CPE2').tree;
  const a = T.fitCustom(s, tree), b = Memb.fitCustom(s, Memb.parseCircuit('R1-p(R2,CPE1)-CPE2').tree);
  same([a.P, a.chi, a.R], [b.P, b.chi, b.R], 'fitCustom = Memb.fitCustom');
  for (const method of ['auto', 'hf', 'arc', 'min', 'spike', 'fit']) {
    const x = T.resistance(s, { method }), y = Memb.resistance(s, { method });
    ok(x.R === y.R && x.used === y.used, `resistance ${method}`);
  }
  same(T.hfIntercept(T.orient(s)), Memb.hfIntercept(Memb.orient(s)), 'hfIntercept');
}
// 4. Parameter recovery from synthetic spectra (with and without noise).
{
  const fr = T.logFreqs(1e6, 0.01, 10);
  const cases = [
    ['R1-p(R2,CPE1)', { R1: 12, R2: 340, 'CPE1.Q': 2e-6, 'CPE1.n': 0.88 }],
    ['R1-p(R2,CPE1)-CPE2', { R1: 5, R2: 80, 'CPE1.Q': 1e-7, 'CPE1.n': 0.92, 'CPE2.Q': 1e-4, 'CPE2.n': 0.8 }],
    ['L1-R1-p(R2,CPE1)', { L1: 2e-6, R1: 8, R2: 150, 'CPE1.Q': 5e-6, 'CPE1.n': 0.9 }],
    ['R1-p(R2-W1,CPE1)', { R1: 10, R2: 50, W1: 20, 'CPE1.Q': 1e-5, 'CPE1.n': 0.9 }],
    ['R1-p(R2-Wo1,C1)', { R1: 3, R2: 30, 'Wo1.R': 60, 'Wo1.τ': 2, C1: 2e-5 }],
  ];
  for (const [text, P] of cases) {
    const m = T.model(text, P, fr), F = T.fitEIS(T.spectrum(fr, m.re, m.im), text);
    ok(!F.error && F.chi < 1e-6, `${text} exact fit (chi ${F.chi})`);
    for (const k of Object.keys(P)) rel(F.P[k], P[k], 1e-4, `${text} ${k}`);
  }
  // 1 % multiplicative noise: parameters within a few standard errors
  let seed = 11; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const gauss = () => Math.sqrt(-2 * Math.log(rnd())) * Math.cos(2 * Math.PI * rnd());
  const [text, P] = cases[0], m = T.model(text, P, fr);
  const F = T.fitEIS(T.spectrum(fr, m.re.map((v, i) => v + 0.01 * m.mod[i] * gauss()), m.im.map((v, i) => v + 0.01 * m.mod[i] * gauss())), text);
  rel(F.P.R2, P.R2, 0.03, 'noisy R2'); ok(Math.abs(F.P.R2 - P.R2) < 5 * F.se.R2, 'R2 within 5 SE');
  rel(F.chi, 0.01, 0.3, 'chi ~ noise level');
  same(F.roles, { Rb: 'R1', Rp: 'R2', Q: 'CPE1' }, 'roles');
  same(T.fitEIS(T.spectrum(fr, m.re, m.im), 'R9-p(R3,C2)').roles, { Rb: 'R1', Rp: 'R2', Q: 'C1' }, 'guessed roles');
  ok(T.fitEIS({ x: [1, 2], y: [1, 2] }, text).error, 'no frequencies -> error');
}
// 5. Spectrum helpers.
{
  const s = T.spectrum([100, 10, NaN], [1, 2, 3], [-1, -2, -3]);
  same(s, { f: [100, 10], x: [1, 2], y: [1, 2] }, 'spectrum drops bad points and flips Z\'\'');
  const b = T.bode(s); rel(b.phase[0], -45, 1e-12, 'bode phase'); rel(b.mod[1], Math.SQRT2 * 2, 1e-12, 'bode modulus');
  ok(T.logFreqs(1e3, 1, 10).length === 31, 'logFreqs count');
  rejects(() => T.spectrum([1], [1, 2], [1]), 'length check');
}
console.log(`ok eis: ${count} checks`);
