// Tests of components/electrochemistry/pzsim-analysis.mjs (KPA-PZSIM-02). Run: node tests/pzsim-analysis.test.mjs
// Independent answers: closed forms (streaming, barodiffusion, junction potential, uniaxial compression, decay of a salt
// profile), the original page's own lines run on the same data, and research/pzsim-qualification/reference.json (a separate
// finite-element solution in Python).
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import * as Z from '../components/electrochemistry/pzsim.mjs';
import * as A from '../components/electrochemistry/pzsim-analysis.mjs';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const html = readFileSync(path.join(root, 'sources/thuan-electrochemistry/original/piezoionic-analysis-simulation V3.html'), 'utf8').split('\n');
let n = 0;
// all sections, or only the ones named: node tests/pzsim-analysis.test.mjs 7 8
const only = process.argv.slice(2).map(Number), part = k => !only.length || only.includes(k);
const ok = (c, m) => { n++; if (!c) { console.error('FAIL', m); process.exit(1); } };
const near = (a, b, tol, m) => ok(Math.abs(a - b) <= tol, `${m}: ${a} vs ${b} (tol ${tol})`), rel = (a, b, r, m) => near(a, b, r * Math.abs(b), m);
const no = (f, re, m) => { let t = ''; try { f(); } catch (e) { t = e.message; } ok(re.test(t), `${m}: ${t || 'not refused'}`); };
const F = 96485.33212, RT = 8.314462618 * 298.15, VT = RT / F;
const run = (name, over = {}, num = null) => { const r = Z.simulate(Z.caseParams(name, over), { num }); ok(r.ok, `${name}: ${r.failed}`); return r; };
const drained = { dim: '1d', drain: { side: false, free: false, top: true, bottom: false } };
/* the engine with no coupling, started from a given profile */
const from = (name, over, init, num = { rampSteps: 24, grow: 1.05 }) => { const P = Z.engineParams(Z.caseParams(name, { coup: { flow: false, baro: false, compact: false }, iface: 'block', ...over })); const s = Z.PzSim.create({ ...P, num, init }); while (!s.run(1000).done); return s; };

const D1 = run('charged', { ...drained, nz: 40, levels: '10', hold: 20, rest: 5 }), D2 = run('charged', { nr: 16, nz: 8, levels: '10', hold: 10, rest: 5 }), D3 = run('plane', { nx: 20, ny: 4, nzp: 2, levels: '10', hold: 10, rest: 5 }), B = run('bench', { nz: 32 });

/* 1. sections are the raw arrays of the solver, cell for cell */
if (part(1)) {
  for (const [r, view, at] of [[D1, 'axis'], [D2, 'rz'], [D3, 'xz', 0], [D3, 'xz', 2.4e-3], [D3, 'xy', 0], [D3, 'xy', 0.9e-3]]) for (const key of A.fieldsOf(r.sim)) {
    const s = r.sim, k = A.stepAt(s, r === B ? 7 : 12), q = A.section(s, k, key, view, at), f = s.fields(k), f0 = s.fields(0), G = s.G;
    ok(q.values.length === q.nx * q.ny && q.x.edges.length === q.nx + 1 && q.y.edges.length === q.ny + 1 && new Set(q.cells).size === q.cells.length, `${key} ${view}: shape`);
    const raw = { cp: i => f.cp[i], cm: i => f.cm[i], psi: i => f.psi[i], p: i => f.p[i], phi: i => f.phi[i], dcp: i => (f.cp[i] / f0.cp[i] - 1) * 100, dcm: i => (f.cm[i] / f0.cm[i] - 1) * 100, dphi: i => (f.phi[i] / f0.phi[i] - 1) * 100 }[key];
    if (raw) ok(q.values.every((v, i) => Object.is(v, raw(q.cells[i]))), `${key} ${view}: equal to the raw array`);
    ok(q.cells.every((c, i) => { const a = i % q.nx, b = Math.floor(i / q.nx), X = q.x.centres[a], Y = q.y.centres[b]; return view === 'xz' ? G.xc[G.ci[c]] === X && G.zc[G.ck[c]] === Y && at >= G.y[G.cj[c]] - 1e-12 && at <= G.y[G.cj[c] + 1] + 1e-12 : view === 'xy' ? G.xc[G.ci[c]] === X && G.yc[G.cj[c]] === Y && at >= G.z[G.ck[c]] - 1e-12 && at <= G.z[G.ck[c] + 1] + 1e-12 : G.rc[G.ci[c]] === X && G.zc[G.cj[c]] === Y; }), `${key} ${view}: coordinates of the cells`);
    ok(q.t === s.out.t[k] && q.V === s.out.V[k] && q.q === s.out.q[k] && q.min === Math.min(...q.values) && q.max === Math.max(...q.values), `${key} ${view}: time, voltage, range`);
  }
  // every cell of a 3D run is in exactly one of the sections through the thickness
  const all = Array.from(D3.sim.G.zc, z => Array.from(A.section(D3.sim, 5, 'p', 'xy', z).cells)).flat(); ok(all.length === D3.sim.G.N && new Set(all).size === all.length, 'the layers cover the strip once');
  const kym = A.kymograph(D1.sim, 'psi'); ok(kym.nx === D1.t.length - 1 && kym.values[3 * kym.nx + 6] === D1.sim.fields(7).psi[D1.sim.G.cell(0, 3)], 'kymograph column 6 is step 7');
  const rr = A.runRange(D2.sim, 'psi'), all2 = D2.t.flatMap((_, s) => Array.from(D2.sim.fields(s).psi)); ok(rr.max === all2.reduce((a, b) => Math.max(a, b)) && rr.min === all2.reduce((a, b) => Math.min(a, b)), 'range of a run');
  no(() => A.section(D2.sim, 5, 'rho', 'rz'), /electroneutral/, 'no space charge in thin layers'); ok(A.fieldsOf(B.sim).includes('rho') && !A.fieldsOf(B.sim).includes('w'), 'fields of the bench');
  no(() => A.section(D2.sim, 5, 'p', 'xy', 0), /does not exist/, 'a view of another geometry'); no(() => A.section(D3.sim, 5, 'p', 'xy'), /height/, 'a section without its place'); no(() => A.section(D3.sim, 5, 'p', 'xz', 3e-3), /0 to 0.0025/, 'outside the strip'); no(() => A.section(D2.sim, 1e4, 'p', 'rz'), /not stored/, 'a step that does not exist'); no(() => A.stepAt(D2.sim, 999), /runs from 0 to/, 'a time after the end');
}

