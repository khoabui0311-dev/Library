// KPA-MEMBRANE-01 tests: fidelity to Thuan PHAM's Memb and Instr modules, and recovery of known conductivity,
// Arrhenius and VTF parameters from synthetic temperature programs.
import { readFileSync } from 'node:fs';
import * as M from '../components/electrochemistry/membrane.mjs';
import { Memb } from '../sources/thuan-electrochemistry/modules/Memb.mjs';

const ROOT = new URL('../', import.meta.url);
const read = p => readFileSync(new URL(p, ROOT), 'utf8');
let count = 0;
const ok = (c, m) => { if (!c) throw Error(m); count++; };
const rel = (a, b, tol, m) => ok(Number.isFinite(a) && Math.abs(a - b) <= tol * Math.abs(b), `${m}: ${a} vs ${b} (rel ${tol})`);
const same = (a, b, m) => ok(JSON.stringify(a) === JSON.stringify(b), m);

// 1. Verbatim blocks.
{
  const tool = read('components/electrochemistry/membrane.mjs');
  const blk = name => tool.slice(tool.indexOf('\n', tool.indexOf(`/* ---------- VERBATIM ${name}`)) + 1, tool.indexOf(`/* ---------- end VERBATIM ${name}`));
  for (const name of ['Instr', 'Memb']) {
    const src = read(`sources/thuan-electrochemistry/modules/${name}.mjs`).split('\n').filter(l => !l.startsWith('export ') && !l.startsWith('import ')).join('\n');
    same(blk(name), src.endsWith('\n') ? src : src + '\n', `verbatim ${name}`);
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
console.log(`ok membrane: ${count} checks`);
