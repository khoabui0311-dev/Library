// Tests of KPA-INSTRUMENT-IO-01 (components/data-io/instrument-io.mjs): verbatim blocks, text exports of the common
// instruments (synthetic files written in each layout), a synthetic BioLogic .mpr file, the workbook writer.
// Every file here is synthetic: no real instrument file is stored in the Library.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import * as IO from '../components/data-io/instrument-io.mjs';
import { unpatch, patchIds } from './kpa-patch.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
let n = 0;
const ok = (c, msg) => { if (!c) throw new Error('FAIL: ' + msg); n++; };
const near = (a, b, tol, msg) => ok(Math.abs(a - b) <= tol, `${msg}: ${a} vs ${b}`);
const enc = s => new TextEncoder().encode(s);
const throwsAsync = async (f, re, msg) => { try { await f(); } catch (e) { ok(re.test(e.message), `${msg}: ${e.message}`); return; } ok(false, msg + ' (no error)'); };

/* ---------- verbatim blocks ---------- */
const tool = readFileSync(join(ROOT, 'components/data-io/instrument-io.mjs'), 'utf8');
for (const m of ['Dunn', 'Instr', 'Mpr', 'XLSXIO']) {
  const src = readFileSync(join(ROOT, `sources/thuan-electrochemistry/modules/${m}.mjs`), 'utf8').split('\n').filter(l => !/^(export|import) /.test(l)).join('\n');
  const a = tool.indexOf(`/* ---------- VERBATIM ${m} ---------- */\n`), b = tool.indexOf(`/* ---------- end VERBATIM ${m} ---------- */`);
  ok(a >= 0 && b > a, `${m} block present`);
  const block = tool.slice(a + `/* ---------- VERBATIM ${m} ---------- */\n`.length, b);
  ok(unpatch(block).replace(/\n$/, '') === src.replace(/\n$/, ''), `${m} block identical to the module once the recorded patches are undone`);
}
ok(!/^import /m.test(tool), 'no import line (copy-paste single file)');

/* ---------- synthetic CV: 0 -> 1 V -> 0 at 100 mV/s, I = 0.1 k mA ---------- */
function cvRows(c0 = 0, dt = 0.1) {
  const out = [];
  for (let c = 1; c <= 2; c++) {
    for (let k = c > 1 ? 1 : 0; k <= 100; k++) out.push({ t: c0 + (c - 1) * 20 + k * dt * 1, E: k * 0.01, I: 0.1 * k, c });
    for (let k = 1; k <= 100; k++) out.push({ t: c0 + (c - 1) * 20 + 10 + k * dt, E: 1 - k * 0.01, I: -0.1 * k, c });
  }
  return out;
}
const R = cvRows();

// EC-Lab .mpt (tab separated, header line count, technique line, I in mA)
{
  let txt = 'EC-Lab ASCII FILE\nNb header lines : 4\nCyclic Voltammetry\nmode\ttime/s\tEwe/V\t<I>/mA\tcycle number\n';
  for (const r of R) txt += `2\t${r.t.toFixed(3)}\t${r.E.toFixed(4)}\t${r.I.toFixed(4)}\t${r.c}\n`;
  const o = await IO.readInstrumentFile('cv.mpt', enc(txt));
  const t = o.tables[0];
  ok(o.tables.length === 1 && t.tab.format === 'BioLogic EC-Lab' && t.tab.technique === 'Cyclic Voltammetry', 'EC-Lab format and technique');
  ok(t.tab.names.E === 'Ewe/V' && t.tab.names.I === '<I>/mA' && t.tab.names.t === 'time/s', 'EC-Lab column roles');
  near(t.tab.cols.I[10], 1e-3, 1e-12, 'mA converted to A in the table');
  ok(t.datasets.length === 1 && t.datasets[0].sr === 100 && t.datasets[0].unit.label === 'mA', 'one CV at the measured 100 mV/s, kept in mA');
  ok(t.datasets[0].E.length === R.length && Math.abs(t.datasets[0].Iraw[10] - 1) < 1e-9, 'all points, current in the file unit');
  ok(o.messages.some(m => /scan rate 100 mV\/s measured/.test(m.text)), 'scan-rate note');
  ok(t.readAs === 'read as a BioLogic EC-Lab export (Cyclic Voltammetry)', 'readAs text');
  // header scan rate wins over the time column (within 10 %)
  const t2 = 'EC-Lab ASCII FILE\nNb header lines : 6\nCyclic Voltammetry\ndE/dt               100.000\ndE/dt unit          mV/s\n' + txt.split('\n').slice(3).join('\n');
  const o2 = await IO.readInstrumentFile('cv2.mpt', enc(t2));
  ok(o2.tables[0].tab.sr === 100 && o2.tables[0].datasets[0].sr === 100, 'scan rate from the EC-Lab header');
}