/* 2. the original's own lines on the same data: flowAt/values, renderSplit, compareMeasured */
if (part(2)) {
  const cut = (a, b) => { const i = html.findIndex(l => l.startsWith(`  function ${a}(`)), j = html.findIndex((l, k) => k > i && l === '  }'); ok(i > 0 && j > i && j - i < (b || 60), `original ${a} found`); return html.slice(i, j + 1).join('\n'); };
  const i0 = html.findIndex(l => l.startsWith('  function interp(tx, y, t)')); ok(i0 > 0, 'interp of the original');
  const Piezo = { interp: new Function(`${html.slice(i0, html.findIndex((l, k) => k > i0 && l === '  }') + 1).join('\n')}; return interp;`)() };
  const S = { sim: D2.sim, done: true, fcache: new Map() }, orig = new Function('S', 'PzSim', 'Piezo', `const fin = Number.isFinite;\n${cut('flowAt')}\n${cut('fieldsAt')}\n${cut('values')}\n${cut('compareMeasured')}\nreturn { values, compareMeasured };`)(S, Z.PzSim, Piezo);
  for (const r of [D2, D3]) { S.sim = r.sim; S.fcache = new Map(); const K = A.stepAt(r.sim, 12); for (const [o, k, u] of [['cp', 'dcp', 1], ['cm', 'dcm', 1], ['psi', 'psi', 1], ['p', 'p', 1e3], ['w', 'w', 1], ['ic', 'ic', 1], ['phi', 'dphi', 1]]) { const a = orig.values(o, K), b = A.fieldValues(r.sim, k, K); ok(a.every((v, i) => Math.abs(v * u - b[i]) <= 1e-14 * Math.abs(b[i])), `${k} as in the original`); } }
  S.sim = D2.sim; const t = Array.from({ length: 300 }, (_, i) => i * 0.1), V = t.map(x => 0.7 * Math.max(0, A.interpolate(D2.t, D2.V, Math.min(x + 1.3, 20))) + 2e-4 + 1e-6 * Math.sin(40 * x)); S.meas = { t, V }; S.measShift = 1.3;
  const a = orig.compareMeasured(), b = A.compareOriginal(D2.sim.out, { t, V }, { shift: 1.3, t0: D2.sim.prog.phases[0].t1 }); for (const k of Object.keys(a)) near(b[k], a[k], 1e-12 * Math.abs(a[k]), `compareMeasured ${k}`);
  // SPLIT: which mechanisms apply and what is switched off
  const at = html.findIndex(l => l.startsWith('  const SPLIT = [')), SPLIT = new Function('plane', `${html.slice(at, at + 5).join('\n')}\nreturn SPLIT;`)(p => p.cfg === 'plane');
  for (const c of Object.keys(Z.CASES)) for (const [key, , , on, drop] of SPLIT) { const p = Z.caseParams(c), m = A.mechanismsOf(p).find(q => q.key === key); ok(!!on(p) === (m.why === ''), `${c} ${key}: applies as in the original`); if (on(p)) { const q = Z.caseParams(c); drop(q); ok(JSON.stringify(q) === JSON.stringify(A.without(p, [key])), `${c} ${key}: the same run`); } }
}

/* 3. leave-one-out: rebuilds V, and says what does not add up */
if (part(3)) {
  const p = Z.caseParams('neutral', { nr: 12, nz: 6, levels: '10', hold: 5, rest: 2 }), full = Z.simulate(p), runs = Object.fromEntries(['conv', 'baro'].map(k => [k, Z.simulate(A.without(p, [k]))])), none = Z.simulate(A.without(p, ['conv', 'baro'])), q = A.splitResult(full, runs, none);
  ok(q.V.every((v, i) => Math.abs(v - q.parts[0].V[i] - q.parts[1].V[i] - q.remainder[i]) <= 1e-12 * Math.abs(q.peak.V)), 'parts and remainder give V'); near(q.peak.remainder, q.peak.interaction + none.V[q.peak.step], 1e-15, 'remainder = interaction + the run without all');
  // not additive in general: strong load
  no(() => A.without(Z.caseParams('charged', { op: 0, om: 0 }), ['baro']), /molar volumes are zero/, 'a mechanism that is off'); no(() => A.without(p, []), /at least one/, 'none chosen'); no(() => A.splitResult(full, { conv: { t: [0, 1], V: [0, 0] } }), /does not cover/, 'a run that is too short');
}

