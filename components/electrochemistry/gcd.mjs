// KPA-GCD-01: galvanostatic charge-discharge (supercapacitors, batteries) and redox-flow-battery cycling - charge and
// discharge steps with rest and IR-drop detection, per-cycle capacity, capacitance, energy, CE/EE/VE, ESR, retention,
// rate series, capacity fade, utilization, polarization curves (ASR, peak power), OCV-SOC Nernst fit (pseudo-OCV) and
// self-discharge / crossover.
// Ported from Thuan PHAM, electrochemical-analysis V3 (modules GCD, RFB and Dunn - GCD uses Dunn.segments - and the
// UI functions avgMetrics, linR2, gcdCompute, rfbCompute, polCompute, pseudoOCV, ocvCompute, sdCompute). Used with
// the author's permission, confirmed to the repository owner; no open-source license is asserted. The VERBATIM blocks
// are the modules sources/thuan-electrochemistry/modules/{Dunn,GCD,RFB}.mjs unchanged, without their import/export
// lines; everything after them is a KPA wrapper that follows the UI code.
//
// Units: t in s, V in V, current in A, charge in C (C / 3.6 = mAh), energy in J (J / 3600 = Wh), capacitance in F,
// area in cm², volumes in mL, concentration in mol/L, current density for RFB polarization in A cm⁻².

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

