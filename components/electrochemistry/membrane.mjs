// KPA-MEMBRANE-01: membrane ionic conductivity - resistance from impedance spectra (HF intercept, arc, spike, circuit
// fit), sigma from through-plane or in-plane geometry with its uncertainty, stable plateaus of a temperature program,
// Arrhenius and VTF fits with AICc, and reading of impedance / temperature-log tables.
// Ported from Thuan PHAM, electrochemical-analysis V3 (module Memb, its dependency Instr, and the UI function
// mbCompute). Used with the author's permission, confirmed to the repository owner; no open-source license is
// asserted. The VERBATIM blocks are sources/thuan-electrochemistry/modules/{Instr,Memb}.mjs unchanged, without their
// import/export lines; everything after them is a KPA wrapper that follows the UI code. ovenProgram holds lines of
// the page (progSetpoints, reachTime, buildProg) marked "VERBATIM EA a-b", unchanged (tests/echem-ui.test.mjs).
//
// Units: R in ohm; geometry {kind: 'through'|'in', thick (µm), area (cm²), gap (cm), width (cm), dThick, dArea, dGap,
// dWidth (% uncertainties)}; sigma in S/cm; temperatures in °C (T0 and Tg inputs in °C, fit results in K where noted);
// Ea in J/mol (EaEV in eV).

/* ---------- VERBATIM Instr ---------- */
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
/* ---------- end VERBATIM Instr ---------- */

