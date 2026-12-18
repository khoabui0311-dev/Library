// Thuan V3 UI-layer tools (wave 15): storage performance (kpa_cv), stability, faradaic efficiency, electrolyzer and
// durability (kpa_echem_basic), oven program (kpa_membrane), load-step program (kpa_piezo), export (kpa_instrument_io).
// 1. Every block marked "VERBATIM EA a-b" / "VERBATIM PZ a-b" / "VERBATIM Dunn.mjs a-b" is lines a-b of the source,
//    unchanged. 2. Values recovered from synthetic data, and the wrappers do what the page's inputs do.
import { readFileSync } from 'node:fs';
import * as C from '../components/electrochemistry/cv.mjs';
import * as B from '../components/electrochemistry/echem-basic.mjs';
import * as M from '../components/electrochemistry/membrane.mjs';
import * as P from '../components/electrochemistry/piezo.mjs';
import * as IO from '../components/data-io/instrument-io.mjs';
import { EC } from '../sources/thuan-electrochemistry/modules/EC.mjs';

const ROOT = new URL('../', import.meta.url);
const read = p => readFileSync(new URL(p, ROOT), 'utf8');
let count = 0;
const ok = (c, m) => { if (!c) throw Error(m); count++; };
const rel = (a, b, tol, m) => ok(Number.isFinite(a) && Math.abs(a - b) <= tol * Math.abs(b), `${m}: ${a} vs ${b} (rel ${tol})`);
const near = (a, b, tol, m) => ok(Number.isFinite(a) && Math.abs(a - b) <= tol, `${m}: ${a} vs ${b} (abs ${tol})`);

// 1. Verbatim blocks
{
  const src = {
    EA: read('sources/thuan-electrochemistry/original/electrochemical-analysis V3.html').split('\n'),
    PZ: read('sources/thuan-electrochemistry/original/piezoionic-analysis-simulation V3.html').split('\n'),
    'Dunn.mjs': read('sources/thuan-electrochemistry/modules/Dunn.mjs').split('\n'),
  };
  const files = ['components/electrochemistry/cv.mjs', 'components/electrochemistry/echem-basic.mjs',
    'components/electrochemistry/membrane.mjs', 'components/electrochemistry/piezo.mjs'];
  let blocks = 0;
  for (const f of files) {
    const re = /\/\* VERBATIM (EA|PZ|Dunn\.mjs) (\d+)-(\d+) \*\/\n([\s\S]*?)\n\/\* end VERBATIM \*\//g;
    for (const m of read(f).matchAll(re)) {
      const want = src[m[1]].slice(+m[2] - 1, +m[3]).join('\n');
      ok(m[4] === want, `${f}: VERBATIM ${m[1]} ${m[2]}-${m[3]} differs from the source`);
      blocks++;
    }
  }
  ok(blocks === 18, `18 line-range blocks (found ${blocks})`);
}