/* 4. the potential along a path: closed forms, one mechanism at a time */
if (part(4)) {
  const mid = A.electrodePath(D1.sim); let c = 0; for (let k = 1; k < D1.t.length; k++) { const q = A.pathTerms(D1.sim, k, mid); c = Math.max(c, Math.abs(q.closure)); ok(k % 40 || Math.max(...q.current.map(Math.abs)) < 1e-3, 'no current at open circuit'); } ok(c < 1e-14, `1D: the terms give V (${c})`); ok(Math.max(...Array.from(D1.t, (_, k) => (k ? Math.abs(A.pathTerms(D1.sim, k, mid).terms.ohmic) : 0))) < 1e-8, 'no ohmic drop at open circuit beyond the rounding of the stored potentials (6e-8 of 63 mV): this can fail, the sum cannot');
  // streaming in a uniform gel: V = -(sum z h c) k dp / (F phi (D+c+ + D-c-)) RT/F ... at a small load, before the salt moves
  const s = run('charged', { ...drained, nz: 40, levels: '0.001', rest0: 0, hold: 1, rest: 0.1 }).sim, k = A.stepAt(s, 0.3), f = s.fields(k), G = s.G, dp = f.p[G.cell(0, 39)] - f.p[G.cell(0, 0)], io = s.P.ions, ct = 1300, ca = 1000, den = io.phi0 * (io.Dp * ct + io.Dm * ca), T = A.pathTerms(s, k, A.electrodePath(s));
  rel(T.terms.convection, -VT * (io.hp * ct - io.hm * ca) * s.P.mech.k * dp / den, 1e-4, 'streaming potential, closed form'); rel(T.terms.baro, -dp / F * (io.Dp * ct * io.Op - io.Dm * ca * io.Om) / (io.Dp * ct + io.Dm * ca), 1e-4, 'barodiffusion, closed form');
  // a salt profile without load: Henderson/Planck V = -(D+ - D-)/(D+ + D-) RT/F ln(c_top/c_bottom), decaying as exp(-Dab pi2 t/L2)
  const L = 1e-3, eps = 0.05, z = from('neutral', { dim: '1d', nz: 80, levels: '1', rest0: 0, ramp: 1, hold: 3000, rest: 1 }, (st, H) => { for (let i = 0; i < H.N; i++) st.x[2 * i] = 1 + eps * Math.cos(Math.PI * H.zc[H.cj[i]] / L); }), P1 = A.electrodePath(z), Dab = 2 * 20e-12 * 10e-12 / 30e-12;
  for (const x of [500, 3000]) { const m = A.stepAt(z, x), g = z.fields(m), c0 = g.cm[z.G.cell(0, 0)], c1 = g.cm[z.G.cell(0, 79)], q = A.pathTerms(z, m, P1); rel(q.terms.diffusion, -(20 - 10) / 30 * VT * Math.log(c1 / c0), 2e-4, 'junction potential, closed form'); rel(c0 - c1, 2000 * eps * Math.exp(-Dab * Math.PI ** 2 * z.out.t[m] / L ** 2) * Math.cos(Math.PI / 160), 0.02, 'decay of a salt profile'); near(q.sum, q.V, 1e-15, 'and nothing else'); }
  // 2D and 3D: every path gives V; the mean over all paths of a disc holds no double-layer term
  const k2 = A.stepAt(D2.sim, 12), k3 = A.stepAt(D3.sim, 12); ok(Math.abs(D2.V[k2]) > 1e-4 && Math.abs(D3.V[k3]) > 1e-5, 'under load');
  for (const r of [0, 1.5e-3, 4.5e-3]) near(A.pathTerms(D2.sim, k2, A.electrodePath(D2.sim, { r })).closure, 0, 1e-14, '2D path'); const M = A.meanTerms(D2.sim, k2); near(M.closure, 0, 1e-14, 'mean over the paths'); ok(Math.abs(M.terms.layerRef + M.terms.layerFloat) < 1e-4 * Math.abs(M.V) && M.highest.layerRef - M.lowest.layerRef > Math.abs(M.V), 'layers cancel in the mean and not on a path');
  for (const w of [{ xRef: 1e-3, xFloat: 19e-3, y: 0, z: 0.7e-3 }, { xRef: 2.9e-3, xFloat: 17.1e-3, y: 2e-3, z: 0 }]) near(A.pathTerms(D3.sim, k3, A.electrodePath(D3.sim, w)).closure, 0, 1e-14, '3D path');
  no(() => A.electrodePath(D3.sim, { xRef: 5e-3, xFloat: 19e-3, y: 0, z: 0 }), /left pad/, 'a path that misses the pad'); no(() => A.electrodePath(D2.sim), /radius/, 'no radius'); no(() => A.pathTerms(B.sim, 5, A.electrodePath(B.sim)), /thin double layers/, 'not for resolved layers');
}

