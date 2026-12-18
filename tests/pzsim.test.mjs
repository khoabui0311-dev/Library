// Tests of components/electrochemistry/pzsim.mjs (KPA-PZSIM-01). Run: node tests/pzsim.test.mjs
// External references: the benchmark of the app's guide (1D Poisson-Nernst-Planck with barodiffusion, 0.986 mV at the
// end of the ramp and 0.835 mV = dOmega dp / 2F (1 - 2 lamD / L) at the end of the hold) and Terzaghi's 1D
// consolidation (series solution) for the finite-element mechanics. The fits are checked on data made by those
// references or by the tool's own simulation with known parameters.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import * as Z from '../components/electrochemistry/pzsim.mjs';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const src = readFileSync(path.join(root, 'components/electrochemistry/pzsim.mjs'), 'utf8');
const mod = name => readFileSync(path.join(root, `sources/thuan-electrochemistry/modules/${name}.mjs`), 'utf8');
const html = readFileSync(path.join(root, 'sources/thuan-electrochemistry/original/piezoionic-analysis-simulation V3.html'), 'utf8').split('\n');
let n = 0;
const ok = (c, m) => { n++; if (!c) { console.error('FAIL', m); process.exit(1); } };
const near = (a, b, tol, m) => ok(Math.abs(a - b) <= tol, `${m}: ${a} vs ${b} (tol ${tol})`);
const block = tag => { const a = src.indexOf(`/* ---------- VERBATIM ${tag}`); const b = src.indexOf('/* ---------- end VERBATIM', a); ok(a >= 0 && b > a, `block ${tag}`); return src.slice(src.indexOf('\n', a) + 1, b); };
const lines = (a, b) => html.slice(a - 1, b).join('\n') + '\n';

/* 1. verbatim blocks */
for (const m of ['PzSim', 'PzFit']) {
  const want = mod(m).split('\n').filter(l => !/^export /.test(l)).join('\n');
  ok(block(m).trimEnd() === want.trimEnd(), `${m} verbatim`);
}
ok(block('UI piezoionic V3 lines 9364') === lines(9364, 9381) + lines(9384, 9429), 'UI simulation lines verbatim');
ok(/const S = /.test(html[9381]) && !src.includes(html[9381].trim()), 'the skipped lines are the state of the page');
ok(block('UI piezoionic V3 lines 10117') === lines(10117, 10136), 'UI fit parameter lines verbatim');
ok(src.includes(mod('Charts').split('\n').slice(38, 45).join('\n')), 'fmtNum verbatim from Charts');
ok(!/^\s*import /m.test(src), 'no import: one file');

/* 2. the form */
const bench = Z.caseParams('bench');
ok(Object.keys(Z.CASES).join() === 'neutral,charged,eutecto,plane,bench', 'cases');
ok(bench.dim === '1d' && bench.T === Z.DEF.T && bench.drain.top === false, 'case over DEF');
ok(Z.caseParams('neutral', { drain: { top: true } }).drain.side === true, 'drain merged, not replaced');
let threw = false; try { Z.caseParams('nope'); } catch { threw = true; } ok(threw, 'unknown case refused');
ok(Z.problems(bench).length === 0, 'bench complete');
const bad = Z.problems(Z.caseParams('neutral', { c0: 0, levels: '' }));
ok(bad.length === 2 && /ion concentration/.test(bad[0]) && /stress/.test(bad[1]), 'problems() names what is missing');
const r0 = Z.simulate(Z.caseParams('neutral', { c0: 0 }));
ok(!r0.ok && /ion concentration/.test(r0.failed), 'simulate refuses an incomplete form');
const P = Z.engineParams(Z.caseParams('neutral'));
near(P.geom.R, 5e-3, 1e-15, 'R mm -> m'); near(P.geom.L, 1e-3, 1e-15, 'L mm -> m');
near(P.mech.E, 1e5, 1e-6, 'E kPa -> Pa');
near(P.mech.k, 1e-16 / 0.05, 1e-30, 'k = kap / eta');
ok(P.geom.mode === '2d' && P.geom.drain.side === true, 'geometry mode and drainage');

