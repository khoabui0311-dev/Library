// Tests of KPA-PIEZO-01 (components/electrochemistry/piezo.mjs): verbatim blocks, then known parameters recovered from
// recordings made by the module's own generators (Piezo.synth: the linear rise-decay response; Piezo.simCV; cellI).
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import * as P from '../components/electrochemistry/piezo.mjs';

const { Piezo, PzGlobal } = P;
const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
let n = 0;
const ok = (c, msg) => { if (!c) throw new Error('FAIL: ' + msg); n++; };
const rel = (a, b, tol, msg) => ok(Math.abs(a - b) <= tol * Math.abs(b), `${msg}: ${a} vs ${b}`);
const near = (a, b, tol, msg) => ok(Math.abs(a - b) <= tol, `${msg}: ${a} vs ${b}`);

/* ---------- verbatim blocks ---------- */
const tool = readFileSync(join(ROOT, 'components/electrochemistry/piezo.mjs'), 'utf8');
for (const m of ['Piezo', 'PzGlobal']) {
  const src = readFileSync(join(ROOT, `sources/thuan-electrochemistry/modules/${m}.mjs`), 'utf8').split('\n').filter(l => !/^(export|import) /.test(l)).join('\n');
  const a = tool.indexOf(`/* ---------- VERBATIM ${m} ---------- */\n`), b = tool.indexOf(`/* ---------- end VERBATIM ${m} ---------- */`);
  ok(a >= 0 && b > a, `${m} block present`);
  ok(tool.slice(a + `/* ---------- VERBATIM ${m} ---------- */\n`.length, b).replace(/\n$/, '') === src.replace(/\n$/, ''), `${m} block identical to the module`);
}
ok(!/^import /m.test(tool), 'no import line');

/* ---------- load channel ---------- */
{
  const M = [0, 1, 2];
  ok(P.loadChannel(M, 'F', { Aload: 2 }).X[2] === 10 && P.loadChannel(M, 'F', { Aload: 2 }).xu === 'kPa', 'force N on 2 cm2 -> kPa (2 N = 10 kPa)');
  ok(P.loadChannel(M, 'F').xu === 'N' && /loaded area/.test(P.loadChannel(M, 'F').note), 'force without area stays in N');
  near(P.loadChannel([50], 'D', { L: 1 }).X[0], 5, 1e-12, '50 um on 1 mm = 5 % strain');
  ok(P.loadChannel([2], 'A', { cal: 10, Aload: 4 }).X[0] === 50 && P.loadChannel([2], 'A', { cal: 10 }).X[0] === 20, 'analog V -> N -> kPa');
  ok(P.loadChannel([2], 'A').xu === 'V' && P.loadChannel([3], 'P').X[0] === 3 && P.loadChannel([3], 'S').xu === '%', 'analog uncalibrated, stress, strain');
}

/* ---------- step recording: a = 2 mV/kPa, tau_r = 0.5 s, tau_d = 8 s, steps of 10 and 20 kPa with 0.3 s ramps ---------- */
const MDL = { a: 0.002, taur: 0.5, taud: 8, b: 0 };
const steps = [{ t: 20, level: 10 }, { t: 80, level: 0 }, { t: 140, level: 20 }, { t: 200, level: 0 }];
const load = Piezo.stepLoad(steps, 0.3);
const rec = Piezo.synth({ T: 260, dt: 0.05, model: MDL, load, noise: 2e-6, seed: 3 });

// the same recording as a labelled table: time, voltage in mV, stress in kPa
{
  const rows = Array.from(rec.t, (t, i) => [t.toFixed(2), (rec.V[i] * 1000).toFixed(6), rec.M[i].toFixed(5)]);
  const R = P.readRecording(['Time (s)', 'Voltage (mV)', 'Stress (kPa)'], rows);
  ok(!R.error && R.names.V === 'Voltage (mV)' && R.names.M === 'Stress (kPa)' && R.mRole === 'P', 'roles from the headers: ' + JSON.stringify(R.names));
  near(R.V[600], rec.V[600], 1e-9, 'mV converted to V');
  near(R.dt, 0.05, 1e-9, 'sampling interval');
  ok(P.readRecording(['Time (s)', 'Stress (kPa)', 'Temp (°C)'], rows).error === 'no voltage column was found', 'no voltage column reported');
}

