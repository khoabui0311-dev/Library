// Inputs from the independent #43 and #44 reviews. All fixtures synthetic.
import test from 'node:test';
import assert from 'node:assert/strict';
import { Mpr, readInstrumentFile } from '../components/data-io/instrument-io.mjs';
import { fitEIS } from '../components/electrochemistry/eis.mjs';
import { Memb, membraneResistance } from '../components/electrochemistry/membrane.mjs';

const seq = (n, fn) => Array.from({ length: n }, (_, i) => fn(i));
const near = (x, y, tol) => assert.ok(Math.abs(x - y) <= tol, x + ' vs ' + y);

test('IO-H4 v3 cut module cannot realign onto padding', () => {
  const size = 406 + 101 * 17, b = Buffer.alloc(117 + size);
  b.write('BIO-LOGIC MODULAR FILE\x1a');
  b.write('MODULE' + 'VMP data'.padEnd(10) + 'data'.padEnd(25), 52);
  [0xffffffff, size, 3, 11].forEach((v, k) => b.writeUInt32LE(v, 93 + 4 * k));
  b.write('01/01/26', 109);
  b.writeUInt32LE(101, 117);
  b.set([4, 1, 0, 4, 0, 6, 0, 8, 0], 121);
  for (let i = 0; i < 101; i++) {
    const p = 523 + 17 * i;
    b[p] = 1;
    b.writeDoubleLE(500 + i, p + 1);
    b.writeFloatLE(.02 * i, p + 9);
    b.writeFloatLE(3, p + 13);
  }
  for (const cut of [0, 18, 306, 307, 340]) {
    const d = Mpr.parse(new Uint8Array(b.subarray(0, b.length - cut)));
    assert.deepEqual(d.rows.map(row => row[1]), seq(101 - Math.ceil(cut / 17), i => 500 + i));
    if (cut) assert.match(d.meta.note, /incomplete/);
  }
});

test('current EC-Lab header: 0 in the first version field, the version in the second', () => {
  // the header and layout seen in real files of data version 11 (CV, OCV, current steps); the values are made up
  const n = 50, R = 39, size = 1007 + n * R, ids = [1, 2, 3, 21, 65, 4, 19, 6, 11, 24, 434, 39], b = Buffer.alloc(117 + size);
  b.write('BIO-LOGIC MODULAR FILE\x1a');
  b.write('MODULE' + 'VMP data'.padEnd(10) + 'VMP data'.padEnd(25), 52);
  [0xffffffff, size, 0, 11].forEach((v, k) => b.writeUInt32LE(v, 93 + 4 * k));
  b.write('01/01/26', 109);
  b.writeUInt32LE(n, 117); b.writeUInt16LE(ids.length, 121); ids.forEach((v, k) => b.writeUInt16LE(v, 123 + 2 * k)); b[117 + 1006] = 1;
  for (let i = 0; i < n; i++) {
    const p = 117 + 1007 + R * i;
    b[p] = 0x16; b.writeDoubleLE(100 + i, p + 1); b.writeFloatLE(.01 * i, p + 9); b.writeFloatLE(.02 * i, p + 13); b.writeDoubleLE(-3 * i, p + 17); b.writeDoubleLE(2, p + 25); b.writeFloatLE(i, p + 33); b.writeUInt16LE(12, p + 37);
  }
  assert.equal(Mpr.modules(new Uint8Array(b))[0].ver, 11);
  const d = Mpr.parse(new Uint8Array(b)), col = name => d.rows.map(r => r[d.header.indexOf(name)]);
  assert.deepEqual(col('time/s'), seq(n, i => 100 + i)); col('Ewe/V').forEach((v, i) => near(v, .02 * i, 1e-6)); assert.deepEqual(col('I/mA').map(v => v + 0), seq(n, i => -3 * i + 0));
  assert.deepEqual([...new Set(col('cycle number')), ...new Set(col('I Range')), ...new Set(col('mode'))], [2, 12, 2]); assert.equal(d.meta.note, '');
  for (const cut of [R, 3 * R + 5]) { const e = Mpr.parse(new Uint8Array(b.subarray(0, b.length - cut))); assert.equal(e.rows.length, n - Math.ceil(cut / R)); assert.equal(e.rows[0][5], 100); assert.match(e.meta.note, /incomplete/); }
});

