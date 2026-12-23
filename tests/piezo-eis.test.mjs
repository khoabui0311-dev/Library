// Tests of KPA-PIEZO-EIS-01 (components/electrochemistry/piezo-eis.mjs). 1. verbatim blocks and parity with Thuan's module.
// 2. References that do not use the tool's formulas: impedances written here, diffusion and Nernst-Planck problems solved
// numerically here, discharge of a circuit. 3. Fits of noisy synthetic spectra (EIS-01). 4. Refusals and withheld values.
import { readFileSync } from 'node:fs';
import * as T from '../components/electrochemistry/piezo-eis.mjs';
import { Piezo } from '../sources/thuan-electrochemistry/modules/Piezo.mjs';
import { fitEIS } from '../components/electrochemistry/eis.mjs';

let count = 0;
const ok = (c, m) => { if (!c) throw Error('FAIL: ' + m); count++; };
const rel = (a, b, tol, m) => ok(Number.isFinite(a) && Math.abs(a - b) <= tol * Math.abs(b), `${m}: ${a} vs ${b} (rel ${tol})`);
const F = 96485.33212, RG = 8.314462618, TK = 298.15;           // CODATA 2018, not the tool's constants
const get = (r, id) => { if (r.error) throw Error(r.error); return r.items.find(q => q.id === id); };
const val = (r, id) => get(r, id)?.value, held = (r, id) => r.withheld.find(q => q.id === id)?.reason;
let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647, gauss = () => Math.sqrt(-2 * Math.log(rnd() + 1e-12)) * Math.cos(2 * Math.PI * rnd());