const E = P.detectEvents(rec.t, rec.V, rec.M);
ok(E.mode === 'load' && E.list.length === 4, 'four events from the load');
ok(E.list.map(e => e.type).join() === 'press,release,press,release', 'press/release types');
E.list.forEach((e, k) => near(e.ts, steps[k].t, 0.05, `event ${k} start`));
E.list.forEach((e, k) => near(e.dX, [10, -10, 20, -20][k], 0.05, `event ${k} load change`));
E.list.forEach((e, k) => near(e.R, 0.3, 0.05, `event ${k} ramp`));

const rows = P.analyzeEvents(rec.t, rec.V, E.list);
ok(rows.length === 4 && rows.every(r => r.o && r.o.F && r.o.F.model === 'rd'), 'rise-decay model chosen by AICc for every event');
rows.forEach((r, k) => {
  rel(r.o.F.P.taur, 0.5, 0.01, `event ${k} tau_r`);
  rel(r.o.F.P.taud, 8, 0.01, `event ${k} tau_d`);
  rel(r.o.F.P.A, MDL.a * r.ev.dX, 0.005, `event ${k} amplitude a dX`);
});
// sensitivity: peak per kPa of a 0.3 s ramp response of a (e^-t/8 - e^-t/0.5)
const peakUnit = (() => { let m = 0; for (let t = 0.3; t < 20; t += 0.001) m = Math.max(m, Piezo.evalModel('rd', { A: MDL.a, taur: 0.5, taud: 8 }, t, 0.3, 0)); return m; })();
const S = P.sensitivitySummary(rows);
ok(S.n === 4 && S.press.n === 2 && S.release.n === 2 && !S.pulse, 'groups');
rel(S.all.S, peakUnit, 0.005, 'sensitivity = peak of the ramp response per kPa');
ok(S.all.r2 > 0.9999 && Math.abs(S.all.line.b) < 1e-5, 'linear through the origin');
rel(P.sensitivitySummary(rows, { peak: 'fit' }).all.S, peakUnit, 0.005, 'sensitivity from the fitted peaks');
const T = P.medianTaus(rows);
ok(T.nRd === 4 && T.B === 0, 'median taus counts');
rel(T.taur, 0.5, 0.01, 'median tau_r'); rel(T.taud, 8, 0.01, 'median tau_d'); rel(T.a, MDL.a, 0.005, 'median a per kPa');
// a skipped event is kept in order but not fitted
{
  const ev = E.list.map((e, k) => ({ ...e, include: k !== 1 }));
  const rs = P.analyzeEvents(rec.t, rec.V, ev);
  // its response is not removed from the next window (module rule), so the next event may need the plateau model
  ok(rs[1].o === null && rs[2].o.F && !rs[2].o.F.error && P.sensitivitySummary(rs).n === 3, 'unticked event skipped, the others fitted');
}
// events from the voltage only, load change typed by the user
{
  const Ev = P.detectEvents(rec.t, rec.V, null, { dx: 15 });
  ok(Ev.mode === 'volt' && Ev.list.length >= 4, 'voltage events without a load channel: ' + Ev.list.length);
  ok(Ev.list[0].type === 'press' && Ev.list[0].dX === 15 && Ev.list.some(e => e.type === 'release' && e.dX === -15), 'typed load change signed by the event type');
  near(Ev.list[0].ts, 20, 0.3, 'first voltage event near the first press');
}
// manual events
{
  const Em = P.detectEvents(rec.t, rec.V, rec.M, { from: 'manual', manual: [{ ts: 140, type: 'press' }, { ts: 20, type: 'press' }], dx: 10 });
  ok(Em.mode === 'manual' && Em.list.map(e => e.ts).join() === '20,140' && Em.list.every(e => e.dX === 10), 'manual events sorted');
}