/* ---------- VERBATIM GCD ---------- */
const GCD = (() => {
  'use strict';
  const median = arr => { if (!arr.length) return 0; const s = arr.slice().sort((x, y) => x - y); return s[s.length >> 1]; };
  /* A rest (open circuit) between two steps is merged by the turning-point split into the following step:
     the potential drifts slowly in the same direction, then jumps when the current is switched on.
     Returns the index where the galvanostatic step starts (the point before that jump), or the turning point. */
  function stepStart(t, V, s, span) {
    const a = s.a > 0 ? s.a - 1 : s.a, b = s.b, T = t[b] - t[a];
    if (b - a < 8 || !(T > 0)) return a;
    const dv = [];
    for (let k = a + 1; k <= b; k++) dv.push(Math.abs(V[k] - V[k - 1]));
    const medDv = median(dv);
    // the switch-on jump: much larger than the steps just before it (the end of a slow relaxation)
    let best = -1, bestR = 0;
    for (let k = a + 3; k <= b && t[k] - t[a] <= 0.5 * T; k++) {
      const d = (V[k] - V[k - 1]) * s.dir;
      if (!(d > 6 * medDv && d > 0.002 * span)) continue;
      const prev = Math.max(Math.abs(V[k - 1] - V[k - 2]), Math.abs(V[k - 2] - V[k - 3]), 1e-12);
      if (d / prev > bestR) { bestR = d / prev; best = k; }
    }
    if (best < 0 || bestR < 5) return a;
    if (t[best - 1] - t[a] < 0.01 * T) return a;
    return best - 1;
  }
  /* cycles: a charge step followed by a discharge step (chDir = +1 when the potential rises on charge) */
  function build(t, V, chDir, opts = {}) {
    const seg = Dunn.segments(V);
    const S = seg.segs;
    if (!S.length) return { seg, cycles: [] };
    const span = seg.hi - seg.lo;
    for (const s of S) {
      // window covered by each step, counted from the turning point so that a large IR drop does not shorten it
      s.cov = Math.abs(V[s.b] - V[s.a > 0 ? s.a - 1 : s.a]);
      s.st = opts.rest === false ? (s.a > 0 ? s.a - 1 : s.a) : stepStart(t, V, s, span);
      s.rest = t[s.st] - t[s.a > 0 ? s.a - 1 : s.a];
      // the step ends at its extreme potential (drops a trailing rest at the end of the file)
      let en = s.b;
      for (let k = s.b; k > s.st; k--) if ((V[k] - V[en]) * s.dir > 0) en = k;
      s.en = en;
    }
    /* KPA PATCH GCD-M3 { */
    const maxCov = Math.max(...S.map(s => s.cov));
    // a charge is judged on the window without the switch jump: the first charge of a file has no jump of its own
    const netCov = Math.max(...S.map(s => s.cov - (s.a > 0 ? Math.abs(V[s.a] - V[s.a - 1]) : 0)));
    /* } KPA PATCH GCD-M3 was: ["    const maxCov = Math.max(...S.map(s => s.cov));"] */
    const cycles = [];
    for (let i = 0; i + 1 < S.length; i++) {
      if (S[i].dir === chDir && S[i + 1].dir === -chDir) {
        /* KPA PATCH GCD-M3b { */
        const chFull = S[i].cov >= 0.8 * netCov, disFull = S[i + 1].cov >= 0.8 * maxCov;
        /* } KPA PATCH GCD-M3b was: ["        const chFull = S[i].cov >= 0.8 * maxCov, disFull = S[i + 1].cov >= 0.8 * maxCov;"] */
        if (disFull) cycles.push({ ch: i, dis: i + 1, chFull });
        i++;
      }
    }
    return { seg, cycles, maxCov, nRest: S.filter(s => s.rest > 0).length };
  }
  /* with the measured current (I in A, sd = sign of the discharge current): each cycle charges from the first to the
     last point with charging current and discharges from the next point with discharging current to the last one */
  function refineByCurrent(info, I, sd) {
    let imax = 0;
    for (const v of I) if (Math.abs(v) > imax) imax = Math.abs(v);
    const thr = 0.02 * imax, S = info.seg.segs;
    for (const c of info.cycles) {
      const ch = S[c.ch], dis = S[c.dis], lo = ch.a > 0 ? ch.a - 1 : 0, hi = dis.b;
      let cs = -1, ce = -1, ds = -1, de = -1;
      for (let k = lo; k <= hi; k++) {
        const s = I[k] * sd;
        if (s < -thr) { if (ds < 0) { if (cs < 0) cs = k; ce = k; } }
        else if (s > thr && cs >= 0) { if (ds < 0) ds = k; de = k; }
      }
      /* KPA PATCH GCD-M4 { */
      // the charge step runs to the last charging sample before the discharge (a CC-CV tail below the threshold)
      if (cs >= 0 && ds > 0) while (ce + 1 < ds && I[ce + 1] * sd < 0) ce++;
      if (cs >= 0 && ds > 0 && de > ds) { c.a0 = Math.max(lo, cs - 1); c.turn = ce; c.top = ds - 1; c.end = de; c.byI = true; }
      /* } KPA PATCH GCD-M4 was: ["      if (cs >= 0 && ds > 0 && de > ds) { c.a0 = Math.max(lo, cs - 1); c.turn = ce; c.top = ds - 1; c.end = de; c.byI = true; }"] */
    }
    info.byI = true;
    return info;
  }
  function integ(t, V, a, b) {
    let s = 0;
    for (let k = a + 1; k <= b; k++) s += (V[k] + V[k - 1]) / 2 * (t[k] - t[k - 1]);
    return s;
  }
  /* metrics of one cycle; I in A (magnitude). Returns SI values (s, V, C, F, J, Ω).
     opts.ir: detect the IR drop; opts.irFirst: only the first step after the switch (battery plateaus);
     opts.rel: potentials against a reference electrode (3-electrode), whose zero is arbitrary: the integral capacitance
     then uses V − V_end instead of V. */
  function cycleMetrics(t, V, info, c, I, opts) {
    const S = info.seg.segs, ch = S[c.ch], dis = S[c.dis];
    const a0 = c.a0 ?? ch.st ?? (ch.a > 0 ? ch.a - 1 : 0), turn = c.turn ?? dis.a - 1, top = c.top ?? dis.st ?? turn, end = c.end ?? dis.en ?? dis.b;
    const tch = t[turn] - t[a0], tdis = t[end] - t[top];
    // IR drop: the excess of the first discharge steps over the steady slope (median |dV/dt| of the middle half)
    /* KPA PATCH GCD-R1 { */
    let kIR = top, drop = 0, floor = 0;    // floor: the largest drop that this sampling would not have shown
    /* } KPA PATCH GCD-R1 was: ["    let kIR = top, drop = 0;"] */
    if (opts.ir && opts.irFirst && end - top > 1) {
      // battery plateaus: the voltage step to the first point after the switch (includes the polarization built in that interval)
      drop = Math.abs(V[top + 1] - V[top]); kIR = top + 1;
    } else if (opts.ir && end - top > 3) {
      const sl = [];
      for (let k = top + 1; k <= end; k++) { const dt = t[k] - t[k - 1]; if (dt > 0) sl.push(Math.abs((V[k] - V[k - 1]) / dt)); }
      const q1 = Math.floor(sl.length * 0.25), q3 = Math.max(q1 + 1, Math.floor(sl.length * 0.75));
      const med = median(sl.slice(q1, q3));
      const lim = top + Math.max(1, Math.floor((end - top) * 0.1));
      for (let k = top + 1; k <= lim; k++) {
        const dt = t[k] - t[k - 1], dv = Math.abs(V[k] - V[k - 1]);
        const excess = dv - med * Math.max(dt, 0);
        /* KPA PATCH GCD-R2 { */
        const fast = dt > 0 ? dv / dt > 3 * med : dv > 0;
        if (k === top + 1 && !(excess > 0.5 * med * dt)) floor = 0.5 * med * dt;
        /* } KPA PATCH GCD-R2 was: ["        const fast = dt > 0 ? dv / dt > 3 * med : dv > 0;"] */
        if (k === top + 1 ? excess > 0.5 * med * dt : fast) { drop += Math.max(0, excess); kIR = k; } else break;
      }
    }
    const sgn = V[end] < V[top] ? -1 : 1;                // direction of the discharge
    const Vtop = V[top], Vafter = Vtop + sgn * drop, Vend = V[end];
    const dVir = drop, dV = Math.abs(Vafter - Vend);
    const iDis = integ(t, V, top, end), iCh = integ(t, V, a0, turn);
    const eDis = Math.abs(iDis);                          // ∫V dt on discharge (V s)
    const dtIR = t[kIR] - t[top];   // replace the jump interval by the post-drop level
    const eDisAfter = Math.max(0, eDis - Math.abs((Vtop + V[kIR]) / 2) * dtIR + Math.abs((Vafter + V[kIR]) / 2) * dtIR);
    const eCh = c.chFull ? Math.abs(iCh) : NaN;
    const Cslope = dV > 0 ? I * tdis / dV : NaN;
    let Cint;
    if (opts.rel) {
      // C = 2 I ∫(V − V_end) dt / (V_after − V_end)²: independent of the reference, = I Δt / ΔV for a linear discharge
      const rel = iDis - Vend * tdis - ((Vtop + V[kIR]) / 2 - Vend) * dtIR + ((Vafter + V[kIR]) / 2 - Vend) * dtIR;
      Cint = dV > 0 ? 2 * I * Math.abs(rel) / (dV * dV) : NaN;
    } else {
      // two-electrode cell: C = 2 I ∫V dt / (V_after² − V_end²) (energy-equivalent capacitance)
      const den = Math.abs(Vafter * Vafter - Vend * Vend);
      Cint = den > 0 ? 2 * I * eDisAfter / den : NaN;
    }
    let VavgDis = tdis > 0 ? iDis / tdis : NaN, VavgCh = c.chFull && tch > 0 ? iCh / tch : NaN;
    let Qdis = I * tdis, Qch = c.chFull ? I * tch : NaN, Edis = I * eDis, Ech = c.chFull ? I * eCh : NaN, CslopeM = Cslope, CintM = Cint;
    if (opts.Iarr) {
      // measured current: charges and energies are integrals of the current that flows each way (CC-CV, unequal currents)
      const A = opts.Iarr, sd = opts.sd || -1;
      let qd = 0, ed = 0, qc = 0, ec = 0;
      // the interval after the last point of each step counts too (the current stops between two samples; trapezoid)
      const last = t.length - 1;
      for (let k = top + 1; k <= Math.min(end + 1, last); k++) { const dt = t[k] - t[k - 1], i = Math.max(0, sd * (A[k] + A[k - 1]) / 2); qd += i * dt; ed += i * (V[k] + V[k - 1]) / 2 * dt; }
      for (let k = a0 + 1; k <= Math.min(turn + 1, last); k++) { const dt = t[k] - t[k - 1], i = Math.max(0, -sd * (A[k] + A[k - 1]) / 2); qc += i * dt; ec += i * (V[k] + V[k - 1]) / 2 * dt; }
      Qdis = qd; Edis = Math.abs(ed);
      if (c.chFull) { Qch = qc; Ech = Math.abs(ec); VavgCh = qc > 0 ? ec / qc : NaN; }
      VavgDis = qd > 0 ? ed / qd : NaN;
      const Im = tdis > 0 ? qd / tdis : I;                  // mean discharge current
      CslopeM = dV > 0 ? qd / dV : NaN;
      CintM = Number.isFinite(Cint) && I > 0 ? Cint * Im / I : Cint;
    }
    return {
      tch: c.chFull ? tch : NaN, tdis, Vtop, Vafter, Vend, dVir: opts.ir ? dVir : NaN, dV, tIR: t[kIR] - t[top],
      Qdis, Qch, CE: c.chFull && Qch > 0 ? 100 * Qdis / Qch : NaN,
      Cslope: CslopeM, Cint: CintM, Edis, Ech, EE: c.chFull && Ech > 0 ? 100 * Edis / Ech : NaN,
      VavgDis, VavgCh, hyst: Number.isFinite(VavgCh) ? Math.abs(VavgCh - VavgDis) : NaN,
      restCh: ch.rest || 0, restDis: dis.rest || 0,
      // after a rest the current steps from 0, not from +I
      /* KPA PATCH GCD-H1 { */
      // with the measured current, the step at the switch is read from it (unequal currents, CC-CV, rest)
      dIsw: opts.Iarr ? Math.abs(opts.Iarr[top + 1] - opts.Iarr[top]) : (dis.rest > 0 ? 1 : 2) * I,
      ESR: opts.ir && (opts.Iarr ? Math.abs(opts.Iarr[top + 1] - opts.Iarr[top]) > 0 : I > 0) ? dVir / (opts.Iarr ? Math.abs(opts.Iarr[top + 1] - opts.Iarr[top]) : (dis.rest > 0 ? 1 : 2) * I) : NaN,     // not measured when the IR detection is off
      /* } KPA PATCH GCD-H1 was: ["      ESR: opts.ir && I > 0 ? dVir / ((dis.rest > 0 ? 1 : 2) * I) : NaN,     // not measured when the IR detection is off"] */
      /* KPA PATCH GCD-R3 { */
      i0: top, i1: end, ic0: a0, ic1: turn, irFloor: floor,
      /* } KPA PATCH GCD-R3 was: ["      i0: top, i1: end, ic0: a0, ic1: turn,"] */
    };
  }
  function pick(info, choice) {
    const n = info.cycles.length;
    if (!n) return { idx: [], label: 'no complete cycle' };
    if (choice.mode === 'avg') return { idx: info.cycles.map((c, k) => k), label: `average of ${n} cycle${n > 1 ? 's' : ''}`, cycle: 'avg' };
    let k = n - 1, note = null;
    if (choice.mode === 'n') { if (choice.n >= 1 && choice.n <= n) k = choice.n - 1; else note = `cycle ${choice.n} not found; cycle ${n} used`; }
    return { idx: [k], label: `cycle ${k + 1} of ${n}`, cycle: k + 1, note };
  }
  return { build, cycleMetrics, pick, integ, refineByCurrent };
})();
/* ---------- end VERBATIM GCD ---------- */

