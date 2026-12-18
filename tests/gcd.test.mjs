// KPA-GCD-01 tests: fidelity to Thuan PHAM's GCD, RFB and Dunn modules, and recovery of known quantities from
// synthetic supercapacitor, battery-like and flow-cell data.
import { readFileSync } from 'node:fs';
import * as G from '../components/electrochemistry/gcd.mjs';
import { GCD } from '../sources/thuan-electrochemistry/modules/GCD.mjs';
import { RFB } from '../sources/thuan-electrochemistry/modules/RFB.mjs';
import { unpatch, patchIds } from './kpa-patch.mjs';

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
    same(unpatch(blk(name)), src.endsWith('\n') ? src : src + '\n', `verbatim ${name}`);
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
// Review findings of PR #30 (docs/REVIEW-BACKLOG.md on branch work/lib-review-backlog @ 1038bb4c).
{
  // the reviewers' cell: 1 F + 0.5 Ω, 20 mA charge 50 s, 10 mA discharge 100 s, switch recorded on both sides
  const t = [], V = [], Iarr = [];
  for (let k = 0; k <= 50; k++) { t.push(k); V.push(0.02 * k + 0.01); Iarr.push(0.02); }
  for (let k = 0; k <= 100; k++) { t.push(50 + k); V.push(1 - 0.01 * k - 0.005); Iarr.push(-0.01); }
  const p = { t, V, I: 0.01, Iarr };
  const r = G.gcdSeries([p], { rest: false }).rows[0];
  rel(r.ESR, 0.5, 1e-9, 'GCD-H1: ESR from the measured step 20 -> -10 mA'); rel(r.C, 1, 1e-9, 'C unchanged'); rel(r.Q, 1, 1e-9, 'Q unchanged'); rel(r.dVir, 0.015, 1e-9, 'dVir');
  rel(r.E, 0.495, 1e-9, 'E unchanged'); rel(G.gcdSeries([p], { rest: false }).esrFit, 0.5, 1e-9, 'esrFit on the measured step');
  // equal currents: the step is 2 I, as before
  const Ie = Iarr.map(v => (v > 0 ? 0.01 : -0.01)), Ve = t.map((x, k) => (k <= 50 ? 0.01 * x + 0.005 : 0.505 - 0.01 * (x - 50) - 0.01));
  rel(G.gcdSeries([{ t, V: Ve, I: 0.01, Iarr: Ie }], { rest: false }).rows[0].ESR, 0.5, 1e-9, 'equal currents: ESR');
  // CC-CV (R 10 Ω, C 1 F, 10 mA to 1.1 V, hold 60 s, 10 mA discharge): ESR = dVir / step from the hold tail
  const R = 10, Cc = 1, I0 = 0.01, tc = [], vc = [], ic = [];
  let q = 0;
  for (let k = 0; k <= 100; k++) { tc.push(k); q = I0 * k; vc.push(q / Cc + I0 * R); ic.push(I0); }
  const Vh = vc[vc.length - 1], q0 = q;
  for (let k = 1; k <= 60; k++) { const i = I0 * Math.exp(-k / (R * Cc)); tc.push(100 + k); ic.push(i); vc.push(Vh); }
  const qEnd = q0 + I0 * R * Cc * (1 - Math.exp(-60 / (R * Cc))), ih = ic[ic.length - 1];
  tc.push(160); ic.push(-I0); vc.push(qEnd / Cc - I0 * R);
  for (let k = 1; k <= 100; k++) { tc.push(160 + k); ic.push(-I0); vc.push((qEnd - I0 * k) / Cc - I0 * R); }
  const cc = G.gcdSeries([{ t: tc, V: vc, I: I0, Iarr: ic }], { rest: false, battery: true }).rows[0];
  rel(cc.ESR, (cc.dVir) / (I0 + ih), 1e-9, 'CC-CV: ESR on the step from the hold tail');
  rel(cc.ESR, 10, 0.03, 'CC-CV: ESR near R');
  // GCD-M4: the CC-CV tail below 2 % of the current is part of the charge
  rel(cc.Qch, qEnd, 2e-4, 'CC-CV: Qch includes the whole hold'); rel(cc.CE, 100 * 1 / qEnd, 2e-4, 'CC-CV: CE');
  // GCD-M1: one Qth, used everywhere; contradictory input refused
  const b = G.rfbCycling([p], { Qth: 2, rest: false });
  ok(b.Qth === 2 && b.rows[0].Qth === 2 && Math.abs(b.rows[0].util - 50) < 1e-6 && Math.abs(b.rows[0].FE - 50) < 1e-6, 'Qth given directly: util 50 %');
  const qc = G.rfbTheoretical(1, 0.1, 10);
  ok(G.rfbCycling([p], { n: 1, conc: 0.1, volCls: 10, rest: false }).rows[0].FE > 0, 'Qth from n F C V reaches FE');
  ok(/disagree/.test(G.rfbCycling([p], { Qth: 2, n: 1, conc: 0.1, volCls: 10, rest: false }).error) && qc > 2, 'contradictory Qth refused');
  // GCD-M2: input checks
  rejects(() => G.gcdSeries([{ ...p, Iarr: [0.02] }], { rest: false }), 'Iarr length checked');
  rejects(() => G.gcdSeries([{ ...p, sd: 2 }], { rest: false }), 'sd checked');
  const tb = t.slice(); [tb[40], tb[41]] = [tb[41], tb[40]];
  rejects(() => G.gcdSeries([{ ...p, t: tb }], { rest: false }), 'time going back refused');
  rejects(() => G.gcdSeries([{ ...p, I: Infinity }]), 'I = Infinity refused');
  const sv = G.gcdSeries([{ ...p, V: V.map(String) }], { rest: false });
  rel(sv.rows[0].C, 1, 1e-9, 'numeric text read');
  const Vn = V.slice(); Vn[30] = NaN; const In = Iarr.slice(); In[120] = null;
  const nn = G.gcdSeries([{ ...p, V: Vn, Iarr: In }], { rest: false });
  ok(/2 row\(s\).*row 30, 120/.test(nn.warnings.join()) && Number.isFinite(nn.rows[0].Q), 'missing samples listed, not hidden');
  // GCD-M3: a first charge without its own switch jump is complete (2 I R / window = 0.3)
  const tl = [], vl = [], ir = 0.15;
  let tt = 0;
  for (let cyc = 0; cyc < 3; cyc++) {
    for (let k = 0; k <= 50; k++) { tl.push(tt++); vl.push(0.9 + 0.01 * k + ir); }
    for (let k = 0; k <= 50; k++) { tl.push(tt++); vl.push(1.4 - 0.01 * k - ir); }
  }
  const lb = G.gcdSeries([{ t: tl, V: vl, I: 0.01, cycle: 1 }], { battery: true, rest: false });
  ok(lb.cyc.length === 3 && lb.cyc.every(c => Number.isFinite(c.CE)), 'first cycle not marked incomplete');
  // GCD-L1: ocvFit uses T
  const T = 333.15, soc = Array.from({ length: 19 }, (_, k) => (k + 1) / 20), U = soc.map(x => 1.2 + 2 * 8.314462618 * T / 96485.332 * Math.log(x / (1 - x)));
  const nf = G.ocvFit(soc, U, { T });
  rel(nf.nFull ?? nf.n, 1, 1e-4, 'ocvFit at 333.15 K');
  // GCD-L2: pseudoOCV charge axis from the measured current
  const po = G.pseudoOCV(G.gcdSeries([{ t: tc, V: vc, I: I0, Iarr: ic }], { rest: false, battery: true }));
  ok(!po.error && po.soc.length > 50, 'pseudoOCV on a CC-CV cycle');
  rel(G.pseudoOCV(G.gcdSeries([{ t: tc, V: vc, I: I0, Iarr: ic }], { rest: false, battery: true }), qEnd).scale, 1, 2e-4, 'pseudoOCV: measured charge spans Qth');
  // esrFit over two files with unequal currents (R 0.5 Ω): the abscissa is the measured step
  const two = (ich, idis) => { const a = [], v = [], i = []; for (let k = 0; k <= 50; k++) { a.push(k); v.push(ich * k + ich * 0.5); i.push(ich); } for (let k = 0; k <= 100; k++) { a.push(50 + k); v.push(ich * 50 - idis * k - idis * 0.5); i.push(-idis); } return { t: a, V: v, I: idis, Iarr: i }; };
  rel(G.gcdSeries([two(0.02, 0.01), two(0.04, 0.03)], { rest: false }).esrFit, 0.5, 1e-9, 'esrFit with unequal currents');
}
// fix round 3, #43 finding 9: numeric text is read in plain decimal syntax; '0,5' needs decimal: ','
{
  const p = cap(1, 0.5, 0.01), txt = { ...p, V: p.V.map((v, i) => (i === 30 ? String(v).replace('.', ',') : v)) };
  const a = G.gcdSeries([txt]), b = G.gcdSeries([txt], { decimal: ',' }), c = G.gcdSeries([p]);
  ok(a.warnings.some(w => /1 row\(s\) with a missing or non-numeric value left out \(row 30\)/.test(w)), '#43-9 comma text is a gap by default');
  ok(!b.warnings.some(w => /non-numeric/.test(w)) && b.rows[0].Qch === c.rows[0].Qch, "#43-9 decimal: ',' reads it");
}
// the recorded patches (checked last)
same(patchIds(read('components/electrochemistry/gcd.mjs')), ['GCD-M3', 'GCD-M3b', 'GCD-M4', 'GCD-H1'], 'patch list');
console.log(`ok gcd: ${count} checks`);