// 2. Storage performance on ideal capacitors (I = C v, box CV from 0 to 1 V), C = 1 F g-1
{
  const box = (v, C = 1, pad = 0) => {
    const E = [], I = [];
    for (let k = 0; k <= 200; k++) { E.push(k / 200); I.push(C * v + pad); }
    for (let k = 199; k >= 1; k--) { E.push(k / 200); I.push(-C * v + pad); }
    return { v, E, I };
  };
  const prep = C.prepareCurves([box(5), box(10), box(20), box(50)]);
  const r = C.storagePerformance(prep, { unit: 'mA g⁻¹' });
  ok(!r.error && r.rows.length === 4 && r.U.C[0] === 'F g⁻¹', '3E rows in F/g');
  r.rows.forEach(x => { rel(x.C, 1, 1e-9, `C at ${x.v} mV/s`); rel(x.ce, 100, 1e-9, 'coulombic efficiency'); rel(x.q, x.C * r.dU, 1e-12, 'q = C dU'); });
  const two = C.storagePerformance(prep, { unit: 'mA g⁻¹', setup: '2E' });
  two.rows.forEach(x => { rel(x.Cel, 4 * x.C, 1e-12, 'single electrode = 4 C cell (both electrodes weighed)'); rel(x.E, 0.5 * x.C * two.dU ** 2, 1e-12, 'E = C dU2 / 2'); rel(x.P, x.E / x.dt, 1e-12, 'P = E / t'); });
  const one = C.storagePerformance(prep, { unit: 'mA g⁻¹', setup: '2E', scope: 'one' });
  ok(one.one && one.rows.every((x, k) => Math.abs(x.C - two.rows[k].C / 2) < 1e-12 && Math.abs(x.Cel - 2 * two.rows[k].C) < 1e-12), 'one electrode weighed: half the cell values, Cel = 2 q / dU');
  const integ = C.storagePerformance(prep, { unit: 'mA g⁻¹', setup: '2E', energy: 'int' });
  integ.rows.forEach((x, k) => rel(x.E, two.rows[k].E, 2e-2, 'integrated energy close to C dU2 / 2 from 0 V'));
  const dev = C.storagePerformance(prep, { unit: 'mA' });
  rel(dev.rows[0].C, 1, 1e-9, 'device current in mA: C in F'); ok(dev.U.C[0] === 'mF' && dev.U.C[1] === 1e3, 'device values shown in mF');
  ok(C.storagePerformance(prep, { unit: 'V' }).error.includes('Capacitance needs a current'), 'potential unit refused');
  const na = C.storagePerformance(prep, { unit: 'mA cm⁻²', normalized: true, sample: 'area' });
  ok(na.si.a === 1e-3 && na.U.C[0] === 'mF cm⁻²', 'normalized per area: mA cm-2'); rel(na.rows[0].C, 1, 1e-9, 'normalized per area: C per cm2');
  // review #41 UI-01: a normalized current is in the standard density of its sample kind, and another unit is refused
  const nm = C.storagePerformance(prep, { normalized: true });
  ok(nm.U.C[0] === 'F g⁻¹' && nm.si.denom === 'g', 'normalized per mass: per gram'); rel(nm.rows[0].C, 1000, 1e-9, 'normalized per mass: read as A g-1');
  ok(dev.si.denom === null && Math.abs(dev.rows[0].C - nm.rows[0].C) > 1, 'normalized and device currents differ');
  ok(/must be in A g⁻¹/.test(C.storagePerformance(prep, { unit: 'mA', normalized: true, sample: 'mass' }).error), 'normalized mA refused');
  ok(/must be in A g⁻¹/.test(C.storagePerformance(prep, { unit: 'mA g⁻¹', normalized: true }).error), 'normalized mA g-1 refused (would read x1000)');
  ok(/unknown sample kind/.test(C.storagePerformance(prep, { normalized: true, sample: 'mole' }).error), 'unknown sample kind refused');
  rel(C.storagePerformance(prep, { unit: 'A cm⁻³', normalized: true, sample: 'volume' }).rows[0].C, 1000, 1e-9, 'normalized per volume: A cm-3');
  const leak = C.storagePerformance(C.prepareCurves([box(5, 1, 0.5), box(10, 1, 0.5), box(20, 1, 0.5)]), { unit: 'mA g⁻¹', mode: 'neg' });
  ok(leak.rows[0].ce < 100, 'a leakage current lowers the coulombic efficiency');
  ok(C.storagePerformance({ error: 'x' }).error === 'x', 'prepare error passed on');
}