// two scan rates in one file -> two datasets
{
  let txt = 'EC-Lab ASCII FILE\nNb header lines : 4\nCyclic Voltammetry\ntime/s\tEwe/V\t<I>/mA\n';
  for (const r of R) txt += `${r.t.toFixed(3)}\t${r.E.toFixed(4)}\t${r.I.toFixed(4)}\n`;
  for (const r of R) txt += `${(50 + r.t / 2).toFixed(4)}\t${r.E.toFixed(4)}\t${(2 * r.I).toFixed(4)}\n`;
  const o = await IO.readInstrumentFile('two.mpt', enc(txt));
  const ds = o.tables[0].datasets;
  ok(ds.length === 2 && ds[0].sr === 100 && ds[1].sr === 200, 'two scan rates split: ' + ds.map(d => d.sr));
}

// Gamry .DTA: CURVE table, units line, rows with a leading tab, current in A
{
  let txt = 'EXPLAIN\nTAG\tCV\nTITLE\tLABEL\tCyclic Voltammetry\tTest &Identifier\nSCANRATE\tQUANT\t100\tScan Rate (mV/s)\nCURVE1\tTABLE\t402\n\tPt\tT\tVf\tIm\tVu\tSig\tAch\tIERange\tOver\n\t#\ts\tV vs. Ref.\tA\tV\tV\tV\t#\tbits\n';
  R.forEach((r, i) => { txt += `\t${i}\t${r.t.toFixed(3)}\t${r.E.toFixed(4)}\t${(r.I * 1e-3).toExponential(6)}\t0\t${r.E}\t0\t5\t...........\n`; });
  const o = await IO.readInstrumentFile('CV.DTA', enc(txt));
  const t = o.tables[0];
  ok(t.tab.format === 'Gamry' && t.tab.technique === 'CV' && t.tab.sr === 100, 'Gamry format, tag, SCANRATE');
  ok(t.tab.names.E === 'Vf' && t.tab.names.I === 'Im', 'Gamry roles Vf/Im');
  ok(t.datasets[0].unit.label === 'A' && Math.abs(t.datasets[0].Iraw[10] - 1e-3) < 1e-12, 'Gamry keeps its own unit (A) when the peak is 10 mA');
}

// CH Instruments: parameters, "Scan Rate (V/s) = 0.1", comma table without time
{
  let txt = 'Cyclic Voltammetry\nDec. 17, 2026   10:00:00\nFile: cv.bin\nInit E (V) = 0\nScan Rate (V/s) = 0.1\n\nPotential/V, Current/A\n';
  for (const r of R) txt += `${r.E.toFixed(3)}, ${(r.I * 1e-6).toExponential(4)}\n`;
  const o = await IO.readInstrumentFile('cv.txt', enc(txt));
  const t = o.tables[0];
  ok(t.tab.format === 'CH Instruments' && t.tab.sr === 100 && /Cyclic/.test(t.tab.technique), 'CHI format, scan rate 0.1 V/s = 100 mV/s');
  ok(t.datasets[0].sr === 100 && t.datasets[0].unit.label === 'µA' && Math.abs(t.datasets[0].Iraw[10] - 1) < 1e-9, 'CHI nanoamp-level current shown in µA');
}

// Windows-1252 file with "µA", semicolon separator and decimal commas (European export)
{
  let txt = 'sample A\nTime (s);Potential (V);Current (\u00b5A)\n';
  for (const r of R) txt += `${r.t.toFixed(2).replace('.', ',')};${r.E.toFixed(3).replace('.', ',')};${r.I.toFixed(3).replace('.', ',')}\n`;
  const bytes = Uint8Array.from(txt, ch => ch.charCodeAt(0));          // one byte per character: 0xB5 for µ
  ok(bytes.includes(0xb5), 'fixture holds a single-byte µ');
  ok(IO.decodeText(bytes).includes('Current (\u00b5A)'), 'decodeText falls back to Windows-1252');
  ok(IO.decodeText(enc('Ewe/V \u00b5')) === 'Ewe/V \u00b5', 'decodeText keeps UTF-8');
  const o = await IO.readInstrumentFile('eu.csv', bytes);
  const t = o.tables[0];
  ok(t.tab.format === 'labelled table' && t.readAs === 'read as a table with labelled columns', 'labelled table');
  near(t.tab.cols.I[10], 1e-6, 1e-15, 'µA factor and decimal comma');
  near(t.tab.cols.E[10], 0.1, 1e-12, 'decimal comma potential');
  ok(t.datasets[0].unit.label === 'µA', 'kept in µA');
}

