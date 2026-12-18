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