/* 3. scales */
const s = Z.scalesOf(Z.caseParams('neutral')), nu = 0.3, E = 1e5, HA = E * (1 - nu) / ((1 + nu) * (1 - 2 * nu));
near(s.HA, HA, 1e-6, 'HA (P-wave modulus)');
near(s.cv, 2e-15 * HA, 1e-22, 'cv = k HA');
const sb = Z.scalesOf(bench), F = 96485.33212, R = 8.314462618, Tk = 298.15, c = 1;
near(sb.lamD, Math.sqrt(80 * 8.8541878128e-12 * R * Tk / (2 * F * F * c)), 2e-11, 'Debye length of 1 mM in water');
near(sb.ratio, 1e-7 / sb.lamD, 1e-9, 'ratio = L / lamD');
near(sb.ratio, 10.3, 0.01, 'bench L/lamD = 10.3 as the guide');

/* 4. the benchmark of the guide: end of the ramp 0.986 mV, end of the hold 0.835 mV (analytic) */
const at = (r, t) => r.V[r.t.findIndex(x => x >= t * (1 - 1e-9))];
const ana = 20e-6 * 1e7 / (2 * F) * (1 - 2 / sb.ratio);
near(ana * 1e3, 0.835, 0.0005, 'analytic hold value as the guide');
const runs = [128, 256].map(nz => Z.simulate(Z.caseParams('bench', { nz })));
ok(runs.every(r => r.ok && r.ms < 20000), 'bench runs');
const ramp = runs.map(r => at(r, 2e-5)), hold = runs.map(r => at(r, 1.2e-4));
ok(hold[0] > 0 && ramp[0] > hold[0], 'sign (opposite to the guide, whose pressure rises the other way) and overshoot');
near(Math.abs(ramp[1]) * 1e3, 0.986, 0.003, 'end of ramp, 256 cells, vs the guide');
near(Math.abs(hold[1]) * 1e3, 0.835, 0.0045, 'end of hold, 256 cells, vs the guide');
near(2 * hold[1] - hold[0], ana, 0.001 * ana, 'end of hold, extrapolated to a fine mesh, vs the analytic value (0.1 %)');
ok(Math.abs(runs[1].V[runs[1].V.length - 1]) < 0.01 * ana, 'relaxes to zero after the rest');

/* 5. the mechanics vs Terzaghi (1D confined, drained at the top, or at both ends) */
const U = Tv => { let u = 1; for (let m = 0; m < 200; m++) { const a = (2 * m + 1) * Math.PI / 2; u -= 2 / (a * a) * Math.exp(-a * a * Tv); } return u; };
const one = Z.caseParams('neutral', { dim: '1d', nz: 40, drain: { side: false, top: true, bottom: false } });
const s1 = Z.scalesOf(one), L = 1e-3, Tc = L * L / s1.cv;
for (const [dr, H] of [[{ side: false, top: true, bottom: false }, L], [{ side: false, top: true, bottom: true }, L / 2]]) {
  const M = Z.unitResponse({ ...one, drain: dr }, 1e-4 * Tc, 10 * Tc);
  let e = 0, cnt = 0;
  for (let i = 0; i < M.t.length; i++) { const tv = s1.cv * M.t[i] / (H * H); if (tv < 0.005) continue; cnt++; e = Math.max(e, Math.abs(-M.uzm[i] * s1.HA / L - U(tv))); }
  ok(cnt > 50 && e < 0.012, `Terzaghi ${dr.bottom ? 'both ends' : 'top'}: max error ${e.toFixed(4)} of the final settlement (time steps)`);
  near(-M.uzm[M.uzm.length - 1], L / s1.HA, 1e-3 * L / s1.HA, 'drained settlement L/HA');
}

