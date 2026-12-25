// KPA-INSTRUMENT-IO-01: reading electrochemistry instrument files and writing workbooks - BioLogic EC-Lab binary
// .mpr, text exports (EC-Lab .mpt, Gamry .DTA, CH Instruments, Arbin, Neware, Autolab NOVA, any labelled table),
// .xlsx workbooks (read and write, no library), CSV; column roles and units by header (time s, potential V, current A),
// scan rate from the header or the time column, technique, and CV / charge-discharge column pairs.
// Ported from Thuan PHAM, electrochemical-analysis V3 (modules Instr, Mpr, XLSXIO and Dunn - Dunn.parseText and
// analyzeSheet build the column pairs - and the UI functions decodeText, mprSheets, tabOfSheet, instrDatasets,
// readFiles). Used with the author's permission, confirmed to the repository owner; no open-source license is
// asserted. The VERBATIM blocks are sources/thuan-electrochemistry/modules/{Dunn,Instr,Mpr,XLSXIO}.mjs unchanged,
// without their export lines; everything after them is a KPA wrapper that follows the UI code.
//
// Runtime: any ES2020 runtime for text and .mpr; .xlsx writing needs Blob (browsers, Node >= 18); .xlsx reading needs
// DecompressionStream and DOMParser (browsers; in Node pass a DOMParser implementation as opts.DOMParser).

