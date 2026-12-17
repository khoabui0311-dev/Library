// KPA-CV-01 tests: fidelity to Thuan PHAM's Dunn and Kin modules, and recovery of known quantities from
// synthetic CV series (Dunn k1/k2 and contributions, Trasatti q_outer, surface-confined Laviron peaks).
import { readFileSync } from 'node:fs';
import * as C from '../components/electrochemistry/cv.mjs';
import { Dunn } from '../sources/thuan-electrochemistry/modules/Dunn.mjs';
import { Kin } from '../sources/thuan-electrochemistry/modules/Kin.mjs';

const ROOT = new URL('../', import.meta.url);
const read = p => readFileSync(new URL(p, ROOT), 'utf8');
let count = 0;
const ok = (c, m) => { if (!c) throw Error(m); count++; };
const rel = (a, b, tol, m) => ok(Number.isFinite(a) && Math.abs(a - b) <= tol * Math.abs(b), `${m}: ${a} vs ${b} (rel ${tol})`);
const near = (a, b, tol, m) => ok(Number.isFinite(a) && Math.abs(a - b) <= tol, `${m}: ${a} vs ${b} (tol ${tol})`);
const same = (a, b, m) => ok(JSON.stringify(a) === JSON.stringify(b), m);
const rejects = (fn, m) => { let t = false; try { fn(); } catch { t = true; } ok(t, m); };