/* ---------- VERBATIM RFB ---------- */
const RFB = (() => {
  'use strict';
  const F = 96485.332, Rg = 8.314462618;
  function linfit(x, y) {
    let n = 0, sx = 0, sy = 0, sxx = 0, sxy = 0, syy = 0;
    for (let k = 0; k < x.length; k++) {
      const a = x[k], b = y[k];
      if (!Number.isFinite(a) || !Number.isFinite(b)) continue;
      n++; sx += a; sy += b; sxx += a * a; sxy += a * b; syy += b * b;
    }
    if (n < 2) return null;
    const cxx = sxx - sx * sx / n, cyy = syy - sy * sy / n, cxy = sxy - sx * sy / n;
    if (!(cxx > 0)) return null;
    const m = cxy / cxx, c = (sy - m * sx) / n;
    return { m, c, r2: cyy > 0 ? cxy * cxy / (cxx * cyy) : 1, n };
  }
  const interp = (xs, ys, x) => {
    if (!xs.length || x < xs[0] || x > xs[xs.length - 1]) return NaN;
    let lo = 0, hi = xs.length - 1;
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (xs[mid] <= x) lo = mid; else hi = mid; }
    const d = xs[hi] - xs[lo];
    return d > 0 ? ys[lo] + (ys[hi] - ys[lo]) * (x - xs[lo]) / d : ys[lo];
  };

  /* Polarization curve. j in A cm⁻² (either sign convention), V in V.
     opts: hfr (Ω cm²), lo / hi (A cm⁻², range of the linear fit on the discharge branch). */
  function polarization(jIn, VIn, opts = {}) {
    const pts = [];
    for (let k = 0; k < jIn.length; k++) if (Number.isFinite(jIn[k]) && Number.isFinite(VIn[k])) pts.push({ j: jIn[k], V: VIn[k] });
    if (pts.length < 4) return { error: 'needs at least 4 points' };
    // sign convention: the voltage falls on discharge
    const all = linfit(pts.map(p => p.j), pts.map(p => p.V));
    const s = !all || all.m <= 0 ? 1 : -1;
    const P0 = pts.map(p => ({ j: s * p.j, V: p.V }));
    // open-circuit voltage: zero-current points, or the intercept of the points nearest to zero current
    const zero = P0.filter(p => Math.abs(p.j) < 1e-7);
    let OCV, ocvSrc;
    if (zero.length) { OCV = zero.reduce((a, p) => a + p.V, 0) / zero.length; ocvSrc = 'measured at zero current'; }
    else {
      const near = P0.slice().sort((a, b) => Math.abs(a.j) - Math.abs(b.j)).slice(0, 4);
      const f = linfit(near.map(p => p.j), near.map(p => p.V));
      OCV = f ? f.c : near[0].V; ocvSrc = 'extrapolated to zero current';
    }
    const dis = P0.filter(p => p.j > 1e-7).sort((a, b) => a.j - b.j);
    const ch = P0.filter(p => p.j < -1e-7).map(p => ({ j: -p.j, V: p.V })).sort((a, b) => a.j - b.j);
    if (dis.length < 3) return { error: 'the discharge branch has fewer than 3 points', OCV, s };
    const jmax = dis[dis.length - 1].j;
    // power density on discharge
    const P = dis.map(p => p.j * p.V);
    let kPk = 0;
    P.forEach((x, k) => { if (x > P[kPk]) kPk = k; });
    const Pmax = P[kPk], jPk = dis[kPk].j, VPk = dis[kPk].V, peakAtEnd = kPk === dis.length - 1;
    // linear (ohmic-like) region
    const fitBranch = (br, lo0, hi0, up) => {
      const jm = br[br.length - 1].j;
      let lo = Number.isFinite(lo0) ? lo0 : 0.2 * jm, hi = Number.isFinite(hi0) ? hi0 : 0.6 * jm;
      let sel = br.filter(p => p.j >= lo - 1e-12 && p.j <= hi + 1e-12);
      if (sel.length < 3) { sel = br.slice(Math.floor(br.length * 0.2), Math.max(Math.floor(br.length * 0.2) + 3, Math.ceil(br.length * 0.6))); lo = sel[0].j; hi = sel[sel.length - 1].j; }
      const f = linfit(sel.map(p => p.j), sel.map(p => p.V));
      return f ? { ASR: up ? f.m : -f.m, V0: f.c, r2: f.r2, lo, hi, n: sel.length } : null;
    };
    const lin = fitBranch(dis, opts.lo, opts.hi);
    if (!lin) return { error: 'the linear region could not be fitted', OCV, s };
    // mass-transport onset: first point above the fitted range that falls clearly below the line
    let jMT = null;
    for (const p of dis) {
      if (p.j <= lin.hi) continue;
      const dev = (lin.V0 - lin.ASR * p.j) - p.V;
      if (dev > Math.max(0.02, 0.1 * (OCV - p.V))) { jMT = p.j; break; }
    }
    // losses at the power peak
    const hfr = opts.hfr > 0 ? opts.hfr : null;
    const etaTot = OCV - VPk, etaAct = Math.max(0, OCV - lin.V0);
    const eta = hfr
      ? { tot: etaTot, ohm: jPk * hfr, lin: jPk * Math.max(0, lin.ASR - hfr), act: etaAct }
      : { tot: etaTot, ohm: NaN, lin: jPk * lin.ASR, act: etaAct };
    eta.mt = Math.max(0, etaTot - (hfr ? eta.ohm : 0) - eta.lin - eta.act);
    // charge branch and voltage efficiency at equal current density
    let chg = null, VE = [];
    if (ch.length >= 3) {
      chg = fitBranch(ch, opts.lo, opts.hi, true);
      const jx = dis.map(p => p.j), vx = dis.map(p => p.V), jc = ch.map(p => p.j), vc = ch.map(p => p.V);
      const top = Math.min(jx[jx.length - 1], jc[jc.length - 1]);
      const grid = [...new Set([...jx, ...jc])].filter(x => x <= top).sort((a, b) => a - b);
      VE = grid.map(x => { const a = interp(jx, vx, x), b = interp(jc, vc, x); return { j: x, VE: a > 0 && b > 0 ? 100 * a / b : NaN }; }).filter(p => Number.isFinite(p.VE));
    }
    const irFree = hfr ? dis.map(p => ({ j: p.j, V: p.V + p.j * hfr })) : null;
    return { s, OCV, ocvSrc, dis, ch, P, Pmax, jPk, VPk, peakAtEnd, jmax, Vmin: dis[dis.length - 1].V, lin, jMT, hfr, eta, chg, VE, irFree };
  }

  /* Nernst fit of the open-circuit voltage: E = E0 + m ln(s/(1−s)), s = SOC (0–1).
     For a full cell with both electrolytes at the same SOC, m = 2RT/(nF). offset: search a SOC offset (pseudo-OCV). */
  function nernst(socIn, VIn, opts = {}) {
    const T = opts.T || 298.15, lo = opts.lo ?? 0.1, hi = opts.hi ?? 0.9;
    const run = s0 => {
      const x = [], y = [];
      for (let k = 0; k < socIn.length; k++) {
        const s = socIn[k] + s0;
        if (!(s > lo && s < hi) || !Number.isFinite(VIn[k])) continue;
        x.push(Math.log(s / (1 - s))); y.push(VIn[k]);
      }
      const f = linfit(x, y);
      if (!f || f.n < 4) return null;
      let ss = 0;
      for (let k = 0; k < x.length; k++) { const r = y[k] - (f.c + f.m * x[k]); ss += r * r; }
      return { ...f, s0, rms: Math.sqrt(ss / x.length) };
    };
    let best = null;
    if (opts.offset) {
      const smax = Math.max(0, 1 - socIn.reduce((m, v) => (v > m ? v : m), -Infinity));
      for (let k = 0; k <= 60; k++) { const r = run(smax * k / 60); if (r && (!best || r.rms < best.rms)) best = r; }
    } else best = run(0);
    if (!best) return { error: `needs at least 4 points between ${+(lo * 100).toFixed(1)} and ${+(hi * 100).toFixed(1)}% SOC` };
    if (!(best.m > 0)) return { error: 'the OCV falls as the SOC rises (negative Nernst slope): the SOC column is probably a depth of discharge, or the potential is that of the other side' };
    const m = best.m, f = Rg * T / F;
    return { E0: best.c, m, r2: best.r2, rms: best.rms, s0: best.s0, n: best.n, nFull: m > 0 ? 2 * f / m : NaN, nHalf: m > 0 ? f / m : NaN, ideal: 2 * f };
  }

  /* Self-discharge at open circuit: t in s, V in V. Knee = first crossing of the mid-point between the early plateau and the final voltage. */
  function selfDischarge(tIn, VIn) {
    const pts = [];
    for (let k = 0; k < tIn.length; k++) if (Number.isFinite(tIn[k]) && Number.isFinite(VIn[k])) pts.push([tIn[k], VIn[k]]);
    pts.sort((a, b) => a[0] - b[0]);
    if (pts.length < 5) return { error: 'needs at least 5 points' };
    const t = pts.map(p => p[0] - pts[0][0]), V = pts.map(p => p[1]);
    const T = t[t.length - 1];
    if (!(T > 0)) return { error: 'the time column does not increase' };
    const Vref = interp(t, V, 0.05 * T), Vend = V[V.length - 1];
    let knee = null;
    if (Vend < 0.5 * Vref || Vref - Vend > 0.3) {
      const mid = (Vref + Vend) / 2;
      for (let k = 1; k < V.length; k++) if (t[k] >= 0.05 * T && V[k] <= mid && V[k - 1] > mid) { knee = t[k - 1] + (t[k] - t[k - 1]) * (V[k - 1] - mid) / (V[k - 1] - V[k]); break; }
    }
    const tEndFit = knee ? 0.8 * knee : T, tStart = 0.05 * (knee || T);
    const sel = t.map((x, k) => k).filter(k => t[k] >= tStart && t[k] <= tEndFit);
    const f = sel.length >= 3 ? linfit(sel.map(k => t[k]), sel.map(k => V[k])) : null;
    return { V0: V[0], Vref, Vend, T, knee, rate: f ? f.m : NaN, r2: f ? f.r2 : NaN, fit: [tStart, tEndFit], t, V };
  }

  /* ---------- synthetic data for the examples ---------- */
  const f1 = Rg * 298.15 / F;
  /* flow cell cycling: A cm², C mol/L, vol mL, j list in mA cm⁻², time-based fade kDay (fraction per day), crossover current Ix (A) */
  function cyclingRun({ A = 5, C = 0.5, vol = 10, n = 1, E0 = 1.2, asr = 1.2, j0 = 0.05, jL = 1.2, jmA = 100, ncyc = 3, kDay = 0, Ix = 0.002, Vhi = 1.6, Vlo = 0.8, npts = 150 }) {
    const Qth = n * F * C * vol / 1000, I = jmA * 1e-3 * A, j = I / A, Rc = asr / A;
    const t = [], V = [];
    let y = 0.02, time = 0, Q = Qth;
    const volt = (sg, yy) => {
      const re = sg > 0 ? 1 - yy : yy;           // reactant fraction: discharged form on charge, charged form on discharge
      const x = j / (jL * Math.max(re, 1e-9));
      const mt = x < 1 ? -2 * f1 * Math.log(1 - x) : 5;
      return E0 + 2 * f1 * Math.log(Math.max(yy, 1e-9) / Math.max(1 - yy, 1e-9)) + sg * (I * Rc + 2 * f1 * Math.asinh(j / (2 * j0)) + mt);
    };
    t.push(0); V.push(+volt(1, y).toFixed(5));
    const steps = [];
    const run = sg => {
      const t0 = time, dtRec = Q / I / npts, sub = 20, dt = dtRec / sub;
      let done = false;
      for (let g = 0; g < 50 * npts && !done; g++) {
        for (let k = 0; k < sub && !done; k++) {
          const Qn = Qth * Math.exp(-kDay * (time + dt) / 86400);
          Q = Qn;
          y += (sg * I - Ix) * dt / Q;
          y = Math.min(Math.max(y, 1e-6), 1 - 1e-6);
          time += dt;
          const v = volt(sg, y);
          done = sg > 0 ? v >= Vhi : v <= Vlo;
        }
        t.push(+time.toFixed(3)); V.push(+volt(sg, y).toFixed(5));
      }
      return time - t0;
    };
    for (let c = 0; c < ncyc; c++) { const tch = run(1), tdis = run(-1); steps.push({ tch, tdis, tEnd: time }); }
    return { t, V, steps, Qth, I };
  }
  /* polarization curve at a given SOC; returns current densities (mA cm⁻²) and cell voltages; charge branch as negative current */
  function polCurve({ soc = 0.5, E0 = 1.2, asr = 0.8, j0 = 0.03, jL = 1.6, jmaxFrac = 0.97, npts = 30, charge = false }) {
    const ocv = E0 + 2 * f1 * Math.log(soc / (1 - soc));
    const out = [];
    const branch = sg => {
      const lim = jL * (sg > 0 ? 1 - soc : soc);
      for (let k = 0; k <= npts; k++) {
        const j = lim * jmaxFrac * k / npts;
        const mt = -2 * f1 * Math.log(1 - j / lim);
        const v = ocv + sg * (j * asr + 2 * f1 * Math.asinh(j / (2 * j0)) + mt);
        if (sg < 0 && v <= 0.05) break;
        out.push([sg > 0 ? -j * 1000 : j * 1000, +v.toFixed(5)]);
      }
    };
    branch(-1);
    if (charge) branch(1);
    return { ocv, pts: out.sort((a, b) => a[0] - b[0]) };
  }
  /* open-circuit decay of a charged cell by crossover */
  function sdCurve({ E0 = 1.2, y0 = 0.95, Qth = 482.4, Ix = 0.002, hours = 80, npts = 400 }) {
    const out = [];
    for (let k = 0; k <= npts; k++) {
      const ts = hours * 3600 * k / npts;
      const y = Math.max(y0 - Ix * ts / Qth, 2e-5);
      const v = Math.max(0.05, E0 + 2 * f1 * Math.log(y / (1 - y)) - (y <= 2e-5 ? 0.6 * Math.min(1, (ts - y0 * Qth / Ix) / 7200) : 0));
      out.push([+(ts / 3600).toFixed(4), +v.toFixed(5)]);
    }
    return out;
  }
  return { F, Rg, linfit, interp, polarization, nernst, selfDischarge, cyclingRun, polCurve, sdCurve };
})();
/* ---------- end VERBATIM RFB ---------- */