/* 5. score: residuals computed here by hand */
if (part(5)) {
  const sim = { t: [0, 10], V: [0, 10] }, t = [1, 2, 3, 5, 9], V = t.map((x, i) => 2 * x + 1 + [0.1, -0.2, 0, 0.3, -0.1][i]), o = { shift: 0, window: [0, 10], weights: 'points', align: 'none', scale: false }, q = A.score(sim, { t, V }, o);
  const e = t.map((x, i) => V[i] - x); rel(q.rms, Math.sqrt(e.reduce((s, v) => s + v * v, 0) / 5), 1e-14, 'rms by hand'); rel(q.bias, e.reduce((s, v) => s + v, 0) / 5, 1e-14, 'bias'); ok(q.worst.t === 9 && q.fitted === 0 && q.k === 1, 'worst point');
  const w = [0.5, 1, 1.5, 3, 2].map(x => x / 8), tm = A.score(sim, { t, V }, { ...o, weights: 'time', gaps: 'span' }); rel(tm.rms, Math.sqrt(e.reduce((s, v, i) => s + w[i] * v * v, 0)), 1e-14, 'weights of time');
  const f = A.score(sim, { t, V }, { ...o, align: 'fit', scale: true }), mx = 4, my = V.reduce((s, v) => s + v, 0) / 5, k = t.reduce((s, x, i) => s + (x - mx) * (V[i] - my), 0) / t.reduce((s, x) => s + (x - mx) ** 2, 0); rel(f.k, k, 1e-13, 'factor = slope of a line'); rel(f.offset, my - k * mx, 1e-13, 'offset = its intercept'); ok(f.fitted === 2, 'counted');
  const sh = A.score(sim, { t: t.map(x => x - 100), V }, { ...o, shift: 100, align: 'value', value: 1 }); rel(sh.rms, Math.sqrt(t.reduce((s, x, i) => s + (V[i] - 1 - x) ** 2, 0) / 5), 1e-13, 'shift and stated rest voltage'); rel(A.score(sim, { t, V }, { ...o, align: 'at', at: 1 }).offset, 3.1, 1e-14, 'value at a stated time');
  ok(A.score(sim, { t, V: t }, o).rms < 1e-15 && t.length === 5, 'a perfect model leaves nothing'); ok(V[0] === 2 + 1 + 0.1, 'the recording is not changed');
  for (const [bad, re] of [[{ shift: undefined }, /time shift/], [{ window: [5, 2] }, /window/], [{ window: [0, 11] }, /inside the simulation/], [{ window: [1, 3] }, /at least 5/], [{ weights: undefined }, /weights/], [{ align: undefined }, /alignment/], [{ scale: undefined }, /factor/], [{ align: 'value' }, /rest voltage/], [{ align: 'at', at: 50 }, /no value/]]) no(() => A.score(sim, { t, V }, { ...o, ...bad }), re, JSON.stringify(bad));
  // a stretch without points: weights by hand for both choices, nothing filled in, the choice is needed
  const u = [0, 0.5, 1, 1.5, 7, 7.5, 8, 8.5], y = u.map((x, i) => x + 0.1 * (i % 3)), T = { ...o, weights: 'time' }, sp = A.score(sim, { t: u, V: y }, { ...T, gaps: 'span', leftAfter: [0, 0, 0, 2, 0, 0, 0, 9] }), cu = A.score(sim, { t: u, V: y }, { ...T, gaps: 'cut', gapMax: 0.5, leftAfter: [0, 0, 0, 2, 0, 0, 0, 9] });
  const hand = { sp: [0.25, 0.5, 0.5, 3, 3, 0.5, 0.5, 0.25].map(x => x / 8.5), cu: [0.25, 0.5, 0.5, 0.25, 0.25, 0.5, 0.5, 0.25].map(x => x / 3) };
  for (const [q, w] of [[sp, hand.sp], [cu, hand.cu]]) { w.forEach((v, i) => near(q.w[i], v, 1e-15, 'weight by hand')); near(q.weighting.sum, 1, 1e-14, 'weights add up to 1'); rel(q.rms, Math.sqrt(w.reduce((c, v, i) => c + v * (y[i] - u[i]) ** 2, 0)), 1e-13, 'rms with these weights'); ok(q.n === 8, 'no point added'); }
  const g = sp.weighting; ok(g.stretches[0].from === 1.5 && g.stretches[0].to === 7 && g.stretches[0].left === 2 && g.left === 2 && g.stretches[0].counted && !cu.weighting.stretches[0].counted && cu.weighting.stretches[0].share === 0, 'the stretch, its left-out rows and what it counts'); rel(g.stretches[0].share, 5.5 / 8.5, 1e-14, 'its share of the weight'); rel(g.largest.w, 3 / 8.5, 1e-14, 'largest weight'); rel(g.largest.timesMedian, 6, 1e-13, 'against the median'); ok(A.score(sim, { t: u, V: y }, o).weighting.stretches[0].share === null, 'equal points: a stretch has no weight');
  no(() => A.score(sim, { t: u, V: y }, T), /stretch without points/, 'no choice for gaps'); no(() => A.score(sim, { t: u, V: y }, { ...o, leftAfter: [1] }), /one number for each point/, 'left-out rows that do not fit'); no(() => A.score(sim, { t: u, V: y }, { ...T, gaps: 'cut' }), /longest time/, 'cut without a length'); no(() => A.score(sim, { t: u, V: y }, { ...T, gaps: 'cut', gapMax: 0.1 }), /nothing is left/, 'everything cut'); no(() => A.score(sim, { t: [0, 1, 2, 5, 8, 9.5], V: [0, 1, 2, 5, 8, 9] }, { ...T, gaps: 'cut', gapMax: 1 }), /only 3 points have a weight/, 'too few points left');
  no(() => A.score(sim, { t: [1, 1, 2, 3, 4], V }, o), /does not increase/, 'a time that repeats'); no(() => A.score(sim, { t, V: [1, NaN, 2, 3, 4] }, o), /no number/, 'a missing value');
}