test('IO-C1 impedance of a three-electrode cell: quality indicators, <Ece> and temperature, one-byte and two-byte codes', () => {
  // [code since EC-Lab 11.50, name]; the older code is 256 less from 217 on
  const cols = [[32, 'freq/Hz'], [37, 'Re(Z)/Ohm'], [38, '-Im(Z)/Ohm'], [462, 'Temperature/°C'], [471, '<Ece>/V'], [473, 'THD Ewe/%'], [475, 'THD Ece/%'], [478, 'NSD Ece/%'], [481, 'NSR Ece/%']];
  const n = 40, value = (i, k) => (k ? 10 * k + i / 8 : 1000 - i);
  for (const old of [false, true]) {
    const ids = cols.map(c => (old && c[0] > 256 ? c[0] - 256 : c[0])), R = 8 + 4 * cols.length, s0 = old ? 100 : 1007, hdr = old ? 57 : 65, size = s0 + n * R, a = 52 + hdr, b = Buffer.alloc(a + size);
    b.write('BIO-LOGIC MODULAR FILE\x1a'); b.write('MODULE' + 'VMP data'.padEnd(10) + 'VMP data'.padEnd(25), 52);
    (old ? [size, 0] : [0xffffffff, size, 0, 11]).forEach((v, k) => b.writeUInt32LE(v, 93 + 4 * k)); b.write('01/01/26', a - 8);
    b.writeUInt32LE(n, a);
    if (old) { b[a + 4] = ids.length + 1; [4, ...ids].forEach((v, k) => { b[a + 5 + k] = v; }); } else { b.writeUInt16LE(ids.length + 1, a + 4); [4, ...ids].forEach((v, k) => b.writeUInt16LE(v, a + 6 + 2 * k)); }
    for (let i = 0; i < n; i++) { b.writeDoubleLE(i, a + s0 + i * R); cols.forEach((c, k) => b.writeFloatLE(value(i, k), a + s0 + i * R + 8 + 4 * k)); }
    const d = Mpr.parse(new Uint8Array(b));
    assert.deepEqual(d.header, ['time/s', ...cols.map(c => c[1])]); assert.equal(d.rows.length, n); assert.equal(d.meta.note, '');
    d.rows.forEach((r, i) => cols.forEach((c, k) => assert.equal(r[k + 1], value(i, k))));
  }
});

const csv = (h, gaps = []) => readInstrumentFile('run.csv',
  [h, ...seq(41, i => gaps.includes(i) ? [i, '', ''] : [i, Math.min(i, 40-i)/10, 3])].join('\n'));
test('IO-H1 consecutive and final omissions', async () => {
  for (const gaps of [[12,13], [40], [1,2,12,13,40]]) {
    const { tab } = (await csv('Time (s),Potential (V),Current (A)', gaps)).tables[0];
    assert.deepEqual(tab.dropped, gaps);
    assert.deepEqual([...tab.cols.t], seq(41, i => i).filter(i => !gaps.includes(i)));
  }
});
test('IO-H2 whole units', async () => {
  for (const unit of ['(10^-6 A)', '(a.u.)']) {
    const r = await csv('Time (s),Potential (V),Current ' + unit);
    assert.ok(r.tables[0].error && !r.plain.length);
  }
  near((await csv('Time (s),Potential (V),Current pA')).tables[0].tab.cols.I[0], 3e-12, 1e-25);
});
test('IO-H3 Unicode impedance', async () => {
  const r = await csv('Frequency (Hz),Z′ (Ω),−Z″ (Ω)');
  assert.ok(!r.plain.length && r.messages.some(m => m.kind === 'crit'));
});
test('EIS-H2 estimability independent of finite diagonals', () => {
  for (const n of [7,6,5, ...seq(73, k => k+8)]) {
    const x = seq(n, i => 50 + Math.sin(i)), s = { f: seq(n, i => n-i), x, y: x.map(() => 0) };
    const sum = fn => x.reduce((a, v) => a + fn(v)/(v*v), 0);
    const w = sum(() => 1), R = sum(v => v)/w, se = Math.sqrt(sum(v => (v-R)**2)/((2*n-1)*w));
    const a = fitEIS(s, 'R1-R2'), b = fitEIS(s, 'R1-R2', {use:['R1']});
    near(a.R, R, 1e-6);
    near(a.Rse, se, 1e-6);
    assert.ok(!Number.isFinite(a.se.R1) && !Number.isFinite(a.se.R2));
    assert.ok(b.flagged && Number.isNaN(b.Rse));
    assert.equal(fitEIS(s, 'R1', {fixed:{R1:3}}).RseFrom, 'fixed');
  }
});
test('membrane H1 draw 1959', () => {
  const f = seq(61, i => 10**(6-i/10)), x = [], y = [];
  const Rs = .6967075373977423, Rb = 24.738886780754186;
  for (const hz of f) {
    const adm = (q,n) => [Math.cos, Math.sin].map(fn => q*(2*Math.PI*hz)**n*fn(n*Math.PI/2));
    const [a,b] = adm(3.0427045704862835e-9,.9101633958867751);
    const [c,d] = adm(3.966706079245556e-7,.7889256370719522);
    const h = a+1/Rb;
    x.push(Rs + h/(h*h+b*b) + c/(c*c+d*d));
    y.push(b/(h*h+b*b) + d/(c*c+d*d));
  }
  const r = membraneResistance({f,x,y});
  assert.ok(r.flagged && r.warning, JSON.stringify([r.R, r.note, Rs+Rb]));
});
test('MB-H1 case-sensitive SI scales', () => {
  const scalar = h => Memb.fromTable([h], [[3]]).points[0];
  near(scalar('Conductivity (MS/m)').sig, 30000, 1e-10);
  near(scalar('Conductivity (nS/m)').sig, 3e-11, 1e-22);
  near(scalar('Resistance (nΩ)').R, 3e-9, 1e-20);
  assert.throws(() => scalar('Resistance (xxΩ)'), /unit|prefix/i);
  const a = Memb.fromTable(['Frequency (GHz)','Re(Z) (Ω)','-Im(Z) (Ω)'], [[3,1,1],[2,2,2],[1,3,3]]);
  assert.equal(a.spectra[0].f[0], 3e9);
});