/* ---------- VERBATIM Memb ---------- */
const Memb = (() => {
  'use strict';
  const RG = 8.314462618, KB = 8.617333262e-5, TK = 273.15;
  const fin = Number.isFinite;
  const sum = a => a.reduce((s, v) => s + v, 0);
  const mean = a => (a.length ? sum(a) / a.length : NaN);
  const sd = a => { if (a.length < 2) return NaN; const m = mean(a); return Math.sqrt(sum(a.map(v => (v - m) ** 2)) / (a.length - 1)); };
  const median = a => { if (!a.length) return NaN; const s = a.slice().sort((p, q) => p - q), h = s.length >> 1; return s.length % 2 ? s[h] : (s[h - 1] + s[h]) / 2; };

  /* ---------- equivalent circuits ----------
     RQ_Q: Rs + (Rb ‖ CPE_b) + CPE_dl   (bulk arc then the blocking-electrode spike)
     R_Q : R + CPE_dl                     (no arc in the frequency range: conductive membranes)
     an inductance L (H) in series can be added (cables) */
  function cpe(Q, n, w) { const m = 1 / (Q * w ** n), th = n * Math.PI / 2; return [m * Math.cos(th), -m * Math.sin(th)]; }
  function rq(R, Q, n, w) {
    const a = R * Q * w ** n, th = n * Math.PI / 2, dr = 1 + a * Math.cos(th), di = a * Math.sin(th), d = dr * dr + di * di;
    return [R * dr / d, -R * di / d];
  }
  /* Z (Ω) of a model at frequency f (Hz): [Z′, Z″] */
  function zOf(model, p, f) {
    const w = 2 * Math.PI * f;
    let re = 0, im = 0;
    if (model === 'RQ_Q') {
      const a = rq(p.Rb, p.Qb, p.nb, w), b = cpe(p.Qdl, p.ndl, w);
      re = p.Rs + a[0] + b[0]; im = a[1] + b[1];
    } else {
      const b = cpe(p.Qdl, p.ndl, w);
      re = p.R + b[0]; im = b[1];
    }
    if (p.L) im += w * p.L;
    return [re, im];
  }
  /* a synthetic spectrum (examples and tests): f from fHi to fLo, ppd points per decade, relative noise */
  function synth(model, p, o = {}) {
    const fHi = o.fHi ?? 1e6, fLo = o.fLo ?? 1, ppd = o.ppd ?? 10;
    let seed = o.seed ?? 1;
    const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
    const gauss = () => Math.sqrt(-2 * Math.log(rnd() + 1e-12)) * Math.cos(2 * Math.PI * rnd());
    const nDec = Math.log10(fHi / fLo), n = Math.round(nDec * ppd) + 1;
    const f = [], x = [], y = [];
    for (let k = 0; k < n; k++) {
      const fk = fHi * 10 ** (-k / ppd);
      const [re, im] = zOf(model, p, fk);
      const mod = Math.hypot(re, im), e = o.noise || 0;
      f.push(fk); x.push(re + e * mod * gauss()); y.push(-im + e * mod * gauss());
    }
    return { f, x, y };
  }

  /* ---------- small fitting tools ---------- */
  /* weighted straight line y = c + m x, with standard errors */
  function linfit(x, y, w) {
    const n = x.length;
    if (n < 2) return null;
    const W = w || x.map(() => 1);
    let sw = 0, sx = 0, sy = 0;
    for (let i = 0; i < n; i++) { sw += W[i]; sx += W[i] * x[i]; sy += W[i] * y[i]; }
    const mx = sx / sw, my = sy / sw;
    let sxx = 0, sxy = 0, syy = 0;
    for (let i = 0; i < n; i++) { const dx = x[i] - mx, dy = y[i] - my; sxx += W[i] * dx * dx; sxy += W[i] * dx * dy; syy += W[i] * dy * dy; }
    if (!(sxx > 0)) return null;
    const m = sxy / sxx, c = my - m * mx;
    let ssr = 0;
    for (let i = 0; i < n; i++) ssr += W[i] * (y[i] - c - m * x[i]) ** 2;
    // relative weights: the standard errors do not depend on their scale
    const dof = n - 2, s2 = dof > 0 ? ssr / dof : NaN;
    const seM = Math.sqrt(s2 / sxx), seC = Math.sqrt(s2 * (1 / sw + mx * mx / sxx));
    return { m, c, seM, seC, r2: syy > 0 ? 1 - ssr / syy : 1, ssr, n };
  }
  /* algebraic (Kåsa) circle fit through points: centre (xc, yc), radius r */
  function circle(xs, ys) {
    const n = xs.length;
    if (n < 3) return null;
    const mx = mean(xs), my = mean(ys);
    let suu = 0, svv = 0, suv = 0, suuu = 0, svvv = 0, suvv = 0, svuu = 0;
    for (let i = 0; i < n; i++) {
      const u = xs[i] - mx, v = ys[i] - my;
      suu += u * u; svv += v * v; suv += u * v; suuu += u ** 3; svvv += v ** 3; suvv += u * v * v; svuu += v * u * u;
    }
    const det = suu * svv - suv * suv;
    if (!(Math.abs(det) > 0)) return null;
    const a = (suuu + suvv) / 2, b = (svvv + svuu) / 2;
    const uc = (a * svv - b * suv) / det, vc = (b * suu - a * suv) / det;
    const r = Math.sqrt(uc * uc + vc * vc + (suu + svv) / n);
    let res = 0;
    for (let i = 0; i < n; i++) res += (Math.hypot(xs[i] - mx - uc, ys[i] - my - vc) - r) ** 2;
    return { xc: uc + mx, yc: vc + my, r, rms: Math.sqrt(res / n) };
  }
  /* Levenberg–Marquardt on a residual function; numeric Jacobian. Returns p, ssr, covariance (s² (JᵀJ)⁻¹) */
  function lm(fun, p0, o = {}) {
    let p = p0.slice(), r = fun(p), ssr = sum(r.map(v => v * v)), lam = 1e-3;
    const np = p.length, iters = o.iters || 200;
    const jac = q => {
      const J = [];
      for (let k = 0; k < np; k++) {
        const h = 1e-6 * Math.max(1, Math.abs(q[k])), qq = q.slice(); qq[k] += h;
        const r2 = fun(qq);
        J.push(r2.map((v, i) => (v - r[i]) / h));
      }
      return J;    // J[k][i]
    };
    let J = jac(p);
    for (let it = 0; it < iters; it++) {
      const A = [], g = [];
      for (let a = 0; a < np; a++) {
        A.push([]);
        g.push(sum(J[a].map((v, i) => v * r[i])));
        for (let b = 0; b < np; b++) A[a].push(sum(J[a].map((v, i) => v * J[b][i])));
      }
      let improved = false;
      for (let tries = 0; tries < 12; tries++) {
        const M = A.map((row, a) => row.map((v, b) => (a === b ? v * (1 + lam) + 1e-12 : v)));
        const d = solve(M, g.map(v => -v));
        if (!d) { lam *= 10; continue; }
        const pn = p.map((v, k) => v + d[k]);
        const rn = fun(pn), sn = sum(rn.map(v => v * v));
        if (fin(sn) && sn < ssr) {
          const rel = (ssr - sn) / Math.max(ssr, 1e-300);
          p = pn; r = rn; ssr = sn; lam = Math.max(lam / 10, 1e-12); improved = true;
          if (rel < 1e-10) it = iters;
          break;
        }
        lam *= 10;
      }
      if (!improved) break;
      J = jac(p);
    }
    // covariance
    const A = [];
    for (let a = 0; a < np; a++) { A.push([]); for (let b = 0; b < np; b++) A[a].push(sum(J[a].map((v, i) => v * J[b][i]))); }
    const inv = invert(A), dof = r.length - np, s2 = dof > 0 ? ssr / dof : NaN;
    const cov = inv ? inv.map(row => row.map(v => v * s2)) : null;
    return { p, ssr, cov, n: r.length };
  }
  function solve(A, b) {
    const n = b.length, M = A.map((row, i) => [...row, b[i]]);
    for (let c = 0; c < n; c++) {
      let piv = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[piv][c])) piv = r;
      if (!(Math.abs(M[piv][c]) > 1e-300)) return null;
      [M[c], M[piv]] = [M[piv], M[c]];
      for (let r = 0; r < n; r++) {
        if (r === c) continue;
        const f = M[r][c] / M[c][c];
        for (let k = c; k <= n; k++) M[r][k] -= f * M[c][k];
      }
    }
    return M.map((row, i) => row[n] / row[i]);
  }
  function invert(A) {
    const n = A.length, out = [];
    for (let k = 0; k < n; k++) { const e = A.map((_, i) => (i === k ? 1 : 0)); const c = solve(A, e); if (!c) return null; out.push(c); }
    return out[0].map((_, i) => out.map(col => col[i]));
  }

  /* ---------- spectra ---------- */
  /* a copy ordered from high to low frequency (or, without frequencies, with −Z″ growing towards the end) */
  function orient(s) {
    const n = s.x.length;
    let idx = [...Array(n).keys()];
    if (s.f && s.f.length === n && s.f.every(fin)) idx.sort((a, b) => s.f[b] - s.f[a]);
    else {
      const k = Math.max(1, Math.floor(n / 5));
      const a = mean(s.y.slice(0, k)), b = mean(s.y.slice(n - k));
      if (a > b) idx.reverse();
    }
    const pick = arr => (arr ? idx.map(i => arr[i]) : null);
    return { f: s.f && s.f.length === n ? pick(s.f) : null, x: pick(s.x), y: pick(s.y) };
  }
  /* points inside an optional frequency window */
  function windowed(s, fmin, fmax) {
    if (!s.f || (!(fmin > 0) && !(fmax > 0))) return s;
    const keep = s.f.map(f => (!(fmin > 0) || f >= fmin) && (!(fmax > 0) || f <= fmax));
    return { f: s.f.filter((_, i) => keep[i]), x: s.x.filter((_, i) => keep[i]), y: s.y.filter((_, i) => keep[i]) };
  }
  /* series inductance of the cables, from the highest-frequency points where −Z″ < 0 (L ≈ Z″ / ω) */
  function inductance(s) {
    if (!s.f || !(s.y[0] < 0)) return 0;
    const L = [];
    for (let i = 0; i < Math.min(3, s.x.length) && s.y[i] < 0; i++) L.push(-s.y[i] / (2 * Math.PI * s.f[i]));
    return L.length ? median(L) : 0;
  }
  /* the high-frequency intercept: Z′ where −Z″ crosses zero (after removing the cable inductance), or the line
     through the first capacitive points extrapolated to −Z″ = 0 */
  function hfIntercept(s0) {
    const L = inductance(s0);
    const s = L > 0 ? { ...s0, y: s0.y.map((v, i) => v + 2 * Math.PI * s0.f[i] * L) } : s0;
    const { x, y } = s, n = x.length;
    for (let i = 1; i < n && i < n * 0.6; i++) {
      if (y[i - 1] <= 0 && y[i] > 0) { const t = -y[i - 1] / (y[i] - y[i - 1]); return { R: x[i - 1] + t * (x[i] - x[i - 1]), how: L > 0 ? 'zero crossing of −Z″ after removing the cable inductance' : 'zero crossing of −Z″', i0: i, L }; }
    }
    let i0 = 0;
    while (i0 < n && !(y[i0] > 0)) i0++;
    const k = Math.min(n - i0, 4);
    if (k < 2) return { R: x[Math.max(0, i0 - 1)] ?? NaN, how: 'last point', i0, L };
    const xs = x.slice(i0, i0 + k), ys = y.slice(i0, i0 + k);
    const F = linfit(ys, xs);
    let R = F ? F.c : xs[0];
    // never past the first point by more than its own −Z″ (a near-flat line extrapolates wildly)
    if (!fin(R) || Math.abs(R - xs[0]) > Math.max(ys[0], 1e-12) * 3) R = xs[0];
    return { R, how: L > 0 ? 'extrapolated from the first points, cable inductance removed' : 'extrapolated from the first points', i0, L };
  }
  /* the bulk arc: −Z″ goes through a maximum (or starts high, when the top of the arc lies above the highest
     frequency) and then a minimum, the cusp, before the low-frequency spike */
  function findArc(s) {
    const { x, y } = s, n = x.length;
    if (n < 8) return null;
    const ys = y.map((v, i) => median(y.slice(Math.max(0, i - 1), Math.min(n, i + 2))));
    let i0 = 0;
    while (i0 < n && !(ys[i0] > 0)) i0++;
    for (let p = i0; p < n - 3; p++) {
      const left = p === i0 || (ys[p] >= ys[p - 1] && (p - 2 < i0 || ys[p] >= ys[p - 2]));
      if (!(left && ys[p] >= ys[p + 1] && ys[p] >= ys[p + 2])) continue;
      // the cusp: lowest −Z″ after the peak, before −Z″ rises above the peak again
      let c = p;
      for (let k = p + 1; k < n; k++) { if (ys[k] < ys[c]) c = k; if (ys[k] > ys[p] * 1.05 && k > c + 1) break; }
      if (c === p || c >= n - 1) continue;
      const depth = (ys[p] - ys[c]) / ys[p];
      if (depth < 0.03 || c - i0 < 4) continue;
      // the arc's own points: from the start to the cusp, leaving out its bottom near the cusp (mixed with the spike)
      const cut = ys[c] + 0.25 * (Math.max(...ys.slice(i0, c + 1)) - ys[c]);
      let e = c;
      while (e > p + 1 && ys[e] < cut) e--;
      return { i0, peak: p, cusp: c, end: Math.max(e, i0 + 3), partial: p === i0 };
    }
    return null;
  }
  /* membrane resistance of one spectrum.
     opt.method: auto | hf | arc | min | spike | fit;  opt.take: total (R_s + R_b) | diam (R_b only)
     returns { R, Rs, Rb, used, note, arc (circle), line (spike), fit (model, params), cusp (index) } */
  function resistance(spec, opt = {}) {
    const s0 = orient(spec), s = windowed(s0, opt.fmin, opt.fmax);
    const n = s.x.length;
    if (n < 3) return { R: NaN, used: null, note: 'too few points' };
    const take = opt.take === 'diam' ? 'diam' : 'total';
    const hf = hfIntercept(s), arc = findArc(s);
    let circ = null;
    if (arc) {
      const ax = s.x.slice(arc.i0, arc.end + 1), ay = s.y.slice(arc.i0, arc.end + 1);
      circ = circle(ax, ay);
      if (circ) {
        const d2 = circ.r * circ.r - circ.yc * circ.yc;
        if (d2 > 0) { circ.lo = Math.max(0, circ.xc - Math.sqrt(d2)); circ.hi = circ.xc + Math.sqrt(d2); }
        else { circ.lo = Math.min(...ax); circ.hi = s.x[arc.cusp]; }
        // a fit that does not match the arc is not used
        if (!(circ.hi > circ.lo) || circ.rms > 0.15 * circ.r) circ = null;
      }
    }
    const fromArc = () => {
      const Rs = circ.lo, Rt = circ.hi;
      return { R: take === 'diam' ? Rt - Rs : Rt, Rs, Rb: Rt - Rs, used: 'arc', note: take === 'diam' ? 'arc diameter (R_b)' : 'arc, low-frequency end (R_s + R_b)' };
    };
    const spike = () => {
      const st = arc ? arc.cusp : hf.i0, pts = n - st;
      const a = st + Math.floor(pts * 0.4);
      const xs = s.x.slice(a), ys = s.y.slice(a);
      const L = xs.length >= 3 ? linfit(ys, xs) : null;
      return L ? { R: L.c, line: { c: L.c, m: L.m, from: a }, used: 'spike', note: 'low-frequency line extrapolated to −Z″ = 0' } : null;
    };
    let out;
    const m = opt.method || 'auto';
    if (m === 'hf') out = circ ? { R: circ.lo, Rs: circ.lo, used: 'hf', note: 'high-frequency end of the arc (R_s)' } : { R: hf.R, Rs: hf.R, used: 'hf', note: `high-frequency intercept (${hf.how})` };
    else if (m === 'arc') out = circ ? fromArc() : { R: hf.R, Rs: hf.R, used: 'hf', note: 'no arc found: high-frequency intercept used' };
    else if (m === 'min') {
      const c = arc ? arc.cusp : s.y.reduce((b, v, i) => (v > 0 && v < s.y[b] ? i : b), Math.max(0, hf.i0));
      out = { R: s.x[c], used: 'min', note: 'Z′ at the minimum of −Z″' };
    } else if (m === 'spike') out = spike() || { R: hf.R, used: 'hf', note: 'no low-frequency line: high-frequency intercept used' };
    else if (m === 'fit' && opt.circuit) {
      // the user's own circuit
      const F = fitCustom(s, opt.circuit.tree, opt.circuit);
      out = F.error ? { R: hf.R, Rs: hf.R, used: 'hf', note: `${F.error}; high-frequency intercept used` }
        : { R: F.R, used: 'fit', fit: { model: 'custom', tree: opt.circuit.tree, p: F.P, se: F.se, chi: F.chi, prm: F.prm, rk: F.rk, free: F.free, Rse: F.Rse }, note: `${circuitText(opt.circuit.tree)} fit, residual ${(F.chi * 100).toFixed(2)}% of |Z|` };
    } else if (m === 'fit') out = fitCircuit(s, circ, hf, take);
    else if (circ) {
      // automatic: the circuit fit when it matches the spectrum and agrees with the arc, else the arc
      const a = fromArc(), F = s.f ? fitCircuit(s, circ, hf, take) : null;
      out = F && F.fit && F.fit.chi < 0.05 && Math.abs(F.R - a.R) < 0.25 * Math.abs(a.R) ? { ...F, used: 'fit', note: `${F.note}; arc estimate ${a.R.toPrecision(4)} Ω` } : a;
    } else if ((hf.L > 0 || /extrapolated/.test(hf.how)) && s.f) {
      // an inductive tail, or a capacitive line that does not reach −Z″ = 0 within the frequency range: R + CPE (+ L)
      // fitted on the high-frequency part, kept when it matches the intercept
      const lim = 5 * Math.max(Math.abs(hf.R), 1e-9), keep = s.y.map(v => v < lim);
      let sh = { f: s.f.filter((_, i) => keep[i]), x: s.x.filter((_, i) => keep[i]), y: s.y.filter((_, i) => keep[i]) };
      if (sh.x.length < 6) sh = { f: s.f.slice(0, Math.min(n, 12)), x: s.x.slice(0, Math.min(n, 12)), y: s.y.slice(0, Math.min(n, 12)) };
      const F = sh.x.length >= 6 ? fitCircuit(sh, null, hf, take) : null;
      out = F && F.fit && F.fit.chi < 0.02 && Math.abs(F.R - hf.R) < 0.15 * Math.abs(hf.R)
        ? { ...F, note: `${F.note} on the high-frequency points; intercept ${hf.R.toPrecision(4)} Ω` }
        : { R: hf.R, Rs: hf.R, used: 'hf', note: `high-frequency intercept (${hf.how})` };
    } else out = { R: hf.R, Rs: hf.R, used: 'hf', note: `high-frequency intercept (${hf.how})` };
    if (opt.blank > 0 && fin(out.R)) out.R -= opt.blank;
    return { ...out, arc: circ, arcIdx: arc, hf: hf.R, s, nPts: n };
  }
  /* complex non-linear least squares (modulus weighting) on R_s + (R_b ‖ CPE) + CPE, or R + CPE without an arc */
  function fitCircuit(s, circ, hf, take) {
    if (!s.f) return { R: circ ? (take === 'diam' ? circ.hi - circ.lo : circ.hi) : hf.R, used: circ ? 'arc' : 'hf', note: 'no frequencies in the file: the circuit cannot be fitted; graphical value used' };
    const f = s.f, X = s.x, Y = s.y, n = f.length;
    const lastW = 2 * Math.PI * f[n - 1];
    const ndl0 = 0.85, yl = Math.max(Y[n - 1], 1e-12);
    const Qdl0 = Math.sin(ndl0 * Math.PI / 2) / (lastW ** ndl0 * yl);
    let model, p0, names;
    if (circ) {
      const Rs = Math.max(circ.lo, 1e-6), Rb = Math.max(circ.hi - circ.lo, 1e-6);
      // the apex of the arc: the highest −Z″ between its ends
      let ia = 0, best = -Infinity;
      for (let i = 0; i < n; i++) if (X[i] >= circ.lo && X[i] <= circ.hi && Y[i] > best) { best = Y[i]; ia = i; }
      const nb = 0.9, wa = 2 * Math.PI * f[ia];
      model = 'RQ_Q'; names = ['Rs', 'Rb', 'Qb', 'nb', 'Qdl', 'ndl'];
      p0 = [Math.log(Rs), Math.log(Rb), Math.log(1 / (Rb * wa ** nb)), nb, Math.log(Qdl0), ndl0];
    } else {
      model = 'R_Q'; names = ['R', 'Qdl', 'ndl'];
      p0 = [Math.log(Math.max(hf.R, 1e-6)), Math.log(Qdl0), ndl0];
    }
    const withL = hf.L > 0;
    if (withL) { p0.push(Math.log(hf.L)); names.push('L'); }
    const unpack = q => {
      const clampN = v => Math.min(1, Math.max(0.3, v));
      const p = model === 'RQ_Q' ? { Rs: Math.exp(q[0]), Rb: Math.exp(q[1]), Qb: Math.exp(q[2]), nb: clampN(q[3]), Qdl: Math.exp(q[4]), ndl: clampN(q[5]) }
        : { R: Math.exp(q[0]), Qdl: Math.exp(q[1]), ndl: clampN(q[2]) };
      if (withL) p.L = Math.exp(q[q.length - 1]);
      return p;
    };
    const fun = q => {
      const p = unpack(q), r = [];
      for (let i = 0; i < n; i++) { const z = zOf(model, p, f[i]), m = Math.hypot(X[i], Y[i]) || 1; r.push((z[0] - X[i]) / m, (-z[1] - Y[i]) / m); }
      return r;
    };
    const res = lm(fun, p0, { iters: 300 });
    const p = unpack(res.p);
    const se = res.cov ? res.cov.map((row, i) => Math.sqrt(Math.abs(row[i]))) : null;
    const rel = k => (se ? se[k] : NaN);          // relative error of a log-parameter
    const R = model === 'RQ_Q' ? (take === 'diam' ? p.Rb : p.Rs + p.Rb) : p.R;
    const chi = Math.sqrt(res.ssr / res.n);
    return {
      R, Rs: model === 'RQ_Q' ? p.Rs : undefined, Rb: model === 'RQ_Q' ? p.Rb : p.R, used: 'fit',
      fit: { model, p, names, relErrR: model === 'RQ_Q' ? Math.hypot(rel(0) * p.Rs, rel(1) * p.Rb) / (p.Rs + p.Rb) : rel(0), chi },
      note: `${model === 'RQ_Q' ? 'R_s + (R_b ‖ CPE) + CPE' : 'R + CPE'}${withL ? ' + L' : ''} fit, residual ${(chi * 100).toFixed(2)}% of |Z|`,
    };
  }

  /* ---------- custom equivalent circuits ----------
     A circuit is a tree: { t: 's', c: [...] } (series), { t: 'p', c: [...] } (parallel) or an element { t: 'e', k, u }
     with k one of R, C, L, CPE, W (semi-infinite Warburg), Wo (finite-space, open), Ws (finite-length, short) and u
     a unique id. Written as elements joined by '-' (series) and p(a, b, …) (parallel), e.g. L1-R1-p(R2,CPE1)-CPE2;
     elements are named by type and order of appearance. */
  const EL = {
    R: { pars: [['', 'Ω']], name: 'resistor' },
    C: { pars: [['', 'F']], name: 'capacitor' },
    L: { pars: [['', 'H']], name: 'inductor' },
    CPE: { pars: [['Q', 'F s^(n−1)'], ['n', '']], name: 'constant-phase element' },
    W: { pars: [['', 'Ω s^−½']], name: 'Warburg (semi-infinite)' },
    Wo: { pars: [['R', 'Ω'], ['τ', 's']], name: 'Warburg, finite space (open)' },
    Ws: { pars: [['R', 'Ω'], ['τ', 's']], name: 'Warburg, finite length (short)' },
  };
  let uidN = 0;
  const leaf = k => ({ t: 'e', k, u: ++uidN });
  /* flattens series in series and parallel in parallel, drops empty and single-child groups */
  function normCircuit(n) {
    if (!n) return null;
    if (n.t === 'e') return n;
    let c = n.c.map(normCircuit).filter(Boolean);
    c = c.flatMap(x => (x.t === n.t ? x.c : [x]));
    if (!c.length) return null;
    if (c.length === 1) return c[0];
    return { t: n.t, c };
  }
  function circuitLeaves(tree) {
    const out = [], cnt = {};
    const walk = n => { if (!n) return; if (n.t === 'e') { cnt[n.k] = (cnt[n.k] || 0) + 1; out.push({ el: n, name: `${n.k}${cnt[n.k]}` }); } else n.c.forEach(walk); };
    walk(tree);
    return out;
  }
  const nameMap = tree => new Map(circuitLeaves(tree).map(l => [l.el.u, l.name]));
  function circuitText(tree, names) {
    const nm = names || nameMap(tree);
    const w = n => (!n ? '' : n.t === 'e' ? nm.get(n.u) : n.t === 's' ? n.c.map(w).join('-') : `p(${n.c.map(w).join(',')})`);
    return w(tree);
  }
  function parseCircuit(str) {
    const s = String(str || '').replace(/\s+/g, '').replace(/\+/g, '-').replace(/[‖|]{1,2}/g, ',');
    let i = 0;
    const err = m => { throw new Error(m); };
    const elem = () => {
      const m = /^(CPE|Wo|Ws|Q|R|C|L|W)\d*/i.exec(s.slice(i));
      if (!m) err(`unexpected “${s.slice(i, i + 6) || 'end'}” at position ${i + 1}`);
      i += m[0].length;
      const k = m[1].toUpperCase() === 'Q' ? 'CPE' : m[1].length === 2 && m[1][0].toUpperCase() === 'W' ? 'W' + m[1][1].toLowerCase() : m[1].toUpperCase();
      return leaf(k);
    };
    const term = () => {
      if (/^p\(/i.test(s.slice(i))) {
        i += 2;
        const c = [series()];
        while (s[i] === ',') { i++; c.push(series()); }
        if (s[i] !== ')') err(`“)” expected at position ${i + 1}`);
        i++;
        if (c.length < 2) err('a parallel group p(…) needs at least two branches');
        return { t: 'p', c };
      }
      if (s[i] === '(') {
        // (a, b) or (a || b) is a parallel group too; (a-b) only groups
        i++;
        const c = [series()];
        while (s[i] === ',') { i++; c.push(series()); }
        if (s[i] !== ')') err(`“)” expected at position ${i + 1}`);
        i++;
        return c.length > 1 ? { t: 'p', c } : c[0];
      }
      return elem();
    };
    const series = () => { const c = [term()]; while (s[i] === '-') { i++; c.push(term()); } return { t: 's', c }; };
    try {
      if (!s) err('the circuit is empty');
      const tree = series();
      if (i < s.length) err(`unexpected “${s.slice(i, i + 6)}” at position ${i + 1}`);
      return { tree: normCircuit(tree) };
    } catch (e) { return { error: e.message }; }
  }
  /* the parameters of a circuit, in order: { key, u (element id), el (type), sym, unit, n (true for a CPE exponent) } */
  function circuitParams(tree) {
    const out = [];
    circuitLeaves(tree).forEach(({ el, name }) => EL[el.k].pars.forEach(([sym, unit], j) => out.push({ key: sym ? `${name}.${sym}` : name, u: el.u, j, name, el: el.k, sym, unit, n: el.k === 'CPE' && j === 1 })));
    return out;
  }
  /* complex helpers on [re, im] */
  const cadd = (a, b) => [a[0] + b[0], a[1] + b[1]];
  const cmul = (a, b) => [a[0] * b[0] - a[1] * b[1], a[0] * b[1] + a[1] * b[0]];
  const cinv = a => { const d = a[0] * a[0] + a[1] * a[1]; return [a[0] / d, -a[1] / d]; };
  function ctanh(z) {
    const x = z[0], y = z[1];
    if (Math.abs(x) > 20) return [Math.sign(x), 0];
    const d = Math.cosh(2 * x) + Math.cos(2 * y);
    return [Math.sinh(2 * x) / d, Math.sin(2 * y) / d];
  }
  /* Z of one element at angular frequency w; v = its parameter values */
  function zElem(k, v, w) {
    switch (k) {
      case 'R': return [v[0], 0];
      case 'C': return [0, -1 / (w * v[0])];
      case 'L': return [0, w * v[0]];
      case 'CPE': return cpe(v[0], v[1], w);
      case 'W': { const a = v[0] / Math.sqrt(w); return [a, -a]; }
      default: {                               // Wo, Ws: R coth|tanh(√(jωτ)) / √(jωτ)
        const r = Math.sqrt(w * v[1] / 2), z = [r, r], t = ctanh(z);
        const f = k === 'Ws' ? t : cinv(t);
        return cmul([v[0], 0], cmul(f, cinv(z)));
      }
    }
  }
  /* Z (Ω) of a circuit at f (Hz): [Z′, Z″]; P maps the parameter keys of circuitParams to values */
  function zCircuit(tree, P, f, prm) {
    const w = 2 * Math.PI * f, ps = prm || circuitParams(tree), byU = new Map();
    ps.forEach(p => { if (!byU.has(p.u)) byU.set(p.u, []); byU.get(p.u)[p.j] = P[p.key]; });
    const z = n => {
      if (n.t === 'e') return zElem(n.k, byU.get(n.u), w);
      if (n.t === 's') return n.c.map(z).reduce(cadd, [0, 0]);
      return cinv(n.c.map(c => cinv(z(c))).reduce(cadd, [0, 0]));
    };
    return z(tree);
  }
  /* starting values from the spectrum: series R from the high-frequency intercept, parallel R from the arcs, their
     capacitances from characteristic frequencies spread over the range, series capacitances from the low end */
  function circuitGuess(s, tree, prm) {
    const n = s.x.length, f = s.f, hf = hfIntercept(s), arc = findArc(s);
    let circ = null;
    if (arc) { circ = circle(s.x.slice(arc.i0, arc.end + 1), s.y.slice(arc.i0, arc.end + 1)); if (circ) { const d2 = circ.r * circ.r - circ.yc * circ.yc; if (d2 > 0) { circ.lo = Math.max(0, circ.xc - Math.sqrt(d2)); circ.hi = circ.xc + Math.sqrt(d2); } else circ = null; } }
    const zmax = Math.max(...s.x.map((x, i) => Math.hypot(x, s.y[i]))), fhi = f[0], flo = f[n - 1], wlo = 2 * Math.PI * flo, ylo = Math.max(s.y[n - 1], zmax * 1e-3);
    const Rhf = Math.max(circ ? circ.lo : hf.R, zmax * 1e-6), xlo = Math.max(...s.x);
    const pblocks = tree.t === 'p' ? [tree] : tree.t === 's' ? tree.c.filter(c => c.t === 'p') : [];
    const P = {};
    const inPar = new Map();            // element id → index of its parallel block (top level)
    pblocks.forEach((b, i) => { const walk = x => { if (x.t === 'e') inPar.set(x.u, i); else x.c.forEach(walk); }; walk(b); });
    const np = pblocks.length;
    // the arcs of the spectrum: maxima of −Z″ (characteristic frequencies) and the minima between them (their ends)
    const ys = s.y.map((v, i) => median(s.y.slice(Math.max(0, i - 1), Math.min(n, i + 2))));
    const peaks = [], mins = [];
    for (let i = 0; i < n - 1; i++) if (ys[i] > 0 && (i === 0 ? ys[0] > ys[1] : ys[i] > ys[i - 1] && ys[i] >= ys[i + 1])) peaks.push(i);
    peaks.forEach((pk, j) => { const to = j + 1 < peaks.length ? peaks[j + 1] : n; let m = pk; for (let i = pk; i < to; i++) if (ys[i] < ys[m]) m = i; mins.push(m); });
    const fc = i => (i < peaks.length ? f[peaks[i]] : fhi * (flo / fhi) ** ((i + 1) / (np + 1)));
    const Rpar = i => {
      if (i < peaks.length && mins[i] > peaks[i]) return Math.max(s.x[mins[i]] - (i === 0 ? Rhf : s.x[mins[i - 1]]), Rhf * 0.1, zmax * 1e-4);
      if (i === 0 && circ) return circ.hi - circ.lo;
      return Math.max((xlo - Rhf) / Math.max(np, 1) / 2, Rhf);
    };
    let topR = 0;
    prm.forEach(p => {
      const i = inPar.get(p.u), par = i !== undefined, w = 2 * Math.PI * fc(i ?? 0);
      let v;
      switch (p.el) {
        case 'R': v = par ? Rpar(i) : topR++ === 0 ? Rhf : Rhf * 0.5; break;
        case 'L': v = hf.L > 0 ? hf.L : zmax * 1e-3 / (2 * Math.PI * fhi); break;
        case 'C': v = par ? 1 / (Rpar(i) * w) : 1 / (wlo * ylo); break;
        case 'CPE': if (p.j === 1) v = par ? 0.9 : 0.85; else { const nn = par ? 0.9 : 0.85; v = par ? 1 / (Rpar(i) * w ** nn) : Math.sin(nn * Math.PI / 2) / (wlo ** nn * ylo); } break;
        case 'W': v = ylo * Math.sqrt(wlo); break;
        default: v = p.j === 0 ? Math.max((xlo - Rhf) / 2, Rhf) : 1 / (2 * Math.PI * flo); break;
      }
      P[p.key] = fin(v) && v > 0 ? v : 1;
    });
    return P;
  }
  /* complex non-linear least squares of a custom circuit (modulus weighting). opt: { fixed: {key: value}, use: [element
     ids whose resistance makes the membrane R], init: {key: value} (e.g. the previous spectrum), starts } */
  function fitCustom(s0, tree, opt = {}) {
    const s = orient(s0);
    if (!s.f) return { error: 'no frequencies in the file: a circuit cannot be fitted' };
    const prm = circuitParams(tree), fixed = opt.fixed || {};
    const free = prm.filter(p => !(fin(fixed[p.key]) && fixed[p.key] > 0 && (!p.n || fixed[p.key] <= 1)));
    const n = s.x.length;
    if (n < free.length + 2) return { error: `too few points (${n}) for ${free.length} free parameters` };
    const W = s.f.map(f => 2 * Math.PI * f), mod = s.x.map((x, i) => Math.hypot(x, s.y[i]) || 1);
    const toQ = (p, v) => (p.n ? v : Math.log(v)), fromQ = (p, q) => (p.n ? Math.min(1, Math.max(0.3, q)) : Math.exp(q));
    const values = q => { const P = { ...fixed }; free.forEach((p, k) => { P[p.key] = fromQ(p, q[k]); }); return P; };
    const fun = q => {
      const P = values(q), r = [];
      for (let i = 0; i < n; i++) { const z = zCircuit(tree, P, s.f[i], prm); r.push((z[0] - s.x[i]) / mod[i], (-z[1] - s.y[i]) / mod[i]); }
      return r.map(v => (fin(v) ? v : 1e6));
    };
    const guess = circuitGuess(s, tree, prm);
    const starts = [];
    if (opt.init && free.every(p => fin(opt.init[p.key]) && opt.init[p.key] > 0)) starts.push(free.map(p => toQ(p, opt.init[p.key])));
    starts.push(free.map(p => toQ(p, guess[p.key])));
    let seed = 7;
    const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
    const extra = opt.starts ?? (8 + 4 * free.length);
    for (let k = 0; k < extra; k++) starts.push(free.map(p => (p.n ? 0.6 + 0.4 * rnd() : Math.log(guess[p.key]) + (rnd() * 2 - 1) * Math.log(30))));
    let best = null, hits = 0;
    const warm = starts.length > extra + 1;
    for (let k = 0; k < starts.length; k++) {
      const res = lm(fun, starts[k], { iters: k < 2 ? 300 : 150 });
      if (!best || res.ssr < best.ssr * (1 - 1e-4)) { best = res; hits = 1; } else if (res.ssr <= best.ssr * (1 + 1e-4)) hits++;
      const chi = Math.sqrt(best.ssr / best.n);
      // a warm start as good as the previous spectrum's fit, or a fit that already matches the data, is kept
      if (k === 0 && warm && (chi < 0.005 || (opt.initChi > 0 && chi <= opt.initChi * 1.5))) break;
      if (k < 2 && chi < 0.005) break;
      // several starts ending at the same minimum: it is the best one found
      if (hits >= 3) break;
    }
    const P = values(best.p), se = {};
    // covariance without the parameters the data do not determine (a resistance that went to zero, for example):
    // they are reported without an error and do not spoil the others
    const r0 = fun(best.p), J = best.p.map((q, k) => { const h = 1e-6 * Math.max(1, Math.abs(q)), qq = best.p.slice(); qq[k] += h; return fun(qq).map((v, i) => (v - r0[i]) / h); });
    const norms = J.map(col => Math.sqrt(sum(col.map(v => v * v)))), big = Math.max(...norms);
    const keep = free.map((_, k) => k).filter(k => norms[k] > big * 1e-7);
    const A = keep.map(a => keep.map(b => sum(J[a].map((v, i) => v * J[b][i]))));
    const inv = keep.length ? invert(A) : null, dof = r0.length - keep.length, s2 = dof > 0 ? best.ssr / dof : NaN;
    const cov = free.map(() => free.map(() => NaN));
    if (inv) keep.forEach((a, ia) => keep.forEach((b, ib) => { cov[a][b] = inv[ia][ib] * s2; }));
    best.cov = cov;
    free.forEach((p, k) => { const c = Math.sqrt(Math.abs(cov[k][k])); se[p.key] = fin(c) ? (p.n ? c : P[p.key] * c) : NaN; });
    // the membrane resistance: the sum of the chosen resistances, with its standard error from the covariance
    const use = new Set(opt.use || prm.filter(p => p.el === 'R').map(p => p.u));
    const rk = prm.filter(p => use.has(p.u) && (p.el === 'R' || ((p.el === 'Wo' || p.el === 'Ws') && p.j === 0)));
    const R = sum(rk.map(p => P[p.key]));
    let v = 0;
    rk.forEach(a => rk.forEach(b => {
      const ia = free.indexOf(a), ib = free.indexOf(b);
      if (ia >= 0 && ib >= 0 && fin(best.cov[ia][ib])) v += P[a.key] * P[b.key] * best.cov[ia][ib];
    }));
    const chi = Math.sqrt(best.ssr / best.n);
    return { R, Rse: Math.sqrt(Math.max(v, 0)), P, se, chi, prm, rk: rk.map(p => p.key), free: free.map(p => p.key), q: P };
  }

  /* ---------- geometry ---------- */
  /* σ (S cm⁻¹) from R (Ω): through-plane L (µm) and A (cm²); in-plane gap (cm), width (cm) and thickness (µm) */
  function sigma(R, g) {
    if (!(R > 0) || !g) return NaN;
    if (g.kind === 'in') return g.gap > 0 && g.width > 0 && g.thick > 0 ? g.gap / (R * g.width * g.thick * 1e-4) : NaN;
    return g.thick > 0 && g.area > 0 ? g.thick * 1e-4 / (R * g.area) : NaN;
  }
  /* relative uncertainty from the geometry (percent inputs) */
  function geoRel(g) {
    const p = v => (v > 0 ? v / 100 : 0);
    return g.kind === 'in' ? Math.hypot(p(g.dGap), p(g.dWidth), p(g.dThick)) : Math.hypot(p(g.dThick), p(g.dArea));
  }

  /* ---------- temperature program: plateaus ----------
     pts: [{ x (time s, or index), T (°C), v (R, Ω), key }]; opt: { n, dev (%), drift (%), tolT (°C), extend, manual: Set of keys | null }
     Steps are runs of consecutive points within tolT of their running mean temperature. Automatic: in each step, the
     last window of n consecutive points whose scatter (relative SD) and drift (|slope| × window length / mean) are
     within the limits (extend: the window grows backwards while the limits hold). Manual: the chosen points, grouped
     by step. */
  function windowStats(w) {
    const v = w.map(p => p.v), m = mean(v), s = sd(v);
    let drift = 0;
    if (w.length >= 2) {
      const L = linfit(w.map(p => p.x), v);
      const span = w[w.length - 1].x - w[0].x;
      drift = L ? Math.abs(L.m * span) / Math.abs(m) * 100 : 0;
    }
    const T = w.map(p => p.T);
    return { n: w.length, mean: m, sd: s, cv: w.length > 1 ? Math.abs(s / m) * 100 : 0, drift, T: mean(T), Tsd: sd(T), x0: w[0].x, x1: w[w.length - 1].x };
  }
  function steps(pts, tolT) {
    const out = [];
    let cur = null;
    for (const p of pts) {
      if (!fin(p.T)) { cur = null; continue; }
      if (cur && Math.abs(p.T - cur.Tm) <= tolT) { cur.pts.push(p); cur.Tm = mean(cur.pts.map(q => q.T)); }
      else { cur = { pts: [p], Tm: p.T }; out.push(cur); }
    }
    return out;
  }
  function plateaus(pts, opt) {
    const n = Math.max(1, Math.round(opt.n || 3)), dev = opt.dev ?? 1, dr = opt.drift ?? 1, tolT = opt.tolT ?? 1;
    const ok = st => st.cv <= dev + 1e-9 && st.drift <= dr + 1e-9;
    const st = steps(pts, tolT), out = [];
    st.forEach((s, si) => {
      if (opt.manual) {
        // runs of chosen points inside this step
        let run = [];
        const flush = () => { if (run.length) { const w = windowStats(run); out.push({ step: si, pts: run, ...w, pass: ok(w), manual: true }); run = []; } };
        for (const p of s.pts) { if (opt.manual.has(p.key)) run.push(p); else flush(); }
        flush();
        return;
      }
      // temperatures given (typed or from the file name) need no stability window when there are fewer than n points
      if (s.pts.length < n && s.pts.every(p => p.fixed)) { out.push({ step: si, pts: s.pts, ...windowStats(s.pts), pass: true, given: true, stepPts: s.pts }); return; }
      if (s.pts.length < n) { out.push({ step: si, pts: [], T: s.Tm, n: s.pts.length, failed: 'too few points', stepPts: s.pts }); return; }
      let found = null;
      for (let e = s.pts.length; e >= n; e--) {
        const w = s.pts.slice(e - n, e), stt = windowStats(w);
        if (ok(stt)) { found = { a: e - n, e }; break; }
      }
      if (!found) {
        const w = s.pts.slice(s.pts.length - n), stt = windowStats(w);
        out.push({ step: si, pts: [], T: s.Tm, n: s.pts.length, failed: `not stable (last ${n} points: scatter ${stt.cv.toFixed(2)}%, drift ${stt.drift.toFixed(2)}%)`, stepPts: s.pts });
        return;
      }
      let a = found.a;
      if (opt.extend) while (a > 0 && ok(windowStats(s.pts.slice(a - 1, found.e)))) a--;
      const w = s.pts.slice(a, found.e);
      out.push({ step: si, pts: w, ...windowStats(w), pass: true, stepPts: s.pts });
    });
    // heating or cooling, from the order of the accepted plateaus
    const acc = out.filter(p => p.pts && p.pts.length);
    acc.forEach((p, k) => {
      const prev = acc[k - 1], next = acc[k + 1];
      p.branch = prev ? (p.T > prev.T + tolT ? 'heating' : p.T < prev.T - tolT ? 'cooling' : prev.branch || 'heating')
        : next ? (next.T > p.T + tolT ? 'heating' : next.T < p.T - tolT ? 'cooling' : 'heating') : 'heating';
    });
    return { steps: st, plateaus: out };
  }

  /* ---------- σ(T) models ---------- */
  const aicOf = (ssr, n, k) => (ssr > 0 && n > k + 1 ? n * Math.log(ssr / n) + 2 * k + (2 * k * (k + 1)) / (n - k - 1) : NaN);   // AICc
  /* Arrhenius: ln σ = ln σ₀ − Ea / (R T)  (form 'sT': ln(σT) = ln σ₀ − Ea/(R T)) */
  function arrhenius(TC, s, w, form) {
    const T = TC.map(t => t + TK), x = T.map(t => 1 / t), y = s.map((v, i) => Math.log(v) + (form === 'sT' ? Math.log(T[i]) : 0));
    /* KPA PATCH MB-M2 { */
    if (T.length < 2) return { error: 'at least 2 temperatures are needed' };
    if (!T.every(t => t > 0)) return { error: 'every temperature must be above absolute zero' };
    if (!s.every(v => v > 0)) return { error: 'every conductivity must be positive' };
    /* } KPA PATCH MB-M2 was: ["    if (T.length < 2) return { error: 'at least 2 temperatures are needed' };"] */
    const L = linfit(x, y, w);
    if (!L) return { error: 'the temperatures are all the same' };
    const Ea = -L.m * RG;
    const pred = tc => { const t = tc + TK; return Math.exp(L.c + L.m / t - (form === 'sT' ? Math.log(t) : 0)); };
    /* KPA PATCH MB-H4 { */
    // the same residual basis as vtf: weighted, normalised by n / ΣW (unchanged without weights)
    const W = w || T.map(() => 1), ssr = sum(y.map((v, i) => W[i] * (v - L.c - L.m * x[i]) ** 2)) * T.length / sum(W);
    /* } KPA PATCH MB-H4 was: ["    const ssr = sum(y.map((v, i) => (v - L.c - L.m * x[i]) ** 2));"] */
    return { model: 'arr', form, Ea, seEa: L.seM * RG, EaEV: Ea / RG * KB, s0: Math.exp(L.c), lnS0: L.c, seLnS0: L.seC, r2: L.r2, n: T.length, ssr, aic: aicOf(ssr, T.length, 2), pred };
  }
  /* VTF: σ = A T^(−p) exp(−B / (T − T₀)), p = ½ ('sqrt') or 0 ('none').
     opt.t0Mode: auto (scan then free 3-parameter fit) | fixed (opt.T0 in K); opt.T0lo: lowest T₀ scanned (K) */
  function vtf(TC, s, w, opt = {}) {
    const T = TC.map(t => t + TK), n = T.length, pw = opt.form === 'none' ? 0 : 0.5;
    const y = s.map((v, i) => Math.log(v) + pw * Math.log(T[i]));
    /* KPA PATCH MB-M2b { */
    if (!T.every(t => t > 0)) return { error: 'every temperature must be above absolute zero' };
    if (!s.every(v => v > 0)) return { error: 'every conductivity must be positive' };
    const Tmin = Math.min(...T);
    /* } KPA PATCH MB-M2b was: ["    const Tmin = Math.min(...T);"] */
    const at = T0 => { const x = T.map(t => 1 / (t - T0)); const L = linfit(x, y, w); return L ? { ...L, T0, x } : null; };
    const W = w || T.map(() => 1);
    const ssrOf = (lnA, B, T0) => sum(y.map((v, i) => W[i] * (v - lnA + B / (T[i] - T0)) ** 2)) * n / sum(W);
    let res, free = false, boundary = false, scan = null;
    if (opt.t0Mode === 'fixed') {
      if (!(opt.T0 < Tmin)) return { error: `T₀ (${fin(opt.T0) ? (opt.T0).toFixed(1) : '?'} K) must be below the lowest temperature (${Tmin.toFixed(1)} K)` };
      if (n < 2) return { error: 'at least 2 temperatures are needed' };
      const L = at(opt.T0);
      if (!L) return { error: 'the fit failed' };
      res = { lnA: L.c, B: -L.m, T0: opt.T0, seLnA: L.seC, seB: L.seM, seT0: 0, r2: L.r2 };
    } else {
      if (n < 4) return { error: 'a free VTF fit needs at least 4 temperatures (enter Tg to fix T₀ with fewer)' };
      const lo = Math.max(1, opt.T0lo > 0 ? opt.T0lo : Tmin - 300), hi = Tmin - 1;
      if (!(hi > lo)) return { error: 'no room for T₀ below the lowest temperature' };
      scan = [];
      let best = null;
      for (let k = 0; k <= 600; k++) {
        const T0 = lo + (hi - lo) * k / 600, L = at(T0);
        if (!L || !(-L.m > 0)) continue;
        const q = ssrOf(L.c, -L.m, T0);
        scan.push([T0, q]);
        if (!best || q < best.q) best = { T0, q, L };
      }
      if (!best) return { error: 'no VTF curve with B > 0 matches these data' };
      boundary = best.T0 <= lo + (hi - lo) / 600 * 1.5 || best.T0 >= hi - (hi - lo) / 600 * 1.5;
      // free three-parameter refinement
      const sw = Math.sqrt;
      const fun = q => y.map((v, i) => sw(W[i] * n / sum(W)) * (v - q[0] + q[1] / (T[i] - q[2])));
      const r = lm(fun, [best.L.c, -best.L.m, best.T0], { iters: 300 });
      const ok = r.p[2] < Tmin - 0.5 && r.p[1] > 0 && fin(r.ssr);
      const p = ok ? r.p : [best.L.c, -best.L.m, best.T0];
      const se = ok && r.cov ? r.cov.map((row, i) => Math.sqrt(Math.abs(row[i]))) : [NaN, NaN, NaN];
      const ssr = ssrOf(p[0], p[1], p[2]), syy = sum(y.map(v => (v - mean(y)) ** 2));
      res = { lnA: p[0], B: p[1], T0: p[2], seLnA: se[0], seB: se[1], seT0: se[2], r2: syy > 0 ? 1 - ssr / syy : 1 };
      free = true;
      if (ok && r.cov) res.corrBT0 = r.cov[1][2] / Math.sqrt(Math.abs(r.cov[1][1] * r.cov[2][2]));
    }
    const ssr = ssrOf(res.lnA, res.B, res.T0);
    const pred = tc => { const t = tc + TK; return t > res.T0 ? Math.exp(res.lnA - pw * Math.log(t) - res.B / (t - res.T0)) : NaN; };
    return {
      model: 'vtf', form: pw ? 'sqrt' : 'none', ...res, A: Math.exp(res.lnA), Ea: res.B * RG, seEa: res.seB * RG, EaEV: res.B * KB,
      n, ssr, aic: aicOf(ssr, n, free ? 3 : 2), free, boundary, scan, pred, lin: { x: T.map(t => 1 / (t - res.T0)), y },
    };
  }

  /* ---------- reading files ---------- */
  const low = h => String(h || '').trim().toLowerCase();
  const ROLE = [
    ['f', /^(freq(uency)?\b|f\s*(\/|\(|\[)\s*hz)/i],
    ['zr', /^(re\s*\(\s*z\s*\)|z\s*['′’](?!['′’])|z_?re(al)?\b|zreal|z\s*real|real\s*(\(|part)|re\s*z\b|z['′]\s*\()/i],
    ['zi', /^([-−]\s*)?(im\s*\(\s*z\s*\)|z\s*(''|″|"|′′|’’)|z_?im(ag)?\b|zimag|z\s*imag|imag(inary)?\s*(\(|part))/i],
    ['T', /^(temp(erature)?\b|t\s*(\/|\(|\[)\s*°?\s*[ck]\b|t_?(cell|sample|oven|bath)\b)/i],
    ['t', /^(time|t)\s*(\/|\(|\[|$)|^(elapsed|test|total|run)[ _]?time|^time\b/i],
    ['cyc', /^(cycle number|z cycle|loop|cycle|scan|spectrum)\b/i],
    ['R', /^(r|res(istance)?|r_?b(ulk)?|r_?mem(brane)?|r_?hf|hfr|r_?ohm(ic)?)\s*(\/|\(|\[|$)/i],
    ['sig', /^(σ|sigma|cond(uctivity)?|kappa|κ|ionic conductivity)\b/i],
  ];
  function roleOf(h) {
    const s = low(h);
    if (!s || /^(\|z\||phase|cs\/|cp\/|re\(y\)|im\(y\)|\|y\||<ewe>|<i>|ewe|i\b|idc|vdc|ierange|zsig|zmod|zphz|pt$|i range|\|ewe\||\|i\|)/.test(s)) return null;
    for (const [r, re] of ROLE) if (re.test(s)) return r;
    return null;
  }
  /* KPA PATCH MB-H1 { */
  // Match a whole SI prefix, preserving case even for textual Ohm/Hz.
  const prefixes = { '': 1, G: 1e9, M: 1e6, k: 1e3, m: 1e-3, µ: 1e-6, μ: 1e-6, u: 1e-6, n: 1e-9, p: 1e-12 };
  function scaleOf(h, re) {
    const m = String(h).match(re);
    if (!m) return 1; // unlabelled column, working unit
    if (!Object.hasOwn(prefixes, m[1])) throw new RangeError('unknown SI prefix in ' + h);
    return prefixes[m[1]];
  }
  // "_" separates a unit too (Zreal_kohm). Ω·cm² or Ω·cm is not a resistance in Ω: refused, as an unknown prefix is.
  const zFactor = h => {
    const by = '[\\s.·⋅∙•*×_)\\]/-]*', area = '[cdmkµμ]?m\\s*(?:\\^?\\s*-?\\s*[2²]|⁻²)', ohm = '(?:Ω|ω|ohms?)';
    if (new RegExp(`${ohm}${by}(?:${area}|[cdmkµμ]?m)(?![A-Za-z0-9])|(?:${area}|cm)${by}[GMkmµμunp]?${ohm}(?![A-Za-z])`, 'i').test(h)) throw new RangeError('resistance times area or length, not ohm, in ' + h);
    const apart = /[([/]\s*([GMkmµμunp])\s+(?:Ω|ω|[Oo]hms?|OHMS?)(?![A-Za-z])/.exec(h);        // "(m Ω)"
    if (apart) return prefixes[apart[1]];
    return scaleOf(h, /(?:^|[\s([/_])([A-Za-zµμ]*)(?:Ω|ω|ohms?)(?![A-Za-z])/i);
  };
  const fFactor = h => scaleOf(h, /(?:^|[\s([/])([A-Za-zµμ]*)hz\b/i);
  /* } KPA PATCH MB-H1 was: ["  const zFactor = h => (/m\\s*(ω|ohm)/i.test(h) ? 1e-3 : /k\\s*(ω|ohm)/i.test(h) ? 1e3 : /\\bM\\s*(Ω|ohm)/.test(h) ? 1e6 : 1);"] */
  const tFactor = h => (/(\/|\(|\[)\s*(min|minutes?)\b/i.test(h) ? 60 : /(\/|\(|\[)\s*(h|hr|hours?)\s*[)\]]?/i.test(h) ? 3600 : /(\/|\(|\[)\s*ms\b/i.test(h) ? 1e-3 : 1);
  const isK = h => /(\/|\(|\[)\s*k\s*[)\]]?\s*$|\bkelvin\b/i.test(h) && !/°/.test(h);
  /* KPA PATCH MB-H1b { */
  const sigFactor = h => {
    const re = /(?:^|[\s([/])([A-Za-zµμ]*)S\s*(?:\/|·|\s)?\s*(c?m)(?![A-Za-z])/;
    const m = String(h).match(re);
    return scaleOf(h, re) * (m && m[2] === 'm' ? 1e-2 : 1);
  };
  /* } KPA PATCH MB-H1b was: ["  const sigFactor = h => (/ms\\s*\\/?\\s*cm|ms\\s*cm/i.test(h) ? 1e-3 : /s\\s*\\/\\s*m\\b|s\\s*m\\s*[-−⁻]/i.test(h) && !/cm/i.test(h) ? 1e-2 : /µs|μs|us\\s*\\/?\\s*cm/i.test(h) ? 1e-6 : 1);"] */
  /* number cells (decimal comma, minus variants); time cells may be hh:mm:ss */
  const numOf = v => (typeof Instr !== 'undefined' ? Instr.num(v) : +v);
  const timeOf = v => { const a = numOf(v); return fin(a) ? a : (typeof Instr !== 'undefined' ? Instr.hms(v) : NaN); };
  /* date-time text → ms; dd/mm or mm/dd decided when unambiguous (prefer: 'mdy' or 'dmy') */
  function dateOf(v, prefer) {
    const s = String(v || '').trim();
    let m = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})[ T](\d{1,2}):(\d{2})(?::(\d{2}(?:[.,]\d+)?))?/);
    if (m) return Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], 0) + parseFloat((m[6] || '0').replace(',', '.')) * 1000;
    m = s.match(/^(\d{1,2})[/.](\d{1,2})[/.](\d{2,4})[ T,]+(\d{1,2}):(\d{2})(?::(\d{2}(?:[.,]\d+)?))?/);
    if (m) {
      let a = +m[1], b = +m[2], y = +m[3];
      if (y < 100) y += 2000;
      let mo = a, d = b;
      if (a > 12 || (prefer === 'dmy' && b <= 12)) { mo = b; d = a; }
      return Date.UTC(y, mo - 1, d, +m[4], +m[5], 0) + parseFloat((m[6] || '0').replace(',', '.')) * 1000;
    }
    return NaN;
  }
  /* temperature written in a file name: "…_60C", "80 °C", "353K" */
  function tFromName(name) {
    const s = String(name || '');
    let m = s.match(/(?:^|[^\dA-Za-z.])([-−]?\d+(?:[.,]\d+)?)\s*(?:°\s*C|deg\s*C|degC|C)(?![A-Za-z])/i);
    if (m) return parseFloat(m[1].replace(',', '.').replace('−', '-'));
    m = s.match(/(?:^|[^\dA-Za-z.])(\d{3}(?:[.,]\d+)?)\s*K(?![A-Za-z])/);
    if (m) return parseFloat(m[1].replace(',', '.')) - TK;
    return null;
  }
  /* a table (header + rows of strings) → spectra or R / σ points */
  function fromTable(header, rows, meta = {}) {
    const roles = header.map(roleOf);
    const col = r => roles.indexOf(r);
    const iF = col('f'), iX = col('zr'), iY = col('zi'), iT = col('t'), iTe = col('T'), iC = col('cyc'), iR = col('R'), iS = col('sig');
    const get = (row, i, fn) => (i >= 0 ? fn(row[i]) : NaN);
    /* KPA PATCH MB-M1 { */
    const tf = iT >= 0 ? tFactor(header[iT]) : 1, Tk = iTe >= 0 && isK(header[iTe]);
    // a number is scaled by the header's time unit; an hh:mm:ss clock value is already in seconds
    const tOf = v => { const a = numOf(v); return fin(a) ? a * tf : timeOf(v); };
    /* } KPA PATCH MB-M1 was: ["    const tf = iT >= 0 ? tFactor(header[iT]) : 1, Tk = iTe >= 0 && isK(header[iTe]);"] */
    const Tof = row => { const v = get(row, iTe, numOf); return fin(v) ? (Tk ? v - TK : v) : NaN; };
    if (iX >= 0 && iY >= 0) {
      /* KPA PATCH MB-H1c { */
      const zxf = zFactor(header[iX]), zyf = zFactor(header[iY]), ff = iF >= 0 ? fFactor(header[iF]) : 1;
      /* } KPA PATCH MB-H1c was: ["      const zxf = zFactor(header[iX]), zyf = zFactor(header[iY]);"] */
      const neg = /^\s*[-−]/.test(header[iY]);             // a "−Z″" column already holds −Z″
      const P = [];
      for (const row of rows) {
        /* KPA PATCH MB-H1d { */
        const x = get(row, iX, numOf) * zxf, z2 = get(row, iY, numOf) * zyf, f = get(row, iF, numOf) * ff;
        /* } KPA PATCH MB-H1d was: ["        const x = get(row, iX, numOf) * zxf, z2 = get(row, iY, numOf) * zyf, f = get(row, iF, numOf);"] */
        if (!fin(x) || !fin(z2) || (iF >= 0 && !(f > 0))) continue;
        /* KPA PATCH MB-M1b { */
        P.push({ f: iF >= 0 ? f : NaN, x, y: neg ? z2 : -z2, t: get(row, iT, tOf), T: Tof(row), c: get(row, iC, numOf) });
        /* } KPA PATCH MB-M1b was: ["        P.push({ f: iF >= 0 ? f : NaN, x, y: neg ? z2 : -z2, t: get(row, iT, timeOf) * tf, T: Tof(row), c: get(row, iC, numOf) });"] */
      }
      // split into spectra: a new cycle/loop number, or a frequency that jumps back up
      const spectra = [];
      let cur = [];
      const steps = [];
      for (let i = 1; i < P.length; i++) if (fin(P[i].f) && fin(P[i - 1].f)) steps.push(Math.log10(P[i].f / P[i - 1].f));
      const dir = median(steps) || -0.1;
      for (let i = 0; i < P.length; i++) {
        const p = P[i], q = P[i - 1];
        const reset = q && ((fin(p.c) && fin(q.c) && p.c !== q.c) || (fin(p.f) && fin(q.f) && Math.sign(Math.log10(p.f / q.f)) === -Math.sign(dir) && Math.abs(Math.log10(p.f / q.f)) > 5 * Math.abs(dir) + 0.3));
        if (reset && cur.length) { spectra.push(cur); cur = []; }
        cur.push(p);
      }
      if (cur.length) spectra.push(cur);
      const out = spectra.filter(s => s.length >= 3).map(s => {
        // a spectrum stored as Z″ with the wrong sign: capacitive points must be positive
        let y = s.map(p => p.y);
        /* KPA PATCH MB-H2 { */
        // the data are kept as read (an inductive spectrum is negative); a mostly negative −Z″ is reported, not flipped
        const warn = median(y) < 0 ? '−Z″ is mostly negative (inductive data, or Z″ stored with the other sign): kept as read' : null;
        /* } KPA PATCH MB-H2 was: ["        if (median(y) < 0 && !neg) y = y.map(v => -v);"] */
        const ts = s.map(p => p.t).filter(fin), Ts = s.map(p => p.T).filter(fin);
        /* KPA PATCH MB-H2b { */
        return { f: iF >= 0 ? s.map(p => p.f) : null, x: s.map(p => p.x), y, t: ts.length ? ts[0] : NaN, tEnd: ts.length ? ts[ts.length - 1] : NaN, T: Ts.length ? mean(Ts) : NaN, ...(warn ? { warn } : {}) };
        /* } KPA PATCH MB-H2b was: ["        return { f: iF >= 0 ? s.map(p => p.f) : null, x: s.map(p => p.x), y, t: ts.length ? ts[0] : NaN, tEnd: ts.length ? ts[ts.length - 1] : NaN, T: Ts.length ? mean(Ts) : NaN };"] */
      });
      return { kind: 'spectra', spectra: out, names: { f: header[iF], x: header[iX], y: header[iY], t: iT >= 0 ? header[iT] : null, T: iTe >= 0 ? header[iTe] : null }, start: meta.start ?? null };
    }
    if (iR >= 0 || iS >= 0) {
      const rf = iR >= 0 ? zFactor(header[iR]) : 1, sf = iS >= 0 ? sigFactor(header[iS]) : 1;
      const pts = [];
      for (const row of rows) {
        const R = get(row, iR, numOf) * rf, sg = get(row, iS, numOf) * sf;
        if (!(R > 0) && !(sg > 0)) continue;
        /* KPA PATCH MB-M1c { */
        pts.push({ t: get(row, iT, tOf), T: Tof(row), R: R > 0 ? R : NaN, sig: sg > 0 ? sg : NaN });
        /* } KPA PATCH MB-M1c was: ["        pts.push({ t: get(row, iT, timeOf) * tf, T: Tof(row), R: R > 0 ? R : NaN, sig: sg > 0 ? sg : NaN });"] */
      }
      return { kind: 'points', points: pts, names: { R: iR >= 0 ? header[iR] : null, sig: iS >= 0 ? header[iS] : null, t: iT >= 0 ? header[iT] : null, T: iTe >= 0 ? header[iTe] : null }, start: meta.start ?? null };
    }
    return null;
  }
  /* a temperature log: time (s, min, h, hh:mm:ss or date-time) and temperature (°C or K) */
  function logFromTable(header, rows) {
    const iT = header.findIndex(h => roleOf(h) === 'T' || /temp/i.test(h));
    let iTime = header.findIndex(h => roleOf(h) === 't');
    const iDate = header.findIndex(h => /date|stamp|clock/i.test(h));
    if (iT < 0) return null;
    const Tk = isK(header[iT]);
    const out = { t: [], T: [], abs: null };
    const useDate = iDate >= 0 && (iTime < 0 || rows.slice(0, 5).every(r => !fin(numOf(r[iTime]))));
    if (iTime < 0 && iDate < 0) iTime = iT === 0 ? 1 : 0;
    const f = iTime >= 0 ? tFactor(header[iTime]) : 1;
    let a0 = null;
    for (const r of rows) {
      const T = numOf(r[iT]);
      if (!fin(T)) continue;
      let t;
      if (useDate) { const ms = dateOf(r[iDate]); if (!fin(ms)) continue; if (a0 === null) a0 = ms; t = (ms - a0) / 1000; }
      /* KPA PATCH MB-M1d { */
      else { const a = numOf(r[iTime]); t = fin(a) ? a * f : timeOf(r[iTime]); if (!fin(t)) continue; }
      /* } KPA PATCH MB-M1d was: ["      else { t = timeOf(r[iTime]) * f; if (!fin(t)) continue; }"] */
      out.t.push(t); out.T.push(Tk ? T - TK : T);
    }
    if (out.t.length < 2) return null;
    out.abs = useDate ? a0 : null;
    out.names = { t: useDate ? header[iDate] : header[iTime], T: header[iT] };
    return out;
  }
  /* temperature of a log at time t (s on the log's own clock), linear interpolation; NaN outside the log */
  function logAt(log, t) {
    const a = log.t;
    if (!(t >= a[0] && t <= a[a.length - 1])) return NaN;
    let lo = 0, hi = a.length - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (a[m] <= t) lo = m; else hi = m; }
    const u = a[hi] > a[lo] ? (t - a[lo]) / (a[hi] - a[lo]) : 0;
    if (u <= 0) return log.T[lo];
    if (u >= 1) return log.T[hi];
    return log.T[lo] + u * (log.T[hi] - log.T[lo]);
  }

  return { EL, leaf, normCircuit, circuitLeaves, circuitText, parseCircuit, circuitParams, zCircuit, circuitGuess, fitCustom, zOf, synth, linfit, circle, lm, orient, resistance, hfIntercept, findArc, inductance, sigma, geoRel, plateaus, windowStats, steps, arrhenius, vtf, roleOf, fromTable, logFromTable, logAt, tFromName, dateOf, mean, sd, median, TK, RG, KB };
})();
/* ---------- end VERBATIM Memb ---------- */

const fin = Number.isFinite;

/* the checks a spectrum {f, x, y} passes before Memb.resistance: equal lengths, finite points, positive frequencies */
function checkSpectrum(sp) {
  if (!sp || !Array.isArray(sp.x) || !Array.isArray(sp.y)) return { error: 'a spectrum needs x (Z′) and y (−Z″) arrays' };
  const n = sp.x.length;
  if (sp.y.length !== n) return { error: `x has ${n} points but y has ${sp.y.length}` };
  if (sp.f != null && (!Array.isArray(sp.f) || sp.f.length !== n)) return { error: `f must have one value per point (${n})` };
  const bad = [];
  // fix round 3 (#43 membrane L3): a frequency must be a finite number too (Infinity and '200' used to pass f > 0)
  for (let i = 0; i < n; i++) if (!fin(sp.x[i]) || !fin(sp.y[i]) || (sp.f && !(fin(sp.f[i]) && sp.f[i] > 0))) bad.push(i);
  if (bad.length) return { error: `point(s) ${bad.slice(0, 5).join(', ')}${bad.length > 5 ? '…' : ''} not finite numbers (or f ≤ 0)` };
  const warn = [];
  if (Memb.median(sp.y) < 0) warn.push('−Z″ is mostly negative: y must hold −Z″ (positive for a capacitive arc), not Z″');
  return { warn };
}

/* membrane resistance of one spectrum {f, x: Z', y: -Z''} (Memb.resistance); opts {method: auto|hf|arc|min|spike|fit,
   take: total|diam, fmin, fmax, blank (ohm)}.
   Guard (review of MEMBRANE-01, H1): when the spectrum shows the cusp before the low-frequency line, R_s + R_b cannot lie
   beyond Z′ at that −Z″ minimum. An arc or fit value past it (the arc apex above the highest frequency), or a
   high-frequency intercept extrapolated along a falling arc tail, is flagged (flagged: true, warning). With
   method 'auto' and take 'total' the low-frequency line (spike) is used instead, and the rejected estimate is kept
   in `rejected`. R ≤ 0 after the blank is flagged too. A method 'arc', 'spike' or 'fit' that had to be replaced by the
   high-frequency intercept keeps that R with its note, and is flagged.
   A circuit fit also returns fitResidual {relative, limit, judged}: the residual as a fraction of |Z|. Which residual is
   too large is yours to say: maxResidual (a fraction, e.g. 0.05) flags a fit above it; without it judged is false and
   nothing here says that the circuit describes the data. */
const TOL_CUSP = 0.05;
function membraneResistance(spectrum, opts = {}) {
  const chk = checkSpectrum(spectrum);
  if (chk.error) return { R: NaN, used: null, error: chk.error, note: chk.error, flagged: true };
  const o = { method: 'auto', take: 'total', ...opts };
  const blank = o.blank > 0 ? o.blank : 0;
  const r = Memb.resistance(spectrum, o);
  const warn = [...chk.warn];
  // the estimate of R_s + R_b behind r, before the blank
  const tot = o.take === 'diam' || blank ? Memb.resistance(spectrum, { ...o, take: 'total', blank: 0 }) : r;
  const s = r.s, n = s ? s.x.length : 0;
  let flag = null;
  if (n >= 3 && fin(tot.R)) {
    const mn = Memb.resistance(spectrum, { ...o, method: 'min', blank: 0 });
    const c = r.arcIdx ? r.arcIdx.cusp : s.x.indexOf(mn.R);
    const spikeAfter = c >= 0 && s.y.slice(c + 1).some(v => v > 1.2 * s.y[c] + 1e-12);
    if (spikeAfter && tot.R > s.x[c] * (1 + TOL_CUSP))
      flag = `the ${tot.used} estimate ${tot.R.toPrecision(4)} Ω lies beyond Z′ at the −Z″ minimum (${s.x[c].toPrecision(4)} Ω): the arc is not resolved (its apex may lie above the highest frequency)`;
    const partialFit = /on the high-frequency points/.test(tot.note || '');
    if (!flag && (partialFit || (tot.used === 'hf' && /extrapolated/.test(tot.note || '')))) {
      const h = Memb.hfIntercept(s), i = h.i0;
      if (i + 1 < n && s.y[i + 1] < s.y[i]) flag = `the high-frequency intercept ${tot.R.toPrecision(4)} Ω was extrapolated along a falling arc tail (−Z″ decreases over the first points)`;
      else {
        // without an arc, the intercept and the low-frequency line meet the axis at the same R (R + CPE); when they do
        // not, the first points still curve (the end of an arc above the highest frequency)
        const sp = Memb.resistance(spectrum, { ...o, method: 'spike', blank: 0 });
        if (sp.used === 'spike' && fin(sp.R) && Math.abs(sp.R - tot.R) > TOL_CUSP * Math.abs(sp.R))
          flag = `the high-frequency intercept ${tot.R.toPrecision(4)} Ω and the low-frequency line ${sp.R.toPrecision(4)} Ω disagree: the first points still curve (an arc above the highest frequency?)`;
      }
    }
  }
  let out = r;
  if (flag) {
    if (o.method === 'auto' && o.take !== 'diam') {
      const sp = Memb.resistance(spectrum, { ...o, method: 'spike' });
      if (sp.used === 'spike' && fin(sp.R)) {
        out = { ...sp, rejected: { R: r.R, used: r.used, note: r.note } };
        warn.push(`${flag}; low-frequency line (spike) used instead`);
      } else warn.push(`${flag}; no low-frequency line to use instead`);
    } else warn.push(flag);
  }
  // a method asked for by name and replaced by another one answers another question (R_s instead of R_s + R_b)
  if (['arc', 'spike', 'fit'].includes(o.method) && out.used !== o.method) {
    flag = flag || out.note;
    warn.push(`method '${o.method}' was not possible (${out.note}): R is not the value asked for`);
  }
  let fitResidual;
  if (out.used === 'fit' && out.fit && fin(out.fit.chi)) {
    const limit = o.maxResidual ?? null;
    if (limit !== null && !(typeof limit === 'number' && limit > 0)) throw new RangeError('maxResidual must be a fraction above 0');
    fitResidual = { relative: out.fit.chi, limit, judged: limit !== null };
    if (limit !== null && out.fit.chi > limit) { flag = flag || 'residual'; warn.push(`the circuit does not describe the spectrum within your limit: residual ${(100 * out.fit.chi).toPrecision(3)} % of |Z|, limit ${+(100 * limit).toPrecision(3)} %`); }
  }
  if (fitResidual) out = { ...out, fitResidual };
  if (fin(out.R) && !(out.R > 0)) warn.push(blank ? `R ≤ 0 after subtracting the blank (${blank} Ω)` : 'R ≤ 0');
  return warn.length ? { ...out, flagged: !!flag || !(out.R > 0), warning: warn.join('; ') } : { ...out, flagged: false };
}

/* conductivity of one sample at one temperature from repeated resistances: mean, SD, CV and relative uncertainty
   (statistics and geometry combined), as the single-temperature table of the V3 app */
function conductivity(R, geometry) {
  if (!geometry || typeof geometry !== 'object') return { error: 'geometry is required ({kind, thick, area} or {kind: \'in\', gap, width, thick})' };
  const all = Array.isArray(R) ? R : [R];
  // numbers, or numeric text; only finite positive resistances count (R and σ use the same valid set)
  const val = all.map(v => (typeof v === 'string' && v.trim() !== '' ? Number(v) : typeof v === 'number' ? v : NaN));
  const rejected = val.map((v, i) => (fin(v) && v > 0 ? -1 : i)).filter(i => i >= 0);
  const Rs = val.filter(v => fin(v) && v > 0), sig = Rs.map(r => Memb.sigma(r, geometry));
  const base = { n: all.length, nValid: Rs.length, rejected };
  if (!Rs.length) return { ...base, error: 'no finite positive resistance' };
  if (!sig.every(fin)) return { ...base, error: 'the geometry is incomplete (thickness and area, or gap, width and thickness, must be > 0)' };
  const sm = Memb.mean(sig), ssd = Memb.sd(sig);
  const out = { ...base, R: Memb.mean(Rs), Rsd: Memb.sd(Rs), sig: sm, sigSd: ssd, cv: sig.length > 1 ? ssd / sm * 100 : NaN,
    uRel: Math.hypot(sig.length > 1 ? ssd / sm / Math.sqrt(sig.length) : 0, Memb.geoRel(geometry)) };
  const w = [];
  if (rejected.length) w.push(`${rejected.length} value(s) rejected (not a finite positive resistance): index ${rejected.join(', ')}`);
  if (Rs.length === 1) w.push('one valid replicate: uRel holds the geometry term only');
  return w.length ? { ...out, warning: w.join('; ') } : out;
}

/* Temperature program (mbCompute): measurements [{x (time s or index), T (°C), R (ohm) | sig (S/cm), fixed?: true when
   T was typed rather than logged, key?}], geometry, opts:
   {n=3, dev=1 (% scatter), drift=1 (%), tolT=1 (°C), extend=false, manual (Set of keys),
    branch='all'|'heating'|'cooling', exclude (Set of plateau keys), weights='none'|'sd', arrForm='lnS'|'sT',
    vForm='sqrt'|'none', t0Mode='auto'|'free'|'fixed'|'tg', Tg (°C), t0Off=50 (K), T0 (°C)}
   -> {pts, steps, pl (plateaus with sig, sigSd, R, uRel, branch, key), fitPts, arr, vtf, t0Mode} */
function temperatureSeries(measurements, geometry, opts = {}) {
  if (!Array.isArray(measurements)) return { error: 'measurements must be an array of {x, T, R | sig}' };
  if (!geometry || typeof geometry !== 'object') return { error: 'geometry is required ({kind, thick, area} or {kind: \'in\', gap, width, thick})' };
  // exclude and manual: a Set or an Array of keys
  const asSet = v => (v instanceof Set ? v : Array.isArray(v) ? new Set(v) : v);
  const sel = { n: 3, dev: 1, drift: 1, tolT: 1, extend: false, ...opts, manual: asSet(opts.manual) || null };
  const F = { arrForm: 'lnS', t0Mode: 'auto', t0Off: 50, vForm: 'sqrt', weights: 'none', branch: 'all', ...opts, exclude: asSet(opts.exclude) || new Set() };
  const sigOf = m => (fin(m.sig) ? m.sig : Memb.sigma(m.R, geometry));
  // only finite positive R or σ, at a temperature above absolute zero; the others are listed in `rejected`
  const keyed = measurements.map((m, k) => ({ ...m, key: m.key ?? k }));
  const good = m => fin(m.T) && m.T > -Memb.TK && ((fin(m.R) && m.R > 0) || (fin(m.sig) && m.sig > 0)) && !(fin(m.sig) && !(m.sig > 0)) && !(fin(m.R) && !(m.R > 0));
  const rejected = keyed.filter(m => !good(m)).map(m => m.key);
  // the plateau test runs on one quantity: R, or the R the geometry gives for a σ (R = σ(1 Ω) / σ). Without a
  // geometry, σ-only series use 1/σ, and a series mixing R and σ is refused.
  const kG = Memb.sigma(1, geometry), mixed = keyed.some(m => good(m) && fin(m.sig)) && keyed.some(m => good(m) && !fin(m.sig));
  if (mixed && !fin(kG)) return { error: 'R and σ measurements are mixed: a complete geometry is needed to put them on one scale', rejected };
  const pts = keyed.filter(good)
    .map(m => ({ x: m.x, T: m.T, v: fin(m.sig) ? (fin(kG) ? kG / m.sig : 1 / m.sig) : m.R, key: m.key, m, fixed: !!m.fixed })).sort((a, b) => a.x - b.x);
  const P = Memb.plateaus(pts, { n: sel.n, dev: sel.dev, drift: sel.drift, tolT: sel.tolT, extend: sel.extend, manual: sel.manual || null });
  const seen = {};
  const pl = P.plateaus.map(p => {
    if (!p.pts || !p.pts.length) return { ...p, ok: false };
    let key = `${Math.round(p.T)}${(p.branch || 'h')[0]}`;
    seen[key] = (seen[key] || 0) + 1;
    if (seen[key] > 1) key += seen[key];
    const sig = p.pts.map(q => sigOf(q.m)), sm = Memb.mean(sig), ssd = Memb.sd(sig);
    const Rv = p.pts.map(q => q.m.R).filter(fin);
    return { ...p, key, sig: sm, sigSd: ssd, R: Rv.length ? Memb.mean(Rv) : NaN, Rsd: Rv.length > 1 ? Memb.sd(Rv) : NaN, ok: true,
      uRel: Math.hypot(sig.length > 1 ? ssd / sm / Math.sqrt(sig.length) : 0, Memb.geoRel(geometry)) };
  });
  const fitPts = pl.filter(p => p.ok && fin(p.sig) && !F.exclude.has(p.key) && (F.branch === 'all' || p.branch === F.branch));
  const TC = fitPts.map(p => p.T), sg = fitPts.map(p => p.sig);
  let w = null;
  if (F.weights === 'sd') {
    const ws = fitPts.map(p => (p.sigSd > 0 ? (p.sig / p.sigSd) ** 2 : NaN));
    const med = Memb.median(ws.filter(fin)) || 1;
    w = ws.map(v => (fin(v) ? v : med));
  }
  const arr = TC.length >= 2 ? Memb.arrhenius(TC, sg, w, F.arrForm) : { error: 'at least 2 stable temperatures are needed' };
  let vopt = { form: F.vForm };
  const Tg = fin(F.Tg) ? F.Tg + Memb.TK : NaN;
  const mode = F.t0Mode === 'auto' ? (fin(Tg) ? 'tg' : 'free') : F.t0Mode;
  if (mode === 'tg') vopt = fin(Tg) ? { ...vopt, t0Mode: 'fixed', T0: Tg - (fin(F.t0Off) ? F.t0Off : 50) } : null;
  else if (mode === 'fixed') vopt = fin(F.T0) ? { ...vopt, t0Mode: 'fixed', T0: F.T0 + Memb.TK } : null;
  const vtf = !vopt ? { error: mode === 'tg' ? 'enter Tg (from DSC) to fix T₀ = Tg − offset' : 'enter the fixed T₀' } : TC.length >= 2 ? Memb.vtf(TC, sg, w, vopt) : { error: 'at least 2 stable temperatures are needed' };
  return { pts, steps: P.steps, pl, fitPts, arr, vtf, t0Mode: mode, rejected };
}


/* Oven program as a temperature log (progSetpoints, reachTime and buildProg of electrochemical-analysis V3.html, blocks
   "VERBATIM EA a-b" unchanged). P: {list (typed setpoints, '20, 40, 60'), T0, T1, step, back (and back down), hold (min,
   one value or one per setpoint), rate, rateDown (°C/min), cool ('natural' to read the end of each cooling ramp from the
   resistance), start ('YYYY-MM-DDTHH:MM' clock time of time zero), delay (min after the first spectrum)}.
   opts: series = [{t (s), v (R, or 1/sigma)}] of the measured spectra on the program time axis, or a function of the
   clock origin returning it (only for natural cooling); sel = {n=3, dev=1 (%), drift=1 (%)} the plateau limits.
   -> {log: {t, T, abs, prog: true, gaps}, pts, sp, holds, up, down, natural, found, natSeg, cut, t0, t1, typed, abs} | {err} */
function ovenProgram(P, opts = {}) {
  const S = { mb: { sel: { n: 3, dev: 1, drift: 1, ...(opts.sel || {}) } } };
  const Dunn = (() => {
/* VERBATIM Dunn.mjs 5-14 */
  const NUM_RE = /^[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+-]?\d+)?$/;
  function toNum(c) {
    if (c === null || c === undefined) return null;
    if (typeof c === 'number') return Number.isFinite(c) ? c : null;
    if (typeof c !== 'string') return null;
    const s = c.trim().replace(/[−‒–]/g, '-').replace(/[\s  ]/g, '');
    if (!s || !NUM_RE.test(s)) return null;
    const v = parseFloat(s.replace(',', '.'));
    return Number.isFinite(v) ? v : null;
  }
/* end VERBATIM */
    return { toNum };
  })();
  const progSeries = abs => (typeof opts.series === 'function' ? opts.series(abs) : (opts.series || []).slice().sort((a, b) => a.t - b.t));
/* VERBATIM EA 10110-10110 */
  const mbFin = Number.isFinite;
/* end VERBATIM */
/* VERBATIM EA 10397-10416 */
  /* ---------- the oven program as a temperature log ----------
     setpoints: typed, or from start to final by the step (and back); hold at each (one value, or one per setpoint, the
     last repeated); linear ramps at the heating or cooling rate; time zero = the first spectrum + the start delay, or
     the clock time typed. Before the start and after the end, the first and last setpoints. */
  const numList = v => String(v ?? '').split(/[;,\s]+/).filter(Boolean).map(Dunn.toNum).filter(mbFin);
  function progSetpoints(P) {
    const typed = numList(P.list);
    if (typed.length) return { sp: typed, typed: true };
    if (!mbFin(P.T0) || !mbFin(P.T1)) return { sp: [], err: 'Enter the start and final temperatures.' };
    if (P.T1 !== P.T0 && !(P.step > 0)) return { sp: [], err: 'Enter a step larger than 0.' };
    const dir = P.T1 >= P.T0 ? 1 : -1, sp = [];
    for (let k = 0; k < 400 && P.T1 !== P.T0; k++) {
      const T = +(P.T0 + dir * k * P.step).toFixed(6);
      if (dir * (T - P.T1) > 1e-9) break;
      sp.push(T);
    }
    if (!sp.length || Math.abs(sp[sp.length - 1] - P.T1) > 1e-9) sp.push(P.T1);
    if (P.back) for (let k = sp.length - 2; k >= 0; k--) sp.push(sp[k]);
    return { sp, typed: false };
  }
/* end VERBATIM */
/* VERBATIM EA 10425-10491 */
  /* natural cooling: after the ramp starts (tFrom), R leaves the level of the previous step and settles at a new one
     (n points within the scatter and drift limits of step 3). The hold ends when R leaves that level again, so the
     setpoint was reached a hold time earlier (the membrane lag cancels); for the last step reached, when R settles.
     Returns { t: arrival (s), end: end of the hold or null, n: spectra after tFrom } */
  function reachTime(ser, tFrom, holdPrev, hold) {
    const sel = S.mb.sel, n = Math.max(3, Math.round(sel.n || 3)), dev = sel.dev ?? 1, dr = sel.drift ?? 1;
    const before = ser.filter(q => q.t <= tFrom && q.t >= tFrom - Math.min(holdPrev, 10 * 60));
    const ref = before.length ? Memb.mean(before.map(q => q.v)) : (ser.filter(q => q.t <= tFrom).pop() || {}).v;
    const after = ser.filter(q => q.t > tFrom);
    const leave = Math.max(3 * dev, 2) / 100;
    for (let j = 0; j + n <= after.length; j++) {
      const w = after.slice(j, j + n), st = Memb.windowStats(w.map(q => ({ x: q.t, v: q.v, T: 0 })));
      if (mbFin(ref) && Math.abs(st.mean / ref - 1) < leave) continue;              // still at the previous level
      if (!(st.cv <= dev + 1e-9 && st.drift <= dr + 1e-9)) continue;
      const settle = w[0].t, level = st.mean;
      let last = j + n - 1;
      while (last + 1 < after.length && Math.abs(after[last + 1].v / level - 1) <= leave) last++;
      if (last + 1 >= after.length) return { t: settle, end: null, n: after.length };
      const end = (after[last].t + after[last + 1].t) / 2;
      return { t: Math.min(settle, Math.max(tFrom, end - hold)), end, n: after.length };
    }
    return { t: null, end: null, n: after.length };
  }
  function buildProg(P) {
    const { sp, err, typed } = progSetpoints(P);
    if (err) return { err };
    if (sp.length > 400) return { err: 'More than 400 setpoints: check the step.' };
    const hl = numList(P.hold);
    if (!hl.length || hl.some(h => h < 0)) return { err: 'Enter the hold time at each step (min).' };
    const holds = sp.map((_, k) => hl[Math.min(k, hl.length - 1)]);
    const natural = P.cool === 'natural';
    const up = P.rate > 0 ? P.rate : null, down = natural ? null : P.rateDown > 0 ? P.rateDown : up;
    if (sp.some((T, k) => k && T > sp[k - 1]) && !up) return { err: 'Enter the heating rate (°C/min).' };
    if (!natural && sp.some((T, k) => k && T < sp[k - 1]) && !down) return { err: 'Enter the cooling rate (°C/min).' };
    // the clock time as written (instrument start times are read the same way, without a time zone)
    const cm = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}(?:\.\d+)?))?/.exec(P.start || '');
    const abs = cm ? Date.UTC(+cm[1], +cm[2] - 1, +cm[3], +cm[4], +cm[5], 0) + (cm[6] ? parseFloat(cm[6]) * 1000 : 0) : NaN;
    const absV = mbFin(abs) ? abs : null;
    const t0 = absV !== null ? 0 : (P.delay || 0) * 60;
    const pts = [[t0, sp[0]], [t0 + holds[0] * 60, sp[0]]];
    const found = [], natSeg = [];
    let t = t0 + holds[0] * 60, cut = null, ser = null;
    for (let k = 1; k < sp.length; k++) {
      const d = sp[k] - sp[k - 1];
      if (d < 0 && natural) {
        // natural cooling: the end of the ramp is read from the resistance
        if (!ser) ser = progSeries(absV);
        const r = reachTime(ser, t, holds[k - 1] * 60, holds[k] * 60);
        if (r.t === null) { cut = { k, T: sp[k], none: r.n === 0 }; break; }
        found.push({ from: sp[k - 1], to: sp[k], dt: r.t - t });
        natSeg.push([t, r.t]);
        t = r.t;
        if (r.end !== null) { pts.push([t, sp[k]]); t = r.end; pts.push([t, sp[k]]); continue; }
      } else t += d ? Math.abs(d) / (d > 0 ? up : down) * 60 : 0;
      pts.push([t, sp[k]]);
      t += holds[k] * 60;
      pts.push([t, sp[k]]);
    }
    const BIG = 1e8;
    // a program cut short (a cooling step not found) gives no temperature after its last known point
    const tail = cut ? [] : [[t + BIG, sp[sp.length - 1]]];
    let all = [[t0 - BIG, sp[0]], ...pts, ...tail];
    // inside a natural-cooling ramp the temperature is not known: no value there
    if (natSeg.length) all = all.flatMap(q => { const g = natSeg.find(([a, b]) => q[0] === b && b - a > 2); return g ? [[g[0] + 1e-3, NaN], [g[1] - 1e-3, NaN], q] : [q]; });
    const log = { t: all.map(q => q[0]), T: all.map(q => q[1]), abs: absV, names: { t: 'program time', T: 'setpoint' }, file: 'oven program', prog: true, gaps: natSeg };
    return { log, pts, sp, holds, up, down, natural, found, natSeg, cut, t0, t1: t, typed, abs: absV };
  }
/* end VERBATIM */
  return buildProg(P);
}

export { Instr, Memb, membraneResistance, conductivity, temperatureSeries, ovenProgram };
