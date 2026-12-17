// KPA-GCD-01 tests: fidelity to Thuan PHAM's GCD, RFB and Dunn modules, and recovery of known quantities from
// synthetic supercapacitor, battery-like and flow-cell data.
import { readFileSync } from 'node:fs';
import * as G from '../components/electrochemistry/gcd.mjs';
import { GCD } from '../sources/thuan-electrochemistry/modules/GCD.mjs';
import { RFB } from '../sources/thuan-electrochemistry/modules/RFB.mjs';

const ROOT = new URL('../', import.meta.url);
const read = p => readFileSync(new URL(p, ROOT), 'utf8');
let count = 0;
const ok = (c, m) => { if (!c) throw Error(m); count++; };
const rel = (a, b, tol, m) => ok(Number.isFinite(a) && Math.abs(a - b) <= tol * Math.abs(b), `${m}: ${a} vs ${b} (rel ${tol})`);
const same = (a, b, m) => ok(JSON.stringify(a) === JSON.stringify(b), m);
const rejects = (fn, m) => { let t = false; try { fn(); } catch { t = true; } ok(t, m); };

// 1. Verbatim blocks.
{
  const tool = read('components/electrochemistry/gcd.mjs');
  const blk = name => tool.slice(tool.indexOf('\n', tool.indexOf(`/* ---------- VERBATIM ${name}`)) + 1, tool.indexOf(`/* ---------- end VERBATIM ${name}`));
  for (const name of ['Dunn', 'GCD', 'RFB']) {
    const src = read(`sources/thuan-electrochemistry/modules/${name}.mjs`).split('\n').filter(l => !l.startsWith('export ') && !l.startsWith('import ')).join('\n');
    same(blk(name), src.endsWith('\n') ? src : src + '\n', `verbatim ${name}`);
  }
}
// Synthetic supercapacitor: C (F), ESR (ohm), current I (A), window 0-1 V, 1 s steps, three cycles
// (each later charge starts one step after the end of the previous discharge, as an instrument records it).
const cap = (C, R, I, cycles = 3) => {
  const t = [], V = []; let tt = 0; const n = Math.round(C / I);
  for (let c = 0; c < cycles; c++) {
    for (let k = c ? 1 : 0; k <= n; k++) { t.push(tt); V.push(k * I / C + (k > 0 ? I * R : 0)); tt += 1; }
    for (let k = 1; k <= n; k++) { t.push(tt); V.push(1 - k * I / C - I * R); tt += 1; }
  }
  return { t, V, I };
};
// 2. Supercapacitor rate series.
{
  const o = G.gcdSeries([cap(1, 0.5, 0.02), cap(1, 0.5, 0.01), cap(1, 0.5, 0.05)]);
  ok(!o.error && o.rows.length === 3 && o.rows[0].I === 0.01, 'rows sorted by current');
  for (const r of o.rows) {
    rel(r.C, 1, 1e-9, `C at ${r.I} A`);
    rel(r.ESR, 0.5, 1e-6, `ESR at ${r.I} A`);
    rel(r.Q, r.I * r.tdis, 1e-12, 'Q = I t');
    rel(r.E, r.I * r.VavgDis * r.tdis, 1e-9, 'E = I ∫V dt');
  }
  rel(o.esrFit, 0.5, 1e-6, 'ESR from all currents');
  ok(o.cyc.length === 3 && o.cyc.every(c => Math.abs(c.ret - 100) < 1e-9), 'retention 100 %');
  ok(o.r2 > 0.9999, 'linear discharge');
  const half = G.gcdSeries([cap(1, 0.5, 0.01)], { energy: 'half' });
  rel(half.rows[0].E, 0.5 * 1 * half.rows[0].dV ** 2, 1e-12, 'E = ½ C ΔV²');
  const sel = G.gcdSeries([cap(1, 0.5, 0.01)], { cycle: 1 });
  ok(sel.rows[0].cycleUsed === 'cycle 1 of 3', 'cycle choice');
  // same metrics as calling the module directly
  const d = cap(1, 0.5, 0.01), info = GCD.build(d.t, d.V, 1, { rest: true });
  same(G.gcdSeries([d]).cyc.map(c => c.C), info.cycles.map(c => GCD.cycleMetrics(d.t, d.V, info, c, d.I, { ir: true, irFirst: false, rel: false }).Cslope), 'cycleMetrics');
  // capacity fade: capacitance falls 2 % per cycle
  const t = [], V = []; let tt = 0;
  for (let c = 0; c < 5; c++) { const Cc = 1 - 0.02 * c, n = Math.round(Cc / 0.01); for (let k = c ? 1 : 0; k <= n; k++) { t.push(tt); V.push(k * 0.01 / Cc); tt += 1; } for (let k = 1; k <= n; k++) { t.push(tt); V.push(1 - k * 0.01 / Cc); tt += 1; } }
  const f = G.gcdSeries([{ t, V, I: 0.01 }], { ir: false });
  rel(f.cyc[4].ret, 92, 1e-6, 'retention after 5 cycles');
  ok(G.gcdSeries([{ t: [0, 1, 2], V: [0, 0, 0], I: 1 }]).error, 'no cycle -> error');
  rejects(() => G.gcdSeries([{ t: [0], V: [0], I: 0 }]), 'I > 0');
}
// 3. Flow cell (synthetic cycling from Thuan's own generator).
{
  const pairs = [50, 100, 200].map(jmA => { const r = RFB.cyclingRun({ jmA, ncyc: 4, Ix: 0 }); return { t: r.t, V: r.V, I: r.I, Qth: r.Qth }; });
  const o = G.rfbCycling(pairs, { area: 5, n: 1, conc: 0.5, volCls: 10, flow: 20 });
  rel(o.Qth, pairs[0].Qth, 1e-12, 'Qth = n F C V');
  rel(G.rfbTheoretical(1, 0.5, 10), 96485.332 * 0.5 * 0.01, 1e-12, 'rfbTheoretical');
  for (const r of o.rows) {
    rel(r.CE, 100, 1e-3, 'CE 100 % without crossover');
    rel(r.EE, r.CE * r.VE / 100, 1e-3, 'EE = CE x VE');
    rel(r.Qvol, r.Q / 3600 / 0.01, 1e-12, 'Ah/L');
    ok(r.util > 0 && r.util <= 100, 'utilization');
  }
  ok(o.rows[0].util > o.rows[2].util && o.rows[0].VE > o.rows[2].VE, 'lower current: more capacity and VE');
  rel(o.rows[1].lambda, (20 / 60000) * 0.5 * 96485.332 / o.rows[1].I, 1e-12, 'flow factor');
  const r = RFB.cyclingRun({ jmA: 100, ncyc: 8, kDay: 0.05, Ix: 0 });
  rel(G.rfbCycling([{ t: r.t, V: r.V, I: r.I }], { area: 5, n: 1, conc: 0.5, volCls: 10 }).fade.perDay, 5, 0.02, 'fade 5 % per day');
  const xr = RFB.cyclingRun({ jmA: 100, ncyc: 3, Ix: 0.01 });
  ok(G.rfbCycling([{ t: xr.t, V: xr.V, I: xr.I }], {}).rows[0].CE < 99, 'crossover lowers CE');
}
// 4. Polarization, OCV and self-discharge.
{
  const j = Array.from({ length: 30 }, (_, k) => 0.02 * (k + 1)), V = j.map(x => 1.3 - 0.9 * x);
  const p = G.polarizationSet([{ j, V, soc: 50 }]);
  rel(p.best.r.lin.ASR, 0.9, 1e-9, 'ASR of a linear curve');
  rel(p.best.r.Pmax, Math.max(...j.map((x, k) => x * V[k])), 1e-9, 'peak power');
  same(p.best.r, RFB.polarization(j, V, {}), 'polarization = RFB.polarization');
  const f1 = 8.314462618 * 298.15 / 96485.332, soc = Array.from({ length: 19 }, (_, k) => 0.05 * (k + 1));
  const n = G.ocvFit(soc, soc.map(s => 1.25 + 2 * f1 * Math.log(s / (1 - s))));
  rel(n.E0, 1.25, 1e-9, 'E0'); rel(n.nFull, 1, 1e-9, 'n = 1 for the full cell');
  const sd = RFB.sdCurve({});
  const s = G.selfDischargeSet([{ t: sd.map(q => q[0] * 3600), V: sd.map(q => q[1]) }], { soc0: 95, Qth: 482.4, area: 5, n: 1 });
  rel(s.ok[0].r.Ix, 0.002, 0.01, 'crossover current from the knee');
  rel(s.ok[0].r.dayLoss, 100 * s.ok[0].r.Ix * 86400 / 482.4, 1e-12, 'capacity loss per day');
  const runs = [50, 100].map(jmA => { const r = RFB.cyclingRun({ jmA, ncyc: 2, Ix: 0 }); return { t: r.t, V: r.V, I: r.I }; });
  const po = G.pseudoOCV(G.rfbCycling(runs, { n: 1, conc: 0.5, volCls: 10 }));
  const fit = G.ocvFit(po.soc, po.V);
  rel(fit.E0, 1.2, 0.002, 'pseudo-OCV E0 of the generator');
}
console.log(`ok gcd: ${count} checks`);