/* 6. conservation, and that a broken balance is seen */
for (const r of [D1, D2, D3]) { const c = A.conservation(r.sim); ok(c.salt.error < 2e-7 && c.liquid.error < 2e-7, `salt and liquid kept (${c.salt.error}, ${c.liquid.error})`); ok(c.charge.error < Math.max(c.charge.rounding, 1e-13), `charge kept (${c.charge.error}, rounding ${c.charge.rounding})`); }
ok(A.conservation(B.sim).salt.error < 2e-7, 'resolved layers: ions kept');
{ const s = D1.sim, k = 60, i = 40, keep = s.out.snaps[k][i]; s.out.snaps[k][i] *= 1.01; ok(A.conservation(s).salt.error > 1e-5, 'a changed concentration is seen'); s.out.snaps[k][i] = keep; }

/* 7. finer mechanics: 8 steps give the engine's own response; more steps go to Terzaghi */
if (part(7)) {
  for (const [c, o] of [['charged', { ...drained, nz: 20 }], ['charged', { nr: 8, nz: 4 }], ['plane', { nx: 10, ny: 2, nzp: 2 }]]) { const P = Z.engineParams(Z.caseParams(c, { ...o, hold: 5, rest: 5 })), M = A.mechanicsResponse(Z.PzSim, P, 8), s = Z.PzSim.create(P); while (!s.run(1000).done); const N = s.mech(); ok(M.t.length === N.t.length && M.p.every((a, i) => a.every((v, j) => Math.abs(v - N.p[i][j]) <= 1e-12)) && M.t.every((t, i) => Math.abs(t / N.t[i] - 1) < 1e-13), `${c}: 8 steps are the engine's own`); }
  const P = Z.engineParams(Z.caseParams('charged', { ...drained, nz: 60, levels: '10', hold: 400, rest: 1 })), sc = Z.PzSim.scales(P), L = 1e-3, U = T => { let u = 1; for (let m = 0; m < 300; m++) { const a = (2 * m + 1) * Math.PI / 2; u -= 2 / a ** 2 * Math.exp(-a * a * T); } return u; };
  const err = [8, 32, 128].map(k => { const M = A.mechanicsResponse(Z.PzSim, P, k); let e = 0; M.t.forEach((t, i) => { const T = sc.cv * t / L ** 2; if (T > 0.02) e = Math.max(e, Math.abs(-M.uzm[i] * sc.HA / L - U(T))); }); return e; }); ok(err[0] > 3 * err[1] && err[1] > 3 * err[2] && err[2] < 1e-3, `Terzaghi with 8, 32, 128 steps: ${err}`);
  no(() => A.mechanicsResponse(Z.PzSim, P, 12), /8, 16, 24/, 'steps that are not a multiple of 8'); ok(A.mechanicsResponse(Z.PzSim, Z.engineParams(Z.caseParams('bench')), 16) === null, 'no mechanics for a given pressure');
}

/* 8. closed forms for 2D and 3D: uniaxial compression between frictionless plates, decay of a salt profile */
if (part(8)) {
  const nu = 0.3, E = 1e5, mu = E / (2 * (1 + nu)), full = { bond: '0', a: 5, ret: 5, reb: 5 };
  const M = Z.unitResponse(Z.caseParams('neutral', { ...full, nr: 10, nz: 6 }), 1e-6, 1e7), last = M.t.length - 1; rel(-M.uzm[last] , 1e-3 / E, 1e-6, '2D drained: L/E'); ok(Math.max(...M.p[last].map(Math.abs)) < 1e-9, '2D drained: no pressure'); 
  // undrained: one row of nodes at the drained side is at zero pressure, so the error is first order in the mesh; the limit is the closed form
  const lim = (a, x, m) => { const e = a.map(v => v / x - 1); for (let i = 1; i < e.length; i++) ok(e[i] / e[i - 1] > 0.4 && e[i] / e[i - 1] < 0.6, `${m}: halves (${e})`); ok(Math.abs(2 * e[e.length - 1] - e[e.length - 2]) < 1.5e-3, `${m}: limit (${e})`); };
  const U2 = [10, 20, 40].map(nr => Z.unitResponse(Z.caseParams('neutral', { ...full, nr, nz: 6 }), 1e-6, 1e-5)); lim(U2.map(m => -m.uz[0]), 1e-3 / (3 * mu), '2D undrained, L/(3 mu)'); lim(U2.map(m => m.p[0][0]), 1 / 3, '2D undrained, p = q/3');
  const s3 = { cfg: 'plane', bond: '0', a: 30, slen: 8, swid: 4, xp: 4, padl: 2, L: 1, nx: 8, ny: 3, nzp: 3, drain: { side: true, free: false, top: false, bottom: false } }, M3 = Z.unitResponse(Z.caseParams('plane', s3), 1e-6, 1e7), l3 = M3.t.length - 1; rel(-M3.uzm[l3], 1e-3 / E, 1e-6, '3D drained: L/E'); lim([1, 2].map(m => -Z.unitResponse(Z.caseParams('plane', { ...s3, nx: 8 * m, ny: 3 * m }), 1e-6, 1e-5).uzm[0]), 1e-3 / (3 * mu), '3D undrained, L/(3 mu)');
  const Me = Z.unitResponse(Z.caseParams('plane', { ...s3, etype: 'ends', drain: { side: true, free: false, top: false, bottom: false } }), 1e-6, 1e7); rel(-Me.uzm[Me.t.length - 1], 1e-3 * (1 - nu * nu) / E, 1e-6, '3D between end walls, drained: L(1 - nu2)/E');
  const Dab = 2 * 20e-12 * 10e-12 / 30e-12, eps = 0.01, fit = (s, g, lam) => { let a = 0, b = 0; const f = s.fields(s.out.t.length - 1), G = s.G; for (let i = 0; i < G.N; i++) { const w = g(G, i) * G.vol[i]; a += (f.cm[i] / 1000 - 1) * w; b += g(G, i) * w; } return a / b / (eps * Math.exp(-lam * Dab * s.out.t[s.out.t.length - 1])); };
  const J0 = x => { let s = 1, t = 1; for (let k = 1; k < 40; k++) { t *= -(x * x / 4) / (k * k); s += t; } return s; }, j1 = 3.8317059702075, g2 = (G, i) => J0(j1 * G.rc[G.ci[i]] / 1e-3) * Math.cos(Math.PI * G.zc[G.cj[i]] / 1e-3), init = g => (st, G) => { for (let i = 0; i < G.N; i++) st.x[2 * i] = 1 + eps * g(G, i); }, slow = { levels: '1', rest0: 0, ramp: 1, hold: 2000, rest: 1, cdl: 1e-6 };
  const d2 = [16, 32].map(m => fit(from('neutral', { ...slow, R: 1, a: 1, ret: 1, reb: 1, nr: m, nz: m }, init(g2)), g2, (j1 ** 2 + Math.PI ** 2) * 1e6)); ok(Math.abs(d2[1] - 1) < 0.02 && Math.abs(d2[1] - 1) < Math.abs(d2[0] - 1), `2D decay ${d2}`);
  const g3 = (G, i) => Math.cos(Math.PI * G.xc[G.ci[i]] / 2e-3) * Math.cos(2 * Math.PI * G.yc[G.cj[i]] / 2e-3) * Math.cos(Math.PI * G.zc[G.ck[i]] / 1e-3), d3 = [6, 10].map(m => fit(from('plane', { ...slow, cf: 0, zf: '0', slen: 2, swid: 2, L: 1, a: 0.5, padl: 0.5, xp: 1, nx: 2 * m, ny: m, nzp: m }, init(g3)), g3, Math.PI ** 2 * (1 / 4 + 1 + 1) * 1e6)); ok(Math.abs(d3[1] - 1) < 0.02 && Math.abs(d3[1] - 1) < Math.abs(d3[0] - 1), `3D decay ${d3}`);
}