/* ---------- galvanostatic cycling: rate test at 10 mA then 20 mA ---------- */
function gcdRows() {
  const rows = []; let t = 0;
  for (const A of [0.01, 0.02]) for (let c = 0; c < 2; c++) {
    const steps = Math.round(100 * 0.01 / A);                 // 1 F: dt = 1 s per 10 mV at 10 mA
    for (let k = 1; k <= steps; k++) rows.push({ t: t += 1, V: k / steps, I: A });
    for (let k = 1; k <= steps; k++) rows.push({ t: t += 1, V: 1 - k / steps, I: -A });
  }
  return rows;
}
const G = gcdRows();
{
  let txt = 'Data_Point,Test_Time(s),Step_Index,Cycle_Index,Current(A),Voltage(V)\n';
  G.forEach((r, i) => { txt += `${i + 1},${r.t},1,1,${r.I},${r.V}\n`; });
  const o = await IO.readInstrumentFile('rate.csv', enc(txt), { mode: 'gcd' });
  const t = o.tables[0], ds = t.datasets;
  ok(t.tab.format === 'Arbin', 'Arbin detected from Test_Time/Cycle_Index');
  ok(ds.length === 2 && Math.abs(ds[0].curA - 0.01) < 1e-12 && Math.abs(ds[1].curA - 0.02) < 1e-12, 'two discharge currents: ' + ds.map(d => d.curA));
  ok(ds.every(d => d.sdis === -1 && d.IarrA && d.IarrA.length === d.E.length), 'measured current kept, discharge sign -1');
  ok(ds[0].E[0] === 0 && Math.abs(Math.max(...ds[0].Iraw) - 1) < 1e-12, 'time from the block start, potential as y');
  ok(o.messages.some(m => /2 discharge currents found/.test(m.text)), 'rate-test note');
  const cv = await IO.readInstrumentFile('rate.csv', enc(txt), { mode: 'cv' });
  ok(cv.messages.some(m => m.kind === 'warn' && /constant-current/.test(m.text)), 'warning when cycling data is read as CV');
}
// Neware: hh:mm:ss total time, current in mA
{
  let txt = 'Record ID\tCycle ID\tStep Type\tTotal Time\tCurrent(mA)\tVoltage(V)\n';
  const hms = s => `${String(Math.floor(s / 3600)).padStart(2, '0')}:${String(Math.floor(s / 60) % 60).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
  G.forEach((r, i) => { txt += `${i + 1}\t1\tCC\t${hms(r.t)}\t${r.I * 1000}\t${r.V}\n`; });
  const o = await IO.readInstrumentFile('neware.txt', enc(txt), { mode: 'gcd' });
  const t = o.tables[0];
  ok(t.tab.format === 'Neware', 'Neware detected');
  ok(t.tab.cols.t[100] === G[100].t && Math.abs(t.tab.cols.I[0] - 0.01) < 1e-12, 'hh:mm:ss times and mA currents');
  ok(t.datasets.length === 2, 'Neware rate test split');
}

/* ---------- impedance and plain pairs ---------- */
{
  let txt = 'EC-Lab ASCII FILE\nNb header lines : 4\nPotentio Electrochemical Impedance Spectroscopy\nfreq/Hz\tRe(Z)/Ohm\t-Im(Z)/Ohm\ttime/s\tEwe/V\t<I>/mA\n';
  for (let k = 0; k < 20; k++) txt += `${1e5 / 2 ** k}\t${10 + k}\t${k}\t${k}\t0.5\t0.001\n`;
  const o = await IO.readInstrumentFile('eis.mpt', enc(txt));
  ok(o.tables[0].error && /impedance \(EIS\)/.test(o.tables[0].error) && o.messages.some(m => m.kind === 'crit'), 'impedance file refused for CV');
}
{
  let txt = 'E (V),I (mA),E (V),I (mA)\n';
  for (let k = 0; k <= 100; k++) txt += `${k / 100},${k / 10},${k / 100},${k / 5}\n`;
  for (let k = 99; k >= 0; k--) txt += `${k / 100},${-k / 10},${k / 100},${-k / 5}\n`;
  const o = await IO.readInstrumentFile('pairs.csv', enc(txt));
  ok(o.tables.length === 0 && o.plain.length === 2 && o.plain[0].sheet === null, 'side-by-side pairs read by column position');
}
await throwsAsync(() => IO.readInstrumentFile('old.xls', new Uint8Array(8)), /old \.xls format/, '.xls refused');
await throwsAsync(() => IO.readSheets('book.xlsx', new Uint8Array(8)), /needs DOMParser/, '.xlsx in Node without DOMParser');

/* ---------- synthetic BioLogic .mpr ---------- */
// layout as the reader decodes it: magic, modules "MODULE" + name (10) + text, then (before EC-Lab 11.50) length u32 at +41,
// version u32 at +45, date (8 characters) at +49, data from +57; data module: n u32, column count u8, codes u8, records at 100
function mprFile({ ids, rows, setText = '', log = null, date = '12/17/26', start = 100 }) {
  const SZ = { 1: 1, 4: 8, 6: 4, 8: 4, 19: 4, 20: 4, 24: 8, 76: 4 }, F8 = new Set([4, 24]), FL = new Set([1]);
  const R = ids.reduce((s, id) => s + SZ[id], 0);
  const data = new Uint8Array(start + rows.length * R), dv = new DataView(data.buffer);
  dv.setUint32(0, rows.length, true); dv.setUint8(4, ids.length); ids.forEach((id, k) => dv.setUint8(5 + k, id));
  rows.forEach((r, j) => {
    let o = start + j * R;
    ids.forEach((id, k) => {
      if (FL.has(id)) dv.setUint8(o, r[k]); else if (F8.has(id)) dv.setFloat64(o, r[k], true); else dv.setFloat32(o, r[k], true);
      o += SZ[id];
    });
  });
  const mod = (name, body) => {
    const h = new Uint8Array(57); const hv = new DataView(h.buffer);
    'MODULE'.split('').forEach((ch, i) => { h[i] = ch.charCodeAt(0); });
    name.padEnd(10, ' ').split('').forEach((ch, i) => { h[6 + i] = ch.charCodeAt(0); });
    hv.setUint32(41, body.length, true); hv.setUint32(45, 2, true);
    date.split('').forEach((ch, i) => { h[49 + i] = ch.charCodeAt(0); });
    const out = new Uint8Array(57 + body.length); out.set(h); out.set(body, 57); return out;
  };
  const parts = [enc('BIO-LOGIC MODULAR FILE\x1a                         \0\0\0\0')];
  parts.push(mod('VMP Set', enc(setText || 'Cyclic Voltammetry\r\n')));
  parts.push(mod('VMP data', data));
  if (log !== null) { const b = new Uint8Array(600); new DataView(b.buffer).setFloat64(465, log, true); parts.push(mod('VMP LOG', b)); }
  const N = parts.reduce((s, p) => s + p.length, 0), u8 = new Uint8Array(N);
  let o = 0; for (const p of parts) { u8.set(p, o); o += p.length; }
  return u8;
}
{
  const start = Date.UTC(2026, 11, 17, 10, 30);
  const ole = start / 864e5 + 25569;
  const rows = R.map(r => [2, r.t, r.E, r.E, r.I]);              // flags (mode 2), time f8, control/V, Ewe/V, I/mA
  const file = mprFile({ ids: [1, 4, 19, 6, 8], rows, log: ole });
  ok(IO.Mpr.isMpr(file), 'magic recognised');
  const mods = IO.Mpr.modules(file);
  ok(mods.map(m => m.name).join('|') === 'VMP Set|VMP data|VMP LOG' && mods.every(m => m.date === '12/17/26'), 'modules and dates');
  const p = IO.Mpr.parse(file);
  ok(p.header.join('|') === 'mode|time/s|control/V|Ewe/V|I/mA', 'columns from the codes: ' + p.header.join('|'));
  ok(p.rows.length === R.length && p.rows[5][0] === 2, 'record count and flag bits');
  ok(p.rows.every((r, j) => r[1] === R[j].t && r[3] === Math.fround(R[j].E) && r[4] === Math.fround(R[j].I)), 'f8 time exact, f4 values to single precision');
  ok(p.meta.technique === 'Cyclic Voltammetry' && p.meta.start === start, 'technique from the control sweep, start from the log OLE date');
  const o = await IO.readInstrumentFile('cv.mpr', file);
  const t = o.tables[0];
  ok(t.tab.format === 'BioLogic EC-Lab (.mpr)' && t.tab.names.E === 'Ewe/V' && t.tab.names.I === 'I/mA', '.mpr through the instrument table');
  ok(t.datasets.length === 1 && t.datasets[0].sr === 100 && Math.abs(t.datasets[0].Iraw[10] - 1) < 1e-6, '.mpr CV at 100 mV/s in mA');
  // no control column and no current: the technique comes from the settings text
  const ca = mprFile({ ids: [4, 6, 8], rows: Array.from({ length: 30 }, (_, j) => [j, 0.2, 0]), setText: 'Chronoamperometry' });
  ok(IO.Mpr.parse(ca).meta.technique === 'Chronoamperometry', 'technique from the settings text when the columns do not tell');
  const bad = file.slice(); bad[0] = 0x58;
  await throwsAsync(() => IO.readInstrumentFile('x.mpr', bad), /not a BioLogic EC-Lab \.mpr/, 'wrong magic refused');
}

/* ---------- review fixes (docs/REVIEW-BACKLOG.md on branch work/lib-review-backlog @ 1038bb4c, PR #32 reviews): each case as the reviewers wrote it ---------- */
{
  const rows = Array.from({ length: 41 }, (_, k) => [+(k * 0.1).toFixed(1), +(k <= 20 ? k * 0.01 : (40 - k) * 0.01).toFixed(2), k <= 20 ? 1 : -1]);
  const txt = (h, data, pre = '') => pre + h + '\n' + data.map(r => r.join('\t')).join('\n');
  const H = 'Time (s)\tPotential (V)\tCurrent (mA)';
  const one = async (name, text, mode) => { const o = await IO.readInstrumentFile(name, text, { mode }); return { o, t: o.tables[0], d: o.tables[0] && o.tables[0].datasets && o.tables[0].datasets[0] }; };
  let r = await one('control.txt', txt(H, rows));
  ok(r.d.E.length === 41 && r.d.sr === 100 && r.d.unit.label === 'mA', 'control file: 41 points, 100 mV/s, mA');
  // IO-H1: a row with blank potential and current in the middle no longer cuts the file; the row is reported
  const gap = rows.map((x, i) => (i === 15 ? [x[0], '', ''] : x));
  r = await one('gap.txt', txt(H, gap));
  ok(r.t.tab.n === 40 && r.d.E.length === 40 && Math.abs(r.d.E[39] - 0) < 1e-12, 'IO-H1 gap: 40 rows kept, reverse sweep present');
  ok(r.o.messages.some(m => m.kind === 'warn' && /1 row without a number .*\(data row 16\)/.test(m.text)), 'IO-H1 gap reported with its row');
  r = await one('gap.mpt', txt('time/s\tEwe/V\t<I>/mA', gap, 'EC-Lab ASCII FILE\nNb header lines : 4\nCyclic Voltammetry\n'));
  ok(r.t.tab.n === 40 && r.o.messages.some(m => m.kind === 'warn' && /left out/.test(m.text)), 'IO-H1 gap in an EC-Lab .mpt');
  r = await one('nan.txt', txt(H, rows.map((x, i) => (i === 15 ? [x[0], 'NaN', 'NaN'] : x))));
  ok(r.t.tab.n === 40, 'IO-H1 NaN text cells in the middle');
  // IO-L1: a blank current alone is reported too
  r = await one('blankI.txt', txt(H, rows.map((x, i) => (i === 15 ? [x[0], x[1], ''] : x))));
  ok(r.t.tab.n === 40 && r.o.messages.some(m => m.kind === 'warn' && /data row 16\)/.test(m.text)), 'IO-L1 dropped row reported');
  // a footer after the data still ends the table
  r = await one('footer.txt', txt(H, rows) + '\nEnd of file\nOperator\tsomeone\n');
  ok(r.t.tab.n === 41 && !r.o.messages.some(m => m.kind === 'warn'), 'footer lines end the table without a warning');
  // IO-H2: prefixes; an unknown unit is refused
  r = await one('pico.txt', txt('Time (s)\tPotential (V)\tCurrent (pA)', rows));
  near(r.t.tab.cols.I[0], 1e-12, 1e-24, 'IO-H2 pA read as 1e-12 A');
  r = await one('microvolt.txt', txt('Time (s)\tPotential (µV)\tCurrent (mA)', rows.map(([t, e, i]) => [t, e * 1e6, i])));
  near(r.t.tab.cols.E[1], 0.01, 1e-12, 'IO-H2 µV read in V'); ok(r.d.sr === 100, 'IO-H2 µV scan rate 100 mV/s: ' + r.d.sr);
  r = await one('nano.txt', txt('Time (s)\tPotential (mV)\tCurrent (nA)', rows.map(([t, e, i]) => [t, (e * 1e3).toExponential(3), i])));
  near(r.t.tab.cols.E[1], 0.01, 1e-12, 'mV in scientific notation'); near(r.t.tab.cols.I[0], 1e-9, 1e-21, 'nA');
  for (const h of ['Current (mmA)', 'Current (MA)']) {
    r = await one('unknown.txt', txt(`Time (s)\tPotential (V)\t${h}`, rows));
    ok(r.t && r.t.error && /unit of Current/.test(r.t.error) && r.o.messages.some(m => m.kind === 'crit') && !r.o.plain.length, `IO-H2 unknown unit refused: ${h}`);
  }
  r = await one('mins.txt', txt('Time (min)\tPotential (V)\tCurrent (mA)', rows.map(([t, e, i]) => [t / 60, e, i])));
  ok(r.d.sr === 100, 'min header');
  // IO-H3: impedance tables are refused in both modes, never read as E/I pairs
  const z = Array.from({ length: 25 }, (_, k) => [1000 * 10 ** (-k / 5), 10 + k, 25 - k]);
  for (const mode of ['cv', 'gcd']) {
    r = await one('eis.mpt', txt('freq/Hz\tRe(Z)/Ohm\t-Im(Z)/Ohm', z, 'EC-Lab ASCII FILE\nNb header lines : 4\nPotentio Electrochemical Impedance Spectroscopy\n'), mode);
    ok(!r.o.plain.length && r.o.messages.some(m => m.kind === 'crit' && /impedance \(EIS\) file/.test(m.text)), 'IO-H3 EC-Lab EIS refused ' + mode);
    r = await one('eis.txt', txt('Frequency (Hz)\tRe(Z) (Ohm)\tIm(Z) (Ohm)', z), mode);
    ok(!r.o.plain.length && r.o.messages.some(m => m.kind === 'crit' && /impedance/.test(m.text)), 'IO-H3 generic EIS refused ' + mode);
    r = await one('eis.csv', ["Freq/Hz,Z'/ohm,Z''/ohm", ...z.map(x => x.join(','))].join('\n'), mode);
    ok(!r.o.plain.length && r.o.messages.some(m => m.kind === 'crit'), 'IO-H3 CHI-style EIS refused ' + mode);
  }
  // IO-M1: clock times under an (h) header are seconds already
  r = await one('clock.txt', txt('Time (h)\tPotential (V)\tCurrent (mA)', rows.map(([t, e, i], k) => ['00:00:' + String(k).padStart(2, '0'), e, i])));
  ok(r.t.tab.cols.t[1] === 1 && r.d.sr === 10, 'IO-M1 hh:mm:ss under (h): 1 s, 10 mV/s: ' + r.d.sr);
  r = await one('hours.txt', txt('Time (h)\tPotential (V)\tCurrent (mA)', rows.map(([t, e, i]) => [t / 3600, e, i])));
  ok(r.d.sr === 100, 'numeric hours still scaled by 3600');
  // IO-M2: every field quoted, an escaped quote in a metadata line, CRLF and BOM
  const q = c => '"' + c + '"';
  const csv = '\uFEFF"Sample ""A"", run 1"\r\n' + [['Time (s)', 'Potential (V)', 'Current (mA)'], ...rows].map(x => x.map(q).join(',')).join('\r\n');
  r = await one('quoted.csv', csv);
  ok(r.t && r.t.tab.n === 41 && r.d.sr === 100 && r.d.unit.label === 'mA', 'IO-M2 all-quoted CSV read with roles and units');
  r = await one('quotedhead.csv', [['Time (s)', 'Potential (V)', 'Current (mA)'].map(q).join(','), ...rows.map(x => x.join(','))].join('\n'));
  ok(r.t && r.t.tab.n === 41 && r.d.sr === 100, 'IO-M2 quoted header with plain numbers keeps roles');
}
{
  // IO-H4: a .mpr cut by k records reads the n0 - k records present (no made-up zero rows) and says so
  const rows = R.map(r => [2, r.t, r.E, r.E, r.I]), ids = [1, 4, 19, 6, 8], Rb = 21;
  for (const start of [100, 405, 406]) {
    const full = mprFile({ ids, rows, start });
    ok(IO.Mpr.parse(full).rows.length === rows.length && !IO.Mpr.parse(full).meta.note, `complete .mpr at ${start}: no note`);
    for (const k of [1, 2, 4]) {
      const cut = full.slice(0, full.length - k * Rb), p = IO.Mpr.parse(cut);
      ok(p.rows.length === rows.length - k && p.rows[0][1] === rows[0][1] && p.rows.at(-1)[1] === rows[rows.length - k - 1][1], `IO-H4 cut by ${k} at ${start}: first and last real points`);
      ok(!p.rows.some(x => x.every(v => v === 0)) && /incomplete: it holds \d+ of the \d+ points/.test(p.meta.note), `IO-H4 cut by ${k} at ${start}: no zero row, note`);
    }
    const mid = full.slice(0, full.length - 2 * Rb - 7), pm = IO.Mpr.parse(mid);
    ok(pm.rows.length === rows.length - 3 && /last record is cut/.test(pm.meta.note), `IO-H4 cut inside a record at ${start}`);
  }
  const o = await IO.readInstrumentFile('cut.mpr', mprFile({ ids, rows }).slice(0, -2 * Rb));
  ok(o.messages.some(m => m.kind === 'warn' && /incomplete/.test(m.text)), 'IO-H4 the reader shows the note as a warning');
}

/* ---------- fix round 3: the #43 review (Codex) counterexamples ---------- */
{
  // #43 finding 1: a version 3 data module (EC-Lab 11.50 and later: 65-byte module header, u16 codes, records at 406)
  // cut at its end; the start 100 in the zero padding must not win and read 18 zero rows as points
  const v3 = lost => {
    const n = 101, b = new Uint8Array(52 + 65 + 406 + n * 17), dv = new DataView(b.buffer);
    const put = (o, t) => t.split('').forEach((ch, i) => { b[o + i] = ch.charCodeAt(0); });
    put(0, 'BIO-LOGIC MODULAR FILE\x1a'); put(52, 'MODULE' + 'VMP data'.padEnd(10) + 'data'.padEnd(25));
    dv.setUint32(93, 4294967295, true); dv.setUint32(97, 406 + n * 17, true); dv.setUint32(101, 3, true); dv.setUint32(105, 11, true);
    put(109, '01/01/26'); dv.setUint32(117, n, true); b.set([4, 1, 0, 4, 0, 6, 0, 8, 0], 121);
    for (let i = 0; i < n; i++) { const q = 523 + i * 17; b[q] = 1; dv.setFloat64(q + 1, 500 + i, true); dv.setFloat32(q + 9, 0.02 * i, true); dv.setFloat32(q + 13, 3, true); }
    return b.slice(0, b.length - lost);
  };
  for (const [lost, n] of [[0, 101], [17, 100], [18, 99], [306, 83], [307, 82], [340, 81]]) {
    const p = IO.Mpr.parse(v3(lost));
    ok(p.rows.length === n && p.rows[0][1] === 500 && p.rows.at(-1)[1] === 500 + n - 1 && !p.rows.some(r => r[1] === 0), `#43-1 v3 .mpr cut by ${lost} bytes: ${p.rows.length} real points`);
    ok(lost ? /incomplete: it holds \d+ of the 101 points/.test(p.meta.note) : !p.meta.note, `#43-1 v3 cut by ${lost}: note`);
  }
}
{
  // #43 finding 2: runs of incomplete rows, a last incomplete row, the whole unit token, typographic impedance headers
  const read = async (h, a) => { const d = await IO.readInstrumentFile('series.csv', enc([h, ...a].map(r => r.join(',')).join('\n'))); return { d, tab: d.tables[0] && d.tables[0].tab }; };
  const base = () => Array.from({ length: 41 }, (_, i) => [i, (20 - Math.abs(20 - i)) * 10000, 3]);
  const H = ['Time (s)', 'Potential (µV)', 'Current (mA)'];
  for (const gaps of [[12], [12, 13], [1], [40], [39, 40], [10, 11, 12, 13, 14, 15, 16, 17, 18, 19]]) {
    const a = base(); for (const i of gaps) { a[i][1] = ''; a[i][2] = ''; }
    const { d, tab } = await read(H, a);
    ok(tab && tab.n === 41 - gaps.length && JSON.stringify(tab.dropped) === JSON.stringify(gaps) && d.messages.some(m => m.kind === 'warn' && /left out/.test(m.text)), `#43-2 rows ${gaps} without E and I: ${tab && tab.n} kept, dropped ${tab && tab.dropped}`);
  }
  for (const u of ['10^-6 A', 'A2', 'pA DC', 'pA/Hz', 'µA rms', 'a.u.']) {
    const { d, tab } = await read(['Time (s)', 'Potential (µV)', `Current (${u})`], base());
    ok(tab && tab.unitError && !d.plain.length && d.messages.some(m => m.kind === 'crit'), `#43-2 unit token refused: ${u}`);
  }
  let r = await read(['Time (s)', 'Potential (V)', 'Current pA'], base());
  near(r.tab.cols.I[0], 3e-12, 1e-24, '#43-2 bare "Current pA" read as pA');
  r = await read(['Time (s)', 'Potential (V vs Ag/AgCl)', 'Current (mA)'], base());
  ok(r.tab && r.tab.cols.E[1] === 10000 && !r.tab.unitError, '#43-2 a reference electrode after "vs" is not part of the unit');
  for (const h of [['Frequency (Hz)', 'Z′ (Ω)', '−Z″ (Ω)'], ['Frequency (Hz)', 'Z’ (Ω)', '–Z” (Ω)']]) {
    r = await read(h, base());
    ok(!r.d.plain.length && !r.d.tables.length && r.d.messages.some(m => m.kind === 'crit' && /impedance/.test(m.text)), `#43-2 impedance header refused: ${h.join(' ')}`);
  }
}