/* average of the metrics of several cycles (avgMetrics of the V3 app) */
const avgMetrics = arr => {
  if (arr.length === 1) return arr[0];
  const out = {};
  for (const k of Object.keys(arr[0])) { const v = arr.map(m => m[k]).filter(Number.isFinite); out[k] = v.length ? v.reduce((a, x) => a + x, 0) / v.length : NaN; }
  return out;
};
/* R² of a straight line through V(t) between two indices: a capacitive discharge is linear (linR2 of the V3 app) */
function linR2(t, V, a, b) {
  let n = 0, sx = 0, sy = 0, sxx = 0, sxy = 0, syy = 0;
  for (let k = a; k <= b; k++) { const x = t[k], y = V[k]; n++; sx += x; sy += y; sxx += x * x; sxy += x * y; syy += y * y; }
  const cxx = sxx - sx * sx / n, cyy = syy - sy * sy / n, cxy = sxy - sx * sy / n;
  return cxx > 0 && cyy > 0 ? cxy * cxy / (cxx * cyy) : 1;
}
const CHOICE = c => (c === 'avg' ? { mode: 'avg' } : c === undefined || c === null || c === 'last' ? { mode: 'last' } : { mode: 'n', n: +c });
const amax = a => a.reduce((m, x) => (x > m ? x : m), -Infinity);