import { readRecording, polarizationFit, periodicResponse } from '../components/electrochemistry/piezo.mjs';
import * as sim from '../components/electrochemistry/pzsim.mjs';
import { execFileSync } from 'node:child_process';

test('R44-1 noisy ohmic controls and nuisance-independent lower bound', () => {
  // Same Gaussian draws as the review. The suite already requires Python.
  for (const seed of [3, 7]) {
    const noise = JSON.parse(execFileSync('python', ['-c',
      'import random,json; g=random.Random(' + seed + '); print(json.dumps([g.gauss(0,1) for _ in range(41)]))']));
    for (const ohmic of [false, true]) {
      const U = [], I = [];
      for (let k = 0; k <= 40; k++) {
        const eta = (k-20)*.000025;
        const i = ohmic ? (k-20)*.0005 : Math.sinh(eta*96485.33212/(2*8.314462618*298.15));
        U.push(10*i + (ohmic ? 0 : eta));
        I.push(i*(1+.005*noise[k]));
      }
      const r = polarizationFit(U, I, {cfg:'three', lim:false});
      assert.ok(Number.isNaN(r.j0) && !r.se?.logi0 && r.warnings.includes('j0-undetermined'));
      near(r.R, ohmic ? 10 : 10.051385, .05);
      // At seed 7 the independent R=9.116119, alpha=.511852 fit allows .02740446.
      assert.ok(r.j0Lower > 0 && r.j0Lower < .027405);
    }
  }
});
test('R44-2 mixed clocks, missing time and row-name collision', () => {
  const read = (ts, order) => readRecording(['Time (µs)','Voltage','__row__ (V)'], ts.map(t => [t,1,2]), {order});
  assert.deepEqual(read([0,'00:00:01',500000]).resets, [2]);
  const r = read([0,'00:00:01',500000,''], 'sort');
  assert.deepEqual(r.order, [0,2,1]);
  assert.deepEqual([...r.t], [0,.5,1]);
  assert.ok(r.warnings.some(w => /time.*3/.test(w)));
  assert.deepEqual([...read([0,500000,'00:00:01']).t], [0,.5,1]);
});
const recording = (h, opts) => readRecording(['Time','Voltage',h], [[0,1,2],[1,1,2],[2,1,2]],opts);
test('R44-3 analog units', () => {
  for (const u of ['counts','MV']) assert.ok(recording('Analog input ('+u+')').error);
  assert.equal(recording('Analog input (mV)').M[0], .002);
});
test('R44-5 paired lock-in cadence', () => {
  const t = seq(800, i => i*.05);
  for (const stride of [6,7,8]) {
    const x = t.map((v,k) => k%stride ? NaN : Math.sin(2*Math.PI*v));
    assert.equal(periodicResponse(t,x,x,{f:1}).status,'undefined');
  }
});
test('R44-11 form omissions and engine domain', () => {
  for (const k of ['T','op','nz']) {
    const a = sim.caseParams();
    delete a[k];
    assert.ok(sim.inputProblems(a).some(v => v.includes(k)));
    assert.equal(sim.simulate(a).ok, false);
  }
  const g = sim.engineParams(sim.caseParams('bench'));
  g.ions.Dp = -1e-10;
  assert.ok(sim.engineProblems(g).length);
});
test('R44-12 null time is excluded before applying shift', async () => {
  const a = sim.caseParams('bench',{nz:26}), r = sim.simulate(a);
  const t = [...r.t], V = [...r.V];
  t[9] = null; V[10] = null;
  const fit = await sim.voltageFit({...a,op:25},{t,V},{keys:['op']});
  assert.equal(fit.dropped, 2);
  near(fit.p.op, 30, .01);
});
