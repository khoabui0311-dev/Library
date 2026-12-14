const Instr = (() => {
  'use strict';
  const NUM = /^[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+-]?\d+)?$/;
  function num(s) {
    if (typeof s === 'number') return Number.isFinite(s) ? s : NaN;
    if (s === null || s === undefined) return NaN;
    const t = String(s).trim().replace(/[−‒–]/g, '-').replace(/[\s  ]/g, '');
    if (!t || !NUM.test(t)) return NaN;
    return parseFloat(t.replace(',', '.'));
  }
  /* "hh:mm:ss(.sss)", "d-hh:mm:ss", "1 day, 02:03:04" → seconds */
  function hms(s) {
    if (typeof s === 'number') return s;
    const t = String(s || '').trim();
    const m = t.match(/^(?:(\d+)\s*(?:-|d(?:ays?)?,?\s*))?(\d+):(\d{1,2}):(\d{1,2}(?:[.,]\d+)?)$/i);
    if (!m) return NaN;
    return (m[1] ? +m[1] * 86400 : 0) + +m[2] * 3600 + +m[3] * 60 + parseFloat(m[4].replace(',', '.'));
  }
  const low = h => String(h || '').trim().toLowerCase();

  /* ---------- column roles from the header text ---------- */
  // each rule: [role, regex, priority]; the highest priority wins, an excluded header is never used
  const EXCLUDE = /^(control|ece(?:\/|\s|$)|<ece>|ewe-ece|vu|sig|ach|ierange|over|pt|date|date_time|datetime|step_time|step time|record|dq|\(q-qo\)|q charge|q discharge|capacity|energy|power|half cycle|ns|counter|mode|ox\/red|error|i range|freq|re\(|im\(|phase|\|z\|)|density|\/\s*cm|cm\s*[-−⁻]?\s*2|\/\s*g\b/i;
  const RULES = [
    ['t', /^(test[_ ]?time|total[_ ]?time|elapsed[_ ]?time|run[_ ]?time)\b/i, 5],
    ['t', /^(time|t)\s*(\/|\(|\[|$)/i, 4],
    ['t', /^time\b/i, 3],
    ['t', /^(time\/s|t\/s)$/i, 4],
    ['E', /^<?ewe>?\s*(\/|\(|$)/i, 6],
    ['E', /^we\(1\)\.potential/i, 6],
    ['E', /^<?ecell>?\s*(\/|\(|$)/i, 5],
    ['E', /^vf$/i, 6],
    ['E', /^(potential|voltage|cell voltage|working electrode potential)\s*(\/|\(|\[|$)/i, 5],
    ['E', /^(potential|voltage)\b/i, 4],
    ['E', /^(e|u|v|ewe)\s*(\/|\(|\[|vs|$)/i, 3],
    ['E', /^potential applied/i, 1],
    ['I', /^<?i>?\s*(\/|\(|\[)\s*(n|µ|μ|u|m)?a\b/i, 6],
    ['I', /^im$/i, 6],
    ['I', /^we\(1\)\.current/i, 6],
    ['I', /^current\s*(\/|\(|\[|$)/i, 5],
    ['I', /^current\b/i, 4],
    ['I', /^(i|<i>)$/i, 3],
    ['cyc', /^(cycle[ _]?(number|index|id|no\.?)|cycle|scan|cycle_index)$/i, 5],
  ];
  function roleOf(h) {
    const s = low(h).replace(/\s+/g, ' ');
    if (!s || EXCLUDE.test(s)) return null;
    let best = null;
    for (const [role, re, pr] of RULES) if (re.test(s) && (!best || pr > best.pr)) best = { role, pr };
    return best;
  }
  /* unit of a header ("Ewe/V", "Current (mA)", "Test_Time(s)", "I/µA") → factor to s, V or A */
  function unitFactor(role, h, unitRow) {
    const s = String(h || '') + ' ' + String(unitRow || '');
    if (role === 't') {
      if (/(\/|\(|\[)\s*(min|minutes?)\b/i.test(s)) return 60;
      if (/(\/|\(|\[)\s*(h|hr|hours?)\s*[)\]]?/i.test(s)) return 3600;
      if (/(\/|\(|\[)\s*ms\b/i.test(s)) return 1e-3;
      return 1;
    }
    if (role === 'E') return /(\/|\(|\[|\b)\s*mV\b/.test(s) ? 1e-3 : 1;
    if (role === 'I') {
      const m = s.match(/(?:\/|\(|\[|\s|^)\s*(n|µ|μ|u|m|k)?A\b(?!h)/);
      if (!m) return /current\s*\(\s*ma\s*\)|\/ma\b/i.test(s) ? 1e-3 : 1;
      return { n: 1e-9, 'µ': 1e-6, 'μ': 1e-6, u: 1e-6, m: 1e-3, k: 1e3 }[m[1]] || 1;
    }
    return 1;
  }

  /* ---------- text formats ---------- */
  function splitLine(l, sep) { return sep === 'ws' ? l.trim().split(/\s+/) : l.split(sep); }
  function guessSep(lines) {
    const cand = ['\t', ';', ','];
    let best = 'ws', bc = 0;
    for (const sep of cand) {
      let c = 0;
      for (const l of lines) { const p = l.split(sep); if (p.length >= 2 && p.filter(x => Number.isFinite(num(x)) || Number.isFinite(hms(x))).length >= 2) c++; }
      if (c > bc) { bc = c; best = sep; }
    }
    return best;
  }
  /* a numeric table after a header line: rows of strings */
  function tableFrom(lines, hIdx, sep) {
    const header = splitLine(lines[hIdx], sep).map(x => x.trim());
    const rows = [];
    for (let k = hIdx + 1; k < lines.length; k++) {
      const l = lines[k];
      if (!l.trim()) continue;
      const p = splitLine(l, sep);
      if (p.filter(x => Number.isFinite(num(x))).length < 2) { if (rows.length > 5) break; else continue; }
      rows.push(p);
    }
    return { header, rows };
  }
  function scanRateMeta(text) {
    // BioLogic: "dE/dt   20.000" + "dE/dt unit   mV/s"; Gamry: SCANRATE QUANT 100 (mV/s); CH Instruments: Scan Rate (V/s) = 0.1
    let m = text.match(/^\s*dE\/dt\s+([\d.,eE+-]+)/m);
    if (m) {
      const v = num(m[1]), u = (text.match(/^\s*dE\/dt unit\s+(\S+)/m) || [])[1] || 'mV/s';
      if (v > 0) return /^µ|^u/i.test(u) ? v / 1000 : /^V/.test(u) ? v * 1000 : v;
    }
    m = text.match(/^SCANRATE\t[^\t]*\t([\d.,eE+-]+)/m);
    if (m && num(m[1]) > 0) return num(m[1]);
    m = text.match(/Scan Rate \((m?V)\/s\)\s*=\s*([\d.,eE+-]+)/i);
    if (m && num(m[2]) > 0) return m[1].toLowerCase() === 'mv' ? num(m[2]) : num(m[2]) * 1000;
    return null;
  }
  /* start of the acquisition written in the header (ms, UTC clock of the local time written), or null */
  function startOf(head) {
    let m = head.match(/Acquisition started on\s*:\s*(\d{1,2})\/(\d{1,2})\/(\d{4})\s+(\d{1,2}):(\d{2}):(\d{2}(?:[.,]\d+)?)/i);
    if (m) return Date.UTC(+m[3], +m[1] - 1, +m[2], +m[4], +m[5], 0) + parseFloat(m[6].replace(',', '.')) * 1000;
    const d = head.match(/^DATE\tLABEL\t(\d{1,2})\/(\d{1,2})\/(\d{4})/m), t = head.match(/^TIME\tLABEL\t(\d{1,2}):(\d{2}):(\d{2})/m);
    if (d && t) return Date.UTC(+d[3], +d[1] - 1, +d[2], +t[1], +t[2], +t[3]);
    return null;
  }
  /* the numeric table of a text export: { format, header, rows, units, meta } (format null for a plain labelled table) */
  function parse(text, name) {
    const lines = String(text || '').replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n').split('\n');
    if (lines.length < 4) return null;
    const head = lines.slice(0, 120).join('\n');
    // BioLogic EC-Lab .mpt
    if (/EC-Lab ASCII FILE/i.test(lines[0])) {
      const n = +(head.match(/Nb header lines\s*:\s*(\d+)/i) || [])[1];
      const hIdx = n > 0 ? n - 1 : lines.findIndex(l => /time\/s|freq\/hz/i.test(l));
      if (hIdx < 0) return null;
      const t = tableFrom(lines, hIdx, '\t');
      const tech = (lines.slice(1, 8).find(l => /voltammetry|galvanostatic|potentiostatic|chrono|polarization|impedance|cycling|open circuit/i.test(l)) || '').trim();
      return { format: 'BioLogic EC-Lab', header: t.header, rows: t.rows, units: null, meta: { sr: scanRateMeta(head), technique: tech, start: startOf(head) } };
    }
    // Gamry .DTA: CURVE tables (or ZCURVE for impedance): header line, units line, rows starting with a tab
    if (/^EXPLAIN/.test(lines[0]) || /^TAG\t/m.test(head)) {
      const eis = lines.some(l => /^ZCURVE\tTABLE/.test(l));
      const want = eis ? /^ZCURVE\tTABLE/ : /^CURVE\d*\tTABLE/;
      let header = null, units = null;
      const rows = [];
      for (let k = 0; k < lines.length; k++) {
        if (!want.test(lines[k])) continue;
        const hdr = lines[k + 1].split('\t').map(x => x.trim()), un = lines[k + 2].split('\t').map(x => x.trim());
        if (!header) { header = hdr; units = un; }
        for (k = k + 3; k < lines.length && /^\t/.test(lines[k]); k++) rows.push(lines[k].split('\t'));
        k--;
      }
      if (!header) return null;
      const tech = (head.match(/^TAG\t(\S+)/m) || [])[1] || '';
      return { format: 'Gamry', header, rows, units, meta: { sr: scanRateMeta(head), technique: tech, start: startOf(head) } };
    }
    // CH Instruments: "Potential/V, Current/A", "Time/sec, Potential/V" or "Freq/Hz, Z'/ohm, …" after the parameters
    const chi = lines.findIndex((l, k) => k < 200 && /^\s*(Potential\/V|Time\/sec|Freq\/Hz)\s*[,\t]/.test(l));
    if (chi >= 0) {
      const sep = lines[chi].includes('\t') ? '\t' : ',';
      const t = tableFrom(lines, chi, sep);
      const tech = (lines.slice(0, 6).find(l => /voltammetry|chrono|potentiometry|amperometric|polarization|galvanostatic|impedance/i.test(l)) || '').trim();
      return { format: 'CH Instruments', header: t.header.map(h => h.replace(/\/sec\b/, ' (s)')), rows: t.rows, units: null, meta: { sr: scanRateMeta(head), technique: tech, start: null } };
    }
    // any labelled table: the last header line before the numeric block
    const sample = lines.filter(l => l.trim()).slice(0, 400);
    const sep = guessSep(sample.slice(Math.floor(sample.length / 3)));
    let first = -1;
    for (let k = 0; k < Math.min(lines.length, 300); k++) {
      const p = splitLine(lines[k], sep);
      if (p.filter(x => Number.isFinite(num(x))).length >= 2 && lines[k + 1] && splitLine(lines[k + 1], sep).filter(x => Number.isFinite(num(x))).length >= 2) { first = k; break; }
    }
    if (first < 1) return null;
    let hIdx = first - 1;
    while (hIdx > 0 && !lines[hIdx].trim()) hIdx--;
    const t = tableFrom(lines, hIdx, sep);
    return { format: null, header: t.header, rows: t.rows, units: null, meta: { sr: scanRateMeta(head), technique: '', start: null } };
  }
  function fromText(text, name) {
    const p = parse(text, name);
    return p ? build(p.format, p.header, p.rows, p.units, p.meta) : null;
  }
  /* spreadsheet sheet (rows of cells): the labelled table, { skip } for summary sheets, or null */
  function parseRows(rows, sheetName) {
    if (!rows || rows.length < 4) return null;
    if (/^(info|global|statistic|stat|summary|step|cycle|log|test information)/i.test(String(sheetName || '').trim())) return { skip: true };
    let first = -1;
    for (let k = 0; k < Math.min(rows.length, 300); k++) {
      const r = rows[k] || [], r2 = rows[k + 1] || [];
      if (r.filter(c => Number.isFinite(num(c))).length >= 2 && r2.filter(c => Number.isFinite(num(c))).length >= 2) { first = k; break; }
    }
    if (first < 1) return null;
    const header = (rows[first - 1] || []).map(c => (c === null || c === undefined ? '' : String(c).trim()));
    const data = rows.slice(first).filter(r => r && r.filter(c => Number.isFinite(num(c))).length >= 2);
    return { format: null, header, rows: data, units: null, meta: { sr: null, technique: '', start: null } };
  }
  /* a table already split into a header and rows (the BioLogic .mpr reader): the same table as from its text export */
  function fromParsed(p) { return p ? build(p.format, p.header, p.rows, p.units, p.meta) : null; }
  function fromRows(rows, sheetName) {
    const p = parseRows(rows, sheetName);
    return !p || p.skip ? p : build(null, p.header, p.rows, null, p.meta);
  }

  /* ---------- the table: roles, units, numbers ---------- */
  function build(format, header, rows, unitRow, meta) {
    const roles = header.map(h => roleOf(h));
    const pick = role => {
      let best = -1;
      roles.forEach((r, k) => { if (r && r.role === role && (best < 0 || r.pr > roles[best].pr)) best = k; });
      return best;
    };
    const iE = pick('E'), iI = pick('I'), iT = pick('t'), iC = pick('cyc');
    // repeated potential headers mean "pairs of columns" (several curves side by side): not an instrument table
    const same = (role, i) => roles.filter(r => r && r.role === role && i >= 0 && r.pr === roles[i].pr).length;
    if (!format && (iE < 0 || same('E', iE) > 1 || same('I', iI) > 1 || same('t', iT) > 1 || (iI < 0 && iT < 0))) return null;
    if (!format && header.length < 3) return null;
    if (iE < 0 && !(format && iT >= 0 && iI >= 0)) return null;     // an instrument file may hold current vs time only (chronoamperometry)
    const col = (k, role) => {
      if (k < 0) return null;
      const f = unitFactor(role, header[k], unitRow ? unitRow[k] : '');
      const out = new Float64Array(rows.length);
      for (let i = 0; i < rows.length; i++) {
        const c = rows[i][k];
        let v = num(c);
        if (!Number.isFinite(v) && role === 't') v = hms(c);
        out[i] = v * f;
      }
      return out;
    };
    const tab = {
      format: format || (header.some(h => /test_time|cycle_index/i.test(h)) ? 'Arbin' : header.some(h => /we\(1\)/i.test(h)) ? 'Autolab NOVA' : header.some(h => /total time|step type|cycle id/i.test(h)) ? 'Neware' : header.some(h => /ewe\/v|<i>\/ma/i.test(h)) ? 'BioLogic EC-Lab' : 'labelled table'),
      header, cols: { t: col(iT, 't'), E: col(iE, 'E'), I: col(iI, 'I'), cyc: col(iC, 'cyc') },
      names: { t: iT >= 0 ? header[iT] : null, E: iE >= 0 ? header[iE] : null, I: iI >= 0 ? header[iI] : null },
      sr: meta.sr || null, technique: meta.technique || '', n: rows.length,
      fI: iI >= 0 ? unitFactor('I', header[iI], unitRow ? unitRow[iI] : '') : 1,   // the file's current unit (kept for display)
    };
    // drop rows without a potential
    const keep = [];
    for (let i = 0; i < tab.n; i++) if ((!tab.cols.E || Number.isFinite(tab.cols.E[i])) && (!tab.cols.I || Number.isFinite(tab.cols.I[i])) && (!tab.cols.t || Number.isFinite(tab.cols.t[i]))) keep.push(i);
    if (keep.length < 5) return null;
    if (keep.length < tab.n) for (const k of Object.keys(tab.cols)) if (tab.cols[k]) tab.cols[k] = Float64Array.from(keep, i => tab.cols[k][i]);
    tab.n = keep.length;
    return tab;
  }

  /* ---------- scan rate measured from the time column ---------- */
  const NICE = [0.1, 0.2, 0.5, 1, 2, 2.5, 5, 10, 15, 20, 25, 30, 40, 50, 60, 75, 80, 100, 150, 200, 250, 300, 400, 500, 600, 750, 800, 1000, 1500, 2000, 2500, 3000, 4000, 5000, 10000, 20000, 50000, 100000];
  const snap = v => { for (const n of NICE) if (Math.abs(v - n) / n < 0.03) return n; return +v.toPrecision(3); };
  /* sweeps between turning points: median |dE/dt| of each (mV/s) */
  function sweepRates(t, E) {
    const out = [];
    let a = 0, dir = 0;
    const span = (() => { let lo = Infinity, hi = -Infinity; for (const e of E) { if (e < lo) lo = e; if (e > hi) hi = e; } return hi - lo; })();
    const close = (a0, b0) => {
      if (b0 - a0 < 5) return;
      const r = [];
      for (let k = a0 + 1; k <= b0; k++) { const dt = t[k] - t[k - 1], de = Math.abs(E[k] - E[k - 1]); if (dt > 0 && de > 0) r.push(de / dt); }
      r.sort((x, y) => x - y);
      if (r.length) out.push({ a: a0, b: b0, v: r[r.length >> 1] * 1000, span: Math.abs(E[b0] - E[a0]) });
    };
    let ext = 0;
    for (let k = 1; k < E.length; k++) {
      if (!dir) { if (Math.abs(E[k] - E[0]) > 0.02 * span) { dir = Math.sign(E[k] - E[0]); ext = k; } continue; }
      if ((E[k] - E[ext]) * dir >= 0) ext = k;
      else if (Math.abs(E[ext] - E[k]) > 0.02 * span) { close(a, ext); a = ext; dir = -dir; ext = k; }
    }
    close(a, E.length - 1);
    return out;
  }

  /* ---------- pairs for the analysis ---------- */
  const fmtI = A => { const a = Math.abs(A); return a >= 1 ? [+(A).toPrecision(4), 'A'] : a >= 1e-3 ? [+(A * 1e3).toPrecision(4), 'mA'] : a >= 1e-6 ? [+(A * 1e6).toPrecision(4), 'µA'] : [+(A * 1e9).toPrecision(4), 'nA']; };
  /* CV / LSV: one pair (or one per scan rate when a file holds several), current in the file's own prefix */
  function cvPairs(tab, label) {
    const { E, I, t } = tab.cols;
    if (!I && /open circuit/i.test(tab.technique || '')) return { error: `${label}: this is an open-circuit voltage recording (voltage against time, no current). It is read by the self-discharge part of the flow batteries, the stability of the electrocatalysts and the durability of the electrolyzers; a recording under mechanical load goes to the piezoionic tool.` };
    if (!I) return { error: `${label}: no current column was found (${tab.header.filter(Boolean).slice(0, 8).join(', ')}).` };
    const notes = [];
    let groups = [{ a: 0, b: tab.n - 1, sr: tab.sr }];
    if (t) {
      const all = sweepRates(t, E), full = all.reduce((m, s) => Math.max(m, s.span), 0);
      const sw = all.filter(s => s.span > 0.2 * full);           // a partial sweep or a hold does not set a scan rate
      if (sw.length) {
        // consecutive sweeps at the same rate form one curve; a change of more than 15% starts another
        const gs = [];
        for (const s of sw) {
          const g = gs[gs.length - 1];
          if (g && Math.abs(s.v - g.v) / g.v < 0.15) { g.b = s.b; g.vs.push(s.v); } else gs.push({ a: s.a, b: s.b, v: s.v, vs: [s.v] });
        }
        if (gs.length > 1) { gs[0].a = 0; gs[gs.length - 1].b = tab.n - 1; groups = gs.map(g => ({ a: g.a, b: g.b, sr: snap(g.vs.sort((x, y) => x - y)[g.vs.length >> 1]) })); notes.push(`${label}: ${gs.length} scan rates found in one file (${groups.map(g => g.sr).join(', ')} mV/s); one curve each.`); }
        else {
          const meas = snap(gs[0].vs.sort((x, y) => x - y)[gs[0].vs.length >> 1]);
          if (!tab.sr) { groups[0].sr = meas; notes.push(`${label}: scan rate ${meas} mV/s measured from the time column.`); }
          else if (Math.abs(meas - tab.sr) / tab.sr > 0.1) notes.push(`${label}: the file says ${tab.sr} mV/s but the time column gives ${meas} mV/s; ${tab.sr} mV/s is used.`);
        }
      }
    }
    let amax = 0;
    for (let i = 0; i < tab.n; i++) if (Math.abs(I[i]) > amax) amax = Math.abs(I[i]);
    // the file's own unit (mA in EC-Lab, A in Gamry…), unless amperes would show only small numbers
    const nat = { 1: 'A', 1e-3: 'mA', 1e-6: 'µA', 1e-9: 'nA' }[tab.fI];
    const u = nat && !(nat === 'A' && amax < 1e-2) ? nat : fmtI(amax)[1], f = { A: 1, mA: 1e3, 'µA': 1e6, nA: 1e9 }[u];
    const pairs = groups.map(g => ({
      head: ['E (V)', `I${g.sr ? ` at ${g.sr} mV/s` : ''} (${u})`],
      x: Array.from(E.subarray(g.a, g.b + 1)), y: Array.from(I.subarray(g.a, g.b + 1), v => v * f),
    }));
    return { pairs, notes };
  }
  /* galvanostatic cycling: time and potential, one pair per discharge current (rate tests), measured current kept */
  function gcdPairs(tab, label) {
    const { E, I, t } = tab.cols;
    if (!t) return { error: `${label}: no time column was found (${tab.header.filter(Boolean).slice(0, 8).join(', ')}).` };
    const notes = [];
    if (!I) return { pairs: [{ head: ['t (s)', 'E (V)'], x: Array.from(t, v => v - t[0]), y: Array.from(E), Iarr: null, curA: null }], notes: [`${label}: no current column; enter the current in the table.`] };
    let imax = 0;
    for (let i = 0; i < tab.n; i++) if (Math.abs(I[i]) > imax) imax = Math.abs(I[i]);
    const thr = 0.02 * imax;
    // the sign of the discharge current: the current while the potential falls
    let sp = 0, sn = 0;
    for (let i = 1; i < tab.n; i++) { if (Math.abs(I[i]) < thr) continue; const dv = E[i] - E[i - 1]; if (dv < 0) { if (I[i] > 0) sp++; else sn++; } }
    const sd = sn >= sp ? -1 : 1;
    // constant-current levels of the discharge (the C-rate convention), clustered within 3 %
    const lv = [];
    for (let i = 0; i < tab.n; i++) if (I[i] * sd > thr) lv.push(Math.abs(I[i]));
    lv.sort((a, b) => a - b);
    const levels = [];
    for (const v of lv) { const L = levels[levels.length - 1]; if (L && (v - L.lo) / L.lo < 0.03) { L.n++; L.sum += v; } else levels.push({ lo: v, n: 1, sum: v }); }
    const big = levels.filter(L => L.n >= Math.max(20, 0.02 * lv.length)).map(L => L.sum / L.n);
    const levelOf = v => { let b = -1, bd = Infinity; big.forEach((L, k) => { const d = Math.abs(v - L) / L; if (d < bd) { bd = d; b = k; } }); return bd < 0.05 ? b : -1; };
    // blocks of consecutive cycles at one discharge current; a block starts after the last discharge point of the previous one
    const blocks = [];
    let cur = -1, lastDis = -1, start = 0;
    for (let i = 0; i < tab.n; i++) {
      if (I[i] * sd <= thr) continue;
      const k = levelOf(Math.abs(I[i]));
      if (k < 0) continue;
      if (cur < 0) cur = k;
      // the point after the last discharge point stays in the block (the trapezoid of the current switching off)
      else if (k !== cur) { blocks.push({ a: start, b: Math.min(lastDis + 1, tab.n - 1), k: cur }); start = lastDis + 1; cur = k; }
      lastDis = i;
    }
    if (cur >= 0) blocks.push({ a: start, b: tab.n - 1, k: cur });
    if (!blocks.length) blocks.push({ a: 0, b: tab.n - 1, k: -1 });
    if (blocks.length > 1) notes.push(`${label}: ${blocks.length} discharge currents found (${blocks.map(B => B.k >= 0 ? fmtI(big[B.k]).join(' ') : '?').join(', ')}); one curve each.`);
    const pairs = blocks.filter(B => B.b - B.a > 10).map(B => {
      const A = B.k >= 0 ? big[B.k] : imax;
      const [v, u] = fmtI(A);
      return {
        head: ['t (s)', `E (V) at ${v} ${u}`],
        x: Array.from(t.subarray(B.a, B.b + 1), x => x - t[B.a]), y: Array.from(E.subarray(B.a, B.b + 1)),
        Iarr: Float64Array.from(I.subarray(B.a, B.b + 1)), curA: A, sd,
      };
    });
    return { pairs, notes };
  }
  /* what the instrument recorded, from the technique name or the instrument family: 'galvano', 'sweep' or null */
  function kindOf(tab) {
    const tq = String(tab.technique || '');
    if (/impedance|eis\b|peis|geis/i.test(tq) || (tab.header || []).some(h => /^(freq(uency)?\b|freq\/hz)/i.test(String(h).trim()))) return 'eis';
    if (/galvano|gcpl|charge|chrono.?potentio|\bcp\b|cycling/i.test(tq) || /^(Arbin|Neware)$/.test(tab.format)) return 'galvano';
    if (/voltam|\bcv\b|\blsv\b|sweep|polari[sz]ation/i.test(tq)) return 'sweep';
    return null;
  }
  const art = w => (/^[AEIOU]/.test(w) ? 'an' : 'a');
  const readAs = tab => {
    const tq = tab.technique ? ` (${tab.technique})` : '';
    if (tab.format === 'labelled table') return 'read as a table with labelled columns';
    return art(tab.format) === 'an' ? `read as an ${tab.format} export${tq}` : `read as a ${tab.format} export${tq}`;
  };
  /* rows for Dunn.analyzeSheet: a header row and the pairs side by side */
  const eisMsg = label => `${label}: this is an impedance (EIS) file. For membrane conductivity, choose “Membrane conductivity (EIS)” as the data type in step 1.`;
  function toSheet(tab, mode, label) {
    if (kindOf(tab) === 'eis') return { error: eisMsg(label) };
    if (!tab.cols.E) return { error: `${label}: no potential column was found; the file holds current against time${tab.technique ? ` (${tab.technique})` : ''}. Load it as a stability test (Electrocatalysis).` };
    const r = mode === 'gcd' ? gcdPairs(tab, label) : cvPairs(tab, label);
    if (r.error) return r;
    const k = kindOf(tab);
    r.warns = [];
    if (mode === 'gcd' && k === 'sweep') r.warns.push(`${label}: this looks like a potential sweep (${tab.technique}). For CV or LSV analysis, choose “CV” as the data type in step 1.`);
    if (mode !== 'gcd' && k === 'galvano') r.warns.push(`${label}: this looks like a constant-current (charge–discharge) record${tab.technique ? ` (${tab.technique})` : ''}. For capacity, efficiency and rate analysis, choose “Charge–discharge” as the data type in step 1.`);
    const L = Math.max(...r.pairs.map(p => p.x.length));
    const rows = [r.pairs.flatMap(p => p.head)];
    for (let i = 0; i < L; i++) rows.push(r.pairs.flatMap(p => (i < p.x.length ? [p.x[i], p.y[i]] : [null, null])));
    return { rows, pairs: r.pairs, notes: r.notes, warns: r.warns };
  }
  return { fromText, fromRows, fromParsed, parse, parseRows, eisMsg, toSheet, roleOf, unitFactor, hms, num, sweepRates, kindOf, art, readAs };
})();
export { Instr };
