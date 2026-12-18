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
  same(s, { f: [100, 10], x: [1, 2], y: [1, 2], kept: [0, 1], dropped: [2] }, 'spectrum drops bad points (listed) and flips Z\'\'');
  const b = T.bode(s); rel(b.phase[0], -45, 1e-12, 'bode phase'); rel(b.mod[1], Math.SQRT2 * 2, 1e-12, 'bode modulus');
  ok(T.logFreqs(1e3, 1, 10).length === 31, 'logFreqs count');
  rejects(() => T.spectrum([1], [1, 2], [1]), 'length check');
}
// 6. Review findings of PR #28 (docs/REVIEW-BACKLOG.md on branch work/lib-review-backlog @ 1038bb4c). Spectra from closed forms written here and an LCG +
// Box-Muller noise (the reviewers' generator), not from T.model.
{
  const f81 = Array.from({ length: 81 }, (_, i) => 1e6 * 10 ** (-i / 10));
  const rq = (f, R1, R2, Q, n) => { const x = [], im = []; for (const h of f) { const z = Q * (2 * Math.PI * h) ** n, A = 1 / R2 + z * Math.cos(n * Math.PI / 2), B = z * Math.sin(n * Math.PI / 2), d = A * A + B * B; x.push(R1 + A / d); im.push(-B / d); } return { x, im }; };
  const gauss = seed => { const r = () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return (seed + 0.5) / 4294967296; }; return () => Math.sqrt(-2 * Math.log(r())) * Math.cos(2 * Math.PI * r()); };
  const noisy = (z, lvl, seed) => { const g = gauss(seed), x = [], im = []; z.x.forEach((v, i) => { const m = Math.hypot(v, z.im[i]); x.push(v + lvl * m * g()); im.push(z.im[i] + lvl * m * g()); }); return { x, im }; };
  // H1: degenerate local minima (R1 -> 0, n -> 0.3) are restarted; none is left unflagged and wrong
  const z1 = rq(f81, 12, 340, 2e-6, 0.88);
  let restarted = 0;
  for (let seed = 1; seed <= 40; seed++) {
    const d = noisy(z1, 0.01, seed), F = T.fitEIS(T.spectrum(f81, d.x, d.im), 'R1-p(R2,CPE1)');
    if (F.restarts) restarted++;
    ok(F.converged && !F.flagged && Math.abs(F.R - 352) <= 5 * F.Rse && F.chi < 0.02, `one arc, 1 % noise, seed ${seed}: R ${F.R} ± ${F.Rse}, chi ${F.chi}`);
  }
  ok(restarted >= 4, `the reviewers' degenerate seeds were restarted (${restarted})`);
  const z2a = rq(f81, 15, 120, 1e-8, 0.93), z2b = rq(f81, 0, 900, 1e-4, 0.8), z2 = { x: z2a.x.map((v, i) => v + z2b.x[i]), im: z2a.im.map((v, i) => v + z2b.im[i]) };
  for (const seed of [3, 9, 17, 18, 23]) {
    const d = noisy(z2, 0.01, seed), F = T.fitEIS(T.spectrum(f81, d.x, d.im), 'R1-p(R2,CPE1)-p(R3,CPE2)');
    ok(F.restarts > 0 && !F.flagged && Math.abs(F.R - 1035) <= 5 * F.Rse, `two arcs, 1 % noise, seed ${seed}: R ${F.R} ± ${F.Rse}`);
  }
  // a circuit that cannot describe the data is flagged, not returned as an ordinary fit
  const wrong = T.fitEIS(T.spectrum(f81, z1.x, z1.im), 'R1-C1');
  ok(!wrong.converged && wrong.flagged && /residual/.test(wrong.warnings.join()), 'wrong circuit flagged');
  // H2: R1-R2 in series: the sum is determined, its error is not 0 (analytic one-parameter oracle 0.1833761536 Ω)
  const f30 = Array.from({ length: 30 }, (_, i) => 1000 * 10 ** (-i / 5));
  const sr = T.spectrum(f30, f30.map((_, i) => 100 + 2 * Math.sin(i)), f30.map((_, i) => 0.3 * Math.cos(i)));
  for (const o of [{ init: { R1: 50, R2: 50 }, starts: 0 }, {}]) {
    const a = T.fitEIS(sr, 'R1-R2', o);
    rel(a.R, 100.0458219993, 1e-9, 'R1 + R2'); rel(a.Rse, 0.1833761536, 1e-6, 'rank-aware Rse'); ok(a.RseFrom === 'rank-aware covariance' && /R1, R2/.test(a.warnings.join()), 'undetermined parameters named');
  }
  rel(T.fitEIS(sr, 'R1').Rse, 0.1833761536, 1e-4, 'equivalent one-resistor fit');
  const r1 = T.fitEIS(sr, 'R1-R2', { use: ['R1'] });
  ok(Number.isNaN(r1.Rse) && r1.flagged && /not determined/.test(r1.warnings.join()), 'R1 alone of R1-R2: no error, flagged');
  // a series resistance absent from the data collapses to 0; a CPE exponent below 0.3 sits at the bound
  const fz = Array.from({ length: 61 }, (_, i) => 1e5 * 10 ** (-i / 10)), zr = rq(fz, 0, 100, 1e-5, 0.9);
  const cz = T.fitEIS(T.spectrum(fz, zr.x, zr.im), 'R1-p(R2,CPE1)');
  ok(cz.flagged && /R1 collapsed to 0/.test(cz.warnings.join()), 'collapsed resistance flagged');
  const zb = rq(fz, 10, 100, 1e-3, 0.2), cb = T.fitEIS(T.spectrum(fz, zb.x, zb.im), 'R1-p(R2,CPE1)');
  ok(cb.flagged && /CPE1.n at its lower bound/.test(cb.warnings.join()), 'exponent at the bound flagged');
  // M1: use takes element names
  const f61 = Array.from({ length: 61 }, (_, i) => 1e5 * 10 ** (-i / 10));
  const s61 = T.spectrum(f61, f61.map(h => 5 + 100 / (1 + (2 * Math.PI * h * 0.01) ** 2)), f61.map(h => -100 * 2 * Math.PI * h * 0.01 / (1 + (2 * Math.PI * h * 0.01) ** 2)));
  const u = T.fitEIS(s61, 'R1-p(R2,C1)', { use: ['R2'] });
  rel(u.R, 100, 1e-6, 'use: [R2]'); same(u.rk, ['R2'], 'use: rk'); rel(u.Rse, u.se.R2, 1e-9, 'use: Rse = se(R2)');
  ok(/unknown element X9/.test(T.fitEIS(s61, 'R1-p(R2,C1)', { use: ['X9'] }).error), 'use: unknown name -> error');
  // M2: every parameter fixed: evaluated, no TypeError
  const af = T.fitEIS(s61, 'R1-p(R2,C1)', { fixed: { R1: 5, R2: 100, C1: 1e-4 } });
  ok(af.R === 105 && af.Rse === null && /not estimated/.test(af.RseFrom) && af.chi < 1e-12 && af.free.length === 0, 'all fixed');
  // M3: a malformed spectrum object, frequencies ≤ 0 in model()
  ok(/same length/.test(T.fitEIS({ f: [100, 10, 1, 0.1, 0.01, 0.001], x: [10, 20, 30, 40, 50, 60], y: [-1, -2, -3] }, 'R1').error), 'length mismatch -> error');
  ok(/not finite/.test(T.fitEIS({ f: [100, -10, 1, 0.1], x: [1, 2, 3, 4], y: [1, 2, 3, 4] }, 'R1').error), 'f ≤ 0 -> error');
  rejects(() => T.model('C1', { C1: 1e-4 }, [-1, 0, 1]), 'model: f ≤ 0');
  // L1: fixed values checked; L3: a bad circuit string -> {error}
  ok(/R1 = 0/.test(T.fitEIS(s61, 'R1-p(R2,C1)', { fixed: { R1: 0 } }).error), 'fixed R ≤ 0 -> error');
  ok(/CPE1.n/.test(T.fitEIS(s61, 'R1-p(R2,CPE1)', { fixed: { 'CPE1.n': 1.2 } }).error), 'fixed n > 1 -> error');
  ok(/unknown parameter/.test(T.fitEIS(s61, 'R1-p(R2,C1)', { fixed: { R7: 1 } }).error), 'fixed: unknown key -> error');
  ok(/circuit "R1-Cdl"/.test(T.fitEIS(s61, 'R1-Cdl').error), 'bad circuit -> error');
  // L2: numeric text accepted, dropped rows listed
  same(T.spectrum([100, 10, 1, -1, 0.1], ['5', 2, null, 4, 5], [1, 1, 1, 1, 1]), { f: [100, 10, 0.1], x: [5, 2, 5], y: [-1, -1, -1], kept: [0, 1, 4], dropped: [2, 3] }, 'spectrum rows kept and dropped');
}
{
  // fix round 3, #43 finding 3 (Codex): R1-R2 on noisy pure-resistance data; only the sum is determined. Oracle: with
  // w = 1/x², R = Σ(wx)/Σw and SE = √(Σw(x−R)² / ((2n−1)Σw)); the source covariance gave 0 or 10.0 for some n
  const sumA = a => a.reduce((x, y) => x + y, 0);
  let zero = 0, off = 0, unflagged = 0;
  for (let n = 5; n <= 80; n++) {
    const s = { f: Array.from({ length: n }, (_, i) => n - i), x: Array.from({ length: n }, (_, i) => 50 + Math.sin(i)), y: Array(n).fill(0) };
    const w = s.x.map(v => 1 / v ** 2), R = sumA(s.x.map((v, i) => v * w[i])) / sumA(w), se = Math.sqrt(sumA(s.x.map((v, i) => w[i] * (v - R) ** 2)) / ((2 * n - 1) * sumA(w)));
    const a = T.fitEIS(s, 'R1-R2'), b = T.fitEIS(s, 'R1-R2', { use: ['R1'] });
    if (a.Rse === 0) zero++;
    if (!(Math.abs(a.R / R - 1) < 1e-8 && Math.abs(a.Rse / se - 1) < 1e-6)) off++;
    if (!(b.flagged && Number.isNaN(b.Rse))) unflagged++;
    if (n === 7) { rel(a.Rse, 0.18506085, 1e-6, '#43-3 n = 7 sum SE'); ok(a.RseFrom === 'rank-aware covariance' && !a.flagged, '#43-3 n = 7 rank-aware, not flagged'); }
    if (n === 6) rel(a.Rse, 0.214961, 1e-5, '#43-3 n = 6 sum SE (source covariance gave 10.0031)');
  }
  ok(zero === 0 && off === 0 && unflagged === 0, `#43-3 n = 5…80: zero SE ${zero}, off the oracle ${off}, R1 alone unflagged ${unflagged}`);
  // #43 finding 8: a fixed model needs data; its Rse is not an estimate
  ok(/no data points/.test(T.fitEIS({ f: [], x: [], y: [] }, 'R1', { fixed: { R1: 3 } }).error), '#43-8 fixed model on no data refused');
}
console.log(`ok eis: ${count} checks`);