/* ---------- whole-recording fit ---------- */
{
  const g = P.fitWholeRecording(rec.t, rec.V, rec.M, E.list);
  ok(!g.error && g.r2 > 0.999, 'whole-recording fit');
  rel(g.P.taur, 0.5, 0.01, 'whole fit tau_r'); rel(g.P.taud, 8, 0.01, 'whole fit tau_d'); rel(g.P.a, MDL.a, 0.005, 'whole fit a');
  rel(g.peakPerLoad, Piezo.evalModel('rd', { A: MDL.a, taur: 0.5, taud: 8 }, Math.log(16) * 4 / 7.5, 0, 0), 0.01, 'whole fit step peak per kPa');
  const g2 = P.fitWholeRecording(rec.t, rec.V, Float64Array.from(rec.M, v => -v), E.list);
  rel(g2.P.a, MDL.a, 0.005, 'load written negative: rest and sign removed');
  ok(P.fitWholeRecording(rec.t, rec.V, null, [{ ts: 20, R: 0.3, dX: NaN }]).error === 'noload', 'no load reported');
}

/* ---------- periodic loading: lock-in against the analytic band-pass H(f) ---------- */
{
  const pts = [];
  for (const f of [0.02, 0.05, 0.2, 0.5, 2]) {
    const s = Piezo.synth({ T: Math.max(12 / f, 40), dt: Math.min(0.05, 0.02 / f), model: MDL, load: t => 5 + 5 * Math.sin(2 * Math.PI * f * t), seed: 1 });
    const r = P.periodicResponse(s.t, s.V, s.M, { skip: 2 }), h = Piezo.hRD(MDL.a, MDL.taur, MDL.taud, f);
    rel(r.f, f, 1e-4, `loading frequency ${f} Hz found`);
    rel(r.S, h[0], 0.005, `|H| at ${f} Hz`);
    near(r.phase, h[1], 0.05, `phase at ${f} Hz`);
    pts.push({ f: r.f, S: r.S, phase: r.phase });
  }
  const bp = Piezo.fitBandpass(pts);
  rel(bp.taur, 0.5, 0.01, 'band-pass tau_r'); rel(bp.taud, 8, 0.01, 'band-pass tau_d'); rel(bp.a, MDL.a, 0.01, 'band-pass a');
  ok(P.periodicResponse(rec.t, rec.V, null).error === 'no load channel', 'periodic needs the load');
  const fq = Piezo.mainFreq(Float64Array.from({ length: 4096 }, (_, i) => i * 0.01), Float64Array.from({ length: 4096 }, (_, i) => Math.sin(2 * Math.PI * 3.3 * i * 0.01)));
  rel(fq, 3.3, 1e-3, 'mainFreq refined between FFT bins');
}

/* ---------- a separate load log on a clock 5 s off ---------- */
{
  const tm = Float64Array.from({ length: 2601 }, (_, i) => i * 0.1), Ml = Float64Array.from(tm, t => load(t - 5));
  const al = P.alignLoadLog(rec.t, rec.V, tm, Ml);
  near(Math.abs(al.shift), 5, 0.01, 'shift of the log recovered');
  ok(al.n === 4 && al.corr > 0.9, 'four onsets matched, correlation');
  const X = Piezo.resample(tm, Ml, rec.t, al.shift);
  near(X[Math.round(50 / 0.05)], 10, 1e-6, 'shifted log lines up with the recording');
  const Ea = P.detectEvents(rec.t, rec.V, X);
  Ea.list.forEach((e, k) => near(e.ts, steps[k].t, 0.05, `aligned event ${k}`));
}