// 3. Stability, durability, faradaic efficiency
{
  const t = [], E = [];
  for (let k = 0; k <= 60; k++) { t.push(k * 10); E.push(1500 + 0.5 * k); }   // minutes, mV: +3 mV/h
  const s = B.stability([{ x: t, y: E }], { kind: 'E', ut: 'min', uy: 'mV', from: 1 });
  ok(!s.error && s.E && s.res.length === 1, 'stability result');
  rel(s.res[0].r.rate * 3600 * 1000, 3, 1e-9, 'drift 3 mV/h after 1 h');
  near(s.res[0].r.y0, 1.5, 1e-12, 'mV read as V');
  ok(B.stability([]).error && B.stability([{ x: t, y: E, include: false }]).error === 'Tick at least one test.', 'stability errors');
  const I = B.stability([{ x: [0, 1, 2, 3, 4], y: [10, 9.5, 9, 8.5, 8] }], { kind: 'I', uy: 'mA' });
  near(I.res[0].r.yEnd / I.res[0].r.y0, 0.8, 1e-12, 'current retention 80%');
  const fe = B.faradaicEfficiency([{ prod: 'H₂', n: 2, amt: 10.5, q: 2 }, { prod: 'CO', n: 2, amt: 0.5, q: 2 }, { prod: 'x', n: 2, amt: null, q: 2 }]);
  rel(fe.rows[0].fe, 100 * 2 * EC.F * 10.5e-6 / 2, 1e-12, 'FE = n F amount / Q');
  ok(Number.isNaN(fe.rows[2].fe) && Math.abs(fe.rows[0].share + fe.rows[1].share - 100) < 1e-9, 'shares of the total');
  ok(fe.note === 'above 100%: check the amounts or the charge', 'total above 102% flagged');
  ok(B.faradaicEfficiency([{ n: 2, amt: 1, q: 1 }]).note.startsWith('the rest'), 'total below 95% flagged');
  ok(B.faradaicEfficiency([{ n: 2, amt: 103 / (100 * EC.F * 1e-6), q: 2 }]).note.startsWith('above 100%'), 'total of 103% flagged');
}