/* 6. mechanicsFit: E and kap back from a Terzaghi displacement under a ramp-hold-unload load */
{
  const Et = 150e3, kapt = 3e-16, eta = 0.05, HAt = Et * (1 - nu) / ((1 + nu) * (1 - 2 * nu)), cvt = kapt / eta * HAt;
  const tc = L * L / cvt, q0 = 20e3, tr = 0.02 * tc, th = 1.5 * tc;
  const stepU = t => (t <= 0 ? 0 : L / HAt * U(cvt * t / (L * L)));
  const t = [], q = [], u = [];
  const nq = 400, ramps = [[0.1 * tc, q0 / tr], [0.1 * tc + tr, -q0 / tr], [0.1 * tc + tr + th, -q0 / tr], [0.1 * tc + 2 * tr + th, q0 / tr]];
  for (let i = 0; i <= 3000; i++) {
    const ti = i / 3000 * 3.5 * tc;
    let qi = 0, ui = 0;
    for (const [t0, k] of ramps) {
      if (ti > t0) qi += k * (ti - t0);
      const dt = ti - t0; if (dt <= 0) continue;               // ramp of slope k: integral of stepU
      let w = 0; for (let j = 0; j < nq; j++) { const tau = dt * (j + 0.5) / nq; w += stepU(tau); } ui += k * w * dt / nq;
    }
    t.push(ti); q.push(qi); u.push(-ui);
  }
  const start = Z.caseParams('neutral', { dim: '1d', nz: 40, E: 60, kap: 1e-15, eta, drain: { side: false, top: true, bottom: false } });
  const f = Z.mechanicsFit(start, { t, q, u });
  ok(!f.error, `mechanicsFit ran ${f.error || ''}`);
  // the finite-element time steps are off Terzaghi by up to 1 % of the settlement (section 5): the fit carries that
  // (E 1.3 % low, kap 2.3 % high here, the same from any start and any mesh)
  near(f.E / Et, 1, 0.02, 'E recovered from Terzaghi (2 %)');
  near(f.kap / kapt, 1, 0.04, 'kap recovered from Terzaghi (4 %)');
  // with a displacement made by the tool's own unit response at the true values, the rescaling E = E0/a,
  // k = s k0 a must give them back
  const truthP = Z.caseParams('neutral', { dim: '1d', nz: 40, E: 150, kap: kapt, eta, drain: { side: false, top: true, bottom: false } });
  const Mt = Z.unitResponse(truthP, 1e-5 * tc, 1e4 * tc), lp = Z.PzFit.loadProfile(t, q, 400);
  const us = Array.from(Z.PzFit.mechPredict(Z.PzFit.unitTable(Mt.t, Mt.uzm), Z.PzFit.segments(lp.points), Float64Array.from(t), 1));
  const g = Z.mechanicsFit(start, { t, q, u: us });
  near(g.E / Et, 1, 0.003, 'E from its own response (0.3 %)');
  near(g.kap / kapt, 1, 0.01, 'kap from its own response (1 %)');
  ok(f.sLnE > 0 && f.sLnE < 0.01, 'uncertainty of ln E small on clean data');
  const p2 = Z.applyMechanics(start, f, { load: { t, q } });
  near(p2.E, +(f.E / 1e3).toPrecision(4), 1e-9, 'applyMechanics: E in kPa'); ok(p2.kap === +f.kap.toPrecision(3), 'applyMechanics: kap');
  ok(p2.lkind === 'profile' && p2.profile.length >= 4 && Math.max(...p2.profile.map(x => x[1])) > 19, 'measured load becomes the profile (kPa)');
  ok(Z.mechanicsFit(bench, { t, q, u }).error.includes('gradient'), 'no mechanics for a prescribed gradient');
  // review #35 L1/L2
  ok(/same length/.test(Z.mechanicsFit(start, { t, q, u: u.slice(0, 400) }).error), 'L1: u shorter than t refused');
  const un = u.slice(); un[5] = NaN; un[9] = NaN;
  const fn = Z.mechanicsFit(start, { t, q, u: un }, { M0: f.M0 });
  ok(!fn.error && fn.dropped === 2, 'L1: rows with a missing value counted');
  ok(/no displacement response/.test(Z.mechanicsFit(start, { t, q, u: u.map(() => 0) }, { M0: f.M0 }).error), 'L2: zero displacement is an error, not E = Infinity');
}

