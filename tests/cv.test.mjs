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
// Review findings of PR #29 (docs/REVIEW-BACKLOG.md on branch work/lib-review-backlog @ 1038bb4c).
{
  // the reviewers' analytic series: i(E, v) = ±(0.02 v + k2 √v)
  const curves = (rates = [2, 5, 10, 20, 50, 100], gap = undefined, k2 = 0.5) => rates.map(v => {
    const E = [], I = [], f = 0.02 * v + k2 * Math.sqrt(v);
    for (let k = 0; k <= 400; k++) { E.push(k / 500); I.push(gap !== undefined && v === 100 && k >= 100 && k <= 300 ? gap : f); }
    for (let k = 399; k >= 0; k--) { E.push(k / 500); I.push(-f); }
    return { v, E, I };
  });
  const j = 80, p = C.prepareCurves(curves()), d = C.dunn(p);
  ok(d.auto.status === 'ok' && Math.abs(d.fit.pos.k1[j] - 0.02) < 1e-12 && Math.abs(d.fit.pos.k2[j] - 0.5) < 1e-12 && d.warnings.length === 0, 'clean control unchanged');
  // CV-H1: a missing current is a gap, not 0 A
  for (const gap of [null, undefined, '', 'n/a']) {
    const b = C.prepareCurves(curves(undefined, gap === undefined ? 'undef' : gap).map(c => (gap === undefined ? { ...c, I: c.I.map(v => (v === 'undef' ? undefined : v)) } : c)));
    const db = C.dunn(b);
    ok(b.notes.some(t => /missing or non-numeric.*row 100/.test(t)), `gap ${JSON.stringify(gap)} reported with its row`);
    ok(Number.isNaN(b.items[5].pos[j]) || Math.abs(db.fit.pos.k1[j] - 0.02) < 1e-9, `gap ${JSON.stringify(gap)}: no fabricated zero`);
    ok(Math.abs(db.fit.pos.k1[j] - 0.02) < 1e-9 && Math.abs(db.fit.pos.k2[j] - 0.5) < 1e-9, `gap ${JSON.stringify(gap)}: fit on the remaining rates`);
  }
  same(C.prepareCurves(curves().map(c => ({ ...c, E: c.E.map(String), I: c.I.map(String) }))).items[0].pos[j], p.items[0].pos[j], 'numeric text read as numbers');
  // L2: a scan rate must be finite
  rejects(() => C.prepareCurves(curves([2, 5, Infinity])), 'v = Infinity rejected');
  // CV-M1 / L3: repeated indices and repeated scan rates
  ok(/more than once/.test(C.dunn(p, { selection: [0, 0, 0, 0, 1] }).error), 'repeated indices -> error');
  ok(/no curve 9/.test(C.dunn(p, { selection: [0, 1, 9] }).error), 'unknown index -> error');
  const same10 = C.prepareCurves(curves([10, 10, 10, 10, 10]));
  ok(/3 different scan rates/.test(C.dunn(same10, { selection: [0, 1, 2, 3, 4] }).error) && /3 different/.test(C.dunn(same10).error), 'one scan rate -> error');
  const rep = C.dunn(C.prepareCurves(curves([2, 5, 5, 10, 20, 50])), { selection: [0, 1, 2, 3, 4] });
  ok(rep.rates === 4 && !rep.confirmed && /repeat a scan rate/.test(rep.warnings.join()), 'repeated rate counted once');
  // CV-M2: opposing terms give shares outside 0-100 %: flagged, not confirmed
  const op = C.dunn(C.prepareCurves(curves(undefined, undefined, -0.02)));
  ok(op.contrib[0].outside && op.contrib[0].surf > 100 && !op.confirmed && /opposite signs/.test(op.warnings.join()), 'opposing terms flagged');
  ok(d.contrib.every(c => !c.outside && Math.abs(c.surf + c.diff - 100) < 1e-9), 'positive terms: shares within 0-100 %');
}
// M1 (kinetics): the linear baseline of the reverse peak near the vertex. Curves from an independent finite-difference
// simulator (R -> O + e, planar diffusion, Butler-Volmer), D = 1e-5 cm²/s, 1 cm², 1 mM.
{
  function cvSim(v, k0, Elo, Ehi) {
    const F = 96485.33212, f = F / (8.314462618 * 298.15), D = 1e-5, Cb = 1e-6, dE = 0.0005, dt = dE / (v / 1000);
    const dx = Math.sqrt(D * dt / 0.45), N = Math.ceil(6 * Math.sqrt(D * 2 * (Ehi - Elo) / (v / 1000)) / dx) + 5;
    let cR = new Float64Array(N).fill(Cb), cO = new Float64Array(N);
    const a = 2 * D * dt / dx ** 2, b = 2 * dt / dx, l = D * dt / dx ** 2, E = [], I = [], ns = Math.round((Ehi - Elo) / dE);
    for (let k = 1; k <= 2 * ns; k++) {
      const e = k <= ns ? Elo + k * dE : Ehi - (k - ns) * dE, ko = k0 * Math.exp(0.5 * f * e), kr = k0 * Math.exp(-0.5 * f * e);
      const nR = new Float64Array(N), nO = new Float64Array(N);
      for (let i = 1; i < N - 1; i++) { nR[i] = cR[i] + l * (cR[i - 1] - 2 * cR[i] + cR[i + 1]); nO[i] = cO[i] + l * (cO[i - 1] - 2 * cO[i] + cO[i + 1]); }
      nR[N - 1] = Cb;
      const AR = cR[0] + a * (cR[1] - cR[0]), AO = cO[0] + a * (cO[1] - cO[0]), m11 = 1 + b * ko, m12 = -b * kr, m21 = -b * ko, m22 = 1 + b * kr, dt2 = m11 * m22 - m12 * m21;
      nR[0] = (AR * m22 - m12 * AO) / dt2; nO[0] = (m11 * AO - m21 * AR) / dt2;
      cR = nR; cO = nO; E.push(e); I.push(F * (ko * nR[0] - kr * nO[0]));
    }
    return { v, E, I };
  }
  const rates = [10, 20, 50, 100, 200, 500, 1000];
  const irr = C.prepareCurves(rates.map(v => cvSim(v, 1e-5, -0.6, 0.55)));
  const k = C.kinetics(irr, { A: 1, C: 1, n: 1, T: 25 });
  ok(k.model === 'irrev' && k.base === 'none' && /zero baseline was used/.test(k.warnings[0][1]), 'irreversible, vertex near the peak: zero baseline used');
  rel(k.res.irrev.D ?? k.res.irrev.rsI.D, 1e-5, 0.01, 'irreversible D within 1 %');
  ok(C.kinetics(irr, { A: 1, C: 1, n: 1, T: 25, base: 'linear' }).base === 'linear', 'base: linear kept when asked');
  const rev = C.kinetics(C.prepareCurves(rates.map(v => cvSim(v, 1, -0.4, 0.5))), { A: 1, C: 1, n: 1, T: 25 });
  ok(rev.model === 'rev' && rev.base === 'linear' && !(rev.warnings || []).some(w => /zero baseline/.test(w[1])), 'reversible series unchanged');
}
{
  // fix round 3: the #43 review (Codex) counterexamples
  const rates = [2, 4, 9, 16, 25, 36], xs = Array.from({ length: 801 }, (_, i) => (400 - Math.abs(400 - i)) / 400);
  // finding 6: a sloping background with peaks 440 mV from the vertices keeps the linear baseline (0.5599/0.4401 V);
  // the zero baseline would give 0.5250/0.4750 V
  for (const slope of [-1.7, 1.7]) {
    const p = C.prepareCurves(rates.map(v => ({ v, E: xs, I: xs.map((e, i) => Math.sqrt(v) * (slope * (e - 0.5) + (i <= 400 ? Math.exp(-(((e - 0.56) / 0.2) ** 2)) : -Math.exp(-(((e - 0.44) / 0.2) ** 2))))) })));
    const z = C.kinetics(p), a = z.peaks[0];
    ok(z.base === 'linear' && !(z.warnings || []).some(w => /zero baseline/.test(w[1])), `#43-6 slope ${slope}: no switch`);
    near(a.pa.E, 0.5599, 6e-4, `#43-6 slope ${slope}: forward peak`); near(a.pc.E, 0.4401, 6e-4, `#43-6 slope ${slope}: reverse peak`);
  }
  // the near-vertex control still switches (forward peak at 0.91 V carried over at the vertex)
  const pn = C.prepareCurves(rates.map(v => ({ v, E: xs, I: xs.map((e, i) => Math.sqrt(v) * (i <= 400 ? Math.exp(-(((e - 0.91) / 0.16) ** 2)) : -Math.exp(-(((e - 0.38) / 0.08) ** 2)) + Math.exp(-((1 - e) / 0.18)) * Math.exp(-((0.09 / 0.16) ** 2)))) })));
  const zn = C.kinetics(pn);
  ok(zn.base === 'none', '#43-6 near-vertex control switches'); near(zn.peaks[0].pc.E, 0.38, 2e-3, '#43-6 near-vertex reverse peak');
  // finding 9: '0,3' is a gap without decimal: ','; Trasatti selections are checked like Dunn's
  const curves = vs => vs.map(v => ({ v, E: xs, I: xs.map((e, i) => (i <= 400 ? 1 : -1) * (0.03 * v + 0.4 * Math.sqrt(v))) }));
  const k1 = (val, decimal) => { const d = curves(rates); d.at(-1).I[200] = val; const p = C.prepareCurves(d, { decimal }); return [C.dunn(p).fit.pos.k1[Math.floor(p.grid.E.length / 2)], p.notes.length]; };
  for (const v of ['0,3', '0x10', true, '1,234.5']) { const [k, nn] = k1(v); near(k, 0.03, 1e-9, `#43-9 ${JSON.stringify(v)} is a gap`); ok(nn === 1, `#43-9 ${JSON.stringify(v)} noted`); }
  ok(Math.abs(k1('0,3', ',')[0] - 0.03) > 0.01 && Math.abs(k1('0.3')[0] - k1('0,3', ',')[0]) < 1e-12, '#43-9 decimal: "," reads 0,3 as 0.3');
  const z5 = C.prepareCurves(curves([2, 2, 2, 4, 4]));
  ok(/listed more than once/.test(C.trasatti(z5, { outer: [0, 0, 0, 3, 3] }).error), '#43-9 Trasatti repeated indices refused');
  ok(/3 different scan rates/.test(C.trasatti(z5, { outer: [0, 1, 2, 3, 4] }).error), '#43-9 Trasatti two rates refused');
  ok(/no curve 9/.test(C.trasatti(C.prepareCurves(curves(rates)), { total: [0, 1, 9] }).error), '#43-9 Trasatti index out of range');
}
console.log(`ok cv: ${count} checks`);