/* ---------- workbook writer and CSV ---------- */
{
  const x = await IO.writeXlsx([{ name: 'CV 1', rows: [['E (V)', 'I (mA)'], [0.1, 1.5], [0.2, -2e-7], ['note & <x>', null]] }, { name: 'Info', rows: [['a']] }]);
  ok(x[0] === 0x50 && x[1] === 0x4b && x[2] === 3 && x[3] === 4, 'zip local header');
  const s = new TextDecoder('latin1').decode(x);
  ok(['[Content_Types].xml', 'xl/workbook.xml', 'xl/worksheets/sheet1.xml', 'xl/worksheets/sheet2.xml'].every(f => s.includes(f)), 'workbook parts');
  // IO-L2: sheet names made unique after the clean-up (Excel refuses duplicates), quotes at the ends and History avoided
  const long = 'A'.repeat(31);
  const y = await IO.writeXlsx(['CV', 'cv', '1/2', '1:2', long + 'x', long + 'y', "'q'", 'History'].map(name => ({ name, rows: [[1]] })));
  const names = [...new TextDecoder('latin1').decode(y).matchAll(/<sheet name="([^"]*)"/g)].map(m => m[1]);
  ok(JSON.stringify(names) === JSON.stringify(['CV', 'cv~2', '1_2', '1_2~2', long, 'A'.repeat(29) + '~2', 'q', 'History_']), 'IO-L2 sheet names: ' + names.join('|'));
  ok(new Set(names.map(x => x.toLowerCase())).size === names.length && names.every(x => x.length <= 31), 'IO-L2 unique, at most 31 characters');
  ok(IO.toCsv({ rows: [['E', 'I'], [0.5, 1.25]] }, ';') === '\uFEFFE;I\r\n0,5;1,25\r\n', 'CSV with BOM, CRLF and decimal comma for ;');
  ok(IO.toCsv({ rows: [['E', 'I'], [0.5, 1.25]] }, ',') === '\uFEFFE,I\r\n0.5,1.25\r\n', 'CSV with decimal point for ,');
}

// last, so that a test run with one patch removed reaches the behaviour checks first
ok(JSON.stringify(patchIds(tool)) === JSON.stringify(['IO-H2', 'IO-M2', 'IO-M2b', 'IO-H1', 'IO-H1b', 'IO-H2b', 'IO-M1', 'IO-L1', 'IO-H4f', 'IO-H4', 'IO-H4b', 'IO-H4e', 'IO-H4c', 'IO-H4d', 'IO-L2']), 'recorded patches: ' + patchIds(tool).join(' '));
console.log(`ok instrument-io: ${n} checks`);
