// KPA-MEMBRANE-01 tests: fidelity to Thuan PHAM's Memb and Instr modules, and recovery of known conductivity,
// Arrhenius and VTF parameters from synthetic temperature programs.
import { readFileSync } from 'node:fs';
import * as M from '../components/electrochemistry/membrane.mjs';
import { Memb } from '../sources/thuan-electrochemistry/modules/Memb.mjs';
import { unpatch, patchIds } from './kpa-patch.mjs';

const ROOT = new URL('../', import.meta.url);
const read = p => readFileSync(new URL(p, ROOT), 'utf8');
let count = 0;
const ok = (c, m) => { if (!c) throw Error(m); count++; };
const rel = (a, b, tol, m) => ok(Number.isFinite(a) && Math.abs(a - b) <= tol * Math.abs(b), `${m}: ${a} vs ${b} (rel ${tol})`);
const same = (a, b, m) => ok(JSON.stringify(a) === JSON.stringify(b), m);

// 1. Verbatim blocks (recorded KPA PATCH fixes restored to their original lines first).
{
  const tool = read('components/electrochemistry/membrane.mjs');
  const blk = name => tool.slice(tool.indexOf('\n', tool.indexOf(`/* ---------- VERBATIM ${name}`)) + 1, tool.indexOf(`/* ---------- end VERBATIM ${name}`));
  for (const name of ['Instr', 'Memb']) {
    const src = read(`sources/thuan-electrochemistry/modules/${name}.mjs`).split('\n').filter(l => !l.startsWith('export ') && !l.startsWith('import ')).join('\n');
    same(unpatch(blk(name)), src.endsWith('\n') ? src : src + '\n', `verbatim ${name}`);
  }
}
// 2. Geometry and single-temperature conductivity.
{
  const thr = { kind: 'through', thick: 100, area: 1, dThick: 3, dArea: 4 }, inp = { kind: 'in', gap: 1, width: 1, thick: 100 };
  rel(M.Memb.sigma(100, thr), 1e-4, 1e-12, 'through-plane: L / (R A)');
  rel(M.Memb.sigma(100, inp), 1, 1e-12, 'in-plane: gap / (R w t)');
  rel(M.Memb.geoRel(thr), 0.05, 1e-12, 'geometry uncertainty 3 % and 4 % -> 5 %');
  const c = M.conductivity([99, 100, 101], thr);
  rel(c.R, 100, 1e-12, 'mean R'); rel(c.sig, M.Memb.mean([99, 100, 101].map(r => 1e-2 / r)), 1e-12, 'mean sigma');
  ok(c.uRel > 0.05 && c.uRel < 0.051, 'combined uncertainty');
  ok(Number.isNaN(M.Memb.sigma(100, { kind: 'through', thick: 100 })), 'missing area -> NaN');
}
// 3. Resistance from a spectrum.
{
  const s = Memb.synth('RQ_Q', { Rs: 10, Rb: 200, Qb: 1e-8, nb: 0.9, Qdl: 1e-5, ndl: 0.85 }, {});
  rel(M.membraneResistance(s).R, 210, 0.01, 'auto: R_s + R_b');
  rel(M.membraneResistance(s, { take: 'diam', method: 'fit' }).R, 200, 0.01, 'fit, arc diameter');
  rel(M.membraneResistance(s, { method: 'hf' }).R, 10, 0.05, 'high-frequency intercept');
  ok(M.membraneResistance(s).R === Memb.resistance(s, { method: 'auto', take: 'total' }).R, 'same as Memb.resistance');
}
// Synthetic temperature program: each step has 2 transient points (approaching T, 5 % off) then 4 stable points.
const program = (sigOf, temps, geo) => {
  const out = []; let x = 0;
  for (const TC of temps) for (let k = 0; k < 6; k++) {
    const T = TC - (k < 2 ? 3 - 1.5 * k : 0), s = sigOf(T) * (k < 2 ? 1.05 : 1);
    out.push({ x: x++, T, R: geo.thick * 1e-4 / (s * geo.area) });
  }
  return out;
};
const geo = { kind: 'through', thick: 50, area: 1 };
// 4. Arrhenius and VTF recovery, plateau detection, model choice.
{
  const R = 8.314462618, arr = TC => 10 * Math.exp(-30000 / (R * (TC + 273.15)));
  const a = M.temperatureSeries(program(arr, [20, 30, 40, 50, 60, 70, 80], geo), geo);
  ok(a.pl.filter(p => p.ok).length === 7 && a.pl.filter(p => p.ok).every(p => p.n === 3), '7 plateaus, last 3 stable points each');
  ok(M.temperatureSeries(program(arr, [20, 30], geo), geo, { extend: true }).pl.filter(p => p.ok).every(p => p.n === 4), 'extend: all 4 stable points');
  ok(a.pl.filter(p => !p.ok).length === 14, 'transient points rejected');
  rel(a.arr.Ea, 30000, 1e-9, 'Arrhenius Ea'); rel(a.arr.s0, 10, 1e-9, 'Arrhenius sigma0');
  const vtfS = TC => { const T = TC + 273.15; return 50 * T ** -0.5 * Math.exp(-800 / (T - 200)); };
  const v = M.temperatureSeries(program(vtfS, [20, 30, 40, 50, 60, 70, 80, 90], geo), geo);
  rel(v.vtf.B, 800, 1e-6, 'VTF B'); rel(v.vtf.T0, 200, 1e-6, 'VTF T0 (K)'); rel(v.vtf.A, 50, 1e-6, 'VTF A');
  ok(v.vtf.aic < v.arr.aic, 'AICc prefers VTF for VTF data');
  const f = M.temperatureSeries(program(vtfS, [20, 40, 60, 80], geo), geo, { t0Mode: 'tg', Tg: -23.15, t0Off: 50 });
  rel(f.vtf.T0, 200, 1e-9, 'T0 = Tg - 50 K'); rel(f.vtf.B, 800, 1e-6, 'B with fixed T0');
  // heating then cooling
  const hc = M.temperatureSeries(program(arr, [20, 40, 60, 40, 20], geo), geo);
  same(hc.pl.filter(p => p.ok).map(p => p.branch), ['heating', 'heating', 'heating', 'cooling', 'cooling'], 'branches');
  const only = M.temperatureSeries(program(arr, [20, 40, 60, 40, 20], geo), geo, { branch: 'cooling' });
  ok(only.fitPts.length === 2, 'fit on the cooling branch only');
  // a step that never settles fails
  const drifting = [0, 1, 2, 3, 4, 5].map(k => ({ x: k, T: 50, R: 100 * (1 + 0.05 * k) }));
  ok(M.temperatureSeries(drifting, geo).pl[0].failed.startsWith('not stable'), 'drifting plateau rejected');
  ok(M.temperatureSeries([{ x: 0, T: 25, R: 100 }], geo).arr.error, 'one temperature -> error');
}
// 5. Review findings of PR #31 (docs/REVIEW-BACKLOG.md on branch work/lib-review-backlog @ 1038bb4c), fixed by recorded patches and wrapper checks.
// An independent spectrum generator (complex arithmetic written here, not Memb.synth).
function rqq({ Rs, Rb, Qb, nb, Qdl, ndl, L = 0, f1 = 1e6 }) {
  const f = [], x = [], y = [];
  for (let k = 0; k <= 60; k++) {
    const fr = f1 * 10 ** (-k / 10), w = 2 * Math.PI * fr;
    const cp = (Q, n) => { const m = Q * w ** n, a = n * Math.PI / 2; return [m * Math.cos(a), m * Math.sin(a)]; };
    const [a, b] = cp(Qb, nb), dr = 1 + Rb * a, di = Rb * b, d2 = dr * dr + di * di;
    const [c, d] = cp(Qdl, ndl), c2 = c * c + d * d;
    f.push(fr); x.push(Rs + Rb * dr / d2 + c / c2); y.push(Rb * di / d2 + d / c2 - w * L);
  }
  return { f, x, y };
}
{
  // MB-H1: SI prefixes of Ω, S/m and Hz
  const R1 = h => M.Memb.fromTable([h], [['2']]).points[0].R, S1 = h => M.Memb.fromTable([h], [['2']]).points[0].sig;
  rel(R1('Resistance (MΩ)'), 2e6, 1e-12, 'MΩ is mega'); rel(R1('Resistance (Mohm)'), 2e6, 1e-12, 'Mohm is mega');
  rel(R1('Resistance (mΩ)'), 2e-3, 1e-12, 'mΩ is milli'); rel(R1('Resistance (kΩ)'), 2e3, 1e-12, 'kΩ');
  rel(R1('Resistance (kOhm)'), 2e3, 1e-12, 'kOhm'); rel(R1('R / Ohm'), 2, 1e-12, 'Ohm'); rel(R1('Resistance (Ω)'), 2, 1e-12, 'Ω');
  rel(S1('Conductivity (S/m)'), 0.02, 1e-12, 'S/m'); rel(S1('Conductivity (mS/m)'), 2e-5, 1e-12, 'mS/m');
  rel(S1('Conductivity (µS/m)'), 2e-8, 1e-12, 'µS/m'); rel(S1('Conductivity (mS/cm)'), 2e-3, 1e-12, 'mS/cm');
  rel(S1('Conductivity (µS/cm)'), 2e-6, 1e-12, 'µS/cm'); rel(S1('Conductivity (S/cm)'), 2, 1e-12, 'S/cm');
  rel(S1('Conductivity (S cm-1)'), 2, 1e-12, 'S cm-1'); rel(S1('Conductivity (mS cm-1)'), 2e-3, 1e-12, 'mS cm-1');
  const fz = h => M.Memb.fromTable([h, 'Re(Z) (Ω)', '-Im(Z) (Ω)'], [[10, 1, 1], [1, 1.1, 1.2], [0.1, 1.2, 1.5]]).spectra[0].f;
  same(fz('Frequency (kHz)'), [1e4, 1e3, 100], 'kHz'); same(fz('Frequency (MHz)'), [1e7, 1e6, 1e5], 'MHz');
  same(fz('Frequency (mHz)'), [0.01, 0.001, 0.0001], 'mHz'); same(fz('freq/Hz'), [10, 1, 0.1], 'Hz');
  // MB-H2: an inductive spectrum (Im Z > 0) is kept as read, with a warning
  const ind = M.Memb.fromTable(['Frequency (kHz)', 'Re(Z) (Ω)', 'Im(Z) (Ω)'], [[10, 1, 1], [1, 1, 0.1], [0.1, 1, 0.01]]).spectra[0];
  same(ind.y, [-1, -0.1, -0.01], 'inductive data not sign-flipped'); ok(/mostly negative/.test(ind.warn), 'inductive data reported');
  ok(!('warn' in M.Memb.fromTable(['f/Hz', 'Re(Z)/Ohm', 'Im(Z)/Ohm'], [[10, 1, -1], [1, 1, -2], [0.1, 1, -3]]).spectra[0]), 'capacitive spectrum: no warning');
  // MB-M1: hh:mm:ss is already in seconds; numbers take the header's unit
  same(M.Memb.logFromTable(['Time (h)', 'Temperature (°C)'], [['00:00:00', 20], ['01:00:00', 25]]).t, [0, 3600], 'clock time not scaled');
  same(M.Memb.logFromTable(['Time (h)', 'Temperature (°C)'], [['0', 20], ['1', 25]]).t, [0, 3600], 'hours scaled');
  const pt = M.Memb.fromTable(['Time (min)', 'R (Ω)'], [['00:02:00', 5], ['3', 6]]).points;
  same(pt.map(p => p.t), [120, 180], 'points: clock and minutes');
  const spT = M.Memb.fromTable(['Time (min)', 'freq/Hz', 'Re(Z)/Ohm', '-Im(Z)/Ohm'], [['00:01:00', 100, 1, 1], ['00:01:00', 10, 1, 2], ['00:01:00', 1, 1, 3]]).spectra[0];
  ok(spT.t === 60, 'spectrum time from a clock value');
  // MB-M2 / Claude M1: invalid replicates counted and excluded from both R and σ
  const g = { kind: 'through', thick: 100, area: 1 };
  const c1 = M.conductivity([100, -90], g);
  ok(c1.n === 2 && c1.nValid === 1 && c1.R === 100 && c1.rejected[0] === 1 && /rejected/.test(c1.warning), 'negative R rejected and counted');
  const c2 = M.conductivity([100, -5, 0], g);
  ok(c2.nValid === 1 && c2.R === 100 && JSON.stringify(c2.rejected) === '[1,2]', 'R and σ from the same valid set');
  rel(M.conductivity(['100', '101'], g).R, 100.5, 1e-12, 'numeric text accepted');
  ok(M.conductivity([-1, 'x'], g).error, 'no valid R -> error');
  ok(M.conductivity([100], null).error, 'no geometry -> error');
  ok(M.Memb.arrhenius([20, 30], [1, -1]).error, 'Arrhenius: σ ≤ 0 -> error');
  ok(M.Memb.arrhenius([-300, 30], [1, 2]).error, 'Arrhenius: T ≤ 0 K -> error');
  ok(M.Memb.vtf([20, 30, 40], [1, 0, 2], null, { t0Mode: 'fixed', T0: 150 }).error, 'VTF: σ ≤ 0 -> error');
  const bz = M.temperatureSeries([{ x: 0, T: -300, sig: 1, fixed: true }, { x: 1, T: 30, sig: 2, fixed: true }], g);
  ok(bz.rejected.length === 1 && bz.rejected[0] === 0, 'below absolute zero rejected');
  // MB-H3: R and σ on one scale before the plateau test
  const run = sig => M.temperatureSeries([{ x: 0, T: 20, R: 100 }, { x: 1, T: 20, sig }, { x: 2, T: 20, R: 100 }], g);
  const same1 = run(1e-4), diff = run(0.01);
  ok(same1.pl[0].ok && same1.pl[0].pass && Math.abs(same1.pl[0].sig / 1e-4 - 1) < 1e-12, 'identical R and σ readings form one plateau');
  ok(!diff.pl[0].pass, 'a σ 100× the R readings is not a stable plateau');
  ok(M.temperatureSeries([{ x: 0, T: 20, R: 100 }, { x: 1, T: 20, sig: 1e-4 }], {}).error, 'mixed R and σ without geometry -> error');
  // MB-H4 / L1: weighted Arrhenius and VTF compared on the same residual basis (review values, NumPy oracle)
  let k = 0;
  const temps = [20, 30, 40, 50, 60, 70, 80, 90], sv = temps.map((t, i) => Math.exp(-3200 / (t + 273.15)) * (1 + [0.08, -0.06, 0.02, -0.01, 0.01, -0.02, 0.04, -0.05][i]));
  const data = temps.flatMap((T, i) => [-1, 0, 1].map(m => ({ x: k++, T, sig: sv[i] * (1 + m * (i >= 2 && i <= 5 ? 0.0001 : 0.01)) })));
  const wr = M.temperatureSeries(data, g, { weights: 'sd', t0Mode: 'fixed', T0: -73.15, dev: 2, drift: 3 });
  ok(wr.fitPts.length === 8, 'eight plateaus');
  rel(wr.arr.aic, -65.4751418728, 1e-6, 'weighted Arrhenius AICc (oracle)'); rel(wr.vtf.aic, -57.1196852262, 1e-6, 'weighted VTF AICc (oracle)');
  ok(wr.arr.aic < wr.vtf.aic, 'Arrhenius preferred, as the oracle');
  const uw = M.temperatureSeries(data, g, { t0Mode: 'fixed', T0: -73.15, dev: 2, drift: 3 });
  rel(uw.arr.ssr, M.Memb.arrhenius(uw.fitPts.map(p => p.T), uw.fitPts.map(p => p.sig)).ssr, 1e-12, 'unweighted SSR unchanged');
  // L2: Arrays accepted for exclude and manual; bad inputs give an error, not a TypeError
  const prog = [20, 40, 60].flatMap((T, i) => [0, 1, 2, 3].map(j => ({ x: i * 4 + j, T, R: 1000 * Math.exp(-0.03 * T) })));
  const ex = M.temperatureSeries(prog, g, { exclude: ['40h'] });
  ok(ex.fitPts.length === 2 && !ex.fitPts.some(p => p.key === '40h'), 'exclude as an Array');
  ok(M.temperatureSeries(prog, g, { manual: [0, 1, 2] }).pl.length > 0, 'manual as an Array');
  ok(M.temperatureSeries(undefined, g).error && M.temperatureSeries(prog, null).error, 'missing inputs -> error');
  // Claude H1: arc apex above the highest frequency (review cases, independent generator)
  const h1 = rqq({ Rs: 1.31, Rb: 106, Qb: 2.85e-10, nb: 0.893, Qdl: 6.21e-6, ndl: 0.881 });
  const a1 = M.membraneResistance(h1);
  rel(a1.R, 107.31, 0.02, 'auto within 2 % of R_s + R_b'); ok(a1.flagged && a1.used === 'spike' && a1.rejected.used === 'arc' && /beyond Z′/.test(a1.warning), 'auto: arc rejected and the spike named');
  for (const m of ['arc', 'fit']) { const r = M.membraneResistance(h1, { method: m }); ok(r.flagged && r.used === m && /beyond Z′/.test(r.warning), `${m}: kept, flagged`); }
  const h2 = rqq({ Rs: 2, Rb: 50, Qb: 5e-9, nb: 0.85, Qdl: 6.21e-6, ndl: 0.881 });
  const a2 = M.membraneResistance(h2);
  ok(Math.abs(a2.R / 52 - 1) <= 0.02 || a2.flagged, 'R_s 2 / R_b 50: within 2 % or flagged');
  // the high-frequency intercept extrapolated along the falling arc tail (spectrum from 300 kHz)
  const h3 = M.membraneResistance(rqq({ Rs: 2, Rb: 50, Qb: 1e-8, nb: 0.85, Qdl: 1e-6, ndl: 0.881, f1: 3e5 }));
  ok(/falling arc tail/.test(h3.warning) && h3.rejected.used === 'hf', 'descending tail: intercept rejected'); rel(h3.R, 52, 0.02, 'descending tail: spike used');
  // a seeded sweep: no unflagged result more than 5 % off
  let seed = 12345;
  const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648, lu = (a, b) => a * (b / a) ** rnd(), U = (a, b) => a + (b - a) * rnd();
  let bad = 0, flagged = 0;
  for (let i = 0; i < 400; i++) {
    const p = { Rs: U(0.5, 5.5), Rb: lu(10, 3000), Qb: lu(1e-10, 1e-8), nb: U(0.8, 0.95), Qdl: lu(3e-7, 1e-5), ndl: U(0.75, 0.95) };
    const r = M.membraneResistance(rqq(p));
    if (r.flagged) flagged++; else if (!(Math.abs(r.R / (p.Rs + p.Rb) - 1) <= 0.05)) bad++;
  }
  ok(bad === 0, `sweep: ${bad} unflagged results > 5 % off`); ok(flagged < 80, `sweep: ${flagged} of 400 flagged`);
  // L3: spectrum integrity
  const sp = rqq({ Rs: 10, Rb: 200, Qb: 1e-8, nb: 0.9, Qdl: 1e-5, ndl: 0.85 });
  ok(M.membraneResistance({ ...sp, f: sp.f.slice(1) }).error, 'f shorter than x -> error');
  ok(M.membraneResistance({ ...sp, y: sp.y.slice(1) }).error, 'y shorter than x -> error');
  ok(M.membraneResistance({ ...sp, x: sp.x.map((v, i) => (i === 5 ? NaN : v)) }).error, 'NaN point -> error');
  const bl = M.membraneResistance(sp, { blank: 500 });
  ok(bl.R < 0 && bl.flagged && /blank/.test(bl.warning), 'R ≤ 0 after the blank flagged');
  ok(/mostly negative/.test(M.membraneResistance({ ...sp, y: sp.y.map(v => -v) }).warning || ''), 'Z″ passed as −Z″ reported');
  rel(M.membraneResistance(sp).R, 210, 0.01, 'full arc unchanged'); ok(!M.membraneResistance(sp).flagged, 'full arc not flagged');
}
// the recorded patches (checked last, so that a run with one patch removed reaches the checks above first)
{
  same(patchIds(read('components/electrochemistry/membrane.mjs')), ['MB-M2', 'MB-H4', 'MB-M2b', 'MB-H1', 'MB-H1b', 'MB-M1', 'MB-H1c', 'MB-H1d', 'MB-M1b', 'MB-H2', 'MB-H2b', 'MB-H1e', 'MB-M1c', 'MB-M1d'], 'patch list');
}
{
  // fix round 3: the #43 review (Codex) counterexamples
  // finding 5: SI prefixes keep their case; unknown scales are refused
  const R1 = h => M.Memb.fromTable([h], [[3]]), F1 = u => M.Memb.fromTable([`Frequency (${u})`, 'Re(Z) (Ω)', 'Im(Z) (Ω)'], [[3, 2, 3], [2, 2, 2], [1, 2, 1]]);
  rel(R1('Conductivity (MS/m)').points[0].sig, 3e4, 1e-12, '#43-5 MS/m is mega'); rel(R1('Conductivity (nS/m)').points[0].sig, 3e-11, 1e-12, '#43-5 nS/m');
  rel(R1('Resistance (nΩ)').points[0].R, 3e-9, 1e-12, '#43-5 nΩ'); rel(R1('Resistance (μΩ)').points[0].R, 3e-6, 1e-12, '#43-5 μΩ');
  same(F1('GHz').spectra[0].f, [3e9, 2e9, 1e9], '#43-5 GHz');
  for (const h of ['Resistance (gΩ)', 'Conductivity (xS/cm)']) ok(/unit prefix not recognised/.test(R1(h).error), `#43-5 refused: ${h}`);
  ok(/unit prefix not recognised/.test(F1('xHz').error), '#43-5 refused: xHz');
  // finding 4: zero-based draw 1959 of the review sweep, apex ≈ 10.67 MHz: the high-frequency R + CPE fit gave 23.70 Ω
  // unflagged instead of Rs + Rb = 25.4356 Ω
  const spec = ([rs, r, q, n, h, m]) => {
    const f = [], x = [], y = [];
    for (let i = 0; i <= 60; i++) {
      const hz = 10 ** (6 - i / 10), w = 2 * Math.PI * hz, a = 1 / r + q * w ** n * Math.cos(n * Math.PI / 2), b = q * w ** n * Math.sin(n * Math.PI / 2), D = a * a + b * b;
      f.push(hz); x.push(rs + a / D + Math.cos(m * Math.PI / 2) / h / w ** m); y.push(b / D + Math.sin(m * Math.PI / 2) / h / w ** m);
    }
    return { f, x, y };
  };
  const p = [0.6967075373977423, 24.738886780754186, 3.0427045704862835e-9, 0.9101633958867751, 3.966706079245556e-7, 0.7889256370719522];
  const r = M.membraneResistance(spec(p));
  ok(r.flagged && r.used === 'spike' && r.rejected && r.rejected.used === 'fit' && /R \+ CPE fit/.test(r.warning), '#43-4 R + CPE fallback cross-checked and flagged');
  rel(r.R, p[0] + p[1], 0.002, '#43-4 low-frequency line used');
  // the review sweep (LCG seed 43), 2000 draws: no unflagged error above 5 %
  let seed = 43, bad = 0;
  const rnd = () => (seed = (1664525 * seed + 1013904223) >>> 0) / 4294967296, U = (a, b) => a + (b - a) * rnd(), L = (a, b) => a * Math.pow(b / a, rnd());
  for (let j = 0; j < 2000; j++) {
    const q = [U(0.5, 5.5), L(10, 3000), L(1e-10, 1e-8), U(0.8, 0.95), L(3e-7, 1e-5), U(0.75, 0.95)], z = M.membraneResistance(spec(q));
    if (!z.flagged && !(Math.abs(z.R / (q[0] + q[1]) - 1) <= 0.05)) bad++;
  }
  ok(bad === 0, `#43-4 sweep of 2000 spectra: ${bad} unflagged errors above 5 %`);
  // finding 8: frequencies must be finite numbers
  for (const f of [[Infinity, 200, 100], ['300', 200, 100]]) {
    const z = M.membraneResistance({ f, x: [20, 40, 60], y: [10, 20, 10] }, { method: 'min' });
    ok(z.flagged && /not finite/.test(z.error), `#43-8 frequency ${f[0]} refused`);
  }
}
console.log(`ok membrane: ${count} checks`);