/* input checks of one pair (review of GCD-01, M2): t, V and Iarr of the same length, numbers (numeric text read),
   time never going back (a repeated time is the switch), I finite > 0, sd = ±1. Rows with a missing value are left
   out and listed in `warnings`; they are never read as 0. Returns a cleaned copy. */
function checkPair(d, k, warnings) {
  if (!(Number.isFinite(d.I) && d.I > 0)) throw new TypeError(`pair ${k}: applied current I (A) must be finite and > 0`);
  if (!d.t || !d.V || d.t.length !== d.V.length) throw new TypeError(`pair ${k}: t and V must have the same length`);
  if (d.Iarr && d.Iarr.length !== d.t.length) throw new TypeError(`pair ${k}: Iarr has ${d.Iarr.length} values for ${d.t.length} times`);
  if (d.sd !== undefined && d.sd !== 1 && d.sd !== -1) throw new TypeError(`pair ${k}: sd must be 1 or -1`);
  const num = v => (typeof v === 'number' ? v : typeof v === 'string' && v.trim() !== '' ? Number(v.trim().replace(',', '.')) : NaN);
  const t = [], V = [], I = d.Iarr ? [] : null, miss = [];
  for (let i = 0; i < d.t.length; i++) {
    const a = num(d.t[i]), b = num(d.V[i]), c = d.Iarr ? num(d.Iarr[i]) : 0;
    if (!Number.isFinite(a) || !Number.isFinite(b) || !Number.isFinite(c)) { miss.push(i); continue; }
    if (t.length && a < t[t.length - 1]) throw new TypeError(`pair ${k}: time goes back at row ${i} (${t[t.length - 1]} -> ${a} s)`);
    t.push(a); V.push(b); if (I) I.push(c);
  }
  if (miss.length) warnings.push(`${d.label ?? `pair ${k + 1}`}: ${miss.length} row(s) with a missing or non-numeric value left out (row ${miss.slice(0, 5).join(', ')}${miss.length > 5 ? '…' : ''})`);
  return { ...d, t, V, ...(I ? { Iarr: I } : {}) };
}

