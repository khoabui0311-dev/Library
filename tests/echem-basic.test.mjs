// KPA-ECHEM-BASIC-01 tests: fidelity to Thuan PHAM V3 (module EC and UI tables), agreement with
// SciPlotStudio reference electrodes, and recovery of known parameters from synthetic data.
import { unpatch, patchIds } from './kpa-patch.mjs';
import { readFileSync } from 'node:fs';
import * as T from '../components/electrochemistry/echem-basic.mjs';
import { EC } from '../sources/thuan-electrochemistry/modules/EC.mjs';

const ROOT = new URL('../', import.meta.url);
const read = p => readFileSync(new URL(p, ROOT), 'utf8');
let count = 0;
const ok = (c, m) => { if (!c) throw Error(m); count++; };
const near = (a, b, tol, m) => ok(Number.isFinite(a) && Math.abs(a - b) <= tol, `${m}: ${a} vs ${b} (tol ${tol})`);
const same = (a, b, m) => ok(JSON.stringify(a) === JSON.stringify(b), `${m}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`);
const rejects = (fn, m) => { let t = false; try { fn(); } catch { t = true; } ok(t, m); };
const HTML = read('sources/thuan-electrochemistry/original/electrochemical-analysis V3.html');
const block = (from, to) => { const a = HTML.indexOf(from); const b = HTML.indexOf(to, a); ok(a > 0 && b > a, `block ${from}`); return HTML.slice(a, b + to.length); };

