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

/* ---------- impedance time scales ---------- */
{
  const r = Piezo.eisTimes({ R1: 10, R2: 1000, 'CPE1.Q': 1e-5, 'CPE1.n': 1 }, { Rb: 'R1', Rp: 'R2', Q: 'CPE1' });
  ok(r && Object.keys(r).length > 0, 'eisTimes returns values');
  rel(Piezo.cpeC(1e-5, 1, 1000), 1e-5, 1e-12, 'CPE with n = 1 is a capacitor');
}

console.log(`ok piezo: ${n} checks`);