/* 7. voltageFit: D+ and Omega+ back from a bench recording */
{
  const truth = Z.simulate(Z.caseParams('bench', { nz: 48 }));
  const meas = { t: Array.from(truth.t), V: Array.from(truth.V, (v, i) => v + 2e-7 * Math.sin(37 * i)) };
  const p0 = Z.caseParams('bench', { nz: 48, dp: 60, op: 45 });
  ok(Z.fittable(p0).join() === 'dp,dm,op,om', 'fittable on the bench form');
  let refused = false; try { await Z.voltageFit(p0, meas, { keys: ['kap'] }); } catch (e) { refused = /gradient/.test(e.message); }
  ok(refused, 'kap refused for a prescribed gradient (the reason of the app)');
  const res = await Z.voltageFit(p0, meas, { keys: ['dp', 'op'] });
  near(res.p.dp / 100, 1, 0.02, 'D+ recovered (2 %)');
  near(res.p.op / 30, 1, 0.02, 'Omega+ recovered (2 %)');
  ok(res.runs > 3 && res.params.every(q => q.se > 0), 'runs counted, standard errors given');
  ok(p0.dp === 60, 'the start form is not changed');
  // review #35 L1/L3
  const throwsWith = async (f, re) => { try { await f(); return false; } catch (e) { return re.test(e.message); } };
  ok(await throwsWith(() => Z.voltageFit(p0, meas, { keys: ['op', 'op'] }), /listed twice/), 'L3: a key listed twice refused');
  ok(await throwsWith(() => Z.voltageFit(p0, meas, {}), /one to five/), 'L3: no keys gives the message of the app, not a TypeError');
  ok(await throwsWith(() => Z.voltageFit(p0, { t: meas.t, V: meas.V.slice(0, 40) }, { keys: ['dp'] }), /same length/), 'L1: V shorter than t refused');
}

/* 7b. review #35 M1: invalid physical inputs are refused with the field named, before the engine runs */
{
  const base = Z.caseParams('bench', { nz: 128 });
  const ref = Z.simulate(base);
  ok(ref.ok, 'reference bench run');
  for (const [over, field] of [[{ T: NaN }, 'T'], [{ T: -273.15 }, 'T'], [{ T: -300 }, 'T'], [{ op: NaN }, 'op'], [{ om: NaN }, 'om'],
    [{ nz: 0 }, 'nz'], [{ nz: 2.5 }, 'nz'], [{ nz: -4 }, 'nz'], [{ E: '' }, 'E'], [{ ratio: undefined }, 'ratio']]) {
    const r = Z.simulate({ ...base, ...over });
    ok(!r.ok && r.failed.includes(field), `M1: ${JSON.stringify(over)} refused (${r.failed})`);
  }
  ok(/T/.test(Z.mechanicsFit(Z.caseParams('neutral', { T: NaN }), { t: [0, 1], q: [0, 1], u: [0, 1] }).error), 'M1: mechanicsFit refuses T = NaN');
  let thrown = '';
  try { await Z.voltageFit({ ...base, om: NaN }, { t: [0], V: [0] }, { keys: ['dp'] }); } catch (e) { thrown = e.message; }
  ok(/om is not a number/.test(thrown), 'M1: voltageFit refuses om = NaN');
  const P = Z.engineParams(base);
  const bad = Z.simulate({ engine: { ...P, ions: { ...P.ions, T: NaN } } });
  ok(!bad.ok && /ions\.T/.test(bad.failed), 'M1: engine parameters with T = NaN refused');
  ok(Z.inputProblems(Z.caseParams('neutral')).length === 0 && Z.inputProblems(Z.caseParams('plane')).length === 0, 'valid cases pass');
}