/* 9. the separate finite-element solution (Python): 1D and 2D come towards it with every refinement */
if (part(9)) {
  const ref = JSON.parse(readFileSync(path.join(root, 'research/pzsim-qualification/reference.json'), 'utf8')), small = { levels: '0.1', rest0: 0, rest: 0.01 }, num = { rampSteps: 24, grow: 1.1 };
  const go = (name, mesh) => { const P = Z.engineParams(Z.caseParams(name, { ...small, ...mesh })); P.num = num; P.mechM = A.mechanicsResponse(Z.PzSim, P, 32); const s = Z.PzSim.create(P); while (!s.run(1000).done); return { ramp: s.out.V[A.stepAt(s, 0.3)] * 1e5, hold: s.out.V[A.stepAt(s, 60.3)] * 1e5 }; };
  for (const name of ['charged', 'neutral']) { const r = ref.layer[name], e = [40, 160, 640].map(nz => { const v = go(name, { ...drained, nz }); return [Math.abs(v.ramp / r.ramp - 1), Math.abs(v.hold / r.hold - 1)]; }); ok(e[0][0] > e[1][0] && e[1][0] > e[2][0] && e[2][0] < 0.09 && e[2][1] < 0.01, `layer ${name}: ${JSON.stringify(e)}`); }
  /* a known limit of KPA-PZSIM-01, kept here so that a change of it is seen: porosity follows the flow sampled at the end of each
     step. At a drained electrode it should fall by q/HA at once; it falls by less, and a finer mesh alone makes that worse. */
  const wall = (nz, rampSteps, grow) => { const P = Z.engineParams(Z.caseParams('charged', { ...drained, ...small, nz })); P.num = { rampSteps, grow }; const s = Z.PzSim.create(P); while (!s.run(1000).done); const f = s.fields(A.stepAt(s, 60.3)), i = s.G.cell(0, nz - 1); return -(f.phi[i] - P.ions.phi0) * Z.PzSim.scales(P).HA / 100; };
  const w = [wall(160, 24, 1.1), wall(640, 24, 1.1), wall(640, 384, 1.02)]; ok(w[0] < 0.6 && w[1] < w[0] - 0.1 && w[2] > w[1] + 0.1 && w[2] < 0.6, `porosity at a drained electrode, exact 1: ${w}`);
  for (const name of ['charged', 'neutral', 'eutecto']) { const r = ref.disc[name], e = [[15, 6], [30, 12]].map(([nr, nz]) => { const v = go(name, { nr, nz }); return [Math.abs(v.ramp / r.ramp - 1), Math.abs(v.hold / r.hold - 1)]; }); ok(e[1][0] < e[0][0] && e[1][1] < e[0][1] && e[1][0] < 0.2, `disc ${name}: ${JSON.stringify(e)}`); }
}