// 1. The VERBATIM block is the EC module unchanged.
{
  const tool = read('components/electrochemistry/echem-basic.mjs');
  const core = tool.slice(tool.indexOf('---------- */\n', tool.indexOf('VERBATIM')) + 14, tool.indexOf('/* ---------- end VERBATIM'));
  const mod = read('sources/thuan-electrochemistry/modules/EC.mjs').split('\n');
  const s = mod.findIndex(l => l.includes('synthetic data for the examples'));
  same(unpatch(core), mod.slice(2, s - 1).map(l => l.replace(/^  /, '')).join('\n') + '\n', 'verbatim EC block');
  same(patchIds(tool), ['EC-S1', 'EC-S2', 'EC-S3'], 'patch list');
}
// 2. Tables equal the original UI tables and SciPlotStudio.
{
  const REFS = new Function(block('const REFS = [', '];') + 'return REFS;')();
  for (const r of REFS.filter(r => r[3] !== null)) {
    const t = T.REFERENCE_ELECTRODES.find(x => x[0] === r[0]);
    ok(t && t[3] === r[3] && t[2] === r[2], `REFS ${r[0]}`);
  }
  const RXN = new Function(block('const fd = (name, M, nu, ph)', '\n  };') + 'return RXN;')();
  same(Object.keys(T.REACTIONS), Object.keys(RXN), 'reaction keys');
  for (const [k, r] of Object.entries(RXN)) {
    ok(T.REACTIONS[k].dir === r.dir && T.REACTIONS[k].name === r.name, `rxn ${k}`);
    same(T.REACTIONS[k].products.map(p => [p.key, p.label, p.Eeq, p.n]), r.products.map(p => p.slice(0, 4)), `products ${k}`);
  }
  const sp = read('sources/phong-sciplot/original/sciplot/sciplot.py');
  const val = name => +new RegExp(`"${name.replace(/[()/]/g, '\\$&')}": ([0-9.]+)`).exec(sp)[1];
  for (const [key, spName] of [['agcl_sat', 'Ag/AgCl'], ['agcl_3m', 'Ag/AgCl(3M)'], ['sce', 'SCE'], ['hgo', 'Hg/HgO'], ['mse', 'Hg/Hg2SO4'], ['she', 'SHE']])
    ok(T.refPotential(key) === val(spName), `SciPlotStudio ${spName}`);
}
// 3. RHE conversion and iR correction.
{
  near(T.rheOffset('agcl_sat', 14), 0.197 + 0.0591 * 14, 1e-12, 'Ag/AgCl pH 14');
  ok(T.rheOffset('rhe') === 0 && T.rheOffset('rhe', NaN) === 0, 'RHE has no offset');
  near(T.rheOffset(0.205, 7), 0.205 + 0.4137, 1e-12, 'numeric reference');
  same(T.toRHE([0.1, 0.2], 'hgo', 13), [0.1 + 0.098 + 0.7683, 0.2 + 0.098 + 0.7683], 'toRHE array');
  ok(T.rheEquation('agcl_sat', 14) === 'E(vs RHE) = E(vs Ag/AgCl, sat. KCl) + 0.197 V + 0.0591 V × 14 = E(vs Ag/AgCl, sat. KCl) + 1.024 V', 'equation text');
  ok(T.rheEquation('rhe', 14) === null, 'no equation on RHE');
  rejects(() => T.rheOffset('agcl_sat'), 'pH required');
  rejects(() => T.rheOffset('xyz', 7), 'unknown ref');
  same(T.iRCorrect([1, 1.1], [0.01, 0.02], 5), [1 - 0.05, 1.1 - 0.1], 'iR full');
  same(T.iRCorrect([1], [0.01], 5, 0.85), [1 - 0.01 * 5 * 0.85], 'iR 85 %');
  rejects(() => T.iRCorrect([1], [1], 5, 1.5), 'comp range');
  rejects(() => T.iRCorrect([1, 2], [1], 5), 'length mismatch');
}
// 4. HER LSV: recover the Tafel slope and j0 after iR correction (synthetic data from Thuan's own generator).
{
  const A = 0.196, Ru = 5, rows = EC.lsvHER({ A, Ru, b: 0.03, j0: 1, jlim: 1e9 });
  const E = rows.map(r => r[0]), ImA = rows.map(r => r[1]);
  const Ec = T.iRCorrect(E, ImA.map(i => i * 1e-3), Ru), j = ImA.map(i => i / A);
  const rx = T.reaction('HER');
  ok(rx.dir === -1 && rx.Eeq === 0 && rx.n === 2, 'HER defaults');
  const res = T.polarization(Ec, j, { dir: rx.dir, Eeq: rx.Eeq, targets: [10], eta: 0.1 });
  near(res.tafel.b, 0.03, 0.0005, 'Tafel slope 30 mV/dec');
  near(res.tafel.j0, 1, 0.05, 'j0');
  near(res.at[0].eta, 0.03, 0.002, 'eta at 10 mA/cm2 (b log10 10)');
  near(res.jAtEta, Math.pow(10, 0.1 / 0.03), 30, 'j at 100 mV');
  same(res.tafel, EC.tafel(Ec, j, -1, 0, {}), 'same as EC.tafel');
  same(T.atCurrent(Ec, j, -1, 10, 0), EC.atCurrent(Ec, j, -1, 10, 0), 'same as EC.atCurrent');
  const raw = T.polarization(E, j, { dir: -1, Eeq: 0 });
  ok(raw.tafel.b > res.tafel.b, 'uncorrected data give a larger slope');
  rejects(() => T.polarization(E, j, { dir: 0, Eeq: 0 }), 'dir');
  rejects(() => T.polarization(E, j, { dir: 1 }), 'Eeq');
}
// 5. Cdl from scan-rate series, then ECSA and activity.
{
  const A = 0.196, sets = [10, 20, 40, 80].map(v => {
    const rows = EC.cvCdl({ A, Cdl: 2, v, R: 0 });
    return { v: v / 1000, E: rows.map(r => r[0]), j: rows.map(r => r[1] / A) };
  });
  const r = T.cdl(sets, 0.15);
  near(r.C, 2, 0.01, 'Cdl 2 mF/cm2');
  same(r, EC.cdl(sets, 0.15), 'same as EC.cdl');
  const e = T.ecsa(r.C, { area: A });
  near(e.RF, r.C / 0.04, 1e-12, 'RF'); near(e.ECSA, r.C * A / 0.04, 1e-12, 'ECSA');
  const a = T.activity(20, { load: 0.5, RF: 50, n: 4, sites: 10 });
  near(a.massAct, 40, 1e-12, 'mass activity'); near(a.specAct, 0.4, 1e-12, 'specific activity');
  near(a.tof, 20e-3 / (4 * T.F * 10e-9), 1e-12, 'TOF');
  ok(Number.isNaN(T.activity(20).massAct), 'no load, no mass activity');
}
// 6. Electrolyzer cell, energy, temperature.
{
  const rows = EC.cellCurve({}), j = rows.map(r => r[0]), U = rows.map(r => r[1]);
  const c = T.cell(j, U, { hfr: 0.1, Erev: 1.182 });
  near(c.tafel.b, 0.06, 0.003, 'cell Tafel slope');
  const p = c.parts(1);
  near(p.Erev + p.kin + p.ohm + p.mt, c.Uat(1), 1e-9, 'voltage breakdown sums to U');
  near(T.kWhPerKg(1.8), 2 * 96485.332 / 2.01588 * 1.8 / 3600, 1e-9, 'kWh/kg H2');
  near(T.ErevWater(80), 1.229 - 0.00085 * 55, 1e-12, 'Erev water 80 C');
  const d = T.drift([0, 1, 2, 3, 4], [1, 1.1, 1.2, 1.3, 1.4]);
  near(d.rate, 0.1, 1e-12, 'drift rate');
}
// Review findings of PR #27 (L1-L6).
{
  const thr = f => { try { f(); return false; } catch { return true; } };
  const c = T.iRCorrect([0.1, 0.2, 0.3], [0.001, NaN, 0.003], 10);
  ok(Math.abs(c[0] - 0.09) < 1e-12 && Number.isNaN(c[1]) && Math.abs(c[2] - 0.27) < 1e-12, 'L1: no current -> NaN, not the uncorrected E');
  ok(thr(() => T.iRCorrect([0.1], [0.001], Infinity)), 'L2: Ru = Infinity refused');
  ok(thr(() => T.ecsa(-2.5)) && thr(() => T.ecsa(NaN)) && T.ecsa(2.5).RF === 62.5, 'L3: negative Cdl refused');
  // L4: OER data with the opposite current sign
  const E = Array.from({ length: 41 }, (_, k) => 1.3 + k * 0.01), j = E.map(e => Math.exp((e - 1.229) / 0.04) * 0.01);
  const good = T.polarization(E, j, { dir: 1, Eeq: 1.229, eta: 0.3 });
  ok(good.jAtEta > 0 && good.warnings.length === 0, 'L4: usual sign unchanged');
  const flip = T.polarization(E, j.map(v => -v), { dir: 1, Eeq: 1.229, eta: 0.3 });
  ok(Number.isNaN(flip.jAtEta) && /negative/.test(flip.warnings.join()), 'L4: opposite sign -> NaN and a warning');
  ok(/automatic window/.test(T.polarization(E, j, { dir: 1, Eeq: 1.229, tafelRange: { lo: 10, hi: 1 } }).warnings.join()), 'L6: swapped Tafel range reported');
  // L5: products not offered for electrolyzers keep the flag
  ok(T.REACTIONS.ORR.products[0].noEly === true && T.REACTIONS.CO2RR.products.at(-1).noEly === true && T.REACTIONS.NO3RR.products.at(-1).noEly === true && !T.REACTIONS.HER.products[0].noEly, 'L5: noEly kept');
}
console.log(`ok echem-basic: ${count} checks`);
