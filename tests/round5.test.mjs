// Fix round 5 (docs/FIX-ROUND-5.md): j0 of a transport-limited fast interface, and the guards of CV, GCD, electrolyser, piezo and membrane
// that were still open after round 4. All fixtures synthetic, expected values from closed forms written here. The last test puts each old
// behaviour back and expects the matching check to fail.
import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const DIR = new URL('../components/electrochemistry/', import.meta.url), BOX = new URL('../toolbox/', import.meta.url);
const near = (a, b, tol, m = '') => assert.ok(Math.abs(a - b) <= tol * Math.abs(b), `${m} ${a} vs ${b}`);
const nf = 96485.33212 / (8.314462618 * 298.15);
const rng = seed => { let a = seed; const u = () => { a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; return () => Math.sqrt(-2 * Math.log(u() + 1e-300)) * Math.cos(2 * Math.PI * u()); };

/* ---------- PIEZO: transport-limited j0 ---------- */
// U(i) = i R + eta with alpha 0.5. Fast interface: eta = ln[(1 + i/ilc) / (1 - i/ila)] / nf (Nernst). With kinetics the root of
// i/j0 = (1 - i/ila) e^(nf eta/2) - (1 + i/ilc) e^(-nf eta/2), a quadratic in e^(nf eta/2). Not taken from the module.
const curve = ({ R = 10, j0 = Infinity, ila, ilc = ila, span, n = 41, noise = 1, seed = 1, U0 = 0 }) => {
  const eta = i => { const a = 1 - i / ila, c = 1 + i / ilc; if (j0 === Infinity) return Math.log(c / a) / nf; const b = i / j0; return 2 / nf * Math.log((b + Math.sqrt(b * b + 4 * a * c)) / (2 * a)); };
  const g = rng(seed), U = [], c = [];
  for (let k = 0; k < n; k++) {
    const u = span * (2 * k / (n - 1) - 1); let lo = -ilc * (1 - 1e-13), hi = ila * (1 - 1e-13);
    for (let q = 0; q < 200; q++) { const m = (lo + hi) / 2; if (m * R + eta(m) < u) lo = m; else hi = m; }
    U.push(u + U0); c.push((lo + hi) / 2);
  }
  const mx = Math.max(...c.map(Math.abs));
  return { U, I: c.map(i => i + noise * (0.004 * i * g() + 0.001 * mx * g())) };
};
const fastLimited = P => {
  // the case documented as open in round 4 (R 10 ohm, Rct/R 0.001, 0.3 V), without and with noise; then other limits, unequal limits, an offset
  const cases = [{ j0: 1 / (nf * 0.01), ila: 0.024, span: 0.3, noise: 0 }, { j0: 1 / (nf * 0.01), ila: 0.024, span: 0.3 }, { j0: 1 / (nf * 0.5), ila: 0.024, span: 0.3 },
    { ila: 0.009, span: 0.3 }, { ila: 0.018, ilc: 0.027, span: 0.3 }, { ila: 0.045, span: 0.6, U0: 0.2 }];
  for (const [k, c] of cases.entries()) {
    const d = curve({ ...c, seed: 40 + k }), r = P.polarizationFit(d.U, d.I, { cfg: 'three' }), m = `case ${k}`;
    assert.ok(Number.isNaN(r.j0) && r.status !== 'ok' && r.se === null, `${m}: j0 ${r.j0}`);
    assert.ok(r.warnings.includes('j0-undetermined')); assert.match(r.notes['j0-undetermined'], /reaches a limiting current.*unconstrained fit, not results/, m);
    assert.ok(r.j0Fit > 0 && r.unconstrained.includes('j0Fit') && r.unconstrained.includes('il'), m + ': the exploratory fit stays, labelled');
    assert.ok(r.transportLimit.dChi2 <= 25 || r.transportLimit.dChi2Nominal <= 4, m);
    if (!(c.j0 < 0.5)) { near(r.R, 10, 0.05, m + ' R'); near(r.transportLimit.ila, c.ila, 0.02, m + ' ila'); near(r.transportLimit.ilc, c.ilc ?? c.ila, 0.02, m + ' ilc'); }
  }
};
const fastSym = P => {
  const l = [0.018, 0.012].map((il, s) => { const a = i => 4 / nf * Math.atanh(i / il), g = rng(7 + s), U = [], I = []; for (let k = 0; k < 41; k++) { const i = (k / 20 - 1) * il * 0.97; U.push(i * 10 + a(i) ); I.push(i * (1 + 0.004 * g())); } return { U, I, il }; });
  for (const c of l) { const r = P.polarizationFit(c.U, c.I, { cfg: 'sym' }); assert.ok(Number.isNaN(r.j0), `sym il ${c.il}: ${r.j0}`); }
};
const limitedNulls = P => {
  let n = 0;
  for (const k of [0.4, 0.9, 2]) for (const span of [0.1, 0.3]) for (const f of [1, 1.7]) for (const seed of [1, 2]) { const d = curve({ ila: k * span / 10, ilc: f * k * span / 10, span, seed: 100 * seed + n++ }), r = P.polarizationFit(d.U, d.I, { cfg: 'three' }); assert.ok(Number.isNaN(r.j0), `il ${k}, ${span} V, ${f}, ${seed}: j0 ${r.j0}`); }
};
const limitedControls = P => {
  // real kinetics with the same limiting current: kept, with the value they had before (noise within 0.4 %)
  for (const [ratio, k, seed] of [[1, 2, 1], [1, 2, 2], [3, 1.2, 1], [3, 1.2, 2], [3, 5, 1]]) {
    const j0 = 1 / (nf * ratio * 10), d = curve({ j0, ila: k * 0.3 / (10 * (1 + ratio)), span: 0.3, seed }), r = P.polarizationFit(d.U, d.I, { cfg: 'three' });
    near(r.j0, j0, 0.1, `Rct/R ${ratio} il ${k} seed ${seed}`); assert.equal(r.unconstrained, undefined); assert.equal(r.status, 'ok'); assert.ok(r.transportLimit.dChi2 > 25);
  }
  const d = curve({ j0: 1 / (nf * 30), ila: 0.05, span: 0.1 }), r = P.polarizationFit(d.U, d.I, { cfg: 'three', lim: false }); assert.equal(r.transportLimit, undefined, 'no limiting current asked for');
};
const eventLabels = P => {
  // 5 mV/kPa response to a 50 ms ramp of 10 kPa: tau_r 50 ms, tau_d 0.3 s, 100 samples/s
  const G = t => (t <= 0 ? 0 : 0.3 * (1 - Math.exp(-t / 0.3)) - 0.05 * (1 - Math.exp(-t / 0.05))), f = t => 0.05 * (G(t - 20) - G(t - 20.05)) / 0.05, t = Array.from({ length: 6001 }, (_, i) => +(i / 100).toFixed(2));
  const V = t.map(f), X = t.map(x => 10 * Math.min(1, Math.max(0, (x - 20) / 0.05))), top = Math.max(...V), ev = P.detectEvents(t, V, X);
  assert.equal(ev.list.length, 1); assert.ok(ev.list[0].R > 0.1, 'the change of 0.05 s is read too long'); assert.match(ev.notes.join(), /upper limit/);
  const o = P.analyzeEvents(t, V, ev.list, { model: 'rd' })[0].o; assert.equal(o.sh.nAvg, 21); assert.ok(o.sh.vPeak < 0.91 * top); near(o.sh.vTop, top, 1e-9, 'unaveraged top'); assert.match(o.F.peak.basis, /sudden load change.*higher and earlier/);
  const slow = P.detectEvents(t, t.map(() => 0), t.map(x => 10 * Math.min(1, Math.max(0, (x - 20) / 5)))); assert.deepEqual(slow.notes, []);
};

/* ---------- CV ---------- */
const cvOf = (rates, make) => rates.map(v => { const E = [], I = []; for (let c = 0; c < 2; c++) for (const d of [1, -1]) for (let k = 0; k <= 400; k++) { const e = d > 0 ? k / 500 : 0.8 - k / 500; E.push(e); I.push(make(e, d, v)); } return { v, E, I, label: 's' + v }; });
const bell = (e, m, w = 0.03) => Math.exp(-(((e - m) / w) ** 2));
const RATES = [10, 20, 50, 100];
const peakDefinition = C => {
  // peaks at exactly 0.450 and 0.380 V above a line of slope s: the curve's own top lies where the bell's slope is -s
  const make = s => (e, d, v) => Math.sqrt(v / 100) * (d * bell(e, d > 0 ? 0.45 : 0.38) + s * (e - 0.4)), run = (s, o) => C.kinetics(C.prepareCurves(cvOf(RATES, make(s))), { base: 'linear', system: 'solution', A: 1, C: 1, D: 1e-5, model: 'quasi', ...o });
  const E = r => r.peaks.map(p => [p.pa.E, p.pc.E]);
  const b = run(12, { peakDefinition: 'baseline' }); for (const [a, c] of E(b)) { near(a, 0.45, 2e-3, 'E_pa'); near(c, 0.38, 2e-3, 'E_pc'); }
  assert.deepEqual(b.peakDefinition, { requested: 'baseline', used: ['baseline'], mixed: false }); assert.equal(b.qualified, true);
  // the top of the curve: root of 2 (e - m) / w^2 exp(-((e - m) / w)^2) = s
  let lo = 0.45, hi = 0.45 + 0.03 / Math.SQRT2; for (let k = 0; k < 99; k++) { const m = (lo + hi) / 2; if (2 * (m - 0.45) / 9e-4 * bell(m, 0.45) < 12) lo = m; else hi = m; }
  const c = run(12, { peakDefinition: 'curve' }); for (const p of c.peaks) { if (p.pa.valid) near(p.pa.E, lo, 2e-3, 'top of the curve'); else assert.match(p.pa.why, /no maximum/); }
  // the reported defect: a capacitive slope grows with v, the peak with v^1/2, so 'auto' reads the slow rates at the top of the curve and the fast
  // ones above the baseline: a shift of 20 mV that is not kinetics
  const wide = (e, d, v) => Math.sqrt(v / 100) * d * bell(e, d > 0 ? 0.45 : 0.38, 0.05) + 20 * v / 100 * (e - 0.4), auto = C.kinetics(C.prepareCurves(cvOf(RATES, wide)), { base: 'linear' });
  assert.ok(Math.max(...auto.peaks.map(p => p.pa.E)) - Math.min(...auto.peaks.map(p => p.pa.E)) > 0.01);
  for (const p of C.kinetics(C.prepareCurves(cvOf(RATES, wide)), { base: 'linear', peakDefinition: 'baseline' }).peaks) near(p.pa.E, 0.45, 2e-3, 'one definition: no false shift');
  for (const r of [auto]) { assert.equal(r.peakDefinition.mixed, true); assert.equal(r.qualified, false); assert.ok(r.warnings.some(([, w]) => /read in two ways.*exploratory.*Choose one definition/.test(w))); }
  const flat = run(0, {}); assert.equal(flat.qualified, true); assert.deepEqual(flat.peakDefinition.used, ['curve']); assert.throws(() => run(0, { peakDefinition: 'best' }), /peakDefinition must be/);
};
const baselineOnPeak = C => {
  const items = cvOf(RATES, (e, d, v) => d * Math.sqrt(v / 100) * bell(e, d > 0 ? 0.45 : 0.38)), run = o => C.kinetics(C.prepareCurves(items), { base: 'linear', peakDefinition: 'baseline', ...o });
  const bad = run({ lo: 0.3, hi: 0.6, baseFrac: 0.6 }); assert.equal(bad.qualified, false); assert.ok(bad.warnings.some(([, w]) => /inside the range its own baseline/.test(w))); assert.equal(run({}).qualified, true); assert.equal(run({}).baseFrac, 0.1);
  for (const f of [0, 1, '0.1', NaN]) assert.throws(() => run({ baseFrac: f }), /baseFrac/);
};
// dEp as Nicholson's working curve gives it for a chosen psi, written as input points of Kin.analyze
const quasiText = C => {
  const pts = [[100, 95], [200, 110], [300, 122], [600, 150], [2000, 205]].map(([v, x]) => ({ v, Epa: x / 2e3, Epc: -x / 2e3, ipa: Math.sqrt(v), ipc: Math.sqrt(v), fwd: 1 })).map(p => ({ ...p, ipa: p.ipa * 2.7e-5, ipc: p.ipc * 2.7e-5 }));
  const run = o => C.Kin.analyze({ pts, n: 1, A: 1, C: 1, T: 25, Ru: 0, minPts: 5, model: 'quasi', system: 'solution', mat: {}, ...o }), w = r => r.warnings.map(x => x[1]).join('\n');
  const r = run({}); assert.equal(r.res.quasi.rs.lowerBound, true); assert.match(w(r), /D is a lower bound.*Fewer than 3/); assert.ok(!/lower bound/.test(w(run({ Duser: 1e-5 }))));
  const falling = pts.map((p, k) => ({ ...p, Epa: p.Epa + 0.004 * k, Epc: p.Epc - 0.004 * k })), t = w(run({ pts: falling, Duser: 1e-5 })); assert.match(t, /k⁰ falls by \d+ %.*do not show the cause.*in no order.*30 % too low.*no R_u was entered/); assert.ok(!/most likely/i.test(t));
};

/* ---------- GCD ---------- */
// 1 F with series R at 20 mA, 48 s per step; `both`: a sample on both sides of each switch; samples every 48/N s
const gcd = ({ N, R = 1, both = false, cur = true, pause = false }) => {
  const t = [], V = [], A = []; let T = 0, q = 0; const put = i => { t.push(+T.toFixed(6)); V.push(q + i * R); A.push(i); };
  const step = (i, D, n) => { if (both) put(i); for (let k = 0; k < n; k++) { T += D / n; q += i * D / n; put(i); } };
  for (let c = 0; c < 3; c++) { step(0.02, 48, N); if (pause) { step(-0.02, 24, N / 2); step(0, 6, 3); step(-0.02, 24, N / 2); } else step(-0.02, 48, N); }
  return { t, V, I: 0.02, ...(cur ? { Iarr: A } : {}) };
};
const switches = G => {
  const run = o => G.gcdSeries([{ ...gcd(o), label: 'x' }], { rest: !!o.pause });
  const exact = run({ N: 20, both: true }), r = exact.rows[0]; near(r.Q, 0.96, 1e-9); near(r.Qlo, 0.96, 1e-9); near(r.Qhi, 0.96, 1e-9); assert.deepEqual(exact.notes, []);
  const loose = run({ N: 20 }), x = loose.rows[0]; assert.ok(x.Qlo < 0.96 - 0.04 && x.Qhi > 0.96 - 1e-9 && x.Qhi < 0.96 + 0.05, `${x.Qlo} to ${x.Qhi}`); assert.match(loose.notes.join(), /switches between two samples/);
  const blind = run({ N: 20, cur: false }); assert.ok(Number.isNaN(blind.rows[0].Qlo)); assert.match(blind.notes.join(), /no measured current.*rest can be missed/);
};
const irDrop = G => {
  // 20 mA steps with dV = 48 mV between samples: a drop of 2 I R = 4 mV is hidden, 200 mV is not
  const run = (R, both, o = {}) => G.gcdSeries([gcd({ N: 20, R, both })], { rest: false, ...o }), h = run(0.1, false), x = h.rows[0];
  assert.ok(Number.isNaN(x.ESR) && Number.isNaN(x.dVir), `ESR ${x.ESR}`); assert.ok(x.ESRmax >= 0.1 && x.ESRmax < 1, `limit ${x.ESRmax}`); assert.match(h.warnings.join(), /no IR drop can be told.*not zero/); assert.ok(Number.isNaN(h.cyc[0].ESR));
  near(run(5, false).rows[0].ESR, 5, 1e-6, 'a visible drop'); near(run(0.1, true).rows[0].ESR, 0.1, 1e-6, 'a sample on both sides'); assert.ok(Math.abs(run(0, true).rows[0].ESR) < 1e-9, 'a measured zero stays zero');
  assert.deepEqual(run(0.1, false, { ir: false }).warnings, []);
};
const pausedR2 = G => { const p = G.gcdSeries([gcd({ N: 40, both: true, R: 0, pause: true })], { rest: false }); assert.ok(Number.isNaN(p.r2), `r2 ${p.r2}`); assert.match(p.warnings.join(), /pauses inside the discharge/); near(G.gcdSeries([gcd({ N: 40, both: true })], { rest: false }).r2, 1, 1e-9); };

/* ---------- electrolyser ---------- */
const reversible = B => {
  const v = B.reversibleVoltage; assert.equal(v(1.229, 1.481, 25).E, 1.229); near(v(1.229, 1.481, 80).E, 1.229 - 0.252 * 55 / 298.15, 1e-12); assert.equal(v(1.229, 1.481, 80).corrected, true);
  for (const T of [-20, -0.001, 100.001, 800, NaN]) { const r = v(1.229, 1.481, T); assert.ok(!r.valid && Number.isNaN(r.E) && r.reason, String(T)); } assert.match(v(1.229, 1.481, 800).reason, /outside 0 to 100/); assert.equal(v(1.229, 1.481, 0).valid && v(1.229, 1.481, 100).valid, true);
  assert.ok(Number.isNaN(v(0.37, null, 80).E) && v(0.37, null, 80).E25 === 0.37); assert.match(v(0.37, null, 80).reason, /E_tn is not known/); assert.equal(v(0.37, null, 25).E, 0.37);
  const j = [0.02, 0.05, 0.1, 0.2, 0.5, 1], U = j.map(x => 1.4 + 0.3 * x); assert.match(B.cell(j.map((x, k) => (k % 2 ? -x : x)), U).error, /both signs/);
  assert.deepEqual(B.cell(j.map(x => -x), U).U, B.cell(j, U).U); assert.equal(B.cell([0, ...j], [1.3, ...U]).error, undefined);
};

/* ---------- MEMBRANE ---------- */
const units = M => {
  const p = h => M.Memb.fromTable([h], [[2]]).points[0].R;
  for (const h of ['R (Ω dm²)', 'R (cm² Ω)', 'R (cm²·Ω)', 'R (cm2 kOhm)', 'R (Ω/cm²)', 'R (Ω) cm²', 'R (Ω∙cm²)', 'R (Ω•cm²)', 'R (Ω cm⁻²)', 'R (Ohm cm-2)', 'R (Ω cm)']) assert.throws(() => p(h), /not ohm/, h);
  for (const [h, k] of [['R (Ω)', 1], ['R (kΩ)', 1e3], ['R (mΩ)', 1e-3], ['R (m Ω)', 1e-3], ['R (k Ohm)', 1e3], ['R (M Ω)', 1e6], ['R / kOhm', 1e3], ['R_ohm', 1], ['R (Ohm) mean', 1]]) near(p(h), 2 * k, 1e-12, h);
};
const fitLimit = M => {
  // two arcs that one R_s + (R ‖ CPE) + CPE cannot follow
  const f = Array.from({ length: 61 }, (_, k) => 1e6 / 10 ** (k / 10)), z = f.map(q => { const w = 2 * Math.PI * q, a = (R, C) => { const d = 1 + (w * R * C) ** 2; return [R / d, w * R * R * C / d]; }, p = a(100, 1e-9), s = a(300, 1e-6); return [5 + p[0] + s[0], p[1] + s[1]]; }), sp = { f, x: z.map(q => q[0]), y: z.map(q => q[1]) };
  const free = M.membraneResistance(sp, { method: 'fit' }); assert.equal(free.used, 'fit'); assert.equal(free.fitResidual.judged, false); assert.ok(free.fitResidual.relative > 0.005, `${free.fitResidual.relative}`);
  const lim = M.membraneResistance(sp, { method: 'fit', maxResidual: free.fitResidual.relative / 2 }); assert.equal(lim.flagged, true); assert.match(lim.warning, /within your limit/); assert.equal(lim.R, free.R);
  assert.ok(!/your limit/.test(M.membraneResistance(sp, { method: 'fit', maxResidual: free.fitResidual.relative * 2 }).warning || '')); assert.throws(() => M.membraneResistance(sp, { method: 'fit', maxResidual: 0 }), /maxResidual/);
};

const CHECKS = { 'piezo.mjs': { fastLimited, fastSym, limitedNulls, limitedControls, eventLabels }, 'cv.mjs': { peakDefinition, baselineOnPeak, quasiText }, 'gcd.mjs': { switches, irDrop, pausedR2 }, 'echem-basic.mjs': { reversible }, 'membrane.mjs': { units, fitLimit } };
const BOXFILE = { 'piezo.mjs': 'kpa_piezo.mjs', 'membrane.mjs': 'kpa_membrane.mjs', 'cv.mjs': 'kpa_cv.mjs', 'gcd.mjs': 'kpa_gcd.mjs', 'echem-basic.mjs': 'kpa_echem_basic.mjs' };
for (const [file, set] of Object.entries(CHECKS)) for (const [name, check] of Object.entries(set)) {
  if (name !== 'limitedNulls') test(`${file}: ${name}`, async () => check(await import(new URL(file, DIR))));
  test(`${BOXFILE[file]}: ${name}`, async () => check(await import(new URL(BOXFILE[file], BOX))));
}

// [file, check, new text, old text]: with the old text back, the check must fail
const MUTANTS = [
  ['piezo.mjs', 'fastLimited', 'if (transport && beats(line) && (!beats(transport)', 'if (false && (!beats(transport)'],
  ['piezo.mjs', 'fastLimited', 'const two = !r.sym && fin(p0.ila)', 'const two = false'],
  ['piezo.mjs', 'fastSym', 'if (transport && beats(line) && (!beats(transport)', 'if (false && (!beats(transport)'],
  ['piezo.mjs', 'limitedControls', 'if (transport && beats(line) && (!beats(transport) || transport.ss < inf.ss))', 'if (transport && Object.assign(inf, { ss: ss0 }))'],
  ['piezo.mjs', 'eventLabels', 'e.R < 5 * w', 'false'],
  ['cv.mjs', 'peakDefinition', "if (def === 'baseline') {", 'if (false) {'],
  ['cv.mjs', 'peakDefinition', 'mixed = defs.length > 1', 'mixed = false'],
  ['cv.mjs', 'baselineOnPeak', "const inside = base === 'linear' ?", 'const inside = false ?'],
  ['cv.mjs', 'quasiText', 'if (r.rs.lowerBound && ', 'if (false && '],
  ['gcd.mjs', 'irDrop', 'if (o.ir && blind.length) {', 'if (false) {'],
  ['gcd.mjs', 'pausedR2', 'some(x => Math.abs(x) <= 0.02 * big)', 'some(x => false)'],
  ['gcd.mjs', 'switches', 'm.Qlo = q; m.Qhi = q + ', 'm.Qlo = m.Qhi = q; void '],
  ['echem-basic.mjs', 'reversible', 'if (T_C < 0 || T_C > 100)', 'if (false)'],
  ['echem-basic.mjs', 'reversible', 's.some(x => x > 0) && s.some(x => x < 0)', 'false'],
  ['membrane.mjs', 'units', '|(?:${area}|cm)${by}[GMkmµμunp]?${ohm}(?![A-Za-z])', ''],
  ['membrane.mjs', 'units', 'if (apart) return', 'if (false) return'],
  ['membrane.mjs', 'fitLimit', 'out.fit.chi > limit) {', 'false) {'],
];
test('each old behaviour, put back, fails its check', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'kpa-round5-'));
  try {
    for (const [k, [file, name, now, old]] of MUTANTS.entries()) {
      const s = readFileSync(new URL(BOXFILE[file], BOX), 'utf8');
      assert.equal(s.split(now).length, 2, `mutant ${k}: text found once`);
      const p = join(dir, `m${k}.mjs`); writeFileSync(p, s.replace(now, () => old));
      const mod = await import(pathToFileURL(p));
      assert.throws(() => CHECKS[file][name](mod), assert.AssertionError, `mutant ${k} (${file} ${name}) survived`);
    }
  } finally { rmSync(dir, { recursive: true, force: true }); }
});