/* Galvanostatic analysis of one or more files at different currents (gcdCompute of the V3 app).
   pairs: [{t (s), V (V), I (A, applied current magnitude), Iarr? (measured current, A), sd? (sign of the discharge
   current, default -1), label?, cycle?: 'last'|'avg'|n}]
   opts: {chargeDir=+1 (potential rises on charge), rest=true, ir=true, battery=false, twoElectrode=true,
          capacitance='slope'|'int', energy='int'|'half', retentionRef='first'|'max', Qth (C, theoretical capacity),
          cyclingPair (index; default the file with most cycles), cycle='last'}
   Rows and cycles also carry Qlo and Qhi: with a measured current, the least and the largest discharge charge that the
   samples allow, because the current switched somewhere between two of them (equal when there is a sample on both sides of
   each switch); NaN without a measured current, where the switch times are not known. `notes` says so per file.
   An IR drop below half a voltage step cannot be seen: dVir and ESR are then NaN, dVirMax and ESRmax the upper limits.
   r2 is NaN when the current pauses inside the discharge it describes.
   -> {rows (one per file, sorted by current), cyc (per cycle of the cycling pair, with retention %), esrFit (ohm),
       r2 (linearity of the lowest-current discharge), noCyc, pairs, main} or {error} */
function gcdSeries(pairs, opts = {}) {
  const o = { chargeDir: 1, rest: true, ir: true, battery: false, twoElectrode: true, capacitance: 'slope', energy: 'int', retentionRef: 'first', ...opts };
  const two = o.twoElectrode, bat = o.battery, noCyc = [], warnings = [];
  const ps = pairs.map((d0, k) => {
    const d = checkPair(d0, k, warnings);
    const label = d.label ?? `pair ${k + 1}`;
    const info = GCD.build(d.t, d.V, o.chargeDir, { rest: o.rest });
    if (d.Iarr) GCD.refineByCurrent(info, d.Iarr, d.sd ?? -1);
    if (!info.cycles.length) { noCyc.push(label); return null; }
    const all = info.cycles.map(c => GCD.cycleMetrics(d.t, d.V, info, c, d.I, { ir: o.ir, irFirst: bat, rel: !two, Iarr: d.Iarr, sd: d.sd ?? -1 }));
    const pk = GCD.pick(info, CHOICE(d.cycle ?? o.cycle));
    return { d: { ...d, label, gInfo: info, index: k }, I: d.I, all, pk, m: avgMetrics(pk.idx.map(i => all[i])) };
  }).filter(Boolean).sort((a, b) => a.I - b.I);
  if (!ps.length) return { error: 'No complete charge–discharge cycle was found. Check the charge direction (chargeDir).', noCyc };
  const capOf = m => (o.capacitance === 'int' ? m.Cint : m.Cslope), notes = [];
  // charge limits from the measured current: the switches lie somewhere in the first and in the last interval
  for (const p of ps) {
    const { t, Iarr: A, label } = p.d, sd = p.d.sd ?? -1, last = t.length - 1;
    for (const m of p.all) {
      m.Qlo = m.Qhi = NaN;
      if (!A) continue;
      let q = 0;
      for (let k = m.i0 + 2; k <= m.i1; k++) q += Math.max(0, sd * (A[k] + A[k - 1]) / 2) * (t[k] - t[k - 1]);
      const at = k => Math.max(0, sd * A[k]);
      m.Qlo = q; m.Qhi = q + at(Math.min(m.i0 + 1, last)) * (t[Math.min(m.i0 + 1, last)] - t[m.i0]) + (m.i1 < last ? at(m.i1) * (t[m.i1 + 1] - t[m.i1]) : 0);
    }
    if (!A) notes.push(`${label}: no measured current, so the switch times are not known. The start of each step is read from the voltage alone; a rest can be missed and then counts as discharge. Q, E and the efficiencies depend on it.`);
    else if (p.all.some(m => m.Qhi > m.Qlo)) { const w = p.all.reduce((a, m) => (m.Qhi - m.Qlo > a.Qhi - a.Qlo ? m : a)); notes.push(`${label}: the current switches between two samples, so the discharge charge is known only as ${w.Qlo.toPrecision(4)} to ${w.Qhi.toPrecision(4)} C (widest cycle). Record a sample on both sides of each switch.`); }
    const blind = p.pk.idx.filter(i => p.all[i].irFloor > 0);
    if (o.ir && blind.length) {
      const f = Math.max(...blind.map(i => p.all[i].irFloor)), s = Math.min(...blind.map(i => p.all[i].dIsw));
      Object.assign(p.m, { dVir: NaN, ESR: NaN, dVirMax: f, ESRmax: f / s });
      warnings.push(`${label}: no IR drop can be told from the first voltage step of the discharge; it is below ${f.toPrecision(3)} V (ESR below ${(f / s).toPrecision(3)} Ω), not zero`);
    }
  }
  const derive = (m, I) => {
    const r = {
      I, C: bat ? NaN : capOf(m), Q: m.Qdis, Qch: m.Qch, CE: m.CE, EE: two ? m.EE : NaN, ESR: m.ESR, dVir: m.dVir, dV: m.dV, tIR: m.tIR,
      dIsw: m.dIsw, tch: m.tch, tdis: m.tdis, Vtop: m.Vtop, Vend: m.Vend, VavgCh: m.VavgCh, VavgDis: m.VavgDis, hyst: m.hyst, restCh: m.restCh, restDis: m.restDis,
      Qlo: m.Qlo, Qhi: m.Qhi, dVirMax: m.dVirMax ?? NaN, ESRmax: m.ESRmax ?? NaN,
    };
    r.Qth = o.Qth > 0 ? o.Qth : NaN;
    r.FE = r.Qth > 0 ? 100 * m.Qdis / r.Qth : NaN;
    if (two) {
      r.E = !bat && o.energy === 'half' ? 0.5 * r.C * m.dV * m.dV : m.Edis;
      r.P = r.tdis > 0 ? r.E / r.tdis : NaN;
    }
    return r;
  };
  const rows = ps.map(p => ({ ...derive(p.m, p.I), label: p.d.label, cycleUsed: p.pk.label, note: p.pk.note }));
  let esrFit = NaN;
  {
    let sxy = 0, sxx = 0;
    // the current step at the switch: measured (Iarr) when given, else 2 I (I after a rest)
    rows.forEach(r => { if (Number.isFinite(r.dVir)) { const x = Number.isFinite(r.dIsw) ? r.dIsw : (r.restDis > 0 ? 1 : 2) * r.I; sxy += x * r.dVir; sxx += x * x; } });
    esrFit = rows.length >= 2 && sxx > 0 ? sxy / sxx : rows[0].ESR;
  }
  const cp = Number.isInteger(o.cyclingPair) && ps.some(p => p.d.index === o.cyclingPair) ? ps.find(p => p.d.index === o.cyclingPair) : ps.reduce((a, p) => (p.all.length > a.all.length ? p : a), ps[0]);
  const cyc = cp.all.map((m, k) => ({ n: k + 1, ...derive(o.ir && m.irFloor > 0 ? { ...m, dVir: NaN, ESR: NaN, dVirMax: m.irFloor, ESRmax: m.irFloor / m.dIsw } : m, cp.I) }));
  const main = bat ? 'Q' : 'C';
  const okv = cyc.map(c => c[main]).filter(Number.isFinite);
  const Cref = o.retentionRef === 'max' ? amax(okv) : okv[0];
  cyc.forEach(c => { c.ret = 100 * c[main] / Cref; });
  const p0 = ps[0], m0 = p0.all[p0.pk.idx[p0.pk.idx.length - 1]];
  let r2 = linR2(p0.d.t, p0.d.V, Math.min(m0.i0 + 1, m0.i1), m0.i1);
  if (p0.d.Iarr) {
    // the 2 % of refineByCurrent: below it the current is off
    const A = p0.d.Iarr, big = A.reduce((a, x) => Math.max(a, Math.abs(x)), 0);
    if (A.slice(m0.i0 + 1, m0.i1 + 1).some(x => Math.abs(x) <= 0.02 * big)) { r2 = NaN; warnings.push(`${p0.d.label}: the current pauses inside the discharge, so the straightness of V(t) (r2) says nothing about the cell`); }
  }
  const nRest = ps.reduce((a, p) => a + (p.d.gInfo.nRest || 0), 0);
  return { rows, pairs: ps, cyc, cp, two, bat, esrFit, noCyc, r2, nRest, main, warnings, notes };
}