/* ---------- interface: Butler-Volmer polarisation, CV at several scan rates ---------- */
{
  const p = { cfg: 'three', Ae: 1, R: 2, Eeq: 0, i0: 1e-4, alpha: 0.5, nf: Piezo.FC / (Piezo.RG * 298.15), ila: Infinity, ilc: Infinity };
  const U = [], I = [];
  for (let k = 0; k <= 120; k++) { const u = -0.3 + k * 0.005; U.push(u); I.push(Piezo.cellI(u, p)); }
  const L = P.polarizationFit(U, I, { cfg: 'three', lim: false });
  rel(L.j0, 1e-4, 1e-3, 'three-electrode j0'); near(L.alpha, 0.5, 1e-3, 'alpha'); rel(L.R, 2, 1e-3, 'ohmic R');
  rel(L.ba, Math.LN10 / (0.5 * p.nf), 1e-3, 'anodic Tafel slope');
  const ps = { ...p, cfg: 'sym', R: 5, ila: 5e-3, ilc: 5e-3 }, U2 = [], I2 = [];
  for (let k = 0; k <= 120; k++) { const u = -0.6 + k * 0.01; U2.push(u); I2.push(Piezo.cellI(u, ps)); }
  const L2 = P.polarizationFit(U2, I2, { cfg: 'sym', lim: true });
  rel(L2.j0, 1e-4, 1e-3, 'symmetric-cell j0'); rel(L2.R, 5, 1e-3, 'symmetric-cell R'); rel(L2.il, 5e-3, 1e-3, 'limiting current');
  ok(P.polarizationFit([1, 2], [1, 2]).error, 'too few points reported');
}
{
  const items = [];
  for (const v of [0.01, 0.05, 0.2, 1]) { const s = Piezo.simCV({ E0: 0, k0: 0.01, alpha: 0.5, n: 1, D: 1e-5, c: 1e-6, A: 1, Ru: 0, Cdl: 0, Ei: -0.4, Ef: 0.4, v, cycles: 1 }); items.push({ v: v * 1000, E: s.E, I: s.I }); }
  const C = P.cvRateSeries(items, { c_mM: 1, A: 1 });
  ok(C.pts.length === 4, 'peaks on all four voltammograms');
  rel(C.Drs, 1e-5, 0.02, 'D from Randles-Sevcik (simulated D = 1e-5 cm2/s)');
  rel(C.k0, 0.01, 0.05, 'k0 from the peak separations (simulated 0.01 cm/s)');
}