/* 10. refinement: known orders, and no verdict from too little */
if (part(10)) {
  const h = [4, 2, 1, 0.5], v = p => h.map(x => 3 + 0.2 * x ** p); for (const p of [0.5, 1, 2]) { const q = A.refinement(v(p), h); ok(q.verdict === 'steady', `order ${p}: ${q.verdict}`); near(q.order, p, 1e-6, 'order'); near(q.extrapolated, 3, 1e-8, 'limit'); ok(q.band >= Math.abs(v(p)[3] - 3), 'the band holds the limit'); }
  ok(A.refinement([1, 1.01], [2, 1]).verdict === 'few' && A.refinement([1, 1.01], [2, 1]).band === null, 'one refinement gives no verdict'); ok(A.refinement(v(1).slice(0, 3), h.slice(0, 3)).verdict === 'order', 'three levels are never called steady'); ok(A.refinement([1, 2, 1.5, 1.8], h).verdict === 'oscillating' && A.refinement([1, 1.1, 1.3, 1.7], h).verdict === 'slow' && A.refinement([2, 2, 2], [3, 2, 1]).verdict === 'noise', 'other cases'); ok(A.refinement([1, 2, 2.9, 3.01], h).verdict === 'order', 'orders that disagree'); no(() => A.refinement([1, 2, 3], [1, 2, 3]), /coarse to fine/, 'wrong order');
}