/* theoretical capacity of a flow cell: n F C V (C), with C in mol/L and V in mL (rfbQth of the V3 app) */
const rfbTheoretical = (n, conc, volMl) => (n > 0 && conc > 0 && volMl > 0 ? n * RFB.F * conc * volMl / 1000 : null);

/* Flow-cell cycling (rfbCompute). opts: gcdSeries options plus {area (cm²), n, conc (mol/L), volCls (mL, capacity-limiting
   side), volOther (mL; default volCls), flow (mL/min), fadeFrom=1}. Adds VE, j (mA cm⁻²), Qvol (Ah L⁻¹), util (%),
   Evol (Wh L⁻¹), Pd (mW cm⁻²), lambda (stoichiometric flow factor) to every row and cycle, and the capacity fade. */
function rfbCycling(pairs, opts = {}) {
  // theoretical capacity (review of GCD-01, M1): Qth given directly, or n F C V; both given must agree within 1 %
  const Qchem = rfbTheoretical(opts.n, opts.conc, opts.volCls), Qgiven = opts.Qth > 0 ? opts.Qth : null;
  if (Qgiven && Qchem && Math.abs(Qgiven / Qchem - 1) > 0.01) return { error: `Qth ${Qgiven} C and n F C V = ${Qchem.toPrecision(6)} C disagree: give one of them` };
  const Qth = Qgiven ?? Qchem;
  const o = gcdSeries(pairs, { battery: true, twoElectrode: true, ...opts, Qth: Qth ?? undefined });
  if (!o || o.error) return o;
  const A = opts.area > 0 ? opts.area : null;
  const Vc = opts.volCls > 0 ? opts.volCls / 1000 : null, Vt = opts.volCls > 0 ? (opts.volCls + (opts.volOther > 0 ? opts.volOther : opts.volCls)) / 1000 : null;
  const flow = opts.flow > 0 ? opts.flow : null;
  const add = r => {
    r.VE = r.VavgCh > 0 && Number.isFinite(r.VavgDis) ? 100 * r.VavgDis / r.VavgCh : NaN;
    r.j = A ? r.I / A * 1e3 : NaN;
    r.Qvol = Vc ? r.Q / 3600 / Vc : NaN; r.QchVol = Vc ? r.Qch / 3600 / Vc : NaN;
    r.util = Qth ? 100 * r.Q / Qth : NaN; r.utilCh = Qth ? 100 * r.Qch / Qth : NaN;
    r.Evol = Vt && Number.isFinite(r.E) ? r.E / 3600 / Vt : NaN;
    r.Pd = A && Number.isFinite(r.P) ? r.P / A * 1e3 : NaN;
    r.lambda = flow && opts.conc > 0 && opts.n > 0 ? (flow / 60000) * opts.conc * opts.n * RFB.F / r.I : NaN;
    return r;
  };
  o.rows.forEach(add);
  const t0 = o.cp.d.t[o.cp.all[0].ic0];
  o.cyc.forEach((c, k) => { add(c); c.tEnd = o.cp.d.t[o.cp.all[k].i1] - t0; });
  const from = Math.min(Math.max(1, Math.round(opts.fadeFrom) || 1), o.cyc.length);
  const fit = o.cyc.filter(c => c.n >= from && Number.isFinite(c.Q));
  let fade = null;
  if (fit.length >= 3) {
    const fn = RFB.linfit(fit.map(c => c.n), fit.map(c => c.Q)), ft = RFB.linfit(fit.map(c => c.tEnd / 86400), fit.map(c => c.Q));
    const q0n = fn ? fn.c + fn.m * fit[0].n : NaN, q0t = ft ? ft.c + ft.m * fit[0].tEnd / 86400 : NaN;
    fade = { from, n: fit.length, last: fit[fit.length - 1].n, perCycle: fn ? -100 * fn.m / q0n : NaN, perDay: ft ? -100 * ft.m / q0t : NaN, fn, ft };
  }
  return { ...o, A, Qth, Vc, Vt, flow, fade, hours: o.cyc[o.cyc.length - 1].tEnd / 3600 };
}