/* ---------- 1. verbatim ---------- */
{
  const text = readFileSync(new URL('../components/electrochemistry/piezo-eis.mjs', import.meta.url), 'utf8'), src = readFileSync(new URL('../sources/thuan-electrochemistry/modules/Piezo.mjs', import.meta.url), 'utf8').split('\n');
  const blocks = [...text.matchAll(/\/\* VERBATIM Piezo\.mjs (\d+)-(\d+) \*\/\n([\s\S]*?)\n\/\* end VERBATIM \*\//g)];
  ok(blocks.length === 5, '5 verbatim blocks');
  for (const m of blocks) ok(m[3] === src.slice(+m[1] - 1, +m[2]).join('\n'), `lines ${m[1]}-${m[2]} unchanged`);
  const lv = [{ name: 'W1', k: 'W' }, { name: 'Ws1', k: 'Ws' }], lu = (a, b) => a * (b / a) ** rnd();
  for (let i = 0; i < 200; i++) {
    const P = { R1: lu(1, 1e6), R2: i % 5 ? lu(1, 1e9) : NaN, 'CPE1.Q': lu(1e-9, 1e-2), 'CPE1.n': 0.5 + rnd() / 2, W1: lu(1, 1e4), 'Ws1.R': lu(1, 1e4), 'Ws1.τ': lu(0.1, 1e3) }, roles = { Rb: 'R1', Rp: 'R2', Q: 'CPE1' }, o = { Ae: lu(0.01, 10), k: lu(0.01, 10), n: 1 + i % 2, T: 300, c: 1e-6, couple: i % 3 ? 'redox' : 'metal', half: 0.05, fmin: 0.01, Rin: 1e9 };
    ok(JSON.stringify(T.interfaceOf(P, roles, lv, o)) === JSON.stringify(Piezo.interfaceOf(P, roles, lv, o)) && JSON.stringify(T.eisTimes(P, roles, o)) === JSON.stringify(Piezo.eisTimes(P, roles, o)), 'same as the module');
    const q = [lu(1e-9, 1e-5), lu(1e-6, 1e-1), lu(1e-5, 1e-2), lu(0.1, 1), 310]; ok(JSON.stringify(T.ionPair(...q)) === JSON.stringify(Piezo.ionPair(...q)) && JSON.stringify(T.apparent(...q)) === JSON.stringify(Piezo.apparent(...q)), 'ionPair, apparent as the module');
  }
}

/* ---------- complex numbers and impedances of this file ---------- */
const add = (a, b) => [a[0] + b[0], a[1] + b[1]], mul = (a, b) => [a[0] * b[0] - a[1] * b[1], a[0] * b[1] + a[1] * b[0]], inv = a => { const d = a[0] ** 2 + a[1] ** 2; return [a[0] / d, -a[1] / d]; }, div = (a, b) => mul(a, inv(b));
const yCPE = (Q, n, w) => [Q * w ** n * Math.cos(n * Math.PI / 2), Q * w ** n * Math.sin(n * Math.PI / 2)], arc = (R, Q, n, w) => inv(add([1 / R, 0], yCPE(Q, n, w)));
const argmax = (g, lo, hi) => { let a = Math.log(lo), b = Math.log(hi); for (let i = 0; i < 200; i++) { const u = a + (b - a) * 0.382, v = b - (b - a) * 0.382; if (g(Math.exp(u)) > g(Math.exp(v))) b = v; else a = u; } return Math.exp((a + b) / 2); };
const fitOf = (circuit, P, se = {}) => ({ circuit, params: Object.fromEntries(Object.entries(P).map(([k, value]) => [k, { value, se: se[k] ?? 1e-6 * value, fixed: false }])) });
const ARC = 'R1-p(R2,CPE1)', roles = { Rb: 'R1', Rp: 'R2', Q: 'CPE1' }, base = { model: 'interface', roles, fit: { matches: true }, fmin: 1e-4, fmax: 1e7, cell: 'symmetric' };

/* ---------- 2a. capacitance of a CPE from the peak of the impedance and of the admittance ---------- */
for (const n of [0.6, 0.8, 0.95, 1]) {
  const Re = 120, Rt = 3500, Q = 2e-5, r = T.impedanceTransport({ ...base, ...fitOf(ARC, { R1: Re, R2: Rt, 'CPE1.Q': Q, 'CPE1.n': n }) });
  const wz = argmax(w => -arc(Rt, Q, n, w)[1], 1e-4, 1e6);                                    // top of the arc in Z: layer
  rel(val(r, 'tauInt'), 1 / wz, 1e-6, `n ${n}: τ = 1/ω at the top of the arc`); rel(val(r, 'Cint'), 1 / wz / Rt, 1e-6, `n ${n}: C = τ/R_p`); rel(r.fApex, wz / 2 / Math.PI, 1e-6, 'frequency of the top');
  const wy = argmax(w => inv(add([Re, 0], arc(Rt, Q, n, w)))[1], 1e-2, 1e9);                    // top of the arc in Y: electrode
  rel(val(r, 'Cdl'), 1 / wy / (Re * Rt / (Re + Rt)), 1e-6, `n ${n}: Brug C from the admittance`); rel(val(r, 'tauCell'), Re * val(r, 'Cdl'), 1e-12, 'R_b C');
  const b = T.impedanceTransport({ ...base, model: 'blocking', roles: { Rb: 'R1', Rp: '', Q: 'CPE1' }, ...fitOf('R1-CPE1', { R1: Re, 'CPE1.Q': Q, 'CPE1.n': n }) });
  rel(val(b, 'tauCell'), 1 / argmax(w => inv(add([Re, 0], inv(yCPE(Q, n, w))))[1], 1e-2, 1e9), 1e-6, `n ${n}: blocking cell, admittance`);
  // limit: a very large R_p is the blocking cell
  const big = T.impedanceTransport({ ...base, ...fitOf(ARC, { R1: Re, R2: 1e12, 'CPE1.Q': Q, 'CPE1.n': n }) }); rel(val(big, 'Cdl'), val(b, 'Cdl'), 1e-6, 'R_p → ∞ gives the blocking cell');
  ok((n < 1) === r.warnings.some(w => /two capacitances/.test(w)), 'two readings of a CPE are said'); if (n === 1) { rel(val(r, 'Cdl'), Q, 1e-9, 'n = 1: a capacitor'); rel(val(r, 'Cint'), Q, 1e-9, 'n = 1: both agree'); }
}
/* ---------- 2b. charge balance: two electrodes in series, any n ---------- */
{
  const Re = 80, r1 = 900, q1 = 4e-5, A = 0.7;
  for (const n of [0.7, 1]) {
    for (const w of [0.1, 10, 1e4]) { const two = add([Re, 0], mul([2, 0], arc(r1, q1, n, w))), one = add([Re, 0], arc(2 * r1, q1 / 2, n, w)); rel(two[0], one[0], 1e-12, 'two equal interfaces = one with 2R, Q/2'); rel(two[1], one[1], 1e-12, 'imaginary part'); }
    const r = T.impedanceTransport({ ...base, Ae: A, n: 1, T: TK, ...fitOf(ARC, { R1: Re, R2: 2 * r1, 'CPE1.Q': q1 / 2, 'CPE1.n': n }) }), tau1 = (r1 * q1) ** (1 / n);
    rel(val(r, 'rct'), r1 * A, 1e-9, 'r_ct of one electrode'); rel(val(r, 'CdlA') * A, tau1 / r1, 1e-9, `n ${n}: capacitance of one electrode`); rel(val(r, 'tauInt'), tau1, 1e-9, 'one electrode and the cell share the time constant');
    // the same charge crosses both interfaces: q = C_cell V = C_1 V/2
    rel(val(r, 'Cint'), val(r, 'CdlA') * A / 2, 1e-12, 'charge balance');
    rel(val(r, 'j0'), RG * TK / F / (r1 * A), 1e-6, 'j₀ = RT/(F r_ct)');
    // independent: slope of the Butler–Volmer equation at zero overpotential
    const j0 = val(r, 'j0'), f = F / RG / TK, bv = e => j0 * (Math.exp(0.3 * f * e) - Math.exp(-0.7 * f * e)), h = 1e-6; rel(2 * h / (bv(h) - bv(-h)), r1 * A, 1e-6, 'dη/dj at 0 is r_ct, also for α ≠ 0.5');
  }
}
/* ---------- 2c. diffusion in a cell with two electrodes, solved here ---------- */
{
  // iω c = D c″, the flux enters at x = 0 and leaves at x = L; finite volumes, complex tridiagonal solution -> [c(0) − c(L)] / flux
  const cellZ = (D, L, w, N = 4000) => { const h = L / N, k = D / h / h, a = Array(N), g = Array(N); for (let i = 0; i < N; i++) { const d = [(i === 0 || i === N - 1 ? 1 : 2) * k, w], s = i === 0 ? [1 / h, 0] : i === N - 1 ? [-1 / h, 0] : [0, 0], m = i ? add(d, mul([k, 0], a[i - 1])) : d; a[i] = div([-k, 0], m); g[i] = div(i ? add(s, mul([k, 0], g[i - 1])) : s, m); } for (let i = N - 2; i >= 0; i--) { const t = mul(a[i], g[i + 1]); g[i] = [g[i][0] - t[0], g[i][1] - t[1]]; } const e = h / 2 / D; return [g[0][0] - g[N - 1][0] + 2 * e, g[0][1] - g[N - 1][1]]; };
  const D = 3e-6, L = 0.04, A = 0.5, c = 2e-6, n = 1, tanhZ = (R, tau, w) => { const s = [Math.sqrt(w * tau / 2), Math.sqrt(w * tau / 2)], e = 2 * s[0], t = div([Math.sinh(e), Math.sin(2 * s[1])], [Math.cosh(e) + Math.cos(2 * s[1]), 0]); return mul([R, 0], div(t, s)); };
  // both forms at concentration c: each electrode's Nernst potential moves by RT/(nF)·(δc_O/c + δc_R/c), flux = I/(nFA)
  const K = 2 * RG * TK / (n * n * F * F * A * c), R0 = K * L / D, half = (L / 2) ** 2 / D;
  for (const w of [0.02, 0.3, 3]) { const z = cellZ(D, L, w).map(v => v * K), s = tanhZ(R0, half, w), wrong = tanhZ(R0, 4 * half, w); ok(Math.hypot(z[0] - s[0], z[1] - s[1]) < 2e-3 * Math.hypot(...s), `ω ${w}: tanh element with half of the spacing: ${z} ${s}`); ok(Math.hypot(z[0] - wrong[0], z[1] - wrong[1]) > 0.02 * Math.hypot(...s), 'not with the whole spacing'); }
  const x = { ...base, Ae: A, n, T: TK, c, couple: 'redox', spacing: L };
  const s = T.impedanceTransport({ ...x, ...fitOf('R1-p(R2,CPE1)-Ws1', { R1: 10, R2: 100, 'CPE1.Q': 1e-6, 'CPE1.n': 1, 'Ws1.R': R0, 'Ws1.τ': half }) }); rel(val(s, 'Dw'), D * 1e-4, 1e-9, 'Ws: D in m² s⁻¹');
  // high frequency: the numerical cell gives the coefficient of W (cell: both electrodes)
  const w = 400, z = cellZ(D, L, w, 40000).map(v => v * K), sw = z[0] * Math.sqrt(w); rel(-z[1], z[0], 2e-2, '45°');
  const W = T.impedanceTransport({ ...x, ...fitOf('R1-p(R2-W1,CPE1)', { R1: 10, R2: 100, 'CPE1.Q': 1e-6, 'CPE1.n': 1, W1: sw }) }); rel(val(W, 'Dw'), D * 1e-4, 0.03, 'W: D from the numerical cell');
  // metal and its ion: one species, half the response, so the same D gives half the coefficient
  const Me = T.impedanceTransport({ ...x, couple: 'metal', ...fitOf('R1-p(R2-W1,CPE1)', { R1: 10, R2: 100, 'CPE1.Q': 1e-6, 'CPE1.n': 1, W1: sw / 2 }) }); rel(val(Me, 'Dw'), D * 1e-4, 0.03, 'metal couple'); ok(/standard concentration/.test(held(Me, 'k0')), 'k⁰ of a metal withheld');
  rel(val(W, 'k0'), RG * TK / (F * F * 50 * A * c), 1e-6, 'k⁰ = RT/(n²F²A R_ct c)'); ok(W.items.filter(q => ['j0', 'k0', 'Dw'].includes(q.id)).every(q => q.basis === 'exploratory'), 'exploratory');
}
/* ---------- 2d. relaxation between walls; ambipolar D and conductivity from linear Nernst–Planck–Poisson ---------- */
{
  const D = 5e-11, L = 1e-3, N = 200, h = L / N, dt = 0.2 * h * h / D; let c = Array.from({ length: N }, (_, i) => (i < N / 4 ? 1 : 0)); const dif = () => c[0] - c[N - 1], step = m => { for (let q = 0; q < m; q++) c = c.map((v, i) => v + D * dt / h / h * ((i ? c[i - 1] : v) - 2 * v + (i < N - 1 ? c[i + 1] : v))); };
  step(40000); const a = dif(); step(20000); const tau = 20000 * dt / Math.log(a / dif()); rel(val(T.transientDiffusivity({ taud: tau, L }), 'Damb'), D, 1e-3, 'slowest relaxation between two walls gives D');
  const Dp = 8e-11, Dm = 2e-11, cs = 100, eps = 15 * 8.8541878128e-12, k = Math.PI / L, g = F * F * cs / (eps * RG * TK);
  // d/dt (c₊, c₋) = −[[D₊(k² + g), −D₊g], [−D₋g, D₋(k² + g)]]: slow root = salt, fast root = charge
  const tr = (Dp + Dm) * (k * k + g), det = Dp * Dm * (k ** 4 + 2 * k * k * g), fast = (tr + Math.sqrt(tr * tr - 4 * det)) / 2, slow = det / fast, Damb = slow / k / k, sigma = (fast - (Dp + Dm) * 0) * eps / 100;
  const r = T.ionDiffusivities({ salt: '1:1', Damb, seDamb: Damb * 0.01, sigma, seSigma: sigma * 0.01, cSalt: cs * 1e-6, ionicity: 1, T: TK });
  rel(val(r, 'Dhi'), Dp, 1e-5, 'D of the faster ion'); rel(val(r, 'Dlo'), Dm, 1e-5, 'D of the slower ion'); rel(val(r, 'tHi'), 0.8, 1e-5, 't'); rel(val(r, 'tHi') + val(r, 'tLo'), 1, 1e-12, 'Σt = 1');
  rel(val(T.ionDiffusivities({ salt: '1:1', Damb, sigma: sigma * 0.6, cSalt: cs * 1e-6, ionicity: 0.6, T: TK }), 'Dhi'), Dp, 1e-5, 'ionicity 0.6'); ok(r.warnings.some(w => /which ion/.test(w)), 'ions are not named');
  // errors: Monte Carlo of the two inputs, solved here by the definitions
  const got = []; for (let i = 0; i < 20000; i++) { const s = (Dp + Dm) * (1 + 0.01 * gauss()), d = 2 * Dp * Dm / (Dp + Dm) * (1 + 0.01 * gauss()); got.push((s + Math.sqrt(s * s - 2 * d * s)) / 2); } const m = got.reduce((a, b) => a + b) / got.length; rel(get(r, 'Dhi').se, Math.sqrt(got.reduce((a, b) => a + (b - m) ** 2, 0) / got.length), 0.03, 'SE against Monte Carlo');
  ok(/within two standard errors/.test(held(T.ionDiffusivities({ salt: '1:1', Damb: (Dp + Dm) / 2 * 0.97, seDamb: Damb * 0.04, sigma, cSalt: cs * 1e-6, ionicity: 1, T: TK }), 'tHi')), 'near D₊ = D₋ the split is withheld');
  const over = T.ionDiffusivities({ salt: '1:1', Damb: 6e-11, sigma, cSalt: cs * 1e-6, ionicity: 1, T: TK }); ok(/no pair/.test(held(over, 'Dhi')) && !get(over, 'Dhi') && over.ratio > 1, 'impossible pair'); rel(val(over, 'Dsum'), Dp + Dm, 1e-5, 'the sum stays');
  ok(T.ionDiffusivities({ salt: '1:1', Damb: 4.99e-11, sigma, cSalt: cs * 1e-6, ionicity: 1, T: TK }).warnings.some(w => /close to its limit/.test(w)), 'ill-conditioned split is said');
}
/* ---------- 2e. discharge of the cell through a voltmeter ---------- */
{
  const Rb = 1e3, Rp = 1e7, C = 1e-6, sim = Rin => { let v = 1, t = 0; const h = 1e-4 * C * Math.min(Rin, Rp); while (v > Math.exp(-1)) { const s = q => -q / C * (1 / Rp + 1 / (Rb + Rin)); const a = s(v), b = s(v + h * a / 2); v += h * b; t += h; } return t; };
  const run = Rin => T.impedanceTransport({ ...base, roles: { ...roles, Q: 'C1' }, Rin, ...fitOf('R1-p(R2,C1)', { R1: Rb, R2: Rp, C1: C }) }), warn = r => r.warnings.some(w => /R_in C assumes/.test(w));
  rel(val(run(1e5), 'tauMeas'), sim(1e5), 0.03, 'R_b ≪ R_in ≪ R_p'); ok(!warn(run(1e5)) && warn(run(1e9)) && warn(run(2e3)), 'outside of these limits the text says so'); rel(+run(1e9).warnings.find(w => /R_in C/.test(w)).match(/([\d.]+) times/)[1], 1e9 * C / sim(1e9), 0.02, 'factor');
  ok(!get(run(1e5), 'Cint') && val(run(1e5), 'C') === C, 'a capacitor has one capacitance');
}
/* ---------- 2f. dimensions: results follow a change of the unit of ohm, second and centimetre ---------- */
{
  const P = { R1: 150, R2: 8e3, 'CPE1.Q': 3e-6, 'CPE1.n': 0.85, 'Ws1.R': 40, 'Ws1.τ': 7 }, go = (r, s, l) => T.impedanceTransport({ ...base, fmin: 1e-4 / s, fmax: 1e7 / s, k: 0.2 / l, Rin: 1e6 * r, Ae: 0.6 * l * l, spacing: 0.05 * l, ...fitOf('R1-p(R2,CPE1)-Ws1', { R1: P.R1 * r, R2: P.R2 * r, 'CPE1.Q': P['CPE1.Q'] / r * s ** 0.85, 'CPE1.n': 0.85, 'Ws1.R': 40 * r, 'Ws1.τ': 7 * s }) });
  const a = go(1, 1, 1), b = go(3, 5, 7), dim = { sigma: 1 / 21, Cint: 5 / 3, Cdl: 5 / 3, tauInt: 5, tauCell: 5, tauMeas: 5, CdlA: 5 / 3 / 49, rct: 3 * 49, Dw: 49 / 5 };
  for (const [id, f] of Object.entries(dim)) rel(val(b, id) / val(a, id), f, 1e-9, `dimension of ${id}`);
  rel(val(a, 'sigma'), 0.2 / 150, 1e-12, 'σ = k/R');
  const t = T.transientDiffusivity({ taud: 100, L: 1e-3, taur: 2, ell: 5e-3, seTaud: 5, seTaur: 0.2 }); rel(val(t, 'Dpor'), 1.25e-5, 1e-12, 'ℓ²/τ'); rel(get(t, 'Damb').se / val(t, 'Damb'), 0.05, 1e-12, 'relative error of τ'); ok(t.items.every(q => q.basis === 'exploratory'), 'exploratory');
}
/* ---------- 3. noisy spectra fitted with EIS-01: values and errors ---------- */
{
  const truth = { R1: 200, R2: 5000, 'CPE1.Q': 1e-6, 'CPE1.n': 0.85 }, f = Array.from({ length: 61 }, (_, i) => 1e6 * 10 ** (-i / 7.5)), runs = [];
  for (let i = 0; i < 80; i++) { const z = f.map(q => add([truth.R1, 0], arc(truth.R2, truth['CPE1.Q'], 0.85, 2 * Math.PI * q))), s = { f, x: [], y: [] }; for (const q of z) { const m = 0.01 * Math.hypot(...q); s.x.push(q[0] + m * gauss()); s.y.push(-q[1] + m * gauss()); }
    const r = fitEIS(s, ARC); runs.push(T.impedanceTransport({ ...base, fmin: f.at(-1), fmax: f[0], k: 0.1, Ae: 1, circuit: r.circuit, params: Object.fromEntries(Object.keys(r.P).map(k => [k, { value: r.P[k], se: Number.isFinite(r.se[k]) ? r.se[k] : null, fixed: false }])) })); }
  const exact = T.impedanceTransport({ ...base, k: 0.1, Ae: 1, ...fitOf(ARC, truth) });
  for (const id of ['sigma', 'Cint', 'Cdl', 'tauInt', 'tauCell', 'rct']) {
    const v = runs.map(r => val(r, id)), m = v.reduce((a, b) => a + b) / v.length, sd = Math.sqrt(v.reduce((a, b) => a + (b - m) ** 2, 0) / (v.length - 1)), se = runs.map(r => get(r, id).se).reduce((a, b) => a + b) / v.length, one = ['sigma', 'rct'].includes(id);
    ok(Math.abs(m - val(exact, id)) < 4 * sd / Math.sqrt(80) + 2e-3 * m, `${id}: no bias (${m})`); ok(get(runs[0], id).seKind === (one ? 'standard-error' : 'upper-bound'), `${id}: kind of error`); ok(one ? se / sd > 0.75 && se / sd < 1.33 : se > 0.95 * sd, `${id}: ± ${se} against the scatter ${sd}`);
  }
}
/* ---------- 4. refusals, withheld values, defects of the bare functions ---------- */
{
  const P = { R1: 100, R2: 1e4, 'CPE1.Q': 1e-5, 'CPE1.n': 0.9 }, go = (o = {}, p = {}) => { const q = { ...base, ...fitOf(ARC, P), ...o }; q.params = { ...q.params, ...p }; return T.impedanceTransport(q); }, err = (r, re, m) => ok(re.test(r.error || ''), `${m}: ${JSON.stringify(r).slice(0, 200)}`);
  // the bare source calls a cell without a usable R_p "blocking"; the wrapper refuses
  for (const v of [NaN, -5, 0]) { ok(T.interfaceOf({ ...P, R2: v }, roles, [], { Ae: 1 }).cls === 'blocking', 'source: blocking'); err(go({}, { R2: { value: v, se: 1 } }), /R2 = .* not a possible value/, 'R_p'); }
  err(go({}, { R2: undefined }), /missing from the fit/, 'missing'); err(go({}, { R2: { value: null, se: null } }), /missing/, 'null'); err(go({}, { 'CPE1.n': { value: 1.4, se: 0.1 } }), /possible/, 'n > 1'); err(go({}, { R1: { value: Infinity, se: null } }), /possible/, 'infinite'); err(go({}, { R1: { value: '100', se: 1 } }), /possible/, 'text'); err(go({}, { R1: { value: 100, se: NaN } }), /standard error/, 'NaN error');
  err(go({ model: undefined }), /state the model/, 'model'); err(go({ model: 'blocking' }), /fits the model "interface"/, 'wrong model'); err(go({ roles: { Rb: 'R1', Q: 'CPE1' } }), /state the element/, 'role'); err(go({ roles: { Rb: 'R2', Rp: 'R1', Q: 'CPE1' } }), /R2 is not the element/, 'exchanged roles'); err(go({ cell: undefined }), /state the cell/, 'cell'); err(go({ fmin: undefined }), /frequency range/, 'range'); err(go({ T: 0 }), /T must be/, 'T'); err(go({ k: '0.1' }), /k must be/, 'text');
  for (const [c, re] of [['R1-p(R2,CPE1)-p(R3,CPE2)', /two arcs/], ['R1-p(R2,CPE1)-CPE2', /followed by/], ['R1-p(R2,CPE1)-Wo1', /reflecting/], ['R1-p(R2-W1,CPE1)-W2', /two diffusion/], ['p(R1,C1)', /supported/], ['', /supported/], ['R1-R2-CPE1', /supported/]]) err(T.circuitRoles(c), re, c);
  for (const [c, q] of [['R1-p(CPE1,R2)', ['R1', 'R2', 'CPE1', '']], ['L1-R1-p(R2,C1)', ['R1', 'R2', 'C1', '']], ['R1-p(CPE1,R2-Ws1)', ['R1', 'R2', 'CPE1', 'Ws1']], ['R1-p(R2,CPE1)-W1', ['R1', 'R2', 'CPE1', 'W1']], ['L1-R1-C1', ['R1', '', 'C1', '']]]) { const r = T.circuitRoles(c); ok([r.roles.Rb, r.roles.Rp, r.roles.Q, r.W.join()].join() === q.join(), `${c}: ${JSON.stringify(r)}`); }
  // not determined, poorly known, fixed
  const u = go({ k: 1, Ae: 1, n: 1, T: TK }, { R2: { value: 1e4, se: null } }); ok(/not determined/.test(held(u, 'tauInt')) && /not determined/.test(held(u, 'j0')) && val(u, 'sigma') > 0, 'an undetermined R_p withholds what needs it, σ stays');
  ok(/± 80 %/.test(held(go({}, { 'CPE1.Q': { value: 1e-5, se: 8e-6 } }), 'Cdl')), 'known within 80 %: withheld'); const x = go({}, { 'CPE1.n': { value: 0.9, se: null, fixed: true } }); ok(val(x, 'Cdl') > 0 && x.warnings.some(w => /was fixed/.test(w)), 'fixed value is said');
  // the ± of τ = (R_p Q)^(1/n) for fully correlated parameters, by hand: no correlation can exceed it
  { const e = { R2: 300, 'CPE1.Q': 4e-7, 'CPE1.n': 0.02 }, y = go({}, Object.fromEntries(Object.entries(e).map(([k, se]) => [k, { value: P[k], se }]))), it = get(y, 'tauInt'); rel(it.se / it.value, (0.03 + 0.04) / 0.9 + Math.abs(Math.log(1e4 * 1e-5)) / 0.81 * 0.02, 1e-6, 'upper bound of the error'); ok(it.seKind === 'upper-bound', 'named as a bound'); }
  // arc not closed at either end
  const low = go({ fmin: 10, Ae: 1 }); ok(low.extrapolated && low.warnings.some(w => /below the lowest/.test(w)) && get(low, 'tauInt').basis === 'exploratory', 'top not reached'); const hi = go({ fmax: 1e-3, k: 1 }); ok(hi.warnings.some(w => /not separated/.test(w)) && get(hi, 'sigma').basis === 'exploratory', 'top above the range');
  // missing entries are named, nothing is assumed
  const no = go(); for (const [id, re] of [['sigma', /geometry/], ['tauMeas', /voltmeter/], ['j0', /area.*electrons.*temperature/], ['k0', /concentration.*reaction/]]) ok(re.test(held(no, id)), `${id}: ${held(no, id)}`);
  const other = go({ cell: 'other', Ae: 1, n: 1, T: TK }); ok(['CdlA', 'rct', 'j0', 'k0'].every(id => /two equal electrodes/.test(held(other, id))), 'unequal electrodes');
  rel(get(go({ k: 0.5, ukRel: 0.03 }, { R1: { value: 100, se: 4 } }), 'sigma').se, 0.005 * 0.05, 1e-6, 'geometry and fit in quadrature');
  err(T.transientDiffusivity({ taud: -1, L: 1 }), /above zero/, 'τ < 0'); ok(T.transientDiffusivity({}).withheld.length === 2, 'nothing given');
  for (const [k, v, re] of [['salt', undefined, /1:1/], ['salt', '2:1', /1:1/], ['ionicity', undefined, /ionicity/], ['T', undefined, /temperature/], ['cSalt', 0, /concentration/], ['seDamb', -1, /seDamb/]]) err(T.ionDiffusivities({ salt: '1:1', Damb: 1e-11, sigma: 1e-3, cSalt: 1e-3, ionicity: 1, T: 300, [k]: v }), re, k);
  ok(T.LIMITS.length === 5 && T.LIMITS.every(q => q.length === 2), 'list of what is not offered');
}
/* ---------- 5. independent review of 2f13b9f ---------- */
{
  const w = f => 2 * Math.PI * f, arc = (R, C) => f => { const x = w(f) * R * C; return [R / (1 + x * x), -R * x / (1 + x * x)]; }, sum = (...z) => f => z.map(q => q(f)).reduce((a, b) => [a[0] + b[0], a[1] + b[1]]);
  const fr = Array.from({ length: 81 }, (_, i) => 1e6 / 10 ** (i / 10)), sweep = z => ({ f: fr, x: fr.map(q => z(q)[0]), y: fr.map(q => -z(q)[1]) });
  const use = (z, fixed) => { const r = fitEIS(sweep(z), 'R1-p(R2,CPE1)', fixed ? { fixed } : {}); return { r, o: { circuit: 'R1-p(R2,CPE1)', model: 'interface', roles: { Rb: 'R1', Rp: 'R2', Q: 'CPE1' }, params: Object.fromEntries(Object.entries(r.P).map(([k, value]) => [k, { value, se: Number.isFinite(r.se[k]) ? r.se[k] : null, fixed: !!fixed?.[k] }])), fmin: 0.01, fmax: 1e6, cell: 'symmetric', k: 0.05, Ae: 4, n: 1, T: TK, c: 1e-5, couple: 'redox', Rin: 1e7 } }; };
  // finding 1: gel arc 200 ohm and interface arc 5000 ohm under 50 ohm of leads, fitted with one arc. sigma is 0.05/200 = 2.5e-4; the fit gave 1.018e-3 +- 4.6e-5
  const two = use(sum(() => [50, 0], arc(200, 1e-6), arc(5000, 2e-5))); ok(two.r.warnings.some(q => /^residual 20.3 %/.test(q)), 'EIS-01 reports the misfit');
  const miss = T.impedanceTransport({ ...two.o, fit: { matches: false, notes: two.r.warnings } });
  ok(miss.items.length === 0 && ['sigma', 'Cint', 'Cdl', 'tauInt', 'tauCell', 'tauMeas', 'CdlA', 'rct', 'j0', 'k0'].every(id => /does not match.*20\.3 %/.test(held(miss, id))), 'a mismatch withholds every value with the reason'); ok(miss.inputs.length === 4 && /circuit/.test(miss.warnings[0]), 'the fitted parameters stay visible, the user is sent back to the fit');
  for (const fit of [undefined, null, {}, { matches: 'yes' }]) ok(/does the fitted curve match/.test(T.impedanceTransport({ ...two.o, fit }).error), 'an unstated match is refused, not assumed');
  const one = use(sum(() => [200, 0], arc(5000, 2e-5))), good = T.impedanceTransport({ ...one.o, fit: { matches: true } }); rel(val(good, 'sigma'), 2.5e-4, 1e-9, 'control: sigma'); rel(val(good, 'rct'), 1e4, 1e-9, 'control: r_ct'); ok(get(good, 'sigma').basis === 'derived', 'control: derived');
  // finding 3: the same circuit read the other way round. Conductivity and relative permittivity written out here
  const P = o => Object.fromEntries(Object.entries(o).map(([k, value]) => [k, { value, se: value / 100 }])), bulk = { circuit: 'R1-p(R2,CPE1)', model: 'interface', roles: { Rb: 'R1', Rp: 'R2', Q: 'CPE1' }, params: P({ R1: 5, R2: 1e4, 'CPE1.Q': 2e-11, 'CPE1.n': 0.95 }), fmin: 10, fmax: 1e7, cell: 'symmetric', k: 0.05, Ae: 1, fit: { matches: true } }, b = T.impedanceTransport(bulk);
  rel(b.ifGel.sigma, 0.05 / 1e4, 1e-12, 'sigma if the arc is the gel'); ok(b.ifGel.permittivity === null && ['Cint', 'CdlA'].every(id => get(b, id).basis === 'exploratory') && get(b, 'tauInt').basis === 'derived', 'CPE: no permittivity, and nothing of the Hsu-Mansfeld capacitance is called derived'); const bc = T.impedanceTransport({ ...bulk, circuit: 'R1-p(R2,C1)', roles: { ...bulk.roles, Q: 'C1' }, params: P({ R1: 5, R2: 1e4, C1: 1e-11 }) }); rel(bc.ifGel.permittivity, 1e-11 * 0.05 / 8.8541878128e-14, 1e-12, 'ideal C: permittivity if the arc is the gel'); ok(bc.warnings.some(q => /permittivity 5\.65/.test(q)) && get(bc, 'CdlA').basis === 'derived', 'ideal C: named');
  ok(b.warnings.some(q => /your statement/.test(q) && /5\.00e-6 S cm/.test(q) && !/permittivity/.test(q)) && val(b, 'sigma') === 0.01, 'both readings are named, the stated one is kept'); ok(good.warnings.some(q => /your statement/.test(q)), 'the assumption is named for every arc, without a limit');
  const nok = T.impedanceTransport({ ...bulk, k: null }); ok(nok.ifGel === null && nok.warnings.some(q => /your statement/.test(q)), 'no geometry: the statement alone');
  // finding 4: corner of R-CPE at |Z_CPE| = R, omega = (R Q)^(-1/n)
  const block = (fmin, fmax, el = 'CPE1') => T.impedanceTransport({ circuit: `R1-${el}`, model: 'blocking', roles: { Rb: 'R1', Q: el }, params: P(el === 'C1' ? { R1: 100, C1: 1e-6 } : { R1: 100, 'CPE1.Q': 1e-6, 'CPE1.n': 0.9 }), fmin, fmax, cell: 'symmetric', k: 0.05, Ae: 1, Rin: 1e7, fit: { matches: true } }), fc = (100 * 1e-6) ** (-1 / 0.9) / (2 * Math.PI), basis = (r, id) => get(r, id).basis;
  const high = block(0.01, 10); rel(high.fCorner, fc, 1e-9, 'corner frequency'); ok(high.extrapolated && high.warnings.some(q => /above the highest/.test(q)) && ['sigma', 'Cdl', 'tauCell', 'tauMeas', 'CdlA'].every(id => basis(high, id) === 'exploratory'), 'corner above the window');
  const lowc = block(1e5, 1e7); ok(lowc.warnings.some(q => /below the lowest/.test(q)) && basis(lowc, 'sigma') === 'derived' && basis(lowc, 'Cdl') === 'exploratory', 'corner below the window: the resistance is seen, the capacitance is not');
  const inside = block(1, 1e6); ok(!inside.extrapolated && inside.items.every(q => q.basis === 'derived') && !inside.warnings.some(q => /corner/.test(q)), 'control: corner inside');
  const c1 = block(0.01, 10, 'C1'); ok(basis(c1, 'sigma') === 'exploratory' && basis(c1, 'C') === 'derived' && basis(c1, 'tauCell') === 'exploratory', 'ideal C: known at low frequency, R is not'); ok(['C', 'CdlA', 'tauMeas'].every(id => basis(block(1e5, 1e7, 'C1'), id) === 'exploratory'), 'ideal C, corner below');
  // finding 5
  for (const c of ['R1-p(R1,CPE1)', 'R1-p(R1-W1,CPE1)', 'L1-R1-p(CPE1,R1)-W1', 'R1-p(R2-W1,C1)-W1']) ok(/twice/.test(T.circuitRoles(c).error), `${c} is refused`); ok(!T.circuitRoles('R1-p(R2,CPE1)').error && !T.circuitRoles('R1-C1').error, 'control: equal numbers of different kinds');
}
console.log(`ok piezo-eis: ${count} checks`);