/* 11. resolved layers in 3D stay closed, with reasons in numbers */
if (part(11)) {
  no(() => Z.PzSim.create({ ...Z.engineParams(Z.caseParams('plane')), elec: { ...Z.engineParams(Z.caseParams('plane')).elec, model: 'pnp' } }), /thin double layers only/, 'the engine refuses'); const P = Z.engineParams(Z.caseParams('plane')), q = A.resolvedLayers3D(Z.PzSim, P), w = A.resolvedLayers3D(Z.PzSim, P, { ratio: 1e4 }); ok(!q.offered && q.lamD < q.ionSize && q.cost.bytes > 1e12, 'true Debye length: smaller than an ion, out of memory'); ok(w.capacitanceFactor > 1e4 && w.cost.bytes > 1e10, 'wide enough for the thin limit: a capacitance far from the stated one, and still too large');
  const thin = run('charged', { ...drained, nz: 160, levels: '0.1', rest0: 0, rest: 0.01, iface: 'block' }), wide = r => { const s = run('charged', { ...drained, nz: 160, levels: '0.1', rest0: 0, rest: 0.01, iface: 'block', model: 'pnp', ratio: r }); return s.V[A.stepAt(s.sim, 0.3)] / thin.V[A.stepAt(thin.sim, 0.3)]; }; ok(wide(20) < 0.01 && wide(1e4) > 0.9, 'a widened layer loses the voltage of a press; the limit needs L/lamD of about 1e4');
}
/* 12. a voltage the engine does not resolve; the feedback it leaves out; names of a component */
if (part(12)) {
  const P = (name, o) => Z.engineParams(Z.caseParams(name, o)), d = (...k) => ({ side: false, free: false, top: false, bottom: false, ...Object.fromEntries(k.map(x => [x, true])) }), un = (n, o) => A.unresolvedVoltage(P(n, o))?.electrodes.join() ?? null, el = { kc: 0.05, u0: -150 }, sp = { dim: '1d', kc: 0, sp: 100 }, why = o => A.unresolvedVoltage(P('eutecto', o))?.causes.map(c => c.key).join();
  ok(why({ ...sp, drain: d('top') }) === 'sp' && why({ ...sp, kc: 0.05, drain: d('top') }) === 'kC,sp' && why({ dim: '1d', drain: d('top') }) === 'kC' && why({ ...sp, kc: 0.05, iface: 'block', drain: d('top') }) === 'kC', 'the causes are named');
  for (const [name, o, want] of [['eutecto', { dim: '1d', drain: d('top') }, 'top'], ['eutecto', { drain: d('side', 'top') }, 'top'], ['eutecto', { dim: '1d', eside: 'both', drain: d('top', 'bottom') }, 'top,bottom'], ['plane', { ...el, drain: d('side', 'bottom') }, 'pads'], ['plane', { ...el, etype: 'ends', drain: d('bottom') }, 'ends'], ['eutecto', { dim: '1d', kc: -0.05, drain: d('top') }, 'top'],
    ['eutecto', {}, null], ['eutecto', { dim: '1d', drain: d('bottom') }, null], ['eutecto', { dim: '1d', drain: d() }, null], ['eutecto', { dim: '1d', kc: 0, drain: d('top') }, null], ['charged', { dim: '1d', drain: d('top') }, null], ['plane', {}, null], ['plane', el, null], ['eutecto', { dim: '1d', lkind: 'gradient', drain: d('top') }, null], ['eutecto', { dim: '1d', model: 'pnp', drain: d('top') }, null], ['bench', {}, null], ['eutecto', { dim: '1d', drain: d('top'), coup: { flow: false, baro: false, compact: false } }, null], ['eutecto', { dim: '1d', drain: d('top'), coup: { flow: false, baro: true, compact: false } }, 'top'],
    ...[['eutecto', { ...sp, drain: d('top') }, 'top'], ['eutecto', { kc: 0, sp: -1, drain: d('side', 'top') }, 'top'], ['charged', { dim: '1d', sp: 100, drain: d('bottom') }, 'bottom'], ['plane', { sp: 100, drain: d('side', 'bottom') }, 'pads'], ['plane', { sp: 100 }, null], ['eutecto', { kc: 0, sp: 100 }, null], ['eutecto', { ...sp, drain: d('bottom') }, null], ['eutecto', { ...sp, drain: d() }, null], ['eutecto', { ...sp, iface: 'block', drain: d('top') }, null], ['eutecto', { ...sp, lkind: 'gradient', drain: d('top') }, null], ['eutecto', { ...sp, model: 'pnp', drain: d('top') }, null], ['eutecto', { ...sp, coup: { flow: false, baro: false, compact: false }, drain: d('top') }, null]]]) ok(un(name, o) === want, `${name} ${JSON.stringify(o)}: ${un(name, o)}`);
  // the numbers it quotes, and why: without kC the voltage is right, with it the error is U0 kC p(last cell); a closed wall works
  const ref = JSON.parse(readFileSync(path.join(root, 'research/pzsim-qualification/reference.json'), 'utf8')).layer.eutecto, E = A.unresolvedVoltage(P('eutecto', { dim: '1d', drain: d('top') })).causes[0].evidence, go = o => run('eutecto', { dim: '1d', levels: '0.1', rest0: 0, rest: 0.01, ...o }, { rampSteps: 24, grow: 1.1 }), at = r => r.V[A.stepAt(r.sim, 0.3)] * 100;
  near(E.independent * 1e3, ref.ramp, 1e-4, 'independent value'); for (const x of E.engine) rel(at(go({ nz: x.cells, drain: d('top') })), x.V, 0.01, `quoted value, ${x.cells} cells`); ok(E.engine.every(x => x.V > 50 * E.independent), 'far too high, not low');
  const a = go({ nz: 40, drain: d('top') }), b = go({ nz: 40, kc: 0, drain: d('top') }), p = a.sim.fields(A.stepAt(a.sim, 0.3)).p[39] * 100; ok(Math.abs(at(b)) < 1e-6, 'without kC nearly nothing'); rel(at(a) - at(b), 0.15 * 0.05e-5 * p, 0.1, 'the error is made by the pressure of the last cell'); rel(at(go({ nz: 40, drain: d('bottom') })) , 0.6922e-3, 5e-3, 'closed wall: the independent value'); rel(at(go({ nz: 40, levels: '10', drain: d('top') })) / 100, at(a), 5e-3, 'linear up to 10 kPa');
  // the same for the potential: the quoted numbers, an effect that is not there, linear, and right where p at the wall is not zero or sp does not act
  { const s = A.unresolvedVoltage(P('eutecto', { ...sp, drain: d('top') })).causes[0].evidence, late = r => r.V[A.stepAt(r.sim, 60.3)] * 100, dr = { drain: d('top') }, x = go({ ...sp, ...dr, nz: 40 }), y = go({ ...sp, ...dr, sp: 0, nz: 40 }); near(s.independent * 1e3, ref.ramp, 1e-4, 'independent value'); near(s.hold.independent * 1e3, ref.hold, 1e-4, 'independent value after the hold'); rel(late(x), s.hold.V, 0.01, 'quoted value after the hold');
    for (const e of s.engine) rel(at(e.cells === 40 ? x : go({ ...sp, ...dr, nz: e.cells })), e.V, 0.01, `quoted value with sp, ${e.cells} cells`); rel(late(go({ ...sp, ...dr, sp: -100, nz: 40 })) - late(y), late(y) - late(x), 1e-3, 'proportional to sp');
    const shut = go({ ...sp, nz: 40, drain: d('bottom') }); rel(late(shut), 1.0033e-3, 5e-3, 'closed wall: the independent value'); ok(late(go({ ...sp, ...dr, iface: 'block', nz: 40 })) === late(go({ ...sp, ...dr, sp: 0, iface: 'block', nz: 40 })), 'without a leak sp does nothing'); const none = { coup: { flow: false, baro: false, compact: false } }; ok(late(go({ ...sp, ...dr, ...none, nz: 40 })) === 0 && late(go({ dim: '1d', ...dr, ...none, nz: 40 })) === 0, 'no coupling: no pressure, no voltage'); }
  // feedback: numbers by hand; the solution of the two balances
  const q = A.feedback(P('charged', {})), s0 = F * F * 0.7 * (20e-12 * 1300 + 10e-12 * 1000) / RT; rel(q.rho, 300 * F, 1e-12, 'charge of the liquid'); rel(q.sigma, s0, 1e-12, 'conductivity'); rel(q.N, 2e-14 * (300 * F) ** 2 / s0, 1e-12, 'N'); { const gp = 1e6, gs = -q.k * q.rho * gp / (q.sigma * (1 + q.N)), w = -q.k * (gp + q.rho * gs); near((q.rho * w - q.sigma * gs) / (q.rho * w), 0, 1e-12, 'no current'); rel(w, -q.k * gp / (1 + q.N), 1e-10, 'permeability without current'); ok(Math.abs(gs) < gp / q.rho, 'bound of the field'); }
  ok(A.feedback(P('eutecto', {})).N === 0, 'a neutral gel: none'); ok(A.feedback(P('neutral', {})).N === null && /held back/.test(A.feedback(P('neutral', {})).why), 'not derived for hindered ions'); ok(A.feedback(P('bench', {})).N === null, 'no flow'); rel(A.feedback(P('charged', { zf: '1' })).rho, -300 * F, 1e-12, 'positive network');
  ok(/upwards/.test(A.section(D2.sim, 5, 'ic', 'rz').name) && /along the strip/.test(A.section(D3.sim, 5, 'ic', 'xy', 0).name), 'the component is named');
}
console.log(`ok pzsim-analysis: ${n} checks`);