/* ---------- review #33 fixes (wrapper): units, time order, undefined lock-in, alignment, timing, BV and CV checks ---------- */
// PZ-H2: units with the right prefix, or refused
{
  const R1 = P.readRecording(['Time (µs)', 'Voltage (V)', 'Stress (mPa)'], [0, 1, 2, 3].map(i => [i * 1000, 0.001 * i, 1]));
  ok(!R1.error, 'µs and mPa read: ' + R1.error);
  near(R1.t[3], 0.003, 1e-15, 'Time (µs) 3000 -> 0.003 s'); near(R1.M[0], 1e-6, 1e-18, 'Stress (mPa) 1 -> 1e-6 kPa (not 1000)');
  near(P.readRecording(['Time (s)', 'Voltage (V)', 'Stress (MPa)'], [0, 1, 2, 3].map(i => [i, 0.001 * i, 1])).M[0], 1000, 1e-9, 'MPa 1 -> 1000 kPa');
  const R2 = P.readRecording(['Time (ms)', 'Voltage (mV)', 'Strain (µε)'], [0, 1, 2, 3].map(i => [i, i, 1000 * (i + 1)]));
  near(R2.M[0], 0.1, 1e-12, 'Strain (µε) 1000 -> 0.1 %'); near(R2.V[2], 0.002, 1e-15, 'mV -> V'); near(R2.t[1], 0.001, 1e-15, 'ms -> s');
  near(P.readRecording(['Time (s)', 'Voltage (V)', 'Strain (-)'], [0, 1, 2, 3].map(i => [i, i, 0.01])).M[0], 1, 1e-12, 'strain as a fraction -> %');
  near(P.readRecording(['Time (s)', 'Voltage (V)', 'Strain (%)'], [0, 1, 2, 3].map(i => [i, i, 2])).M[0], 2, 1e-12, 'strain in %');
  ok(/time unit "fortnight"/.test(P.readRecording(['Time (fortnight)', 'Voltage (V)'], [0, 1, 2, 3].map(i => [i, i])).error), 'unknown time unit refused');
  ok(/unit "MV"/.test(P.readRecording(['Time (s)', 'Voltage (MV)'], [0, 1, 2, 3].map(i => [i, i])).error || ''), 'MV (megavolt) refused, not read as mV');
  const R3 = P.readRecording(['Time (s)', 'Voltage (V)', 'Stress (furlong)'], [0, 1, 2, 3].map(i => [i, i, 1]));
  ok(R3.M === null && R3.warnings.some(w => /Stress \(furlong\) left out/.test(w)), 'a load column with an unknown unit is named in warnings');
}
// PZ-H3: a time that goes back or repeats is refused; sorting is opt-in with the row map
{
  const rr = [0, 1, 2, 0, 1, 2].map((t, i) => [t, 0.01 * i, i]);
  const R = P.readRecording(['Time (s)', 'Voltage (V)', 'Stress (kPa)'], rr);
  ok(/goes back at row 3/.test(R.error) && R.resets.join() === '3', 'timestamp reset refused: ' + R.error);
  ok(/repeats at row 2/.test(P.readRecording(['Time (s)', 'Voltage (V)'], [[0, 1], [1, 1], [1, 2], [2, 3]]).error), 'repeated time refused');
  const S = P.readRecording(['Time (s)', 'Voltage (V)', 'Stress (kPa)'], rr, { order: 'sort' });
  ok(S.order.join() === '0,3,1,4,2,5' && Array.from(S.M).join() === '0,3,1,4,2,5' && S.warnings.length === 1, 'order: sort keeps the row of every sample');
}
// PZ-H1: no resolved load harmonic -> no sensitivity
{
  const t = Float64Array.from({ length: 2001 }, (_, i) => i * 0.05), f = 0.2;
  const V = Float64Array.from(t, x => 0.006 * Math.sin(2 * Math.PI * f * x + Math.PI / 6));
  const c = P.periodicResponse(t, V, Float64Array.from(t, x => 2 * Math.sin(2 * Math.PI * f * x)));
  rel(c.S, 0.003, 1e-4, 'clean control S'); near(c.phase, 30, 0.01, 'clean control phase'); ok(c.status === 'ok', 'control status ok');
  for (const [lbl, X] of [['constant', Float64Array.from(t, () => 10)], ['zero', new Float64Array(t.length)]]) {
    const r = P.periodicResponse(t, V, X, { f });
    ok(r.status === 'undefined' && /no load harmonic/.test(r.error) && r.S === undefined, `${lbl} load: sensitivity undefined`);
  }
  for (let s = 1; s <= 5; s++) { const g = Piezo.rng(s); ok(P.periodicResponse(t, V, Float64Array.from(t, () => Piezo.gauss(g)), { f }).status === 'undefined', `pure-noise load ${s} refused`); }
  ok(/fewer than 4 usable samples per cycle/.test(P.periodicResponse(t, V, Float64Array.from(t, x => Math.sin(2 * Math.PI * 7 * x)), { f: 7 }).error), 'under-sampled frequency refused');
}
// PZ-M1: a flat load log gives no shift
{
  const t = Float64Array.from({ length: 2001 }, (_, i) => i * 0.05), V = Float64Array.from(t, x => 0.006 * Math.sin(2 * Math.PI * 0.2 * x));
  const a = P.alignLoadLog(t, V, t, Float64Array.from(t, () => 3));
  ok(a.status === 'undetermined' && Number.isNaN(a.shift) && a.error, 'flat log: shift undetermined');
}
// PZ-M2: ideal steps sampled at 0.05 s: the timing warning, and the bias it names (pinned)
{
  const st = [[20, 10], [80, -10], [140, 20], [200, -20]], t = Array.from({ length: 5201 }, (_, i) => i * 0.05);
  const M = t.map(x => st.reduce((s, [u, d]) => s + (x >= u - 1e-9 ? d : 0), 0));
  const V = t.map(x => st.reduce((s, [u, d]) => (x >= u - 1e-9 ? s + 0.002 * d * (Math.exp(-(x - u) / 8) - Math.exp(-(x - u) / 0.5)) : s), 0));
  const ev = P.detectEvents(t, V, M);
  ok(ev.warnings.length === 1 && /about one sample/.test(ev.warnings[0]), 'abrupt steps: timing warning');
  const auto = P.medianTaus(P.analyzeEvents(t, V, ev.list, { model: 'rd' }));
  const man = P.medianTaus(P.analyzeEvents(t, V, st.map(([ts, dX]) => ({ ts, dX, R: 0, D: 0, type: dX > 0 ? 'press' : 'release', include: true })), { model: 'rd' }));
  ok(auto.taur > 0.5 * 1.03 && auto.taur < 0.5 * 1.1, 'detected events: tau_r biased high as the warning says: ' + auto.taur);
  rel(man.taur, 0.5, 1e-3, 'typed event times: tau_r'); rel(man.taud, 8, 1e-3, 'typed event times: tau_d');
  ok(P.detectEvents(rec.t, rec.V, rec.M).warnings.length === 0, 'ramped steps (6 samples): no timing warning');
  ok(P.alignLoadLog(rec.t, rec.V, Float64Array.from({ length: 2601 }, (_, i) => i * 0.1), Float64Array.from({ length: 2601 }, (_, i) => load(i * 0.1 - 5))).status === 'events', 'shifted log: aligned on events');
}
// PZ-Q-H1, Q-L1, Q-L3: the polarisation fit says when j0 is not determined
{
  const nf = Piezo.FC / (Piezo.RG * 298.15);
  const gen = (p, N, noise, seed) => { const g = Piezo.rng(seed), U = [], I = []; for (let k = 0; k <= N; k++) { const u = -0.3 + 0.6 * k / N; U.push(u); I.push(Piezo.cellI(u, p) * (1 + noise * Piezo.gauss(g))); } return [U, I]; };
  const pA = { cfg: 'three', Ae: 1, R: 2, Eeq: 0, i0: 1e-4, alpha: 0.5, nf, ila: Infinity, ilc: Infinity };
  const A = P.polarizationFit(...gen(pA, 120, 0, 1), { cfg: 'three', lim: false });
  ok(A.status === 'ok' && A.warnings.length === 0, 'case A: no warning'); rel(A.j0, 1e-4, 1e-6, 'case A j0 within 1e-6');
  for (const seed of [1, 3]) {
    const H = P.polarizationFit(...gen({ ...pA, R: 10, i0: 0.5 }, 120, 0.005, seed), { cfg: 'three', lim: false });
    ok(Number.isNaN(H.j0) && H.status === 'j0-lower-bound' && !(H.se && 'logi0' in H.se) && H.warnings.includes('j0-undetermined'), `ohmic-dominated H${seed}: no finite j0, no SE`);
    ok(H.j0Lower > 0 && H.j0Lower < 0.5, `H${seed}: j0 lower bound below the truth: ${H.j0Lower}`);
    rel(H.R, 10.05, 0.01, `H${seed}: R with j0 -> inf (R + Rct = 10.05)`);
  }
  const g = Piezo.rng(11), U = [], I = [];
  for (let k = 0; k <= 120; k++) { const u = -0.3 + k * 0.005; U.push(u); I.push(u / 10 * (1 + 0.005 * Piezo.gauss(g))); }
  const G = P.polarizationFit(U, I, { cfg: 'three', lim: false });
  ok(Number.isNaN(G.j0) && G.warnings.includes('j0-undetermined'), 'pure resistor: j0 undetermined'); rel(G.R, 10, 0.01, 'pure resistor: R');
  const C = P.polarizationFit(...gen({ ...pA, cfg: 'sym', R: 10, i0: 2e-4, ilc: 1e-3 }, 120, 0, 1), { cfg: 'sym', lim: true, couple: 'metal' });
  rel(C.j0, 2e-4, 1e-6, 'symmetric metal cell j0'); ok(C.se === null && C.warnings.includes('no-se') && C.notes['no-se'], 'missing SEs are explicit (se null)');
  const D = P.polarizationFit(...gen(pA, 599, 0, 1), { cfg: 'three', lim: false });
  ok(D.nIn === 600 && D.n === 300 && D.warnings.includes('decimated'), `decimation reported: ${D.n} of ${D.nIn} (every 2nd)`);
}
// PZ-Q-L2, Q-M1, Q-M2: the per-rate analysis is returned, the Ru and Klingler-Kochi limits are flagged
{
  const run = (o, Ru) => P.cvRateSeries([0.01, 0.05, 0.2, 1].map(v => { const s = Piezo.simCV({ E0: 0, n: 1, D: 1e-5, c: 1e-6, A: 0.1, Cdl: 0, Ei: -0.6, Ef: 0.6, v, cycles: 1, ...o }); return { v: v * 1000, E: s.E, I: s.I }; }), { c_mM: 1, A: 0.1, Ru });
  const R = run({ k0: 0.01, alpha: 0.5, Ru: 200 }, 200);
  ok(R.pts.every(p => Number.isFinite(p.dEp) && p.regime && p.eq) && R.peaks.length === 4, 'per-rate dEp, regime, eq kept; raw peaks in peaks');
  ok(R.warnings.includes('ru-currents') && /peak potentials only/.test(R.notes['ru-currents']), 'Ru: peak currents not corrected, flagged');
  const K = run({ k0: 1e-4, alpha: 0.35, Ru: 0 }, 0);
  ok(K.warnings.includes('kk-bias') && !K.warnings.includes('ru-currents'), 'Klingler-Kochi path flagged');
}