/* ---------- VERBATIM Dunn ---------- */
const Dunn = (() => {
  'use strict';

  /* ---------- numbers & text ---------- */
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
  function cleanCell(s) {
    let t = String(s).trim();
    if (t.length >= 2 && t[0] === '"' && t[t.length - 1] === '"') t = t.slice(1, -1).trim();
    if (t === '') return null;
    const n = toNum(t);
    return n !== null ? n : t;
  }

  /* Delimited text: detect tab / semicolon / comma / whitespace and decimal commas */
  function parseText(text) {
    const lines = text.replace(/^﻿/, '').replace(/\r\n?/g, '\n').split('\n');
    const nonEmpty = lines.filter(l => l.trim() !== '');
    const tail = nonEmpty.slice(Math.floor(nonEmpty.length * 0.4)).slice(0, 400);
    const splitters = [
      { name: 'tab', fn: l => l.split('\t') },
      { name: 'semicolon', fn: l => l.split(';') },
      { name: 'comma', fn: l => l.split(',') },
      { name: 'space', fn: l => l.trim().split(/\s+/) },
    ];
    let best = null;
    for (const sp of splitters) {
      let good = 0;
      for (const l of tail) {
        const ne = sp.fn(l).map(s => s.trim()).filter(s => s !== '');
        if (ne.length >= 2 && ne.every(s => toNum(s) !== null)) good++;
      }
      if (!best || good > best.good) best = { sp, good };
    }
    const sp = best.sp;
    return lines.map(l => {
      if (l.trim() === '') return [];
      if (sp.name === 'space' && /[A-Za-z]/.test(l)) {
        const row = l.trim().split(/\t|\s{2,}/).map(cleanCell);
        row._alt = l.trim().split(/\s+/).map(cleanCell);
        row._line = l.trim();
        return row;
      }
      const row = sp.fn(l).map(cleanCell);
      row._line = l.trim();
      return row;
    });
  }

  /* ---------- header interpretation ---------- */
  const SR_RE = /(\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?)\s*(µ|μ|u|m)?\s*V\s*(?:\/\s*s(?:ec)?\b|[\s.·*]*s\s*\^?\s*[-−‑]\s*1|[\s.·*]*s⁻¹)/i;
  const SR_RE2 = /(\d+(?:[.,]\d+)?)\s*(µ|μ|u|m)Vs(?![a-z])/i;
  function findScanRate(text) {
    if (!text) return null;
    const s = String(text);
    const m = s.match(SR_RE) || s.match(SR_RE2);
    if (!m) return null;
    const v = parseFloat(m[1].replace(',', '.'));
    if (!Number.isFinite(v) || v <= 0) return null;
    const p = (m[2] || '').toLowerCase();
    return p === 'm' ? v : (p === 'µ' || p === 'μ' || p === 'u') ? v / 1000 : v * 1000;
  }
  function findAllScanRates(text) {
    const out = [];
    const re = new RegExp(SR_RE.source, 'gi');
    let m;
    while ((m = re.exec(text))) out.push(findScanRate(m[0]));
    if (!out.length) {
      const re2 = new RegExp(SR_RE2.source, 'gi');
      while ((m = re2.exec(text))) out.push(findScanRate(m[0]));
    }
    return out.filter(v => v !== null);
  }
  function stripSR(h) {
    return String(h).replace(new RegExp(SR_RE.source, 'gi'), ' ').replace(new RegExp(SR_RE2.source, 'gi'), ' ');
  }
  function currentUnit(h) {
    if (!h) return null;
    const s = stripSR(h);
    let m = s.match(/[(\[]\s*((?:n|µ|μ|u|m)?A(?:[^)\]]*)?)\s*[)\]]/) || s.match(/\/\s*((?:n|µ|μ|u|m)?A(?:\s*(?:\/|·|\.|\s)\s*(?:cm\S*|g\S*|mg\S*))?)\s*$/);
    if (!m) m = s.match(/(?:^|\s)((?:n|µ|μ|u|m)?A(?:\s*(?:\/|·|\.)\s*\S+)?)\s*$/);
    if (!m) return null;
    const label = m[1].trim().replace(/μ/g, 'µ').replace(/^u/, 'µ');
    const pm = label.match(/^(n|µ|m)?A/);
    if (!pm) return null;
    return { label, prefix: pm[1] || '', rest: label.slice(pm[0].length).trim() };
  }
  const PREFIX = { '': 1, m: 1e-3, 'µ': 1e-6, n: 1e-9 };
  /* potential unit declared in a header, if any: 'mV', 'V' or null */
  function potentialUnitHint(h) {
    if (!h) return null;
    const t = stripSR(h);
    if (/(?:[(\[\/]\s*)mV\b/i.test(t)) return 'mV';
    if (/(?:[(\[\/]\s*)V\b/.test(t)) return 'V';
    return null;
  }

  /* ---------- sheet → datasets ---------- */
  /*
    The sheet is read as one table from the first rows that hold numbers down to the end.
    Empty cells and cells that are not numbers (text, units, error values) are ignored:
    a row enters a pair only when both its potential and current cells are numbers.
  */
  function analyzeSheet(rawRows, src) {
    const rows = rawRows.map(r => {
      if (!r) return [];
      const out = r.map(c => (typeof c === 'string' ? (toNum(c) !== null ? toNum(c) : (c.trim() === '' ? null : c.trim())) : (typeof c === 'number' && Number.isFinite(c) ? c : null)));
      out._alt = r._alt; out._line = r._line;
      return out;
    });
    const numCount = r => { let n = 0; if (r) for (const c of r) if (typeof c === 'number') n++; return n; };
    let start = -1;
    for (let k = 0; k < rows.length; k++) {
      if (numCount(rows[k]) >= 2 && numCount(rows[k + 1]) >= 2 && numCount(rows[k + 2]) >= 2) { start = k; break; }
    }
    if (start < 0) return { datasets: [], warnings: [`${src.label}: no numeric data was found.`] };
    const data = rows.slice(start);
    let ncols = 0;
    for (const r of data) if (r.length > ncols) ncols = r.length;
    const hdr = [];
    for (let k = start - 1; k >= 0 && hdr.length < 3; k--) {
      const r = rows[k];
      if (!r || r.every(c => c === null)) break;
      hdr.unshift(r);
    }
    return buildPairs(data, hdr, ncols, src, 0);
  }

  /*
    Columns are paired by position among the columns that hold data: 1st = potential,
    2nd = current, 3rd = potential, 4th = current, and so on. Empty or text-only columns
    are skipped. Header rows are optional; when present they only label the pairs and
    suggest a scan rate.
  */
  function buildPairs(data, hdr, ncols, src, block) {
    const warnings = [];
    const H = hdr.map((r, k) => {
      let row = r;
      const isLast = k === hdr.length - 1;
      if (isLast && row._alt && row.filter(c => c !== null).length !== ncols && row._alt.length === ncols) row = row._alt;
      const out = [];
      let last = null;
      for (let c = 0; c < ncols; c++) {
        let v = row[c] === undefined || row[c] === null ? null : String(row[c]).trim();
        if (v === '') v = null;
        if (!isLast) { if (v !== null) last = v; else v = last; }
        out.push(v);
      }
      return out;
    });
    const lastRow = H.length ? H[H.length - 1] : new Array(ncols).fill(null);
    const upper = H.slice(0, -1);
    const all = [];
    let maxN = 0;
    for (let c = 0; c < ncols; c++) {
      const raw = data.map(r => (r[c] === undefined ? null : r[c]));
      const arr = raw.map(v => (typeof v === 'number' ? v : null));
      const n = arr.filter(v => v !== null).length;
      const text = raw.filter(v => typeof v === 'string').length;
      maxN = Math.max(maxN, n);
      all.push({ c, head: lastRow[c], upper: upper.map(u => u[c]).filter(Boolean), raw, arr, n, text });
    }
    const minN = 10;
    const cols = [];
    for (const col of all) {
      if (col.n >= minN) { cols.push(col); continue; }
      if (col.n > 0) warnings.push(`${src.label}: column ${colLetter(col.c)} holds only ${col.n} number${col.n === 1 ? '' : 's'} and was skipped.`);
      else if (col.text > 0 && col.c < (all.filter(x => x.n >= minN).pop() || { c: -1 }).c) warnings.push(`${src.label}: column ${colLetter(col.c)} holds no numbers and was skipped.`);
    }
    const nPairs = Math.floor(cols.length / 2);
    if (cols.length % 2) warnings.push(`${src.label}: column ${colLetter(cols[cols.length - 1].c)} has no current column after it and was ignored.`);
    let lineSRs = null;
    const lastHdr = hdr[hdr.length - 1];
    if (lastHdr && lastHdr._line) {
      lineSRs = findAllScanRates(lastHdr._line);
      if (lineSRs.length !== nPairs) lineSRs = null;
    }
    const datasets = [];
    for (let k = 0; k < nPairs; k++) {
      const pc = cols[2 * k], ic = cols[2 * k + 1];
      const E = [], Iv = [];
      let skipped = 0;
      for (let r = 0; r < data.length; r++) {
        const e = pc.arr[r], cur = ic.arr[r];
        if (e !== null && cur !== null) { E.push(e); Iv.push(cur); }
        else if (pc.raw[r] !== null || ic.raw[r] !== null) skipped++;
      }
      const pl = colLetter(pc.c), il = colLetter(ic.c);
      if (E.length < 10) { warnings.push(`${src.label}: pair ${k + 1} (columns ${pl}, ${il}) has fewer than 10 numeric rows and was skipped.`); continue; }
      let sr = null, srSource = null;
      const tries = [
        [ic.head, 'column header'], [pc.head, 'column header'],
        ...ic.upper.map(u => [u, 'group header']), ...pc.upper.map(u => [u, 'group header']),
      ];
      for (const [t, w] of tries) { const v = findScanRate(t); if (v !== null) { sr = v; srSource = w; break; } }
      if (sr === null && lineSRs) { sr = lineSRs[k]; srSource = 'header line'; }
      if (sr === null && nPairs === 1 && src.sheet) { const v = findScanRate(src.sheet); if (v !== null) { sr = v; srSource = 'sheet name'; } }
      if (sr === null && nPairs === 1 && src.file) { const v = findScanRate(src.file); if (v !== null) { sr = v; srSource = 'file name'; } }
      datasets.push({
        file: src.file, sheet: src.sheet, block, pair: k + 1, nPairs,
        pCol: pl, iCol: il, pHead: pc.head || null, iHead: ic.head || null,
        E: Float64Array.from(E), Iraw: Float64Array.from(Iv), skipped,
        sr, srSource, unit: currentUnit(ic.head), eUnit: potentialUnitHint(pc.head),
      });
    }
    if (!nPairs) warnings.push(`${src.label}: at least two numeric columns (potential, current) are needed.`);
    return { datasets, warnings };
  }
  function colLetter(i) { let s = ''; i++; while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); } return s; }

  /* bring all currents to one unit when only the SI prefix differs */
  function harmonizeUnits(datasets) {
    const counts = {};
    for (const d of datasets) if (d.unit) counts[d.unit.label] = (counts[d.unit.label] || 0) + 1;
    const labels = Object.keys(counts).sort((a, b) => counts[b] - counts[a]);
    const target = labels.length ? datasets.find(d => d.unit && d.unit.label === labels[0]).unit : null;
    let mixed = false;
    for (const d of datasets) {
      let f = 1;
      if (target && d.unit && d.unit.label !== target.label) {
        if (d.unit.rest === target.rest) f = PREFIX[d.unit.prefix] / PREFIX[target.prefix];
        else mixed = true;
      }
      d.I = f === 1 ? d.Iraw : d.Iraw.map(x => x * f);
      d.scaled = f !== 1;
    }
    return { label: target ? target.label : 'a.u.', mixed };
  }

  /* ---------- sweeps ---------- */
  function movAvg(a, w) {
    if (!(w > 1)) return a;
    const h = Math.floor(w / 2), n = a.length, out = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      let s = 0, c = 0;
      for (let k = Math.max(0, i - h); k <= Math.min(n - 1, i + h); k++) { s += a[k]; c++; }
      out[i] = s / c;
    }
    return out;
  }
  function segments(E) {
    const n = E.length;
    let lo = Infinity, hi = -Infinity;
    for (const e of E) { if (e < lo) lo = e; if (e > hi) hi = e; }
    const tol = Math.max((hi - lo) * 0.02, 1e-12);
    const turns = [0];
    let dir = 0, ext = 0;
    for (let i = 1; i < n; i++) {
      if (dir === 0) {
        if (E[i] - E[0] > tol) { dir = 1; ext = i; } else if (E[0] - E[i] > tol) { dir = -1; ext = i; }
        continue;
      }
      if (dir === 1) {
        if (E[i] >= E[ext]) ext = i;
        else if (E[ext] - E[i] > tol) { turns.push(ext); dir = -1; ext = i; }
      } else {
        if (E[i] <= E[ext]) ext = i;
        else if (E[i] - E[ext] > tol) { turns.push(ext); dir = 1; ext = i; }
      }
    }
    if (turns[turns.length - 1] !== n - 1) turns.push(n - 1);
    const segs = [];
    for (let k = 0; k < turns.length - 1; k++) {
      const a = turns[k] + (k > 0 ? 1 : 0), b = turns[k + 1];
      if (b - a < 3) continue;
      segs.push({ a, b, dir: E[b] > E[a] ? 1 : -1, cov: Math.abs(E[b] - E[a]) });
    }
    return { segs, lo, hi };
  }
  function makePiece(E, I, a, b) {
    const idx = [];
    for (let i = a; i <= b; i++) idx.push(i);
    idx.sort((x, y) => E[x] - E[y]);
    return { E: Float64Array.from(idx, i => E[i]), I: Float64Array.from(idx, i => I[i]) };
  }
  function interpPiece(p, e) {
    const E = p.E, n = E.length;
    if (e < E[0] - 1e-9 || e > E[n - 1] + 1e-9) return null;
    if (e <= E[0]) return p.I[0];
    if (e >= E[n - 1]) return p.I[n - 1];
    let lo = 0, hi = n - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (E[m] <= e) lo = m; else hi = m; }
    const e0 = E[lo], e1 = E[hi];
    if (e1 === e0) return (p.I[lo] + p.I[hi]) / 2;
    return p.I[lo] + (p.I[hi] - p.I[lo]) * (e - e0) / (e1 - e0);
  }
  function interpBranch(br, e) {
    let s = 0, c = 0;
    for (const p of br.pieces) { const v = interpPiece(p, e); if (v !== null) { s += v; c++; } }
    return c ? s / c : NaN;
  }
  /*
    Cycles: two consecutive full sweeps of opposite direction (a full sweep covers
    ≥ 90 % of the longest sweep). Leading/trailing partial sweeps are not part of a cycle.
  */
  function findCycles(seg) {
    const segs = seg.segs;
    if (!segs.length) return [];
    const maxCov = Math.max(...segs.map(x => x.cov));
    if (maxCov < 0.9 * (seg.hi - seg.lo)) return [];
    const full = segs.map(x => x.cov >= 0.9 * maxCov);
    const out = [];
    let i = 0;
    while (i + 1 < segs.length) {
      if (full[i] && full[i + 1] && segs[i].dir !== segs[i + 1].dir) {
        out.push(segs[i].dir > 0 ? { pos: i, neg: i + 1, first: i } : { pos: i + 1, neg: i, first: i });
        i += 2;
      } else i++;
    }
    return out;
  }
  function cycleInfo(E) {
    const seg = segments(E);
    return { seg, cycles: findCycles(seg) };
  }
  /* choice: {mode:'last'} | {mode:'avg'} | {mode:'n', n} → sweep indices used for each direction */
  function pickCycles(info, choice) {
    const { seg, cycles } = info;
    if (!cycles.length) {
      const range = seg.hi - seg.lo;
      const side = dir => {
        const idx = seg.segs.map((x, k) => k).filter(k => seg.segs[k].dir === dir);
        if (!idx.length) return [];
        const maxCov = Math.max(...idx.map(k => seg.segs[k].cov));
        if (maxCov < 0.9 * range) return idx;
        return [idx.filter(k => seg.segs[k].cov >= 0.9 * maxCov).pop()];
      };
      return { pos: side(1), neg: side(-1), label: 'joined sweeps', joined: true, cycle: null, note: null };
    }
    if (choice && choice.mode === 'avg') {
      return { pos: cycles.map(c => c.pos), neg: cycles.map(c => c.neg), label: `average of ${cycles.length} cycle${cycles.length === 1 ? '' : 's'}`, cycle: 'avg', note: null };
    }
    let k = cycles.length - 1, note = null;
    if (choice && choice.mode === 'n') {
      if (choice.n >= 1 && choice.n <= cycles.length) k = choice.n - 1;
      else note = `cycle ${choice.n} not found; cycle ${cycles.length} used`;
    }
    return { pos: [cycles[k].pos], neg: [cycles[k].neg], label: `cycle ${k + 1} of ${cycles.length}`, cycle: k + 1, note };
  }
  function branchFrom(E, I, seg, idxs) {
    if (!idxs.length) return null;
    const pieces = idxs.map(k => makePiece(E, I, seg.segs[k].a, seg.segs[k].b));
    let lo = Infinity, hi = -Infinity;
    for (const p of pieces) { lo = Math.min(lo, p.E[0]); hi = Math.max(hi, p.E[p.E.length - 1]); }
    return { pieces, lo, hi };
  }
  function prepare(d, opts, choice) {
    const I = movAvg(d.I, opts.smooth);
    const info = d.cycInfo || cycleInfo(d.E);
    const pick = pickCycles(info, choice);
    return { seg: info.seg, pick, pos: branchFrom(d.E, I, info.seg, pick.pos), neg: branchFrom(d.E, I, info.seg, pick.neg), sweeps: info.seg.segs.length, nCycles: info.cycles.length };
  }
  function niceStep(raw) {
    const opts = [0.5, 1, 2, 2.5, 5, 10, 20, 25, 50, 100, 200, 500, 1000];
    for (const o of opts) if (o >= raw) return o;
    return 1000;
  }
  function buildGrid(preps, opts) {
    let lo = -Infinity, hi = Infinity;
    for (const p of preps) {
      for (const b of [p.pos, p.neg]) { if (!b) continue; lo = Math.max(lo, b.lo); hi = Math.min(hi, b.hi); }
    }
    const auto = { lo, hi };
    if (!(hi > lo)) return { error: 'The potential ranges of the selected curves do not overlap.', auto };
    const trim = (opts.trim || 0) / 1000;
    let a = lo + trim, b = hi - trim;
    if (opts.eMin !== null && opts.eMin !== undefined && Number.isFinite(opts.eMin)) a = Math.max(a, opts.eMin);
    if (opts.eMax !== null && opts.eMax !== undefined && Number.isFinite(opts.eMax)) b = Math.min(b, opts.eMax);
    if (!(b > a)) return { error: 'The potential window is empty. Widen it or reduce the vertex exclusion.', auto };
    const autoStep = niceStep((b - a) * 1000 / 250);
    const stepMV = opts.step && opts.step > 0 ? opts.step : autoStep;
    const step = stepMV / 1000;
    const n = Math.floor((b - a) / step + 1e-9) + 1;
    if (n < 5) return { error: 'The grid step is too large for this potential window.', auto };
    const E = new Float64Array(n);
    for (let j = 0; j < n; j++) E[j] = +(a + j * step).toFixed(9);
    return { E, lo: a, hi: E[n - 1], stepMV, autoStep, auto };
  }

  /* ---------- fits ---------- */
  function linfit(xs, ys) {
    const n = xs.length;
    if (n < 2) return null;
    let sx = 0, sy = 0;
    for (let i = 0; i < n; i++) { sx += xs[i]; sy += ys[i]; }
    const mx = sx / n, my = sy / n;
    let sxx = 0, sxy = 0, syy = 0;
    for (let i = 0; i < n; i++) { const dx = xs[i] - mx, dy = ys[i] - my; sxx += dx * dx; sxy += dx * dy; syy += dy * dy; }
    if (!(sxx > 0)) return null;
    const m = sxy / sxx, c = my - m * mx;
    let ssr = 0;
    for (let i = 0; i < n; i++) { const r = ys[i] - (m * xs[i] + c); ssr += r * r; }
    const r2 = syy > 0 ? 1 - ssr / syy : (ssr < 1e-30 ? 1 : 0);
    return { m, c, r2, n };
  }
  /* items: [{v, pos: Float64Array, neg: Float64Array}] ; sel: array of item indices */
  function fitPoint(items, sel, branch, j) {
    const xs = [], ys = [];
    for (const k of sel) {
      const it = items[k], y = it[branch][j];
      if (!Number.isFinite(y)) continue;
      const sv = Math.sqrt(it.v);
      xs.push(sv); ys.push(y / sv);
    }
    const f = linfit(xs, ys);
    if (!f) return null;
    return { k1: f.m, k2: f.c, r2: f.r2, n: f.n };
  }
  function bValue(items, sel, branch, j) {
    const xs = [], ys = [];
    let sign = 0;
    for (const k of sel) {
      const y = items[k][branch][j];
      if (!Number.isFinite(y) || y === 0) return null;
      const s = Math.sign(y);
      if (sign && s !== sign) return null;
      sign = s;
      xs.push(Math.log10(items[k].v)); ys.push(Math.log10(Math.abs(y)));
    }
    const f = linfit(xs, ys);
    return f ? { b: f.m, r2: f.r2 } : null;
  }
  function fitAll(items, sel, nGrid) {
    const out = {};
    for (const br of ['pos', 'neg']) {
      const k1 = new Float64Array(nGrid).fill(NaN), k2 = new Float64Array(nGrid).fill(NaN), r2 = new Float64Array(nGrid).fill(NaN), b = new Float64Array(nGrid).fill(NaN);
      for (let j = 0; j < nGrid; j++) {
        const f = fitPoint(items, sel, br, j);
        if (f) { k1[j] = f.k1; k2[j] = f.k2; r2[j] = f.r2; }
        const bv = bValue(items, sel, br, j);
        if (bv) b[j] = bv.b;
      }
      out[br] = { k1, k2, r2, b };
    }
    return out;
  }
  function median(a) {
    if (!a.length) return NaN;
    const s = a.slice().sort((x, y) => x - y), m = s.length >> 1;
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }
  /* median R² over potentials where the current is significant (>10 % of the branch maximum) */
  function linearityScore(items, sel, nGrid) {
    const vals = [];
    const top = sel.reduce((a, k) => (items[k].v > items[a].v ? k : a), sel[0]);
    for (const br of ['pos', 'neg']) {
      const ref = items[top][br];
      let mx = 0;
      for (let j = 0; j < nGrid; j++) if (Number.isFinite(ref[j])) mx = Math.max(mx, Math.abs(ref[j]));
      for (let j = 0; j < nGrid; j++) {
        if (!(Math.abs(ref[j]) >= 0.1 * mx)) continue;
        const f = fitPoint(items, sel, br, j);
        if (f) vals.push(f.r2);
      }
    }
    return median(vals);
  }
  /* contiguous windows of scan rates (sorted) — longest window with score ≥ thr */
  function autoRange(items, nGrid, thr, minPts) {
    const N = items.length;
    const order = items.map((it, k) => k).sort((a, b) => items[a].v - items[b].v);
    if (N < 3) return { status: 'too-few', selection: order, N, score: NaN, len: N };
    const wins = [];
    for (let len = N; len >= 3; len--) {
      for (let a = 0; a + len <= N; a++) {
        const sel = order.slice(a, a + len);
        wins.push({ sel, len, score: linearityScore(items, sel, nGrid) });
      }
    }
    const pass = wins.filter(w => w.score >= thr);
    const pick = arr => arr.reduce((best, w) => (!best || w.len > best.len || (w.len === best.len && w.score > best.score) ? w : best), null);
    const okWin = pick(pass.filter(w => w.len >= minPts));
    if (okWin) return { status: 'ok', selection: okWin.sel, score: okWin.score, len: okWin.len, N };
    if (N < minPts) {
      const all = wins.find(w => w.len === N);
      return { status: 'too-few', selection: order, score: all ? all.score : NaN, len: N, N };
    }
    const partial = pick(pass);
    if (partial) return { status: 'short', selection: partial.sel, score: partial.score, len: partial.len, N };
    const bestAny = wins.filter(w => w.len >= Math.min(minPts, N)).reduce((b, w) => (!b || w.score > b.score ? w : b), null);
    return { status: 'none', selection: bestAny ? bestAny.sel : order, score: bestAny ? bestAny.score : NaN, len: bestAny ? bestAny.len : N, N };
  }
  function trapz(E, f) {
    let s = 0;
    for (let j = 1; j < E.length; j++) {
      const a = f(j - 1), b = f(j);
      if (Number.isFinite(a) && Number.isFinite(b)) s += (a + b) / 2 * (E[j] - E[j - 1]);
    }
    return s;
  }
  function contributions(grid, items, fit) {
    return items.map(it => {
      const v = it.v, sv = Math.sqrt(v);
      const aExp = trapz(grid, j => it.pos[j] - it.neg[j]);
      const aSurf = trapz(grid, j => v * (fit.pos.k1[j] - fit.neg.k1[j]));
      const aDiff = trapz(grid, j => sv * (fit.pos.k2[j] - fit.neg.k2[j]));
      const surf = aExp !== 0 ? 100 * aSurf / aExp : NaN;
      return { v, aExp, aSurf, aDiff, surf, diff: 100 - surf, diffFit: aExp !== 0 ? 100 * aDiff / aExp : NaN };
    });
  }

  /* ---------- Trasatti ---------- */
  /* voltammetric charge q* = |∫ i dE| / v over the grid window; i·V/(V s⁻¹) → (current unit)·s */
  function charges(grid, items, mode) {
    return items.map(it => {
      const ap = trapz(grid, j => it.pos[j]), an = trapz(grid, j => it.neg[j]);
      const area = mode === 'pos' ? Math.abs(ap) : mode === 'neg' ? Math.abs(an) : Math.abs(ap - an) / 2;
      return area / (it.v / 1000);
    });
  }
  /*
    Trasatti extrapolations use the extreme scan rates: the highest ones for q_outer
    (prefer 'high') and the lowest ones for q_total (prefer 'low'). The window of minPts
    consecutive scan rates nearest that end with R² ≥ thr is taken; if the extreme points
    are not linear the window slides inward.
  */
  function autoLinear(xs, ys, vs, thr, minPts, prefer) {
    const N = vs.length;
    const order = vs.map((v, k) => k).sort((a, b) => vs[a] - vs[b]);
    const r2 = sel => { const f = linfit(sel.map(k => xs[k]), sel.map(k => ys[k])); return f ? f.r2 : NaN; };
    const starts = L => { const out = []; for (let a = 0; a + L <= N; a++) out.push(a); return prefer === 'high' ? out.reverse() : out; };
    if (N < 3) return { status: 'too-few', selection: order, score: NaN, len: N, N };
    if (N < minPts) return { status: 'too-few', selection: order, score: r2(order), len: N, N };
    for (const a of starts(minPts)) {
      const sel = order.slice(a, a + minPts), sc = r2(sel);
      if (sc >= thr) return { status: 'ok', selection: sel, score: sc, len: minPts, N };
    }
    for (let L = minPts - 1; L >= 3; L--) {
      for (const a of starts(L)) {
        const sel = order.slice(a, a + L), sc = r2(sel);
        if (sc >= thr) return { status: 'short', selection: sel, score: sc, len: L, N };
      }
    }
    let best = null;
    for (const a of starts(minPts)) { const sel = order.slice(a, a + minPts), sc = r2(sel); if (!best || sc > best.score) best = { sel, score: sc }; }
    return { status: 'none', selection: best.sel, score: best.score, len: minPts, N };
  }

  /* per scan rate: ∫ i dE of each sweep and ∫ U·|i| dU of the negative-going (discharge) sweep */
  function sweepIntegrals(grid, items) {
    return items.map(it => ({
      pos: trapz(grid, j => it.pos[j]),
      neg: trapz(grid, j => it.neg[j]),
      uNeg: trapz(grid, j => grid[j] * Math.abs(it.neg[j])),
    }));
  }

  return {
    toNum, parseText, analyzeSheet, harmonizeUnits, findScanRate, currentUnit,
    prepare, cycleInfo, pickCycles, buildGrid, interpBranch, fitPoint, fitAll, bValue, autoRange, linearityScore, contributions, segments,
    linfit, charges, autoLinear, sweepIntegrals,
  };
})();
/* ---------- end VERBATIM Dunn ---------- */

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
  /* KPA PATCH IO-H2 { */
  const UNITS = {
    t: { s: 1, sec: 1, secs: 1, second: 1, seconds: 1, ms: 1e-3, min: 60, mins: 60, minute: 60, minutes: 60, h: 3600, hr: 3600, hrs: 3600, hour: 3600, hours: 3600, d: 86400, day: 86400, days: 86400 },
    E: { V: 1, mV: 1e-3, 'µV': 1e-6, 'μV': 1e-6, uV: 1e-6, nV: 1e-9, kV: 1e3, v: 1, mv: 1e-3, uv: 1e-6 },
    I: { A: 1, mA: 1e-3, 'µA': 1e-6, 'μA': 1e-6, uA: 1e-6, nA: 1e-9, pA: 1e-12, fA: 1e-15, kA: 1e3, a: 1, ma: 1e-3, ua: 1e-6, na: 1e-9, pa: 1e-12 },
  };
  // Read the complete unit expression. Bare suffixes occur in plain CSV.
  function unitToken(h, unitRow) {
    const u = String(unitRow || '').trim();
    if (u) return u.replace(/^([µμum]?V)\s+vs\.?\s+.+$/i, '$1');
    const s = String(h || '').trim();
    const m = s.match(/[([]\s*([^()[\]]*?)\s*[)\]]\s*$/) ||
      s.match(/\/\s*(.+)$/) || s.match(/^(?:current|potential|voltage|time|Ewe|I)\s+(.+)$/i);
    return m ? m[1] : '';
  }
  function unitFactor(role, h, unitRow) {
    if (UNITS[role]) {
      const tok = unitToken(h, unitRow);
      if (tok) return Object.prototype.hasOwnProperty.call(UNITS[role], tok) ? UNITS[role][tok] : NaN;
    }
    const s = String(h || '') + ' ' + String(unitRow || '');
  /* } KPA PATCH IO-H2 was: ["  function unitFactor(role, h, unitRow) {", "    const s = String(h || '') + ' ' + String(unitRow || '');"] */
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
  /* KPA PATCH IO-M2 { */
  function splitLine(l, sep) {
    if (sep === 'ws') return l.trim().split(/\s+/);
    if (!l.includes('"')) return l.split(sep);
    const out = [];
    let f = '', q = false;
    for (let i = 0; i < l.length; i++) {
      const ch = l[i];
      if (q) { if (ch === '"') { if (l[i + 1] === '"') { f += '"'; i++; } else q = false; } else f += ch; }
      else if (ch === '"' && !f.trim()) { f = ''; q = true; }
      else if (ch === sep) { out.push(f); f = ''; }
      else f += ch;
    }
    out.push(f);
    return out;
  }
  /* } KPA PATCH IO-M2 was: ["  function splitLine(l, sep) { return sep === 'ws' ? l.trim().split(/\\s+/) : l.split(sep); }"] */
  function guessSep(lines) {
    const cand = ['\t', ';', ','];
    let best = 'ws', bc = 0;
    for (const sep of cand) {
      let c = 0;
      /* KPA PATCH IO-M2b { */
      for (const l of lines) { const p = splitLine(l, sep); if (p.length >= 2 && p.filter(x => Number.isFinite(num(x)) || Number.isFinite(hms(x))).length >= 2) c++; }
      /* } KPA PATCH IO-M2b was: ["      for (const l of lines) { const p = l.split(sep); if (p.length >= 2 && p.filter(x => Number.isFinite(num(x)) || Number.isFinite(hms(x))).length >= 2) c++; }"] */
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
      /* KPA PATCH IO-H1 { */
      // Preserve same-width data rows through the end of the run. build()
      // filters incomplete observations and reports their original indices.
      const count = p.filter(x => Number.isFinite(num(x))).length;
      if (count < 2 && !(p.length === header.length && (count || p.every(x => !x.trim())))) {
        if (rows.length > 5) break;
        continue;
      }
      /* } KPA PATCH IO-H1 was: ["      if (p.filter(x => Number.isFinite(num(x))).length < 2) { if (rows.length > 5) break; else continue; }"] */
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
    /* KPA PATCH IO-R3-header { */
    // The first complete pair can be preceded by incomplete data rows.
    while (hIdx > 0) {
      const row = splitLine(lines[hIdx], sep);
      if (row.some(roleOf) || (lines[hIdx].trim() && !row.some(x => Number.isFinite(num(x))))) break;
      hIdx--;
    }
    /* } KPA PATCH IO-R3-header was: ["    while (hIdx > 0 && !lines[hIdx].trim()) hIdx--;"] */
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
    /* KPA PATCH IO-H2b { */
    const iE = pick('E'), iI = pick('I'), iT = pick('t'), iC = pick('cyc');
    // a column whose unit is not one of its role (pA is read, "Current (mmA)" is not) refuses the table
    const badU = [['t', iT], ['E', iE], ['I', iI]].filter(([r, k]) => k >= 0 && !Number.isFinite(unitFactor(r, header[k], unitRow ? unitRow[k] : '')));
    if (badU.length) return { unitError: badU.map(([r, k]) => `${header[k]}${unitRow && unitRow[k] ? ` (${unitRow[k]})` : ''}`).join(', '), format: format || 'labelled table', header, technique: meta.technique || '', cols: {}, names: {}, n: rows.length };
    /* } KPA PATCH IO-H2b was: ["    const iE = pick('E'), iI = pick('I'), iT = pick('t'), iC = pick('cyc');"] */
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
        /* KPA PATCH IO-M1 { */
        if (!Number.isFinite(v) && role === 't') { out[i] = hms(c); continue; }
        out[i] = v * f;
        /* } KPA PATCH IO-M1 was: ["        if (!Number.isFinite(v) && role === 't') v = hms(c);", "        out[i] = v * f;"] */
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
    /* KPA PATCH IO-L1 { */
    tab.dropped = [];
    if (keep.length < tab.n) { let j = 0; for (let i = 0; i < tab.n; i++) { if (keep[j] === i) j++; else tab.dropped.push(i); } }
    if (keep.length < tab.n) for (const k of Object.keys(tab.cols)) if (tab.cols[k]) tab.cols[k] = Float64Array.from(keep, i => tab.cols[k][i]);
    /* } KPA PATCH IO-L1 was: ["    if (keep.length < tab.n) for (const k of Object.keys(tab.cols)) if (tab.cols[k]) tab.cols[k] = Float64Array.from(keep, i => tab.cols[k][i]);"] */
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

/* ---------- VERBATIM Mpr ---------- */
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
  /* KPA PATCH IO-C1 { */
  def('u1', [[509, 'Acir/Dcir Control']]);
  // files with one-byte codes hold a two-byte code minus 256 (182 is 438, 215 is 471): the names and types above, for the
  // codes that are free and that yadg 7.0.1 (mpr_columns.py) names the same way
  for (const id of [15, 45, 46, 105, 106, 135, 136, 166, 167, 175, 176, 177, 182, 206, 215, 249, 253]) COLS[id] = COLS[id + 256];
  COLS[241] = COLS[497];                         // '|I h7|/A', as in galvani 0.5.0 and yadg, not '|E1|/V'
  // third electrode and AC resistance: named by yadg only
  def('f8', [[110, 'Energy ce/W.h'], [112, 'Energy we/W.h'], [115, 'Energy ce charge/W.h'], [116, 'Energy ce discharge/W.h']]);
  def('f4', [[219, 'THD Ece/%'], [222, 'NSD Ece/%'], [225, 'NSR Ece/%'], [248, 'Rac/Ohm']]);
  // the two-byte codes of the last three quality indicators, inferred: Ewe and I follow the same rule (217 and 473, 218 and 474…)
  for (const id of [219, 222, 225]) COLS[id + 256] = COLS[id];
  /* } KPA PATCH IO-C1 was: ["  def('u1', [[509, 'Acir/Dcir Control']]);"] */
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
        /* KPA PATCH IO-R3-length { */
        // the new header has two version fields; current EC-Lab writes 0 in the first and the version (10, 11…) in the second
        const ver = dv.getUint32(p + vo, true) || (hdr === 65 ? dv.getUint32(p + 53, true) : 0);
        return { a, b, declared: L, ver, date: txt(u8, p + dO, p + dO + 8), fits: b <= N && (b === N || isMod(u8, b)) };
      }).filter(Boolean);
      let m = cand.find(c => c.fits);
      if (!m) {                                    // the length does not lead to the next module: end at its marker
        const nx = nextMod(u8, p + 6);
        m = cand.find(c => DATE.test(c.date)) || cand[0];
        if (!m) break;
        m = { ...m, b: nx < 0 ? N : nx };
        if (m.b < m.a) break;
      }
      out.push({ name: txt(u8, p + 6, p + 16).replace(/\0/g, '').trim(), a: m.a, b: m.b, declared: m.declared, ver: m.ver, date: m.date });
        /* } KPA PATCH IO-R3-length was: ["        return { a, b, ver: dv.getUint32(p + vo, true), date: txt(u8, p + dO, p + dO + 8), fits: b <= N && (b === N || isMod(u8, b)) };", "      }).filter(Boolean);", "      let m = cand.find(c => c.fits);", "      if (!m) {                                    // the length does not lead to the next module: end at its marker", "        const nx = nextMod(u8, p + 6);", "        m = cand.find(c => DATE.test(c.date)) || cand[0];", "        if (!m) break;", "        m = { ...m, b: nx < 0 ? N : nx };", "        if (m.b < m.a) break;", "      }", "      out.push({ name: txt(u8, p + 6, p + 16).replace(/\\0/g, '').trim(), a: m.a, b: m.b, ver: m.ver, date: m.date });"] */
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
        /* KPA PATCH IO-H4 { */
        // aligned on the end of the module, unless that start lies in the zero padding before a known start (a cut file)
        const se = L - n0 * R, pad = k => { for (let q = se; q < k; q++) if (u8[m.a + q] !== 0) return false; return true; };
        if (se >= h && (KNOWN.includes(se) || !KNOWN.some(k => k >= h && k > se && k < L && pad(k)))) cands.push({ s: se, n: n0, R });
        /* } KPA PATCH IO-H4 was: ["        if (L - n0 * R >= h) cands.push({ s: L - n0 * R, n: n0, R });"] */
        for (const s of KNOWN) if (s >= h && s < L) {
          if (s + n0 * R <= L) cands.push({ s, n: n0, R });
          const n1 = Math.floor((L - s) / R);
          /* KPA PATCH IO-H4b { */
          if (n1 > 0 && n1 !== n0 && ((L - s) % R === 0 || n1 < n0)) cands.push({ s, n: n1, R });
          /* } KPA PATCH IO-H4b was: ["          if (n1 > 0 && n1 !== n0 && (L - s) % R === 0) cands.push({ s, n: n1, R });"] */
        }
      } else if (unk.length === 1) {
        // one code that is not in the list: its width is what is left of the record, at a known start of the records
        for (const s of KNOWN) if (s >= h && s < L && (L - s) % n0 === 0) {
          const R = (L - s) / n0, x = R - known;
          if ([1, 2, 4, 8].includes(x)) cands.push({ s, n: n0, R, unkType: { 1: 'u1', 2: 'u2', 4: 'f4', 8: 'f8' }[x] });
        }
      }
      /* KPA PATCH IO-R3-layout { */
      // A truncated module still declares its original length. Use it with n0 and
      // the record width, never the truncated end, to locate the first sample.
      for (const c of cands) {
        if (m.ver === 3 && (w !== 2 || ![405, 406, 1007].includes(c.s))) continue;
        if (m.ver === 0 && (w !== 1 || c.s !== 100)) continue;
        if (c.s + n0 * c.R !== m.declared || c.n !== Math.floor((L - c.s) / c.R)) continue;
      /* } KPA PATCH IO-R3-layout was: ["      for (const c of cands) {"] */
        const its = items.map(x => (x.kind === 'col' && !x.type ? { ...x, type: c.unkType } : x));
        if (its.some(x => x.kind === 'col' && !x.type)) continue;
        let zero = true;
        for (let q = h; q < c.s - 1; q++) if (u8[m.a + q] !== 0) { zero = false; break; }
        const score = (c.s + c.n * c.R === L ? 2 : 0) + (zero ? 2 : 0) + (KNOWN.includes(c.s) ? 1 : 0) + (c.n === n0 ? 1 : 0);
        if (best && best.score >= score) continue;
        const cols = decode(dv, c.s, c.n, c.R, its);
        /* KPA PATCH IO-H4c { */
        if (sane(cols)) best = { ...c, w, o, ids, cols, score, guessed: c.unkType ? unk[0].id : null, n0, rest: L - c.s - c.n * c.R };
        /* } KPA PATCH IO-H4c was: ["        if (sane(cols)) best = { ...c, w, o, ids, cols, score, guessed: c.unkType ? unk[0].id : null };"] */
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
    /* KPA PATCH IO-H4d { */
    if (D.guessed !== null) notes.push(`column code ${D.guessed} is not known; its width was read from the file and it is named “column ${D.guessed}”`);
    if (D.n < D.n0) notes.push(`the file is incomplete: it holds ${D.n} of the ${D.n0} points its header announces${D.rest > 0 ? ' (the last record is cut)' : ''}; the points present are read`);
    else if (D.n > D.n0) notes.push(`the file holds ${D.n} points, more than the ${D.n0} its header announces`);
    /* } KPA PATCH IO-H4d was: ["    if (D.guessed !== null) notes.push(`column code ${D.guessed} is not known; its width was read from the file and it is named “column ${D.guessed}”`);"] */
    if (mods.some(m => /^VMP ExtDev/i.test(m.name)) && header.some(h => /^Analog IN/.test(h))) notes.push('the analog inputs are read in volts (the conversion of the external device set in EC-Lab is not applied): give the calibration in step 2');
    return { format: 'BioLogic EC-Lab (.mpr)', header, rows, units: null, meta: { sr: null, technique: techniqueOf(u8, mods, D.cols), start: startOf(u8, mods), note: notes.join('; ') } };
  }
  return { parse, isMpr, modules, COLS, FLAGS };
})();
/* ---------- end VERBATIM Mpr ---------- */