/* polarization curves (polCompute): curves [{j (A cm⁻²), V (V), soc?, label?}], opts {hfr (ohm cm²), lo, hi (A cm⁻²)} */
function polarizationSet(curves, opts = {}) {
  const res = curves.map((d, k) => ({ d: { label: d.label ?? `curve ${k + 1}`, soc: d.soc }, r: RFB.polarization(d.j, d.V, { hfr: opts.hfr, lo: opts.lo, hi: opts.hi }) }))
    .sort((a, b) => (a.d.soc ?? 1e9) - (b.d.soc ?? 1e9));
  const ok = res.filter(x => !x.r.error);
  return { res, ok, best: ok.reduce((a, x) => (!a || x.r.Pmax > a.r.Pmax ? x : a), null) };
}
/* pseudo-OCV from the lowest-current cycle of a gcdSeries/rfbCycling result: mean of charge and discharge voltages at
   the same state of charge (pseudoOCV). Qth (C) scales the SOC axis; without it the cycle spans 0-100 % SOC. */
function pseudoOCV(o, Qth = null) {
  if (!o || o.error) return { error: (o && o.error) || 'no cycling result' };
  const p = o.pairs[0], m = p.all[p.pk.idx[p.pk.idx.length - 1]];
  if (!Number.isFinite(m.tch)) return { error: 'The cycle used at the lowest current has no complete charge step.' };
  const t = p.d.t, V = p.d.V, I = p.I, A = p.d.Iarr, sd = p.d.sd ?? -1;
  const qc = [], vc = [], qd = [], vd = [];
  // the charge axis: the measured current integrated when Iarr is given (CC-CV, unequal currents), else I·Δt
  const acc = (a, b, dir, q, v) => { let s = 0; for (let i = a; i <= b; i++) { if (i > a) s += A ? Math.max(0, dir * sd * (A[i] + A[i - 1]) / 2) * (t[i] - t[i - 1]) : I * (t[i] - t[i - 1]); q.push(s); v.push(V[i]); } };
  acc(m.ic0, m.ic1, -1, qc, vc);
  acc(m.i0, m.i1, 1, qd, vd);
  const Qc = qc[qc.length - 1], Qd = qd[qd.length - 1];
  const scale = Qth ? Qc / Qth : 1;
  const s = [], ocv = [], vch = [], vdis = [];
  for (let k = 1; k < 100; k++) {
    const f = k / 100, a = RFB.interp(qc, vc, f * Qc), b = RFB.interp(qd, vd, (1 - f) * Qd);
    if (Number.isFinite(a) && Number.isFinite(b)) { s.push(f * scale); vch.push(a); vdis.push(b); ocv.push((a + b) / 2); }
  }
  return { soc: s, V: ocv, vch, vdis, scale, offset: !!Qth && scale < 0.995, hasQth: !!Qth };
}
/* Nernst fit of OCV vs SOC (ocvCompute): soc as fractions 0-1, V in V; opts {lo=0.1, hi=0.9 (fractions), offset, T (K)} */
function ocvFit(soc, V, opts = {}) {
  // opts.T (K, default 298.15) is passed on (review of GCD-01, L1)
  return RFB.nernst(soc, V, { lo: opts.lo ?? 0.1, hi: opts.hi ?? 0.9, offset: !!opts.offset, ...(opts.T > 0 ? { T: opts.T } : {}) });
}
/* self-discharge tests (sdCompute): tests [{t (s), V (V), label?}], opts {soc0 (% at the start), Qth (C), area (cm²), n}.
   With Qth: crossover current Ix (A), jx (A cm⁻²), flux (mol cm⁻² s⁻¹) and capacity loss per day (%). The flux needs
   area and n; without n it is NaN with a warning (n = 1 used to be assumed). */
function selfDischargeSet(tests, opts = {}) {
  const res = tests.map((d, k) => {
    const r = RFB.selfDischarge(d.t, d.V);
    if (!r.error && r.knee && opts.Qth > 0) {
      const A = opts.area > 0 ? opts.area : null;
      r.Ix = ((opts.soc0 ?? 100) / 100) * opts.Qth / r.knee;
      r.jx = A ? r.Ix / A : NaN;
      r.flux = A && opts.n > 0 ? r.Ix / (opts.n * RFB.F * A) : NaN;
      if (A && !(opts.n > 0)) r.warnings = ['n (electrons per ion) not given: no crossover flux in mol'];
      r.dayLoss = 100 * r.Ix * 86400 / opts.Qth;
    }
    return { d: { label: d.label ?? `test ${k + 1}` }, r };
  });
  return { res, ok: res.filter(x => !x.r.error) };
}

export { Dunn, GCD, RFB, avgMetrics, linR2, gcdSeries, rfbTheoretical, rfbCycling, polarizationSet, pseudoOCV, ocvFit, selfDischargeSet };
