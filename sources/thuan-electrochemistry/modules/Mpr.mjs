const Mpr = (() => {
  'use strict';
  const SIZE = { f4: 4, f8: 8, u1: 1, u2: 2, u4: 4 };
  const COLS = {};
  const def = (type, list) => list.forEach(([id, name]) => { COLS[id] = [name, type]; });
  def('f8', [[4, 'time/s'], [7, 'dQ/mA.h'], [11, 'I/mA'], [13, '(Q-Qo)/mA.h'], [23, 'dQ/mA.h'], [24, 'cycle number'], [74, '|Energy|/W.h'],
    [123, 'Energy charge/W.h'], [124, 'Energy discharge/W.h'], [125, 'Capacitance charge/µF'], [126, 'Capacitance discharge/µF'],
    [211, 'Q charge/discharge/mA.h'], [438, 'step time/s'], [467, 'Q charge/discharge/mA.h'], [498, 'Q charge/mA.h'], [499, 'Q discharge/mA.h'],
    [500, 'step time/s'], [501, 'Efficiency/%'], [502, 'Capacity/mA.h']]);
  def('f4', [[5, 'control/V/mA'], [6, 'Ewe/V'], [8, 'I/mA'], [9, 'Ece/V'], [16, 'Analog IN 1/V'], [17, 'Analog IN 2/V'], [19, 'control/V'],
    [20, 'control/mA'], [26, 'Rapp/Ohm'], [27, 'Ewe-Ece/V'], [32, 'freq/Hz'], [33, '|Ewe|/V'], [34, '|I|/A'], [35, 'Phase(Z)/deg'], [36, '|Z|/Ohm'],
    [37, 'Re(Z)/Ohm'], [38, '-Im(Z)/Ohm'], [69, 'R/Ohm'], [70, 'P/W'], [75, 'Analog OUT/V'], [76, '<I>/mA'], [77, '<Ewe>/V'], [78, 'Cs-2/µF-2'],
    [96, '|Ece|/V'], [98, 'Phase(Zce)/deg'], [99, '|Zce|/Ohm'], [100, 'Re(Zce)/Ohm'], [101, '-Im(Zce)/Ohm'], [163, '|Estack|/V'], [168, 'Rcmp/Ohm'],
    [169, 'Cs/µF'], [172, 'Cp/µF'], [173, 'Cp-2/µF-2'], [174, '<Ewe>/V'], [178, '(Q-Qo)/C'], [179, 'dQ/C'], [217, 'THD Ewe/%'], [218, 'THD I/%'],
    [220, 'NSD Ewe/%'], [221, 'NSD I/%'], [223, 'NSR Ewe/%'], [224, 'NSR I/%'], [241, '|E1|/V'], [242, '|E2|/V'], [271, 'Phase(Z1)/deg'],
    [272, 'Phase(Z2)/deg'], [301, '|Z1|/Ohm'], [302, '|Z2|/Ohm'], [331, 'Re(Z1)/Ohm'], [332, 'Re(Z2)/Ohm'], [361, '-Im(Z1)/Ohm'], [362, '-Im(Z2)/Ohm'],
    [391, '<E1>/V'], [392, '<E2>/V'], [422, 'Phase(Zstack)/deg'], [423, '|Zstack|/Ohm'], [424, 'Re(Zstack)/Ohm'], [425, '-Im(Zstack)/Ohm'],
    [426, '<Estack>/V'], [430, 'Phase(Zwe-ce)/deg'], [431, '|Zwe-ce|/Ohm'], [432, 'Re(Zwe-ce)/Ohm'], [433, '-Im(Zwe-ce)/Ohm'], [434, '(Q-Qo)/C'],
    [435, 'dQ/C'], [441, '<Ecv>/V'], [462, 'Temperature/°C'], [471, '<Ece>/V'], [473, 'THD Ewe/%'], [474, 'THD I/%'], [476, 'NSD Ewe/%'],
    [477, 'NSD I/%'], [479, 'NSR Ewe/%'], [480, 'NSR I/%'], [505, 'Rdc/Ohm']]);
  for (let h = 2; h <= 7; h++) { COLS[228 + h] = [`|Ewe h${h}|/V`, 'f4']; COLS[484 + h] = [`|Ewe h${h}|/V`, 'f4']; COLS[490 + h] = [`|I h${h}|/A`, 'f4']; }
  for (let h = 2; h <= 6; h++) COLS[234 + h] = [`|I h${h}|/A`, 'f4'];
  def('u2', [[39, 'I Range'], [131, 'Ns']]);
  def('u4', [[212, 'half cycle'], [213, 'z cycle'], [468, 'half cycle'], [469, 'z cycle']]);
  def('u1', [[509, 'Acir/Dcir Control']]);
  const FLAGS = { 1: ['mode', 0x03], 2: ['ox/red', 0x04], 3: ['error', 0x08], 21: ['control changes', 0x10], 31: ['Ns changes', 0x20], 65: ['counter inc.', 0x80] };
  const TECH = ['Potentio Electrochemical Impedance Spectroscopy', 'Galvano Electrochemical Impedance Spectroscopy', 'Cyclic Voltammetry',
    'Linear Sweep Voltammetry', 'Linear Polarization', 'Open Circuit Voltage', 'Chronoamperometry', 'Chronopotentiometry', 'Galvanostatic Cycling'];

  const txt = (u8, a, b) => { let s = ''; for (let i = a; i < b && i < u8.length; i++) s += String.fromCharCode(u8[i]); return s; };
  const isMod = (u8, p) => p >= 0 && p + 6 <= u8.length && u8[p] === 77 && txt(u8, p, p + 6) === 'MODULE';
  const nextMod = (u8, from) => { for (let p = from; p + 6 <= u8.length; p++) if (u8[p] === 77 && isMod(u8, p)) return p; return -1; };
  const DATE = /^(\d{2})[/.\-](\d{2})[/.\-](\d{2})$/;
  const isMpr = u8 => txt(u8, 0, 22) === 'BIO-LOGIC MODULAR FILE';

  /* the modules: { name, a, b (data from a to b), ver, date } */
  function modules(u8) {
    const N = u8.length, dv = new DataView(u8.buffer, u8.byteOffset, N), out = [];
    let p = nextMod(u8, 0);
    while (isMod(u8, p)) {
      // the header before EC-Lab 11.50: length, version, date (51 bytes); after: maximum length, length, version, ?, date (59)
      const cand = [[57, 41, 45, 49], [65, 45, 49, 57]].map(([hdr, lo, vo, dO]) => {
        if (p + hdr > N) return null;
        const a = p + hdr, L = dv.getUint32(p + lo, true), b = a + L;
        return { a, b, ver: dv.getUint32(p + vo, true), date: txt(u8, p + dO, p + dO + 8), fits: b <= N && (b === N || isMod(u8, b)) };
      }).filter(Boolean);
      let m = cand.find(c => c.fits);
      if (!m) {                                    // the length does not lead to the next module: end at its marker
        const nx = nextMod(u8, p + 6);
        m = cand.find(c => DATE.test(c.date)) || cand[0];
        if (!m) break;
        m = { ...m, b: nx < 0 ? N : nx };
        if (m.b < m.a) break;
      }
      out.push({ name: txt(u8, p + 6, p + 16).replace(/\0/g, '').trim(), a: m.a, b: m.b, ver: m.ver, date: m.date });
      p = m.b;
    }
    return out;
  }

  /* the columns of one record: flags (one byte, at the first flag code) and the coded columns, unknown codes sized later */
  function itemsOf(ids) {
    const items = [], seen = {};
    let flags = null;
    for (const id of ids) {
      if (FLAGS[id]) { if (!flags) { flags = { kind: 'flags', list: [] }; items.push(flags); } flags.list.push(FLAGS[id]); continue; }
      const c = COLS[id], base = c ? c[0] : `column ${id}`;
      seen[base] = (seen[base] || 0) + 1;
      items.push({ kind: 'col', id, name: seen[base] > 1 ? `${base} ${seen[base]}` : base, type: c ? c[1] : null });
    }
    return items;
  }
  const sizeOf = it => (it.kind === 'flags' ? 1 : SIZE[it.type] || 0);
  function decode(dv, s, n, R, items) {
    const cols = [];
    let off = 0;
    for (const it of items) {
      if (it.kind === 'flags') {
        const raw = new Uint8Array(n);
        for (let j = 0; j < n; j++) raw[j] = dv.getUint8(s + j * R + off);
        it.list.forEach(([name, mask]) => { const sh = Math.log2(mask & -mask), d = new Float64Array(n); for (let j = 0; j < n; j++) d[j] = (raw[j] & mask) >> sh; cols.push({ name, data: d, float: false }); });
      } else {
        const d = new Float64Array(n), o = s + off;
        const get = { f4: q => dv.getFloat32(q, true), f8: q => dv.getFloat64(q, true), u1: q => dv.getUint8(q), u2: q => dv.getUint16(q, true), u4: q => dv.getUint32(q, true) }[it.type];
        for (let j = 0; j < n; j++) d[j] = get(o + j * R);
        cols.push({ name: it.name, data: d, float: it.type[0] === 'f' });
      }
      off += sizeOf(it);
    }
    return cols;
  }
  /* the checks of a decoded table: a time that never runs backwards, frequencies above zero, numbers everywhere */
  function sane(cols) {
    const t = cols.find(c => c.name === 'time/s');
    if (t) {
      const d = t.data;
      if (!(Math.abs(d[0]) < 1e9)) return false;
      for (let j = 1; j < d.length; j++) if (!(d[j] >= d[j - 1] - 1e-9 * Math.abs(d[j - 1])) || !(d[j] < 1e9)) return false;
    }
    const f = cols.find(c => c.name === 'freq/Hz');
    if (f && f.data.some(v => !(v > 0 && v < 1e9))) return false;
    let bad = 0, tot = 0;
    for (const c of cols) if (c.float) for (const v of c.data) { tot++; if (!(Math.abs(v) < 1e15)) bad++; }
    return bad <= tot * 0.01;
  }
  /* the measured points of a data module */
  function dataOf(u8, m) {
    const L = m.b - m.a, dv = new DataView(u8.buffer, u8.byteOffset + m.a, L);
    if (L < 6) throw new Error('the data module is empty');
    const n0 = dv.getUint32(0, true);
    if (!n0) throw new Error('the file holds no measured point');
    let best = null, unknownIds = null, allKnown = false;
    // [where the codes start, their width]: u8 count and u8 codes; u8 count and u16 codes; u16 count and u16 codes
    for (const [o, w] of [[5, 1], [5, 2], [6, 2]]) {
      const nc = o === 6 ? dv.getUint16(4, true) : dv.getUint8(4), h = o + w * nc;
      if (!nc || h > L) continue;
      const ids = [];
      for (let k = 0; k < nc; k++) ids.push(w === 1 ? dv.getUint8(o + k) : dv.getUint16(o + 2 * k, true));
      const items = itemsOf(ids), unk = items.filter(x => x.kind === 'col' && !x.type), known = items.reduce((s, x) => s + sizeOf(x), 0);
      if (unk.length && (!unknownIds || unk.length < unknownIds.length)) unknownIds = unk.map(x => x.id);
      if (!unk.length) allKnown = true;
      const cands = [];
      const KNOWN = [1007, 406, 405, 100];
      if (!unk.length && known > 0) {
        const R = known;
        if (L - n0 * R >= h) cands.push({ s: L - n0 * R, n: n0, R });
        for (const s of KNOWN) if (s >= h && s < L) {
          if (s + n0 * R <= L) cands.push({ s, n: n0, R });
          const n1 = Math.floor((L - s) / R);
          if (n1 > 0 && n1 !== n0 && (L - s) % R === 0) cands.push({ s, n: n1, R });
        }
      } else if (unk.length === 1) {
        // one code that is not in the list: its width is what is left of the record, at a known start of the records
        for (const s of KNOWN) if (s >= h && s < L && (L - s) % n0 === 0) {
          const R = (L - s) / n0, x = R - known;
          if ([1, 2, 4, 8].includes(x)) cands.push({ s, n: n0, R, unkType: { 1: 'u1', 2: 'u2', 4: 'f4', 8: 'f8' }[x] });
        }
      }
      for (const c of cands) {
        const its = items.map(x => (x.kind === 'col' && !x.type ? { ...x, type: c.unkType } : x));
        if (its.some(x => x.kind === 'col' && !x.type)) continue;
        let zero = true;
        for (let q = h; q < c.s - 1; q++) if (u8[m.a + q] !== 0) { zero = false; break; }
        const score = (c.s + c.n * c.R === L ? 2 : 0) + (zero ? 2 : 0) + (KNOWN.includes(c.s) ? 1 : 0) + (c.n === n0 ? 1 : 0);
        if (best && best.score >= score) continue;
        const cols = decode(dv, c.s, c.n, c.R, its);
        if (sane(cols)) best = { ...c, w, o, ids, cols, score, guessed: c.unkType ? unk[0].id : null };
      }
    }
    if (!best) {
      if (!allKnown && unknownIds && unknownIds.length) throw new Error(`the .mpr file has column codes this page does not know (${unknownIds.join(', ')})`);
      throw new Error('the layout of this .mpr file was not recognised (perhaps a newer EC-Lab version)');
    }
    return best;
  }
  /* the start of the acquisition: an OLE date (days since 30 Dec 1899) in the log module, on the day the module was written */
  const ole2ms = v => Math.round((v - 25569) * 864e5);
  function startOf(u8, mods) {
    const log = mods.find(m => /^VMP LOG/i.test(m.name));
    if (!log) return null;
    const L = log.b - log.a, dv = new DataView(u8.buffer, u8.byteOffset + log.a, L);
    const dm = DATE.exec(log.date.trim()), days = [];
    if (dm) for (const [mo, d] of [[+dm[1], +dm[2]], [+dm[2], +dm[1]]]) if (mo >= 1 && mo <= 12 && d >= 1 && d <= 31) days.push(Date.UTC(2000 + +dm[3], mo - 1, d) / 864e5 + 25569);
    const ok = v => Number.isFinite(v) && v > 36526 && v < 73051 && (!days.length || days.some(d => Math.abs(Math.floor(v) - d) <= 1));
    for (const o of [465, 469, 473, 585]) if (o + 8 <= L) { const v = dv.getFloat64(o, true); if (ok(v)) return ole2ms(v); }
    if (days.length) for (let o = 0; o + 8 <= L; o++) { const v = dv.getFloat64(o, true); if (ok(v) && v % 1 !== 0) return ole2ms(v); }
    return null;
  }
  /* the technique, from the columns (impedance, a swept control potential, galvanostatic cycling, a constant current or
     potential, no current), else from the settings */
  function techniqueOf(u8, mods, cols) {
    const col = nm => cols.find(c => c.name === nm);
    if (col('freq/Hz')) return 'Potentio Electrochemical Impedance Spectroscopy';
    const span = d => { let lo = Infinity, hi = -Infinity; for (const v of d) { if (v < lo) lo = v; if (v > hi) hi = v; } return hi - lo; };
    // a reversal: the potential turns back by more than a quarter of its span
    const turns = d => {
      const w = span(d);
      let ext = d[0], dir = 0;
      for (const v of d) {
        const x = v - ext;
        if (!dir) { if (Math.abs(x) > 0.005) { dir = Math.sign(x); ext = v; } continue; }
        if (Math.sign(x) === dir) ext = v; else if (Math.abs(x) > w / 4) return true;
      }
      return false;
    };
    const sweep = d => (turns(d) ? 'Cyclic Voltammetry' : 'Linear Sweep Voltammetry');
    const ctl = col('control/V');
    if (ctl && ctl.data.length > 8 && span(ctl.data) > 0.02) return sweep(ctl.data);
    // galvanostatic cycling (half cycles, charge and discharge capacities), then a constant current or a constant potential
    if (cols.some(c => /^(half cycle|Q charge\/discharge\/mA\.h|Q charge\/mA\.h|Capacity\/mA\.h|Energy charge\/W\.h)$/.test(c.name))) return 'Galvanostatic Cycling with Potential Limitation';
    const I = cols.find(c => /^(<I>|I)\/mA$/.test(c.name)), flows = !!I && I.data.some(v => v !== 0);
    if (flows && col('control/mA')) return 'Chronopotentiometry';
    if (flows && ctl) return 'Chronoamperometry';
    // no control column: a potential that moves at a steady rate while a current flows is a sweep
    const E = col('Ewe/V') || col('<Ewe>/V');
    if (flows && E && E.data.length > 20 && span(E.data) > 0.02) {
      const st = [];
      for (let j = 1; j < E.data.length; j++) st.push(Math.abs(E.data[j] - E.data[j - 1]));
      const m = st.slice().sort((x, y) => x - y)[st.length >> 1];
      if (m > 0 && st.filter(v => Math.abs(v - m) < 0.25 * m).length >= 0.8 * st.length) return sweep(E.data);
    }
    const set = mods.find(m => /^VMP Set/i.test(m.name));
    if (set) { const s = txt(u8, set.a, Math.min(set.b, set.a + 8192)), k = TECH.find(nm => s.includes(nm)); if (k) return k; }
    return !flows ? 'Open Circuit Voltage' : '';
  }
  /* the table of a .mpr file, as the text reader returns it: { format, header, rows, units, meta: { sr, technique, start, note } } */
  function parse(buf) {
    const u8 = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
    if (!isMpr(u8)) throw new Error('this is not a BioLogic EC-Lab .mpr file (it does not start with “BIO-LOGIC MODULAR FILE”)');
    const mods = modules(u8), data = mods.filter(m => /^VMP data/i.test(m.name));
    if (!data.length) throw new Error('the .mpr file holds no data module');
    let D = null, why = null;
    for (const m of data) { try { D = dataOf(u8, m); break; } catch (e) { why = why || e.message; } }
    if (!D) throw new Error(`${why}. In EC-Lab, use “Export as text” and load the .mpt file`);
    const header = D.cols.map(c => c.name), n = D.n, rows = new Array(n);
    for (let j = 0; j < n; j++) { const r = new Array(D.cols.length); for (let k = 0; k < D.cols.length; k++) r[k] = D.cols[k].data[j]; rows[j] = r; }
    const notes = [];
    if (D.guessed !== null) notes.push(`column code ${D.guessed} is not known; its width was read from the file and it is named “column ${D.guessed}”`);
    if (mods.some(m => /^VMP ExtDev/i.test(m.name)) && header.some(h => /^Analog IN/.test(h))) notes.push('the analog inputs are read in volts (the conversion of the external device set in EC-Lab is not applied): give the calibration in step 2');
    return { format: 'BioLogic EC-Lab (.mpr)', header, rows, units: null, meta: { sr: null, technique: techniqueOf(u8, mods, D.cols), start: startOf(u8, mods), note: notes.join('; ') } };
  }
  return { parse, isMpr, modules, COLS, FLAGS };
})();
export { Mpr };