/* ---------- VERBATIM XLSXIO ---------- */
const XLSXIO = (() => {
  'use strict';
  const CRC_TABLE = (() => {
    const t = new Uint32Array(256);
    for (let n = 0; n < 256; n++) {
      let c = n;
      for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1;
      t[n] = c >>> 0;
    }
    return t;
  })();
  function crc32(buf) {
    let c = 0xFFFFFFFF;
    for (let i = 0; i < buf.length; i++) c = CRC_TABLE[(c ^ buf[i]) & 0xFF] ^ (c >>> 8);
    return (c ^ 0xFFFFFFFF) >>> 0;
  }
  async function inflateRaw(u8) {
    if (typeof DecompressionStream === 'undefined') throw new Error('This browser cannot read compressed .xlsx files. Use a recent Chrome, Edge, Firefox or Safari, or export the data as .txt/.csv.');
    const stream = new Blob([u8]).stream().pipeThrough(new DecompressionStream('deflate-raw'));
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }
  async function unzip(buf) {
    const u8 = new Uint8Array(buf);
    const dv = new DataView(u8.buffer, u8.byteOffset, u8.byteLength);
    let eocd = -1;
    for (let i = u8.length - 22; i >= Math.max(0, u8.length - 65557); i--) {
      if (dv.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
    }
    if (eocd < 0) throw new Error('not a valid .xlsx workbook (an old .xls file? Save it as .xlsx or .txt)');
    const n = dv.getUint16(eocd + 10, true);
    let p = dv.getUint32(eocd + 16, true);
    const td = new TextDecoder();
    const files = {};
    for (let k = 0; k < n; k++) {
      if (dv.getUint32(p, true) !== 0x02014b50) break;
      const method = dv.getUint16(p + 10, true);
      const csize = dv.getUint32(p + 20, true);
      const nl = dv.getUint16(p + 28, true), xl = dv.getUint16(p + 30, true), cl = dv.getUint16(p + 32, true);
      const lho = dv.getUint32(p + 42, true);
      const name = td.decode(u8.subarray(p + 46, p + 46 + nl));
      files[name] = { method, csize, lho };
      p += 46 + nl + xl + cl;
    }
    async function read(name) {
      const f = files[name] || files[Object.keys(files).find(k => k.toLowerCase() === name.toLowerCase())];
      if (!f) return null;
      const q = f.lho;
      const start = q + 30 + dv.getUint16(q + 26, true) + dv.getUint16(q + 28, true);
      const data = u8.subarray(start, start + f.csize);
      if (f.method === 0) return data;
      if (f.method === 8) return inflateRaw(data);
      throw new Error('unsupported compression inside the workbook');
    }
    return { read, async text(name) { const d = await read(name); return d ? td.decode(d) : null; } };
  }
  const tags = (node, tag) => Array.from(node.getElementsByTagNameNS('*', tag));
  const parseXml = s => new DOMParser().parseFromString(s, 'application/xml');
  function colIndex(ref) {
    let n = 0;
    for (let i = 0; i < ref.length; i++) {
      const c = ref.charCodeAt(i);
      if (c >= 65 && c <= 90) n = n * 26 + (c - 64); else break;
    }
    return n - 1;
  }
  function parseSheet(xml, shared) {
    const doc = parseXml(xml);
    const rows = [];
    let ri = -1;
    for (const r of tags(doc, 'row')) {
      const ra = r.getAttribute('r');
      ri = ra ? parseInt(ra, 10) - 1 : ri + 1;
      const row = [];
      let ci = -1;
      for (const c of Array.from(r.children)) {
        if (c.localName !== 'c') continue;
        const ref = c.getAttribute('r');
        ci = ref ? colIndex(ref) : ci + 1;
        const t = c.getAttribute('t') || 'n';
        let val = null;
        if (t === 'inlineStr') {
          val = tags(c, 't').map(x => x.textContent).join('');
        } else {
          const v = tags(c, 'v')[0];
          if (v) {
            const s = v.textContent;
            if (t === 's') val = shared[+s] ?? null;
            else if (t === 'str' || t === 'e') val = s;
            else if (t === 'b') val = null;
            else { const x = parseFloat(s); val = Number.isFinite(x) ? x : s; }
          }
        }
        row[ci] = val;
      }
      for (let k = 0; k < row.length; k++) if (row[k] === undefined) row[k] = null;
      rows[ri] = row;
    }
    for (let k = 0; k < rows.length; k++) if (!rows[k]) rows[k] = [];
    return rows;
  }
  async function read(buf) {
    const z = await unzip(buf);
    let wbPath = 'xl/workbook.xml';
    const rootRels = await z.text('_rels/.rels');
    if (rootRels) {
      for (const r of tags(parseXml(rootRels), 'Relationship')) {
        if (/officeDocument$/.test(r.getAttribute('Type') || '')) wbPath = r.getAttribute('Target').replace(/^\//, '');
      }
    }
    const wbXml = await z.text(wbPath);
    if (!wbXml) throw new Error('workbook part missing');
    const wbDir = wbPath.includes('/') ? wbPath.slice(0, wbPath.lastIndexOf('/') + 1) : '';
    const rels = {};
    let ssTarget = null;
    const relText = await z.text(wbDir + '_rels/' + wbPath.slice(wbDir.length) + '.rels');
    if (relText) {
      for (const r of tags(parseXml(relText), 'Relationship')) {
        rels[r.getAttribute('Id')] = r.getAttribute('Target');
        if (/sharedStrings$/.test(r.getAttribute('Type') || '')) ssTarget = r.getAttribute('Target');
      }
    }
    const resolve = t => t.startsWith('/') ? t.slice(1) : wbDir + t;
    let shared = [];
    const sst = await z.text(ssTarget ? resolve(ssTarget) : wbDir + 'sharedStrings.xml');
    if (sst) {
      shared = tags(parseXml(sst), 'si').map(si =>
        tags(si, 't').filter(t => t.parentNode.localName !== 'rPh').map(t => t.textContent).join(''));
    }
    const out = [];
    const RNS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
    for (const s of tags(parseXml(wbXml), 'sheet')) {
      const rid = s.getAttributeNS(RNS, 'id') || s.getAttribute('r:id');
      const target = rels[rid];
      if (!target) continue;
      const xml = await z.text(resolve(target));
      if (!xml) continue;
      out.push({ name: s.getAttribute('name'), rows: parseSheet(xml, shared) });
    }
    return out;
  }

  /* ---------- writer ---------- */
  const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, '');
  function colName(i) {
    let s = ''; i++;
    while (i > 0) { const m = (i - 1) % 26; s = String.fromCharCode(65 + m) + s; i = Math.floor((i - 1) / 26); }
    return s;
  }
  function sheetXml(sh) {
    let o = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">';
    if (sh.freeze) o += `<sheetViews><sheetView workbookViewId="0"><pane ySplit="${sh.freeze}" topLeftCell="A${sh.freeze + 1}" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>`;
    if (sh.widths && sh.widths.length) o += '<cols>' + sh.widths.map((w, i) => `<col min="${i + 1}" max="${i + 1}" width="${w}" customWidth="1"/>`).join('') + '</cols>';
    o += '<sheetData>';
    const parts = [];
    sh.rows.forEach((row, r) => {
      let cells = '';
      const bold = sh.boldRows && sh.boldRows.includes(r) ? ' s="1"' : '';
      (row || []).forEach((v, c) => {
        if (v === null || v === undefined || v === '') return;
        const ref = colName(c) + (r + 1);
        if (typeof v === 'number') { if (Number.isFinite(v)) cells += `<c r="${ref}"${bold}><v>${v}</v></c>`; }
        else cells += `<c r="${ref}" t="inlineStr"${bold}><is><t xml:space="preserve">${esc(v)}</t></is></c>`;
      });
      parts.push(`<row r="${r + 1}">${cells}</row>`);
    });
    return o + parts.join('') + '</sheetData></worksheet>';
  }
  function zip(files, type) {
    const enc = new TextEncoder();
    const parts = [], central = [];
    let offset = 0;
    for (const f of files) {
      const name = enc.encode(f.name);
      const data = typeof f.data === 'string' ? enc.encode(f.data) : f.data;
      const crc = crc32(data);
      const lh = new Uint8Array(30 + name.length);
      const lv = new DataView(lh.buffer);
      lv.setUint32(0, 0x04034b50, true); lv.setUint16(4, 20, true); lv.setUint16(6, 0x0800, true);
      lv.setUint16(8, 0, true); lv.setUint16(10, 0, true); lv.setUint16(12, 0x21, true);
      lv.setUint32(14, crc, true); lv.setUint32(18, data.length, true); lv.setUint32(22, data.length, true);
      lv.setUint16(26, name.length, true); lv.setUint16(28, 0, true);
      lh.set(name, 30);
      parts.push(lh, data);
      const ch = new Uint8Array(46 + name.length);
      const cv = new DataView(ch.buffer);
      cv.setUint32(0, 0x02014b50, true); cv.setUint16(4, 20, true); cv.setUint16(6, 20, true);
      cv.setUint16(8, 0x0800, true); cv.setUint16(10, 0, true); cv.setUint16(12, 0, true); cv.setUint16(14, 0x21, true);
      cv.setUint32(16, crc, true); cv.setUint32(20, data.length, true); cv.setUint32(24, data.length, true);
      cv.setUint16(28, name.length, true); cv.setUint32(42, offset, true);
      ch.set(name, 46);
      central.push(ch);
      offset += lh.length + data.length;
    }
    const cdSize = central.reduce((a, c) => a + c.length, 0);
    const end = new Uint8Array(22);
    const ev = new DataView(end.buffer);
    ev.setUint32(0, 0x06054b50, true); ev.setUint16(8, files.length, true); ev.setUint16(10, files.length, true);
    ev.setUint32(12, cdSize, true); ev.setUint32(16, offset, true);
    return new Blob([...parts, ...central, end], { type: type || 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
  }
  function write(sheets) {
    /* KPA PATCH IO-L2 { */
    // sheet names: Excel's forbidden characters replaced, no quote at either end, not "History", unique (case-insensitive)
    const taken = [];
    const safe = (n, i) => {
      if (taken[i] !== undefined) return taken[i];
      let b = String(n).replace(/[\[\]:*?\/\\]/g, '_').replace(/^'+|'+$/g, '').slice(0, 31) || ('Sheet' + (i + 1));
      if (/^history$/i.test(b)) b += '_';
      let x = b;
      for (let k = 2; taken.some(m => m !== undefined && m.toLowerCase() === x.toLowerCase()); k++) x = b.slice(0, 31 - String(k).length - 1) + '~' + k;
      return (taken[i] = x);
    };
    /* } KPA PATCH IO-L2 was: ["    const safe = (n, i) => (String(n).replace(/[\\[\\]:*?\\/\\\\]/g, '_').slice(0, 31) || ('Sheet' + (i + 1)));"] */
    const ct = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
      + sheets.map((s, i) => `<Override PartName="/xl/worksheets/sheet${i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join('')
      + '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>';
    const rootRels = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>';
    const wb = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
      + sheets.map((s, i) => `<sheet name="${esc(safe(s.name, i))}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join('') + '</sheets></workbook>';
    const wbRels = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
      + sheets.map((s, i) => `<Relationship Id="rId${i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet${i + 1}.xml"/>`).join('')
      + `<Relationship Id="rId${sheets.length + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`;
    const styles = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>';
    const files = [
      { name: '[Content_Types].xml', data: ct },
      { name: '_rels/.rels', data: rootRels },
      { name: 'xl/workbook.xml', data: wb },
      { name: 'xl/_rels/workbook.xml.rels', data: wbRels },
      { name: 'xl/styles.xml', data: styles },
      ...sheets.map((s, i) => ({ name: `xl/worksheets/sheet${i + 1}.xml`, data: sheetXml(s) })),
    ];
    return zip(files);
  }
  /* CSV of one sheet: sep ',' with decimal point, or ';' with decimal comma (French Excel) */
  function csv(sheet, sep) {
    const dec = sep === ';' ? ',' : '.';
    const cell = v => {
      if (v === null || v === undefined) return '';
      if (typeof v === 'number') return Number.isFinite(v) ? String(v).replace('.', dec) : '';
      const t = String(v);
      return /[",;\n\r]/.test(t) || t.includes(sep) ? '"' + t.replace(/"/g, '""') + '"' : t;
    };
    return '\ufeff' + sheet.rows.map(r => (r || []).map(cell).join(sep)).join('\r\n') + '\r\n';
  }
  return { read, write, zip, csv };
})();
/* ---------- end VERBATIM XLSXIO ---------- */

const toU8 = b => (b instanceof Uint8Array ? b : ArrayBuffer.isView(b) ? new Uint8Array(b.buffer, b.byteOffset, b.byteLength) : new Uint8Array(b));
/* text files: UTF-8, or Windows-1252 / Latin-1 when the bytes are not valid UTF-8 (EC-Lab and older instruments) */
function decodeText(bytes) {
  const u8 = toU8(bytes);
  try { return new TextDecoder('utf-8', { fatal: true }).decode(u8); } catch (e) { return new TextDecoder('windows-1252').decode(u8); }
}
const extOf = name => (String(name || '').split('.').pop() || '').toLowerCase();

/* the sheets of a file, as readFiles of the V3 app: [{name, rows, text?, mpr?}] */
async function readSheets(name, bytes, opts = {}) {
  const ext = extOf(name);
  if (ext === 'xlsx' || ext === 'xlsm') {
    const had = globalThis.DOMParser;
    if (!had && !opts.DOMParser) throw new Error('reading .xlsx needs DOMParser: run in a browser, or pass opts.DOMParser (for example from @xmldom/xmldom)');
    if (!had) globalThis.DOMParser = opts.DOMParser;
    try { return await XLSXIO.read(toU8(bytes)); } finally { if (!had) delete globalThis.DOMParser; }
  }
  if (ext === 'xls') throw new Error('the old .xls format cannot be read here. Save the workbook as .xlsx, or export the data as .txt or .csv.');
  if (ext === 'mpr') { const p = Mpr.parse(toU8(bytes)); return [{ name: null, rows: [p.header, ...p.rows], mpr: p }]; }
  const text = typeof bytes === 'string' ? bytes : decodeText(bytes);
  return [{ name: null, rows: Dunn.parseText(text), text }];
}
/* the instrument table of one sheet (tabOfSheet): {format, header, cols: {t, E, I, cyc} in s, V, A, names, sr, technique, n} */
const tableOf = (sh, file) => (sh.mpr ? Instr.fromParsed(sh.mpr) : sh.text !== undefined ? Instr.fromText(sh.text, file) : Instr.fromRows(sh.rows, sh.name));

/* datasets of one instrument table (instrDatasets): mode 'cv' -> d.E = potential (V), d.Iraw = current in d.unit, one per
   scan rate (d.sr, mV/s); mode 'gcd' -> d.E = time (s from the block start), d.Iraw = potential (V), one per discharge
   current, with d.IarrA = measured current (A), d.sdis = sign of the discharge current, d.curA = its level (A) */
function datasetsOf(tab, mode, label, file = label, sheet = null) {
  if (tab.unitError) return { error: `${label}: the unit of ${tab.unitError} is not one this reader knows; no value was converted. Use V or mV for potentials, A, mA, µA, nA or pA for currents, s, ms, min or h for times.` };
  const conv = Instr.toSheet(tab, mode === 'gcd' ? 'gcd' : 'cv', label);
  if (conv.error) return { error: conv.error };
  const r = Dunn.analyzeSheet(conv.rows, { file, sheet, label });
  r.datasets.forEach((d, k) => {
    d.instr = { label, file, sheet };
    if (sheet === null || sheet === undefined) d.sheet = null;
    const p = conv.pairs[k];
    if (p && p.Iarr && p.Iarr.length === d.E.length) { d.IarrA = p.Iarr; d.sdis = p.sd; d.curA = p.curA; }
  });
  return { datasets: r.datasets, notes: conv.notes || [], warns: conv.warns || [] };
}

/* Read one file (readFiles): name decides the reader (.mpr, .xlsx/.xlsm, else text). opts: {mode: 'cv'|'gcd', DOMParser}.
   Errors of the readers (not .mpr, .xls, unknown .mpr layout) are thrown, as the app shows them.
   -> {tables: [{label, tab, readAs, datasets, notes, warns} | {label, tab, error}], plain: datasets of unlabelled column pairs,
       messages: [{kind, text}]} */
async function readInstrumentFile(name, bytes, opts = {}) {
  const mode = opts.mode === 'gcd' ? 'gcd' : 'cv', messages = [], tables = [], plain = [];
  const sheets = await readSheets(name, bytes, opts);
  const tabs = sheets.map(sh => tableOf(sh, name));
  if (tabs.some(tb => tb && !tb.skip)) {
    sheets.forEach((sh, i) => {
      const tab = tabs[i];
      if (!tab || tab.skip) return;
      const label = sh.name && sheets.length > 1 ? `${name} › ${sh.name}` : name;
      const r = datasetsOf(tab, mode, label, name, sh.name);
      if (r.error) { tables.push({ label, tab, error: r.error }); messages.push({ kind: 'crit', text: r.error }); return; }
      tables.push({ label, tab, readAs: Instr.readAs(tab), ...r });
      messages.push({ kind: 'info', text: `${label}: ${Instr.readAs(tab)}; columns used: ${[tab.names.E, tab.names.I, mode === 'gcd' ? tab.names.t : null].filter(Boolean).join(', ')}.` });
      if (sh.mpr && sh.mpr.meta && sh.mpr.meta.note) messages.push({ kind: /incomplete|more than/.test(sh.mpr.meta.note) ? 'warn' : 'info', text: `${label}: ${sh.mpr.meta.note}.` });
      if (tab.dropped && tab.dropped.length) messages.push({ kind: 'warn', text: `${label}: ${tab.dropped.length} row${tab.dropped.length > 1 ? 's' : ''} without a number in the potential, current or time column ${tab.dropped.length > 1 ? 'were' : 'was'} left out (data row${tab.dropped.length > 1 ? 's' : ''} ${tab.dropped.slice(0, 8).map(i => i + 1).join(', ')}${tab.dropped.length > 8 ? ', …' : ''}).` });
      r.notes.forEach(n => messages.push({ kind: 'info', text: n }));
      r.warns.forEach(n => messages.push({ kind: 'warn', text: n }));
    });
    if (!tables.some(t => t.datasets && t.datasets.length)) messages.push({ kind: 'crit', text: `${name}: no usable curve was found.` });
    return { tables, plain, messages };
  }
  // an impedance table (EC-Lab impedance technique, or frequency with Re/Im/|Z|/phase columns) is never read as E/I pairs
  const eisOf = sh => {
    if (sh.text !== undefined && /EC-Lab ASCII FILE/i.test(sh.text.slice(0, 40)) && /impedance/i.test(sh.text.split(/\r?\n/).slice(1, 8).join('\n'))) return true;
    return (sh.rows || []).slice(0, 300).some(r => {
      const c = (r || []).map(x => String(x === null || x === undefined ? '' : x).trim().toLowerCase()
        .replace(/[−–]/g, '-').replace(/′/g, "'").replace(/″/g, "''"));
      return c.some(x => /^(freq(uency)?\b|freq\/hz|f\s*[(/[]\s*hz)/.test(x)) && c.some(x => /^(-?re\s*\(?\s*z|-?im\s*\(?\s*z|z'|-?z''|zre|zim|z_?real|z_?imag|\|z\||phase)/.test(x));
    });
  };
  const eis = sheets.filter(eisOf);
  if (eis.length) {
    eis.forEach(sh => messages.push({ kind: 'crit', text: Instr.eisMsg(sh.name && sheets.length > 1 ? `${name} › ${sh.name}` : name) }));
    return { tables, plain, messages };
  }
  const warns = [];
  for (const sh of sheets) {
    const label = sh.name && sheets.length > 1 ? `${name} › ${sh.name}` : name;
    const r = Dunn.analyzeSheet(sh.rows, { file: name, sheet: sh.name, label });
    warns.push(...r.warnings);
    r.datasets.forEach(d => { if (sheets.length === 1) d.sheet = null; plain.push(d); });
  }
  warns.filter(w => !(plain.length && /no numeric data block/.test(w))).forEach(w => messages.push({ kind: 'warn', text: w }));
  if (!plain.length) messages.push({ kind: 'crit', text: `${name}: no potential/current column pairs were found.` });
  return { tables, plain, messages };
}

/* write a workbook: sheets [{name, rows: [[cell...]...]}] -> Promise<Uint8Array> of an .xlsx file */
async function writeXlsx(sheets) {
  const blob = XLSXIO.write(sheets);
  return new Uint8Array(await blob.arrayBuffer());
}
/* CSV text of one sheet {rows}: sep ',' (decimal point) or ';' (decimal comma) */
const toCsv = (sheet, sep = ',') => XLSXIO.csv(sheet, sep);


/* Export as the page's "Export" button does (exportXlsx of electrochemical-analysis V3.html, without the download):
   fmt 'book' one workbook; 'files' one .xlsx per sheet (zipped when more than one); 'csv' (comma, decimal point) or
   'csvfr' (semicolon, decimal comma), zipped when more than one sheet. Files are named `${stem}_${sheet}`.
   -> Promise<{name, data: Uint8Array}> */
async function exportSheets(sheets, { fmt = 'book', stem = 'export' } = {}) {
  if (!sheets.length) throw new Error('nothing to export');
  const bytes = async blob => new Uint8Array(await blob.arrayBuffer());
  if (fmt === 'book') return { name: `${stem}.xlsx`, data: await bytes(XLSXIO.write(sheets)) };
  if (fmt === 'files') {
    if (sheets.length === 1) return { name: `${stem}_${sheets[0].name}.xlsx`, data: await bytes(XLSXIO.write(sheets)) };
    const files = [];
    for (const sh of sheets) files.push({ name: `${stem}_${sh.name}.xlsx`, data: await bytes(XLSXIO.write([sh])) });
    return { name: `${stem}.zip`, data: await bytes(XLSXIO.zip(files, 'application/zip')) };
  }
  if (fmt !== 'csv' && fmt !== 'csvfr') throw new RangeError("fmt: 'book', 'files', 'csv' or 'csvfr'");
  const sep = fmt === 'csvfr' ? ';' : ',';
  const csvs = sheets.map(sh => ({ name: `${stem}_${sh.name}.csv`, data: XLSXIO.csv(sh, sep) }));
  if (csvs.length === 1) return { name: csvs[0].name, data: new TextEncoder().encode(csvs[0].data) };
  return { name: `${stem}_csv.zip`, data: await bytes(XLSXIO.zip(csvs, 'application/zip')) };
}
/* The page's file stem: `${kind}_${file without extension, unsafe characters as _, 40 characters}_${YYYY-MM-DD}`;
   kind e.g. 'cv-energy', 'gcd', 'rfb', 'electrocatalysis', 'membrane'; example data give 'example'. */
function exportStem({ kind = 'cv-energy', file = 'data', example = false, date = new Date() } = {}) {
  const base = (example ? 'example' : String(file || 'data')).replace(/\.[^.]+$/, '').replace(/[^\w.-]+/g, '_').slice(0, 40);
  return `${kind}_${base}_${date.toISOString().slice(0, 10)}`;
}

export { Dunn, Instr, Mpr, XLSXIO, decodeText, readSheets, tableOf, datasetsOf, readInstrumentFile, writeXlsx, toCsv, exportSheets, exportStem };