// 4. Electrolyzer
{
  const curve = (p, n = 30) => { const rows = EC.cellCurve({ n, ...p }); return { x: rows.map(r => r[0]), y: rows.map(r => r[1]) }; };
  // water, PEM at 80 °C
  const w = new B.Electrolyzer();
  w.setTemperature(80);
  near(w.cell.Erev, EC.ErevT(1.229, 1.481, 80), 1e-4, 'E_rev at 80 °C from E_tn');
  const id = w.addCurve({ ...curve({ Erev: w.cell.Erev, b: 0.06, j0: 1e-6, hfr: 0.1, jl: 4, jlo: 0.01, jhi: 3 }), hfr: 0.1, name: 'PEM' });
  w.setTargets({ j: [1, 2], U: [1.8] });
  const a = w.analyze();
  ok(!a.error && a.ok.length === 1 && a.j1 === 1 && id === 1, 'water analysis');
  const r = a.ok[0].r;
  rel(r.tafel.b, 0.06, 0.05, 'Tafel slope recovered');
  near(r.parts(1).ohm, 0.1, 1e-12, 'ohmic loss j x HFR');
  rel(r.Uat(1), EC.cellU({ Erev: w.cell.Erev, b: 0.06, j0: 1e-6, hfr: 0.1, jl: 4 }, 1), 1e-3, 'U at 1 A cm-2');
  const k = a.columns.indexOf('kWh/kg H₂ at 1 A/cm2');
  rel(a.table[0].values[k], EC.kWhPerKg(r.Uat(1), 1, 2, 2.016), 1e-9, 'kWh per kg of H2');
  ok(a.columns[0].startsWith('ε HHV') && a.equations.some(l => l.includes('1.481 V x FE / U')), 'water: HHV efficiency first, plain equations');
  rel(a.merits.effH(1.481, 1), 100, 1e-12, 'HHV efficiency 100% at 1.481 V');
  const dur = w.durability([{ x: EC.durability({}).map(q => q[0]), y: EC.durability({}).map(q => q[1]) }], { from: 100 });
  rel(dur.res[0].r.rate * 3.6e9, 10, 0.05, 'degradation 10 µV/h after break-in');
  rel(dur.res[0].kWhStart, EC.kWhPerKg(dur.res[0].r.y0, 1, 2, 2.016), 1e-12, 'durability energy per kg');
  // ammonia electrolyzer with the same cell on OER as reference: electricity saved
  const n = new B.Electrolyzer('ammonia');
  ok(n.cell.anR === 'AOR' && Math.abs(n.cell.Erev - 0.06) < 1e-9 && n.config().hybrid, 'ammonia type: AOR anode, E_rev 0.06 V');
  n.setArea(5).setFeed('an', { flow: 2, conc: 1 }).setTargets({ j: 0.1 });
  n.addCurve({ ...curve({ Erev: 0.06, b: 0.09, j0: 2e-5, hfr: 0.4, jl: 0.35, jlo: 0.002, jhi: 0.25 }), hfr: 0.4, name: 'PtIr' });
  const ref = n.addCurve({ ...curve({ Erev: 1.229, b: 0.1, j0: 1e-7, hfr: 0.4, jl: 0.35, jlo: 0.002, jhi: 0.25 }), name: 'OER ref' });
  n.setReference(ref);
  const an = n.analyze();
  ok(an.ok.length === 1 && an.ref && an.ref.name === 'OER ref', 'reference curve only compared with');
  const save = an.merits.save(an.ok[0], 0.1);
  ok(save > 50 && save < 100, `saving vs water electrolysis (${save})`);
  const spc = an.merits.spc(an.ok[0], an.merits.feeds.find(f => f.s === 'an'), 0.1);
  rel(spc, 100 * (0.1 * 5 / (6 * EC.F)) * 2 / EC.feedMol(2, 1, false), 1e-12, 'NH3 single-pass conversion');
  n.setReference('const').setUref(1.6);
  ok(n.analyze().ref.konst, 'constant reference voltage');
  // CO2 to CO, FE per curve, target product changes
  const c = new B.Electrolyzer('co2');
  c.addCurve({ ...curve({ Erev: 1.329, b: 0.2, j0: 1e-6, hfr: 0.25, jl: 0.5, jlo: 0.005, jhi: 0.4 }), fe: 95 });
  rel(c.analyze().ok[0].fe, 0.95, 1e-12, 'FE of the curve');
  c.setProduct('cat', 'HCOOH');
  ok(c.cell.ds[0].fe === null && c.config().tg.key === 'HCOOH' && Math.abs(c.cell.Erev - (1.229 + 0.12)) < 1e-9, 'new cathode product: curve FE cleared, E_rev from the half-reactions');
  c.setTarget('an');
  ok(c.cell.n === 4 && c.cell.M === 31.998, 'counted product O2: n and M');
  // custom product: E_rev to type; currents need the area
  const u = new B.Electrolyzer('custom');
  u.setProduct('an', 'custom');
  ok(u.cell.Erev === null, 'custom product: E_rev to type');
  u.addCurve(curve({ Erev: 1, b: 0.1, j0: 1e-6, hfr: 0.2, jl: 0.7, jlo: 0.005, jhi: 0.5 }));
  ok(/reversible voltage/.test(u.analyze().error), 'E_rev required');
  u.setErev(1).setUnits({ x: 'mA' });
  ok(/active area/.test(u.analyze().error), 'currents need the area');
  u.setArea(10);
  ok(!u.analyze().error, 'mA over 10 cm2');
  ok(new B.Electrolyzer().analyze().error.startsWith('Load electrolyzer'), 'no curve');
  let threw = false; try { u.setUnits({ x: 'V' }); } catch { threw = true; } ok(threw, 'bad current unit');
  // review #41 UI-02: no silent fallback in the API
  const raises = (f, re, msg) => { let e = null; try { f(); } catch (x) { e = x; } ok(e instanceof RangeError && re.test(e.message), msg + (e ? '' : ': no error')); };
  const z = new B.Electrolyzer();
  raises(() => z.setFE('cat', 120), /faradaic efficiency/, 'FE 120 % refused');
  raises(() => z.setFE('cat', 'abc'), /faradaic efficiency/, 'FE text refused');
  raises(() => z.setFE('an', 0), /faradaic efficiency/, 'FE 0 refused');
  ok(z.setFE('cat', 90).cell.feC === 90 && z.setFE('an', '80').cell.feA === 80, 'FE in range kept');
  raises(() => z.addCurve({ x: [1, 2], y: [1.8, 1.9], fe: 150 }), /curve faradaic/, 'curve FE 150 refused');
  raises(() => z.addCurve({ x: [1, 2], y: [1.8, 1.9], hfr: -1 }), /HFR/, 'negative HFR refused');
  ok(z.cell.ds.length === 0, 'a refused curve is not added');
  raises(() => z.setUnits({ v: 'kV' }), /voltage unit/, 'voltage unit kV refused');
  ok(z.setUnits({ v: 'mV' }).cell.uv === 'mV', 'voltage unit mV kept');
  raises(() => z.durability([{ x: [0, 1, 2], y: [1.8, 1.8, 1.8] }], { uv: 'kV' }), /voltage unit uv/, 'durability uv kV refused');
  raises(() => z.durability([{ x: [0, 1, 2], y: [1.8, 1.8, 1.8] }], { ut: 'days' }), /time unit ut/, 'durability ut refused');
  raises(() => B.stability([{ x: [0, 1, 2], y: [1, 1, 1] }], { ut: 'days' }), /time unit ut/, 'stability ut refused');
  // review #41 UI-03: paths the earlier checks did not pin
  rel(dur.res[0].kWhEnd, EC.kWhPerKg(dur.res[0].r.yEnd, 1, 2, 2.016), 1e-12, 'durability energy per kg at the end');
  ok(dur.res[0].kWhEnd > dur.res[0].kWhStart, 'degradation raises the energy per kg');
  const tc = new B.Electrolyzer('co2');
  tc.addCurve({ ...curve({ Erev: 1.329, b: 0.2, j0: 1e-6, hfr: 0.25, jl: 0.5, jlo: 0.005, jhi: 0.4 }), fe: 95 });
  ok(tc.cell.ds[0].fe === 95 && tc.setTarget('an').cell.ds[0].fe === null, 'new target side: curve FE cleared');
  ok(n.cell.Uref === 1.6, 'reference voltage kept as typed');
}