/* ---------- impedance time scales ---------- */
{
  const r = Piezo.eisTimes({ R1: 10, R2: 1000, 'CPE1.Q': 1e-5, 'CPE1.n': 1 }, { Rb: 'R1', Rp: 'R2', Q: 'CPE1' });
  ok(r && Object.keys(r).length > 0, 'eisTimes returns values');
  rel(Piezo.cpeC(1e-5, 1, 1000), 1e-5, 1e-12, 'CPE with n = 1 is a capacitor');
}

/* ---------- fix round 3: the #44 review (Codex) counterexamples ---------- */
{
  const read = (h, a, m, o = {}) => P.readRecording([h, 'Voltage', m], a.map((v, k) => [v, k + 1, 2]), o);
  // R44-2: mixed clocks refused; clock text never scaled by the unit; the row map uses a name not in the header
  for (const a of [[0, '00:00:01', 500000], [0, 500000, '00:00:01']]) for (const o of [{}, { order: 'sort' }])
    ok(/mixes numbers .* and clock or date text/.test(read('Time (µs)', a, 'Force (N)', o).error), `R44-2 mixed time ${JSON.stringify(a)} ${JSON.stringify(o)} refused`);
  ok(JSON.stringify([...read('Time (µs)', ['00:00:00', '00:00:01', '00:00:02'], 'Force (N)').t]) === '[0,1,2]', 'R44-2 clock text stays in seconds under (µs)');
  ok(JSON.stringify(read('Time', [0, 2, 1], '__row__ (V)', { order: 'sort' }).order) === '[0,2,1]', 'R44-2 row map with a "__row__ (V)" column');
  const gap = read('Time', [0, '', 2], 'Force (N)');
  ok(gap.t.length === 2 && gap.warnings.some(w => /1 row without a readable time left out \(row 1/.test(w)), 'R44-2 a row without time is reported');
  // R44-3: analog inputs are volts; other units refused
  for (const u of ['counts', 'MV']) ok(/not supported \(an analog input is read in V/.test(read('Time (s)', [0, 1, 2], `Analog input (${u})`).error), `R44-3 analog (${u}) refused`);
  near(read('Time (s)', [0, 1, 2], 'Analog input (mV)').M[0], 0.002, 1e-15, 'R44-3 analog mV'); ok(read('Time (s)', [0, 1, 2], 'Analog input').M[0] === 2, 'R44-3 analog without unit read in V');
  // R44-4: force units the Piezo block does not classify are read through the strict table; unknown units are named
  near(read('Time (s)', [0, 1, 2], 'Force (mN)').M[0], 0.002, 1e-15, 'R44-4 mN'); ok(read('Time (s)', [0, 1, 2], 'Force (MN)').M[0] === 2e6, 'R44-4 MN');
  const un = P.readRecording(['Time', 'Voltage', 'Force'], [[0, 1, 2], [1, 1, 2], [2, 1, 2]], { units: ['s', 'V', 'mN'] });
  near(un.M[0], 0.002, 1e-15, 'R44-4 mN given in opt.units');
  ok(read('Time (s)', [0, 1, 2], 'P (xyz)').warnings.some(w => /P \(xyz\) left out/.test(w)), 'R44-4 "P (xyz)" named in the warnings');
  // R44-5: the cadence comes from the samples with time, voltage and load
  const seq = (k, dt) => Array.from({ length: k }, (_, i) => i * dt), sn = x => Math.sin(2 * Math.PI * x);
  for (const stride of [6, 7, 8]) {
    const t = seq(800, 0.05), x = t.map((v, k) => (k % stride ? NaN : sn(v))), r = P.periodicResponse(t, x, x, { f: 1 });
    ok(r.status === 'undefined' && r.S === undefined && /fewer than 4 usable samples/.test(r.error), `R44-5 every ${stride}th sample: undefined`);
  }
  { const t = seq(800, 0.05), x = t.map(sn); ok(P.periodicResponse(t, x, x, { f: 1 }).status === 'ok', 'R44-5 dense control ok'); }
}
{
  // R44-1: Butler-Volmer fixtures of the review (tests/fixtures_review44_bv.json). Seed 3 of H and G2 passed chi2 = 4
  // in the linear regime and returned a finite j0 with an SE; seed 7 of H claimed j0 > 0.0548 although half of it fits
  const F = JSON.parse(readFileSync(join(ROOT, 'tests/fixtures_review44_bv.json'), 'utf8')).cases;
  for (const k of ['H3', 'G23', 'H7']) {
    const r = P.polarizationFit(F[k].U, F[k].I, { cfg: 'three', Ae: 1, lim: false });
    ok(Number.isNaN(r.j0) && r.status === 'j0-lower-bound' && !(r.se && ('logi0' in r.se || 'R' in r.se)), `R44-1 ${k}: j0 withheld, no SE of log j0 or R`);
    ok(r.j0Lower > 0 && r.j0Lower < 0.5, `R44-1 ${k}: lower bound ${r.j0Lower} below the true 0.5 (or the infinite limit)`);
  }
  const h7 = P.polarizationFit(F.H7.U, F.H7.I, { cfg: 'three', Ae: 1, lim: false });
  ok(h7.j0Lower < 0.054809 / 2, `R44-1 H7: the bound ${h7.j0Lower} lies below half the earlier claim (0.0548), which the data fit`);
  for (const [k, j] of [['A1', 1e-4], ['A331', 1e-3]]) {
    const r = P.polarizationFit(F[k].U, F[k].I, { cfg: 'three', Ae: k === 'A331' ? 0.5 : 1, lim: false });
    ok(r.status === 'ok' && Math.abs(r.j0 / j - 1) < 0.05, `R44-1 identifiable control ${k}: j0 ${r.j0} reported`);
  }
}
console.log(`ok piezo: ${n} checks`);