/* 7c. fix round 3, #44 R44-11 and R44-12 (reviewer counterexamples) */
{
  const a = Z.caseParams(); delete a.T;
  const r = Z.simulate(a);
  ok(!r.ok && /\bT is missing/.test(r.failed), `R44-11: a deleted T is reported (${r.failed})`);
  const b = Z.caseParams(); delete b.op; ok(Z.inputProblems(b).some(x => /op is missing/.test(x)), 'R44-11: a deleted op is reported');
  const c = Z.caseParams(); delete c.coup; ok(Z.inputProblems(c).some(x => /coup is missing/.test(x)), 'R44-11: a missing coupling object is reported, not a TypeError');
  ok(Z.inputProblems(Z.caseParams('neutral', { model: 'PNP' })).some(x => /model must be one of/.test(x)), 'R44-11: an unknown model refused');
  const g = Z.engineParams(Z.caseParams('bench')); g.ions.Dp = -1e-10;
  ok(Z.engineProblems(g).some(x => /ions\.Dp/.test(x)), 'R44-11: a negative SI diffusivity refused');
  const g2 = Z.engineParams(Z.caseParams('bench')); g2.ions.hm = 1.5; g2.mech.k = 0;
  const e2 = Z.engineProblems(g2);
  ok(e2.some(x => /ions\.hm/.test(x)) && e2.some(x => /mech/.test(x)), 'R44-11: h outside [0, 1] and k = 0 refused in SI');
  for (const name of ['neutral', 'charged', 'eutecto', 'plane', 'bench']) {
    ok(Z.inputProblems(Z.caseParams(name)).length === 0 && Z.engineProblems(Z.engineParams(Z.caseParams(name))).length === 0, `R44-11: case ${name} still valid`);
  }
  // R44-12: null in t or V is excluded like NaN (null + shift used to be a valid time)
  const truth = Z.simulate(Z.caseParams('bench', { nz: 26 }));
  const t = Array.from(truth.t), V = Array.from(truth.V);
  const p0 = Z.caseParams('bench', { nz: 26, op: 45 });
  const tn = t.slice(), Vn = V.slice(); tn[9] = null; Vn[10] = null;
  const tN = t.slice(), VN = V.slice(); tN[9] = NaN; VN[10] = NaN;
  const rn = await Z.voltageFit(p0, { t: tn, V: Vn }, { keys: ['op'] });
  const rN = await Z.voltageFit(p0, { t: tN, V: VN }, { keys: ['op'] });
  near(rn.p.op / 30, 1, 0.01, `R44-12: op recovered with null cells (${rn.p.op})`);
  ok(rn.p.op === rN.p.op && rn.dropped === 2 && rN.dropped === 2, 'R44-12: null and NaN give the same fit and the same count');
  const tS = t.slice(); tS[9] = '0.5';
  ok((await Z.voltageFit(p0, { t: tS, V }, { keys: ['op'] })).dropped === 1, 'R44-12: a text time is excluded and counted');
  let thr = ''; try { await Z.voltageFit(p0, { t, V }, { keys: ['op'], shift: null }); } catch (e) { thr = e.message; }
  ok(/shift/.test(thr), 'R44-12: a non-finite shift refused');
}

/* 8. the other cases of the app run and give a voltage */
for (const cname of ['neutral', 'charged', 'eutecto']) {
  const r = Z.simulate(Z.caseParams(cname));
  ok(r.ok && r.t.length > 100 && r.V.some(v => Math.abs(v) > 1e-6), `${cname} runs (${r.ms} ms)`);
}

console.log(`ok pzsim: ${n} checks`);