// 5. Oven program and load-step program
{
  const o = M.ovenProgram({ T0: 20, T1: 80, step: 20, back: true, hold: '30', rate: 2, rateDown: 1, delay: 5 });
  ok(!o.err && o.sp.join() === '20,40,60,80,60,40,20', 'setpoints up and back');
  ok(o.pts[0][0] === 300 && o.pts[2][0] - o.pts[1][0] === 600 && o.pts[8][0] - o.pts[7][0] === 1200, 'delay, heating and cooling ramps');
  ok(o.log.t[0] < 0 && o.log.T.at(-1) === 20 && M.Memb.logAt(o.log, 2400) === 30, 'temperature log: before, after and on a ramp');
  ok(M.ovenProgram({ T0: 20, T1: 60, step: 0 }).err === 'Enter a step larger than 0.', 'step required');
  ok(M.ovenProgram({ list: '25; 50, 75', hold: '10 20', rate: 5 }).holds.join() === '10,20,20', 'typed setpoints, holds repeated');
  ok(M.ovenProgram({ list: '80, 40', hold: 10 }).err === 'Enter the cooling rate (°C/min).', 'cooling rate required');
  // natural cooling: R at 100 ohm during the 80 °C hold, then settles at 200 ohm 15 min into the cooling
  const series = [];
  for (let t = 0; t <= 20000; t += 60) series.push({ t, v: t < 600 + 1800 + 900 ? 100 : t < 600 + 1800 + 900 + 3600 ? 200 : 300 });
  const nat = M.ovenProgram({ list: '80, 40, 20', hold: '30 60', rate: 2, cool: 'natural', delay: 10 }, { series });
  ok(!nat.err && nat.natural && nat.found.length >= 1 && Math.abs(nat.found[0].dt - 900) <= 60, `cooling ramp read from R (${nat.found[0] && nat.found[0].dt} s)`);
  ok(nat.log.T.some(Number.isNaN), 'no temperature inside a natural-cooling ramp');
  const rev = M.ovenProgram({ list: '80, 40, 20', hold: '30 60', rate: 2, cool: 'natural', delay: 10 }, { series: series.slice().reverse() });
  ok(JSON.stringify(rev.found) === JSON.stringify(nat.found), 'series in any order: sorted by time first');
  // the same with a scatter of 0.8% around each level: inside the default limit of 1%
  const noisy = series.map((q, k) => ({ t: q.t, v: q.v * (k % 2 ? 1.008 : 0.992) }));
  const nat2 = M.ovenProgram({ list: '80, 40, 20', hold: '30 60', rate: 2, cool: 'natural', delay: 10 }, { series: noisy });
  ok(nat2.found.length === nat.found.length && !nat2.cut, 'scatter within the default 1% limit');
  ok(M.ovenProgram({ list: '80, 40, 20', hold: '30 60', rate: 2, cool: 'natural', delay: 10 }, { series: noisy, sel: { dev: 0.5 } }).cut, 'scatter above a 0.5% limit: cooling not found');
  const sp = P.stepProgram([5, 10, 20], 60, 30, 20);
  ok(sp.end === 20 + 3 * 90 && sp.st.length === 6 && sp.st[2].t === 110 && sp.st[3].level === 0, 'load steps');
}