// 1. Verbatim blocks.
{
  const tool = read('components/electrochemistry/cv.mjs');
  const blk = name => tool.slice(tool.indexOf('\n', tool.indexOf(`/* ---------- VERBATIM ${name}`)) + 1, tool.indexOf(`/* ---------- end VERBATIM ${name}`));
  for (const name of ['Dunn', 'Kin']) {
    const src = read(`sources/thuan-electrochemistry/modules/${name}.mjs`).split('\n').filter(l => !l.startsWith('export ')).join('\n');
    same(blk(name), src.endsWith('\n') ? src : src + '\n', `verbatim ${name}`);
  }
}
// Synthetic CV series: two cycles 0-0.8 V, i = ±(Cc v + g(E) v^1/2), v in mV/s.
const g = e => 0.5 * Math.exp(-(((e - 0.4) / 0.08) ** 2)), Cc = 0.02, RATES = [2, 5, 10, 20, 50, 100];
const cvSeries = (sign = 1) => RATES.map(v => {
  const E = [], I = [];
  for (let c = 0; c < 2; c++) {
    for (let k = 0; k <= 400; k++) { const e = 0.8 * k / 400; E.push(e); I.push(sign * (Cc * v + g(e) * Math.sqrt(v))); }
    for (let k = 1; k <= 400; k++) { const e = 0.8 - 0.8 * k / 400; E.push(e); I.push(sign * (-Cc * v - 0.6 * g(e) * Math.sqrt(v))); }
  }
  return { v, E, I };
});
// 2. Preparation and Dunn.
{
  const p = C.prepareCurves(cvSeries());
  ok(!p.error && p.items.length === 6 && p.grid.stepMV === 5, 'grid');
  ok(p.items[0].pb.pick.label === 'cycle 2 of 2', 'last complete cycle by default');
  ok(C.prepareCurves(cvSeries(), { cycle: 1 }).items[0].pb.pick.label === 'cycle 1 of 2', 'cycle n');
  ok(C.prepareCurves(cvSeries(), { cycle: 'avg' }).items[0].pb.pick.label === 'average of 2 cycles', 'average');
  const d = C.dunn(p);
  ok(d.auto.status === 'ok' && d.confirmed && d.sel.length === 6, 'all rates linear');
  const j = p.grid.E.reduce((b, e, k) => (Math.abs(e - 0.4) < Math.abs(p.grid.E[b] - 0.4) ? k : b), 0), e = p.grid.E[j];
  rel(d.fit.pos.k1[j], Cc, 1e-9, 'k1 pos'); rel(d.fit.pos.k2[j], g(e), 1e-9, 'k2 pos');
  rel(d.fit.neg.k1[j], -Cc, 1e-9, 'k1 neg'); rel(d.fit.neg.k2[j], -0.6 * g(e), 1e-9, 'k2 neg');
  const dE = p.grid.E[p.grid.E.length - 1] - p.grid.E[0];
  for (const c of d.contrib) {
    rel(c.aSurf, c.v * 2 * Cc * dE, 1e-9, `capacitive area ${c.v}`);
    rel(c.surf + c.diff, 100, 1e-12, 'percentages');
  }
  ok(d.contrib[0].surf < d.contrib[5].surf, 'capacitive share grows with scan rate');
  // same as calling the module directly
  same(d.fit.pos.k1, Dunn.fitAll(p.items, d.sel, p.grid.E.length).pos.k1, 'fitAll');
  // pure diffusion: b = 0.5
  const pd = C.prepareCurves(RATES.map(v => { const E = [], I = []; for (let k = 0; k <= 400; k++) { const x = 0.8 * k / 400; E.push(x); I.push((0.1 + g(x)) * Math.sqrt(v)); } for (let k = 1; k <= 400; k++) { const x = 0.8 - 0.8 * k / 400; E.push(x); I.push(-(0.1 + g(x)) * Math.sqrt(v)); } return { v, E, I }; }));
  near(C.dunn(pd).fit.pos.b[j], 0.5, 1e-9, 'b-value 0.5 for diffusion');
  const sel = C.dunn(p, { selection: [0, 1, 2] });
  ok(sel.sel.length === 3 && !sel.confirmed, 'user selection below minPts is not confirmed');
}
// 3. Trasatti.
{
  const p = C.prepareCurves(cvSeries()), t = C.trasatti(p);
  const dE = p.grid.E[p.grid.E.length - 1] - p.grid.E[0];
  rel(t.qOuter, 1000 * Cc * dE, 1e-9, 'q_outer = capacitive charge');
  ok(t.qTotal > t.qOuter && t.flags.length === 0, 'q_total > q_outer');
  same(t.q, Dunn.charges(p.grid.E, p.items, 'avg'), 'charges');
}
// 4. Kinetics: surface-confined Laviron peaks, IUPAC and US sign conventions.
{
  const F = 96485.332, R = 8.314462618, f = F / (R * 298.15), G = 1e-9, E0 = 0.3;
  const ip = (e, v) => { const x = Math.exp(f * (e - E0)); return F * f * (v / 1000) * G * x / (1 + x) ** 2; };
  const series = sign => [5, 10, 20, 50, 100, 200].map(v => {
    const E = [], I = [];
    for (let c = 0; c < 2; c++) {
      for (let k = 0; k <= 600; k++) { const e = 0.6 * k / 600; E.push(e); I.push(sign * ip(e, v)); }
      for (let k = 1; k <= 600; k++) { const e = 0.6 - 0.6 * k / 600; E.push(e); I.push(-sign * ip(e, v)); }
    }
    return { v, E, I };
  });
  for (const sign of [1, -1]) {
    const o = C.kinetics(C.prepareCurves(series(sign)), { A: 1, n: 1, system: 'film' });
    ok(!o.error && o.sign === sign, `sign ${sign}`);
    near(o.diag.b, 1, 1e-6, 'b = 1 for a surface process');
    near(o.res.thin.E0, E0, 1e-3, 'E0');
    rel(o.res.thin.GammaQ, G, 0.01, 'Gamma from charge'); rel(o.res.thin.GammaI, G, 0.005, 'Gamma from ip');
    rel(o.res.thin.fwhm, o.res.thin.fwhmIdeal, 0.01, 'FWHM 90.6 mV / n');
    rel(o.pts[0].ipa, F * f * 0.005 * G / 4, 0.002, 'ip = n²F²vAΓ/4RT');
  }
  // Kin helpers are the source functions
  ok(C.Kin.psiOf(100) === Kin.psiOf(100) && C.Kin.k0Irrev(1e-5, 0.5, 1, 38.9, 0.1, 0.2) === Kin.k0Irrev(1e-5, 0.5, 1, 38.9, 0.1, 0.2), 'Kin helpers');
}
// 5. Input checks.
{
  const p = C.prepareCurves([...cvSeries().slice(0, 2), { v: 7, E: [0, 0.1, 0.2, 0.3, 0.4, 0.5], I: [0, 1, 2, 3, 4, 5] }]);
  ok(p.error && p.notes.length === 1, 'a curve without a reverse sweep is skipped');
  rejects(() => C.prepareCurves([{ v: 0, E: [0], I: [0] }]), 'v > 0');
  rejects(() => C.prepareCurves([{ v: 1, E: [0, 1], I: [0] }]), 'length');
  ok(C.dunn({ error: 'x' }).error === 'x', 'errors pass through');
}
console.log(`ok cv: ${count} checks`);