// 6. Export
{
  const sheets = [{ name: 'Performance', rows: [['v (mV/s)', 'C (F/g)'], [5, 1.25]] }, { name: 'Fit', rows: [['b'], [0.5]] }];
  const stem = IO.exportStem({ kind: 'gcd', file: 'my run (1).mpt', date: new Date('2026-12-18T10:00:00Z') });
  ok(stem === 'gcd_my_run_1__2026-12-18', `stem ${stem}`);
  ok(IO.exportStem({ file: 'a'.repeat(50) + '.csv', date: new Date('2026-01-02T00:00:00Z') }) === `cv-energy_${'a'.repeat(40)}_2026-01-02`, 'file part cut at 40 characters');
  ok(IO.exportStem({ example: true, date: new Date('2026-01-02T00:00:00Z') }) === 'cv-energy_example_2026-01-02', 'example stem');
  const book = await IO.exportSheets(sheets, { stem });
  ok(book.name === `${stem}.xlsx` && book.data[0] === 0x50 && book.data[1] === 0x4b, 'one workbook (zip)');
  const files = await IO.exportSheets(sheets, { fmt: 'files', stem: 's' });
  const txt = new TextDecoder('latin1').decode(files.data);
  ok(files.name === 's.zip' && txt.includes('s_Performance.xlsx') && txt.includes('s_Fit.xlsx'), 'one file per sheet, zipped');
  const one = await IO.exportSheets([sheets[0]], { fmt: 'csvfr', stem: 's' });
  ok(one.name === 's_Performance.csv' && new TextDecoder().decode(one.data) === 'v (mV/s);C (F/g)\r\n5;1,25\r\n', 'French CSV: semicolon, decimal comma');
  const csvs = await IO.exportSheets(sheets, { fmt: 'csv', stem: 's' });
  ok(csvs.name === 's_csv.zip', 'several CSV files zipped');
  let threw = false; try { await IO.exportSheets([]); } catch { threw = true; } ok(threw, 'nothing to export');
}

/* fix round 3, #44 R44-18 (reviewer counterexamples) */
{
  const throws = (f, re) => { try { f(); return false; } catch (e) { return re.test(e.message); } };
  for (const bad of ['abc', Infinity, -Infinity, NaN, -0.1, '1e400']) {
    ok(throws(() => new B.Electrolyzer().addCurve({ x: [1, 2], y: [1, 2], hfr: bad }), /curve HFR/), `R44-18: HFR ${String(bad)} refused`);
  }
  const e0 = new B.Electrolyzer(); e0.addCurve({ x: [1, 2], y: [1, 2], hfr: 0 });
  ok(e0.cell.ds[0].hfr === null, 'R44-18: HFR 0 accepted (no correction)');
  const e1 = new B.Electrolyzer(); e1.addCurve({ x: [1, 2], y: [1, 2], hfr: '0.2' });
  ok(e1.cell.ds[0].hfr === 0.2, 'R44-18: HFR as text parsed');
  const t = [0, 1, 2, 3, 4, 5, 6, 7], E = t.map(v => 1.5 + 0.01 * v);
  ok(throws(() => B.stability([{ x: t, y: E }], { kind: 'E', uy: 'kV' }), /potential unit/), 'R44-18: E trace with uy kV refused');
  ok(throws(() => B.stability([{ x: t, y: E }], { kind: 'X' }), /trace kind/), 'R44-18: unknown kind refused');
  ok(throws(() => B.stability([{ x: t, y: E }], { from: -1 }), /from/), 'R44-18: negative start refused');
  const mv = B.stability([{ x: t, y: E.map(v => v * 1e3) }], { kind: 'E', uy: 'mV' });
  const v = B.stability([{ x: t, y: E }], {});            // defaults again, not the mV of the previous call
  ok(Math.abs(mv.res[0].r.rate - v.res[0].r.rate) < 1e-12 * Math.abs(v.res[0].r.rate) && v.res[0].r.rate > 0, 'R44-18: units reset between calls');
}

console.log(`echem-ui: ${count} checks passed`);
