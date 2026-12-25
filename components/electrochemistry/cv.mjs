// KPA-CV-01: cyclic voltammetry series - sweep and cycle detection, branch interpolation on a common potential grid,
// Dunn analysis i = k1 v + k2 v^1/2 with capacitive/diffusive contributions and b-values, automatic choice of the
// linear scan-rate window, Trasatti charge extrapolation, peak finding and kinetic models (Randles-Sevcik,
// Nicholson, Klingler-Kochi, Laviron, thin film, finite diffusion).
// Ported from Thuan PHAM, electrochemical-analysis V3 (modules Dunn and Kin, and the UI functions rebuild, runAuto,
// computeResults, trRebuild/trCompute, forwardDir, knDetectSign, knCompute). Used with the author's permission,
// confirmed to the repository owner; no open-source license is asserted. Blocks VERBATIM Dunn and VERBATIM Kin are
// the modules sources/thuan-electrochemistry/modules/{Dunn,Kin}.mjs unchanged (without their export lines);
// everything after them is a KPA wrapper that follows the UI code. storagePerformance holds lines of the page
// itself (curSI, PU, computePerf) marked "VERBATIM EA a-b", unchanged (tests/echem-ui.test.mjs checks them).
//
// Units, as in the source: E in V, scan rate v in mV/s, current in any unit (amperes for kinetics, or pass ampFactor).
// k1 is in current per (mV/s), k2 in current per (mV/s)^1/2.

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

/* ---------- VERBATIM Kin ---------- */
const Kin = (() => {
  'use strict';
  const F = 96485.332, R = 8.314462618;
  const MODELS = {
    rev: 'Reversible (Randles–Ševčík)',
    quasi: 'Quasi-reversible (Nicholson)',
    irrev: 'Irreversible (Randles–Ševčík + Klingler–Kochi)',
    surf: 'Surface-confined (Laviron)',
    thin: 'Thin-layer film (all sites converted, Laviron for kinetics)',
    semi: 'Semi-infinite diffusion in the material (Randles–Ševčík)',
    finite: 'Finite diffusion (thin-layer to semi-infinite crossover)',
  };
  const MODEL_SETS = { solution: ['rev', 'quasi', 'irrev', 'surf'], insertion: ['semi', 'finite', 'thin', 'surf'], film: ['thin', 'semi', 'finite', 'surf'] };

  function lin(xs, ys) {
    const n = xs.length;
    if (n < 2) return null;
    let sx = 0, sy = 0;
    for (let i = 0; i < n; i++) { sx += xs[i]; sy += ys[i]; }
    const mx = sx / n, my = sy / n;
    let sxx = 0, sxy = 0, syy = 0;
    for (let i = 0; i < n; i++) { const dx = xs[i] - mx, dy = ys[i] - my; sxx += dx * dx; sxy += dx * dy; syy += dy * dy; }
    if (!(sxx > 0)) return null;
    const m = sxy / sxx, c = my - m * mx;
    let ss = 0;
    for (let i = 0; i < n; i++) { const r = ys[i] - (m * xs[i] + c); ss += r * r; }
    return { m, c, r2: syy > 0 ? 1 - ss / syy : 1, n };
  }
  function linOrigin(xs, ys) {
    let sxy = 0, sxx = 0, syy = 0;
    for (let i = 0; i < xs.length; i++) { sxy += xs[i] * ys[i]; sxx += xs[i] * xs[i]; syy += ys[i] * ys[i]; }
    if (!(sxx > 0)) return null;
    const m = sxy / sxx;
    let ss = 0;
    for (let i = 0; i < xs.length; i++) { const r = ys[i] - m * xs[i]; ss += r * r; }
    return { m, r2: syy > 0 ? 1 - ss / syy : 1, n: xs.length };
  }
  const median = a => { const s = a.filter(Number.isFinite).sort((x, y) => x - y); if (!s.length) return NaN; const k = s.length >> 1; return s.length % 2 ? s[k] : (s[k - 1] + s[k]) / 2; };

  /*
    Peak on one sweep, searched in [lo, hi]. dir = +1 for the positive-going sweep (oxidation peak),
    -1 for the negative-going sweep (reduction peak). sgn = +1 when oxidation currents are positive (IUPAC), -1 when
    they are negative (US convention). The baseline is a straight line fitted on the first `frac` of the search range
    in the sweep direction, or zero.
  */
  function sweep(fn, lo, hi, dir, baseMode, frac) {
    const step = Math.min(0.001, (hi - lo) / 3000);
    const E = [], I = [];
    for (let e = lo; e <= hi + 1e-12; e += step) { const v = fn(e); if (Number.isFinite(v)) { E.push(e); I.push(v); } }
    let bm = 0, bc = 0;
    if (E.length >= 20 && baseMode === 'linear') {
      const nb = Math.max(5, Math.round(E.length * frac));
      const idx = dir > 0 ? [...Array(nb).keys()] : [...Array(nb).keys()].map(k => E.length - 1 - k);
      const f = lin(idx.map(k => E[k]), idx.map(k => I[k]));
      if (f) { bm = f.m; bc = f.c; }
    }
    return { E, I, step, bm, bc };
  }
  /* height, charge and width of the peak at sample k (Ep refined by a parabola when refine) */
  function describe(fn, sw, k, s, refine, Efix) {
    const { E, I, step, bm, bc } = sw;
    let Ep = Number.isFinite(Efix) ? Efix : E[k];
    if (refine && k > 0 && k < E.length - 1) {
      const y0 = s * I[k - 1], y1 = s * I[k], y2 = s * I[k + 1], den = y0 - 2 * y1 + y2;
      if (den < 0) { const d = 0.5 * (y0 - y2) / den; if (Math.abs(d) <= 1) Ep = E[k] + d * step; }
    }
    const h = s * (fn(Ep) - (bm * Ep + bc)), h0 = s * fn(Ep);
    // baseline-corrected charge over the search range (for surface coverage)
    let q = 0;
    for (let i = 1; i < E.length; i++) {
      const a = s * (I[i - 1] - (bm * E[i - 1] + bc)), b = s * (I[i] - (bm * E[i] + bc));
      q += Math.max(0, (a + b) / 2) * (E[i] - E[i - 1]);
    }
    // full width at half height of the baseline-corrected peak
    let fwhm = NaN;
    if (h > 0 && k >= 0 && k < E.length) {
      const half = h / 2, yk = i => s * (I[i] - (bm * E[i] + bc));
      let a = k, b2 = k;
      while (a > 0 && yk(a) > half) a--;
      while (b2 < E.length - 1 && yk(b2) > half) b2++;
      if (a > 0 && b2 < E.length - 1 && a < k && b2 > k) {
        const ea = E[a] + (half - yk(a)) / (yk(a + 1) - yk(a)) * step, eb = E[b2 - 1] + (yk(b2 - 1) - half) / (yk(b2 - 1) - yk(b2)) * step;
        fwhm = eb - ea;
      }
    }
    return { E: Ep, h, h0, base: [bm, bc], area: q, fwhm };
  }
  /* KPA PATCH CV-P1 { */
  /* def: which point is the peak. 'auto' (the page): the top of the measured curve near the highest point above the
     baseline, or that highest point itself where the curve has no top there; 'curve': only the first (no peak where there
     is no top); 'baseline': only the second. The result says in `def` which one it is: the two lie at different potentials
     on a sloping background, so a separation must not be taken between one of each. */
  function findPeak(fn, lo, hi, dir, sgn, baseMode, frac, def = 'auto') {
  /* } KPA PATCH CV-P1 was: ["  function findPeak(fn, lo, hi, dir, sgn, baseMode, frac) {"] */
    const sw = sweep(fn, lo, hi, dir, baseMode, frac), { E, I, bm, bc } = sw;
    if (E.length < 20) return { valid: false, why: 'no data in the peak search range' };
    const s = dir * sgn;
    let best = -1, bv = -Infinity;
    for (let k = 0; k < E.length; k++) { const y = s * (I[k] - (bm * E[k] + bc)); if (y > bv) { bv = y; best = k; } }
    const edge = Math.max(2, Math.round(E.length * 0.01));
    if (best < edge || best > E.length - 1 - edge) return { valid: false, why: 'the current keeps rising to the edge of the search range' };
    if (!(bv > 0)) return { valid: false, why: 'no current above the baseline' };
    // peak potential: extremum of the measured current near the baseline-corrected maximum
    let kraw = best;
    const span = Math.max(3, Math.round(E.length * 0.03));
    const w0 = Math.max(1, best - span), w1 = Math.min(E.length - 2, best + span);
    for (let k = w0; k <= w1; k++) if (s * I[k] > s * I[kraw]) kraw = k;
    // no maximum of the measured current inside the window (peak on a sloping background): keep the baseline-corrected one
    /* KPA PATCH CV-P2 { */
    const top = !(kraw <= 0 || kraw >= E.length - 1 || (kraw !== best && (kraw === w0 || kraw === w1))) && s * I[kraw] >= s * I[kraw - 1] && s * I[kraw] >= s * I[kraw + 1];
    if (def === 'curve' && !top) return { valid: false, why: 'the measured curve has no maximum near the highest point above the baseline' };
    if (def === 'baseline') {
      const y = k => s * (I[k] - (bm * E[k] + bc)), den = y(best - 1) - 2 * y(best) + y(best + 1), d = den < 0 ? 0.5 * (y(best - 1) - y(best + 1)) / den : 0;
      return { valid: true, def: 'baseline', ...describe(fn, sw, best, s, false, E[best] + (Math.abs(d) <= 1 ? d * sw.step : 0)) };
    }
    if (kraw <= 0 || kraw >= E.length - 1 || (kraw !== best && (kraw === w0 || kraw === w1))) kraw = best;
    return { valid: true, def: top ? 'curve' : 'baseline', ...describe(fn, sw, kraw, s, true) };
    /* } KPA PATCH CV-P2 was: ["    if (kraw <= 0 || kraw >= E.length - 1 || (kraw !== best && (kraw === w0 || kraw === w1))) kraw = best;", "    return { valid: true, ...describe(fn, sw, kraw, s, true) };"] */
  }
  /*
    Peak chosen by the user at potential Ec on the same sweep. snap (V) > 0: move to the maximum of the
    baseline-corrected current within ±snap when there is a true maximum there (not at the edge of that window);
    otherwise the chosen potential is kept, so shoulders can be picked.
  */
  function peakAt(fn, lo, hi, dir, sgn, baseMode, frac, Ec, snap) {
    const sw = sweep(fn, lo, hi, dir, baseMode, frac), { E, I, bm, bc } = sw;
    if (E.length < 20) return { valid: false, why: 'no data in the peak search range', manual: true };
    if (!Number.isFinite(fn(Ec))) return { valid: false, why: 'no current at the chosen potential on this sweep', manual: true };
    const s = dir * sgn;
    let k = 0;
    for (let i = 1; i < E.length; i++) if (Math.abs(E[i] - Ec) < Math.abs(E[k] - Ec)) k = i;
    let r = null, snapped = false;
    if (snap > 0) {
      const idx = [];
      for (let i = 0; i < E.length; i++) if (Math.abs(E[i] - Ec) <= snap) idx.push(i);
      if (idx.length >= 3) {
        let best = idx[0];
        for (const i of idx) if (s * (I[i] - (bm * E[i] + bc)) > s * (I[best] - (bm * E[best] + bc))) best = i;
        if (best !== idx[0] && best !== idx[idx.length - 1]) { r = describe(fn, sw, best, s, true); snapped = true; }
      }
    }
    if (!r) r = describe(fn, sw, k, s, false, Ec);
    if (!(r.h > 0)) return { valid: false, why: 'the chosen point is not above the baseline', manual: true, ...r };
    return { valid: true, manual: true, snapped, ...r };
  }

  /* k⁰ from the separation of two totally irreversible peaks: both peak potentials from Bard & Faulkner (eq. 6.3.11,
     Ep = E⁰′ ∓ [0.780 + ln(D^½/k⁰) + ln((α n f v)^½)] / (α n f), with 1 − α for the anodic peak) give
     ln k⁰ = 0.780 + ½ ln D − α(1−α) n f ΔEp + ((1−α)/2) ln(α n f v) + (α/2) ln((1−α) n f v).
     At α = 0.5 this is exactly Klingler–Kochi, 2.18 (D α n f v)^½ exp(−α² n f ΔEp); it stays exact for other α. */
  function k0Irrev(D, alpha, n, f, v, dEp) {
    const a = alpha, b = 1 - alpha, x = n * f;
    return Math.exp(0.780 + 0.5 * Math.log(D) - a * b * x * dEp + (b / 2) * Math.log(a * x * v) + (a / 2) * Math.log(b * x * v));
  }
  /* Nicholson ψ from n·ΔEp (mV, 25 °C equivalent), Lavagnini et al. 2004; valid ~61 < X ≤ 212 mV */
  const psiOf = X => (-0.6288 + 0.0021 * X) / (1 - 0.017 * X);

  /*
    input: { pts: [{v (mV/s), Epa, Epc (V), ipa, ipc (A, magnitudes), qa, qc (A·V, peak areas)}],
             n, A (cm²|null), C (mM|null), T (°C), Ru (Ω), alpha (|null), Duser (|null), E0 (|null), minPts, model }
  */
  function analyze(inp) {
    const T = (inp.T ?? 25) + 273.15, f = F / (R * T), n = inp.n || 1;
    const Ru = inp.Ru || 0;
    const pts = inp.pts.map(p => {
      // ohmic drop with the total current at the peak (not the baseline-corrected height)
      const ia = Number.isFinite(p.ipa0) ? p.ipa0 : p.ipa, ic = Number.isFinite(p.ipc0) ? p.ipc0 : p.ipc;
      const Epa = p.Epa - ia * Ru, Epc = p.Epc + ic * Ru;
      const dEp = Epa - Epc;
      const ifwd = p.fwd > 0 ? p.ipa : p.ipc, irev = p.fwd > 0 ? p.ipc : p.ipa;
      const ifwd0 = p.fwd > 0 ? p.ipa0 : p.ipc0, irev0 = p.fwd > 0 ? p.ipc0 : p.ipa0;
      // reverse/forward ratio; with a zero baseline, Nicholson's correction for the decaying forward current
      const ratio = inp.baseMode === 'none' && Number.isFinite(p.isp)
        ? irev0 / ifwd0 + 0.485 * p.isp / ifwd0 + 0.086
        : irev / ifwd;
      return { ...p, Epa, Epc, dEp, X: n * dEp * 1000 * 298.15 / T, Ehalf: (Epa + Epc) / 2, vs: p.v / 1000, ratio, ifwd, irev };
    }).sort((a, b) => a.v - b.v);
    const N = pts.length;
    const out = { pts, n, f, T, warnings: [], N };
    if (N < 3) { out.error = 'At least 3 scan rates with both an oxidation and a reduction peak are needed.'; return out; }
    const dEmed0 = median(pts.map(p => p.dEp));
    if (dEmed0 < -0.005) { out.error = `The oxidation peaks lie at lower potentials than the reduction peaks (median ΔEp = ${(dEmed0 * 1000).toFixed(0)} mV), which is not possible for a single redox couple: the peaks found probably belong to different processes. Narrow the peak search range, or set the peaks manually.`; out.errorKind = 'order'; return out; }
    const lv = pts.map(p => Math.log10(p.v));
    const ba = lin(lv, pts.map(p => Math.log10(p.ipa))), bc = lin(lv, pts.map(p => Math.log10(p.ipc)));
    const b = ((ba ? ba.m : NaN) + (bc ? bc.m : NaN)) / 2;
    const Xs = pts.map(p => p.X), Xmin = Math.min(...Xs), Xmax = Math.max(...Xs);
    const dEtrend = lin(lv, pts.map(p => p.dEp * 1000));
    out.diag = { b, ba: ba && ba.m, bc: bc && bc.m, Xmin, Xmax, dEslope: dEtrend ? dEtrend.m : NaN, ratio: median(pts.map(p => p.ratio)) };

    // automatic model
    const system = inp.system || 'solution';
    out.system = system;
    const half = Math.max(2, Math.floor(N / 2));
    const lowI = pts.slice(0, half), highI = pts.slice(N - half);
    const bOf = arr => { const l = arr.map(p => Math.log10(p.v)); const a = lin(l, arr.map(p => Math.log10(p.ipa))), c = lin(l, arr.map(p => Math.log10(p.ipc))); return ((a ? a.m : NaN) + (c ? c.m : NaN)) / 2; };
    const bLow = bOf(lowI), bHigh = bOf(highI);
    out.diag.bLow = bLow; out.diag.bHigh = bHigh;
    let auto, why;
    if (system !== 'solution') {
      const bs = `peak current ∝ v^${bLow.toFixed(2)} at low and v^${bHigh.toFixed(2)} at high scan rates`;
      if (bLow >= 0.8 && bHigh >= 0.8) { auto = 'thin'; why = `${bs}: every redox site is converted at each scan rate (thin-layer behaviour)`; }
      else if (bLow <= 0.65 && bHigh <= 0.65) { auto = 'semi'; why = `${bs}: transport inside the ${system === 'insertion' ? 'particles' : 'film'} limits the current (semi-infinite diffusion)`; }
      else if (bLow - bHigh >= 0.2) { auto = 'finite'; why = `${bs}: the response changes from thin-layer to diffusion-limited as the scan rate increases`; }
      else if (b >= 0.75) { auto = 'thin'; why = `${bs} (mostly thin-layer)`; }
      else { auto = 'semi'; why = `${bs} (mostly diffusion-limited)`; }
    } else if (b >= 0.75 || (b >= 0.65 && Xmin < 30)) {
      auto = 'surf';
      why = `peak current ∝ v^${b.toFixed(2)} (close to v: surface-confined)${Xmin < 30 ? `, n·ΔEp only ${Xmin.toFixed(0)} mV at the lowest scan rate` : ''}`;
    } else if (Xmax <= 70) {
      auto = 'rev'; why = `peak current ∝ v^${b.toFixed(2)} (diffusion), n·ΔEp between ${Xmin.toFixed(0)} and ${Xmax.toFixed(0)} mV (close to 59 mV)`;
    } else if (Xmin > 212) {
      auto = 'irrev'; why = `peak current ∝ v^${b.toFixed(2)} (diffusion), n·ΔEp above 212 mV at every scan rate (${Xmin.toFixed(0)}–${Xmax.toFixed(0)} mV)`;
    } else {
      auto = 'quasi'; why = `peak current ∝ v^${b.toFixed(2)} (diffusion), n·ΔEp from ${Xmin.toFixed(0)} to ${Xmax.toFixed(0)} mV${dEtrend && dEtrend.m > 5 ? ', increasing with scan rate' : ''}`;
    }
    out.auto = auto; out.why = why;
    out.model = inp.model && inp.model !== 'auto' ? inp.model : auto;

    // general checks
    const W = out.warnings;
    if (N < inp.minPts) W.push(['warn', `Only ${N} scan rates have both peaks; at least ${inp.minPts} are recommended for each fit.`]);
    const rmed = out.diag.ratio;
    if (system !== 'solution' && (rmed < 0.8 || rmed > 1.25)) W.push(['info', `Reverse/forward peak-current ratio ${rmed.toFixed(2)}: charge and discharge are not symmetric (common for two-phase insertion or for films with different oxidised and reduced forms).`]);
    else if (rmed < 0.8 || rmed > 1.25) W.push(['warn', `The reverse/forward peak-current ratio is ${rmed.toFixed(2)}, far from 1: a coupled chemical step, adsorption, or different diffusion coefficients for the two forms. The models below assume a simple electron transfer.`]);
    out.fwdOx = pts.filter(p => p.fwd > 0).length >= N / 2;
    if (!Ru && dEtrend && dEtrend.m > 5 && Xmax > 70 && out.model !== 'surf') W.push(['info', 'ΔEp grows with the scan rate. Uncompensated resistance widens ΔEp in the same way as slow kinetics; enter R_u to correct the peak potentials if it was not compensated.']);
    const halfSpread = Math.max(...pts.map(p => p.Ehalf)) - Math.min(...pts.map(p => p.Ehalf));
    if (halfSpread > 0.03 && out.model !== 'irrev') W.push(['info', `The midpoint potential (Epa + Epc)/2 moves by ${(halfSpread * 1000).toFixed(0)} mV across the scan rates; α differs from 0.5 or the peaks are distorted.`]);

    const res = {};
    const need = [];
    const haveAC = inp.A > 0 && inp.C > 0;
    if (!(inp.A > 0)) need.push('electrode area A');
    if (!(inp.C > 0) && system === 'solution' && out.model !== 'surf') need.push('concentration C');
    const Cmol = inp.C > 0 ? inp.C * 1e-6 : NaN;   // mol cm⁻³
    const sv = pts.map(p => Math.sqrt(p.vs));

    // Randles–Ševčík (reversible): ip = 0.4463 n F A C (n f v D)^1/2
    const K = 0.4463 * n * F * inp.A * Cmol * Math.sqrt(n * f);
    const bothPk = inp.dPeak === 'both';
    function rsRev(idx) {
      const use = idx.map(k => pts[k]);
      const x = use.map(p => Math.sqrt(p.vs));
      const fw = use.length >= 2 ? lin(x, use.map(p => p.ifwd)) : null, rv = use.length >= 2 ? lin(x, use.map(p => p.irev)) : null;
      const fa = use.length >= 2 ? lin(x, use.map(p => p.ipa)) : null, fc = use.length >= 2 ? lin(x, use.map(p => p.ipc)) : null;
      let Df = fw && haveAC ? (fw.m / K) ** 2 : NaN;
      if (use.length === 1 && haveAC) Df = (use[0].ifwd / (K * Math.sqrt(use[0].vs))) ** 2;
      let Dr = rv && haveAC ? (rv.m / K) ** 2 : NaN;
      if (use.length === 1 && haveAC) Dr = (use[0].irev / (K * Math.sqrt(use[0].vs))) ** 2;
      return { fa, fc, fw, Df, Dr, D: bothPk ? (Df + Dr) / 2 : Df, idx };
    }
    // E_p shift with log v (irreversible branch): |dEp/dlog v| = 2.303/(2 αn f)
    function tafelSlopes(idx) {
      const use = idx.map(k => pts[k]);
      const sa = lin(use.map(p => Math.log10(p.v)), use.map(p => p.Epa)), sc = lin(use.map(p => Math.log10(p.v)), use.map(p => p.Epc));
      return { sa, sc, anA: sa && sa.m > 0 ? 2.303 / (2 * f * sa.m) : NaN, anC: sc && sc.m < 0 ? 2.303 / (2 * f * -sc.m) : NaN };
    }
    const all = pts.map((p, k) => k);
    const alphaIn = inp.alpha > 0 && inp.alpha < 1 ? inp.alpha : null;

    function modelRev() {
      const rs = rsRev(all);
      const D = inp.Duser > 0 ? inp.Duser : rs.D;
      const top = pts[N - 1];
      const psi = top.X <= 212 ? psiOf(Math.max(top.X, 63)) : NaN;      // Lavagnini ψ is valid up to n·ΔEp = 212 mV
      const kMin = Number.isFinite(D) ? psi * Math.sqrt(Math.PI * D * n * f * top.vs) : NaN;
      return { model: 'rev', rs, D, kMin, kLabel: 'k⁰ lower bound', psiBound: psi };
    }
    function modelQuasi() {
      const lowIdx = all.filter(k => pts[k].X <= 90);
      const rs = rsRev(lowIdx.length >= 3 ? lowIdx : lowIdx.length ? lowIdx : [0]);
      rs.subset = lowIdx.length >= 3 ? 'scan rates with n·ΔEp ≤ 90 mV' : lowIdx.length ? `${lowIdx.length} scan rate${lowIdx.length > 1 ? 's' : ''} with n·ΔEp ≤ 90 mV` : 'the lowest scan rate only';
      rs.lowerBound = lowIdx.length < 3;
      const D = inp.Duser > 0 ? inp.Duser : rs.D;
      const alpha = alphaIn || 0.5;
      const per = pts.map(p => {
        if (!Number.isFinite(D)) return { k0: NaN };
        if (p.X > 61 && p.X <= 212) { const psi = psiOf(p.X); return { psi, x: 1 / Math.sqrt(Math.PI * D * n * f * p.vs), k0: psi * Math.sqrt(Math.PI * D * n * f * p.vs), eq: 'Nicholson' }; }
        if (p.X > 212) return { k0: k0Irrev(D, alpha, n, f, p.vs, p.dEp), eq: 'Klingler–Kochi' };
        return { k0: NaN, eq: 'outside range' };
      });
      const nic = per.map((q, k) => ({ q, k })).filter(o => o.q.eq === 'Nicholson');
      const fit = nic.length >= 2 ? linOrigin(nic.map(o => o.q.x), nic.map(o => o.q.psi)) : null;
      const k0 = fit ? fit.m : median(per.map(q => q.k0));
      return { model: 'quasi', rs, D, per, fit, k0, nNic: nic.length, alpha };
    }
    function modelIrrev() {
      const ts = tafelSlopes(all);
      // the Ep shifts give αn and (1 − α)n (one n-electron step); α itself is used in Klingler–Kochi
      const anC = alphaIn ? alphaIn * n : ts.anC, anA = alphaIn ? (1 - alphaIn) * n : ts.anA;
      const alpha = Number.isFinite(anC) && anC > 0 && anC / n < 1 ? anC / n : 0.5;
      const Ki = 0.4958 * n * F * inp.A * Cmol;
      const fa = lin(sv, pts.map(p => p.ipa)), fc = lin(sv, pts.map(p => p.ipc));
      const Dc = fc && haveAC && Number.isFinite(anC) ? (fc.m / Ki) ** 2 / (anC * f) : NaN;
      const Da = fa && haveAC && Number.isFinite(anA) ? (fa.m / Ki) ** 2 / (anA * f) : NaN;
      const fwdOx = pts.filter(p => p.fwd > 0).length >= pts.length / 2;
      const Dm = bothPk ? [Da, Dc].filter(Number.isFinite) : [fwdOx ? Da : Dc].filter(Number.isFinite);
      const Drs = Dm.length ? Dm.reduce((a, x) => a + x, 0) / Dm.length : NaN;
      const D = inp.Duser > 0 ? inp.Duser : Drs;
      const per = pts.map(p => ({ k0: Number.isFinite(D) ? k0Irrev(D, alpha, n, f, p.vs, p.dEp) : NaN, eq: 'Klingler–Kochi' }));
      return { model: 'irrev', ts, anC, anA, alpha, rsI: { fa, fc, Da, Dc }, D, Drs, per, k0: median(per.filter((q, k) => pts[k].X > 212).map(q => q.k0).concat([])) || median(per.map(q => q.k0)) };
    }
    function modelSurf() {
      const low = pts.slice(0, Math.min(2, N));
      const E0 = Number.isFinite(inp.E0) ? inp.E0 : low.reduce((a, p) => a + p.Ehalf, 0) / low.length;
      const hiIdx = all.filter(k => pts[k].X > 200);            // n·ΔEp > 200 mV (25 °C equivalent): linear Laviron regime
      let alpha = alphaIn, sa = null, sc = null;
      if (hiIdx.length >= 2) {
        sa = lin(hiIdx.map(k => Math.log10(pts[k].vs)), hiIdx.map(k => pts[k].Epa));
        sc = lin(hiIdx.map(k => Math.log10(pts[k].vs)), hiIdx.map(k => pts[k].Epc));
        if (!alpha && sa && sc && sa.m > 0 && sc.m < 0) {
          const aC = 2.303 / (n * f * -sc.m), oneMinus = 2.303 / (n * f * sa.m);
          alpha = aC / (aC + oneMinus);
        }
      }
      if (!(alpha > 0 && alpha < 1)) alpha = 0.5;
      const ksOf = p => {
        const lg = alpha * Math.log10(1 - alpha) + (1 - alpha) * Math.log10(alpha) - Math.log10(1 / (n * f * p.vs)) - alpha * (1 - alpha) * n * f * p.dEp / 2.303;
        return Math.pow(10, lg);
      };
      const per = pts.map((p, k) => ({ ks: hiIdx.includes(k) ? ksOf(p) : NaN }));
      const ks = median(per.map(q => q.ks));
      let ksMin = NaN;
      if (!hiIdx.length) { const top = pts[N - 1]; ksMin = ksOf({ ...top, dEp: 0.2 / n }); }
      // surface coverage: from charge at the lowest scan rate and from ip = n²F²AΓv/(4RT)
      const p0 = pts[0];
      const Q = p0.qa && p0.qc ? ((p0.qa + p0.qc) / 2) / p0.vs : NaN;   // C
      const GammaQ = inp.A > 0 && Number.isFinite(Q) ? Q / (n * F * inp.A) : NaN;
      const lowIdx = all.filter(k => pts[k].X < 30);
      const fi = lowIdx.length >= 2 ? linOrigin(lowIdx.map(k => pts[k].vs), lowIdx.map(k => (pts[k].ipa + pts[k].ipc) / 2)) : null;
      const GammaI = fi && inp.A > 0 ? 4 * R * T * fi.m / (n * n * F * F * inp.A) : NaN;
      return { model: 'surf', E0, alpha, sa, sc, hiIdx, per, ks, ksMin, GammaQ, GammaI, nHi: hiIdx.length };
    }
    /* ----- redox-active electrode materials ----- */
    const mat = inp.mat || {};
    const Lcm = mat.L > 0 ? mat.L * 1e-7 : NaN;               // nm → cm (particle radius or film thickness)
    const p0 = pts[0];
    const Qlow = p0.qa && p0.qc ? ((p0.qa + p0.qc) / 2) / p0.vs : NaN;   // C, charge of the lowest scan rate
    const GammaTot = inp.A > 0 && Number.isFinite(Qlow) ? Qlow / (n * F * inp.A) : NaN;   // mol cm⁻²
    function hostConc() {
      if (system === 'insertion') return mat.rho > 0 && mat.M > 0 ? (mat.x > 0 ? mat.x : 1) * mat.rho / mat.M : NaN;   // mol cm⁻³
      return Number.isFinite(GammaTot) && Lcm > 0 ? GammaTot / Lcm : NaN;
    }
    function rsMat(idx) {
      const use = idx.map(k => pts[k]), x = use.map(p => Math.sqrt(p.vs));
      const fa = lin(x, use.map(p => p.ipa)), fc = lin(x, use.map(p => p.ipc));
      const K0 = 0.4463 * n * F * inp.A * Math.sqrt(n * f);       // ip = K0 · C D^1/2 · v^1/2
      const C = hostConc();
      const sqrtDCa = fa && inp.A > 0 ? fa.m / K0 : NaN, sqrtDCc = fc && inp.A > 0 ? fc.m / K0 : NaN;
      return { fa, fc, C, sqrtDCa, sqrtDCc, Dox: Number.isFinite(C) ? (sqrtDCa / C) ** 2 : NaN, Dred: Number.isFinite(C) ? (sqrtDCc / C) ** 2 : NaN };
    }
    function hysteresis() {
      const fit = lin(pts.map(p => p.ipa + p.ipc), pts.map(p => p.dEp));
      return fit ? { dE0: fit.c, Rapp: fit.m } : { dE0: NaN, Rapp: NaN };
    }
    function modelSemi(idx) {
      const use = idx || all;
      const rs = rsMat(use);
      const ts = tafelSlopes(pts.slice(N - half).map((p, k) => N - half + k));
      const hy = hysteresis();
      return { model: 'semi', rs, ts, hy, Dox: rs.Dox, Dred: rs.Dred, D: [rs.Dox, rs.Dred].filter(Number.isFinite).reduce((a, x, k, arr) => a + x / arr.length, 0) || NaN, C: rs.C, GammaTot };
    }
    function modelFinite() {
      // crossover between ip ∝ v (thin layer, low v) and ip ∝ v^1/2 (semi-infinite, high v)
      const ipm = p => (p.ipa + p.ipc) / 2;
      const a1 = lowI.reduce((a, p) => a + Math.log10(ipm(p)) - Math.log10(p.vs), 0) / lowI.length;
      const a2 = highI.reduce((a, p) => a + Math.log10(ipm(p)) - 0.5 * Math.log10(p.vs), 0) / highI.length;
      const vStar = Math.pow(10, 2 * (a2 - a1));        // V s⁻¹
      /* the asymptotes ip = n²F²AΓv/(4RT) (Γ = C·L) and Randles–Ševčík cross at D = n f v* L² / 3.187 for a film of thickness L;
         for spherical particles of radius L (area = particle surface, Γ = C·L/3) the factor is 9 × 3.187 = 28.68 */
      const Dcross = Lcm > 0 ? n * f * vStar * Lcm * Lcm / (system === 'insertion' ? 28.68 : 3.187) : NaN;
      const semi = modelSemi(highI.map((p, k) => N - half + k));
      return { model: 'finite', vStar, Dcross, a1, a2, semi, Dox: semi.Dox, Dred: semi.Dred, D: semi.D, C: semi.C, GammaTot, hy: semi.hy };
    }
    function modelThin() {
      const sf = modelSurf();
      const fw = pts.slice(0, Math.min(2, N)).map(p => [p.fwhma, p.fwhmc]).flat().filter(Number.isFinite);
      const fwhm = fw.length ? fw.reduce((a, x) => a + x, 0) / fw.length : NaN;
      const Dmin = Lcm > 0 ? n * f * pts[N - 1].vs * Lcm * Lcm : NaN;   // still thin-layer at the highest v → D larger than this
      return { ...sf, model: 'thin', fwhm, fwhmIdeal: 0.0906 / n * T / 298.15, Dmin };
    }
    const runners = { rev: modelRev, quasi: modelQuasi, irrev: modelIrrev, surf: modelSurf, semi: () => modelSemi(), finite: modelFinite, thin: modelThin };
    res[out.model] = runners[out.model]();
    if (out.model !== auto) res[auto] = runners[auto]();
    out.res = res;
    out.need = need;

    // model-specific consistency checks for the chosen model
    const m = out.model;
    if (m !== auto) W.unshift(['crit', `The data point to the ${MODELS[auto]} model (${why}). Results with that model are shown next to your choice for comparison.`]);
    if (m === 'rev' && Xmax > 70) W.push(['crit', `Reversible model: n·ΔEp reaches ${Xmax.toFixed(0)} mV (> ~60 mV); the couple is not reversible at the higher scan rates, so D is underestimated there.`]);
    if ((m === 'rev' || m === 'quasi' || m === 'irrev') && b > 0.7) W.push(['crit', `Diffusion model chosen but the peak current scales as v^${b.toFixed(2)}: a surface-confined or thin-layer response. Randles–Ševčík does not apply.`]);
    if (system === 'solution' && m !== 'surf' && Xmin < 55) W.push(['warn', `n·ΔEp is only ${Xmin.toFixed(0)} mV at the lowest scan rate, below the 57–59 mV of a reversible diffusing couple: adsorption, a thin-layer cell, or over-corrected R_u.`]);
    if (m === 'quasi') {
      const r = res.quasi;
      const out61 = pts.filter(p => p.X <= 61).length, out212 = pts.filter(p => p.X > 212).length;
      if (out61) W.push(['info', `${out61} scan rate${out61 > 1 ? 's have' : ' has'} n·ΔEp ≤ 61 mV: outside the Nicholson range and left out of the ψ fit.`]);
      if (out212) W.push(['info', `${out212} scan rate${out212 > 1 ? 's have' : ' has'} n·ΔEp > 212 mV: k⁰ from Klingler–Kochi for ${out212 > 1 ? 'those points' : 'that point'}, not used in the ψ fit.`]);
      const inNic = pts.filter(p => p.X > 61 && p.X <= 212).length;
      /* KPA PATCH CV-P3 { */
      if (inNic < inp.minPts) W.push(['warn', `Only ${inNic} scan rates fall in the Nicholson range (61 < n·ΔEp ≤ 212 mV); at least ${inp.minPts} are recommended.`]);
      if (r.rs.lowerBound && !(inp.Duser > 0) && Number.isFinite(r.D)) W.push(['warn', `D is a lower bound, and k⁰ ∝ √D carries its error: the reversible equation was applied to ${r.rs.subset}. Fewer than 3 scan rates have n·ΔEp up to 90 mV: record slower scans, or give a known D.`]);
      /* } KPA PATCH CV-P3 was: ["      if (inNic < inp.minPts) W.push(['warn', `Only ${inNic} scan rates fall in the Nicholson range (61 < n·ΔEp ≤ 212 mV); at least ${inp.minPts} are recommended.`]);"] */
    }
    if (m === 'irrev' && Xmin <= 212) W.push(['warn', `Irreversible model: n·ΔEp is only ${Xmin.toFixed(0)} mV at the lowest scan rate; the Klingler–Kochi and irreversible Randles–Ševčík equations need ΔEp > 212/n mV.`]);
    if (m === 'surf') {
      const r = res.surf;
      if (b < 0.65) W.push(['crit', `Surface-confined model chosen but the peak current scales as v^${b.toFixed(2)} (diffusion-like). Laviron's analysis assumes ip ∝ v.`]);
      if (r.nHi === 0) W.push(['warn', 'No scan rate reaches n·ΔEp > 200 mV, the linear Laviron regime. Only a lower bound of k_s is given; record faster scans.']);
      else if (r.nHi === 1) W.push(['warn', `Only one scan rate reaches n·ΔEp > 200 mV, the linear Laviron regime: k_s comes from that single point${alphaIn ? '' : ' with α = 0.5 (α needs at least 2 such scan rates)'}; record faster scans.`]);
      else if (r.nHi < inp.minPts) W.push(['info', `${r.nHi} scan rates are in the linear Laviron regime (n·ΔEp > 200 mV); at least ${inp.minPts} are recommended for α and k_s.`]);
    }
    if (system !== 'solution') {
      const r = res[m];
      if ((m === 'semi' || m === 'finite') && bLow >= 0.8 && bHigh >= 0.8) W.push(['crit', `A diffusion model is chosen but ip ∝ v at every scan rate (thin-layer behaviour): the material is fully converted, so Randles–Ševčík does not apply.`]);
      if ((m === 'thin' || m === 'surf') && bLow <= 0.65 && bHigh <= 0.65) W.push(['crit', `A thin-layer model is chosen but ip ∝ v^${b.toFixed(2)}: transport inside the material limits the current; Γ from the charge is underestimated at high scan rates.`]);
      if (m === 'finite' && !(bLow - bHigh >= 0.15)) W.push(['crit', `Finite-diffusion model chosen but no clear change of slope (b = ${bLow.toFixed(2)} at low, ${bHigh.toFixed(2)} at high scan rates): the crossover scan rate is not defined.`]);
      if ((m === 'semi' || m === 'finite') && !Number.isFinite(r.C)) W.push(['warn', system === 'insertion' ? 'Enter the density, molar mass and inserted ions per formula unit to convert D^1/2·C into a diffusion coefficient.' : 'Enter the film thickness (and the electrode area) to convert D^1/2·C into a charge-transport diffusion coefficient.']);
      if ((m === 'semi' || m === 'finite') && system === 'insertion') W.push(['info', 'D from Randles–Ševčík is an apparent value: it scales with 1/A², so geometric and BET areas give results that can differ by orders of magnitude. State the area used.']);
      const sm = m === 'finite' ? r.semi : r;
      if ((m === 'semi' || m === 'finite') && Number.isFinite(sm.Dox) && Number.isFinite(sm.Dred) && Math.max(sm.Dox, sm.Dred) / Math.min(sm.Dox, sm.Dred) > 1.3) W.push(['info', `D from the oxidation and reduction peaks differ (×${(Math.max(sm.Dox, sm.Dred) / Math.min(sm.Dox, sm.Dred)).toFixed(1)}). The reverse peak (${out.fwdOx ? 'reduction' : 'oxidation'}) sits on the decaying current of the forward sweep, so its value depends on the baseline; the forward peak is more reliable unless the two processes really differ.`]);
      if ((m === 'semi' || m === 'finite') && sm.ts && !(sm.ts.anC > 0 && sm.ts.anC <= 1.5) && !(sm.ts.anA > 0 && sm.ts.anA <= 1.5)) W.push(['info', 'The peak potentials hardly move with the scan rate: no kinetic limitation is detected, so the apparent αn is not defined.']);
      if ((m === 'semi' || m === 'finite') && Number.isFinite(r.hy.dE0) && r.hy.dE0 * n * 1000 > 100) W.push(['info', `ΔEp extrapolates to ${(r.hy.dE0 * 1000).toFixed(0)} mV at zero current: a large intrinsic hysteresis (two-phase reaction, as in LiFePO₄). Nicholson and Laviron do not apply; the apparent α and resistance are given instead.`]);
      if (m === 'finite' && !(Lcm > 0)) W.push(['warn', `Enter the ${system === 'insertion' ? 'particle radius' : 'film thickness'} to turn the crossover scan rate into a diffusion coefficient.`]);
      if (m === 'thin' && Number.isFinite(r.fwhm) && Math.abs(r.fwhm / r.fwhmIdeal - 1) > 0.2) W.push(['info', `Peak width at half height ${(r.fwhm * 1000).toFixed(0)} mV vs ${(r.fwhmIdeal * 1000).toFixed(0)}/n mV for ideal, non-interacting sites: ${r.fwhm > r.fwhmIdeal ? 'repulsive interactions or a distribution of E⁰′' : 'attractive interactions between sites'} (Frumkin behaviour).`]);
      if (!(inp.A > 0)) W.push(['warn', 'Enter the electrode area to calculate Γ and D.']);
    }
    if (need.length && m !== 'surf' && system === 'solution') W.push(['warn', need.length > 1 ? 'Enter the electrode area A and the concentration C to calculate D (and k⁰, unless you enter D yourself).' : need[0] === 'electrode area A' ? 'Enter the electrode area A to calculate D (and k⁰, unless you enter D yourself).' : 'Enter the concentration C to calculate D (and k⁰, unless you enter D yourself).']);
    if (m === 'surf' && !(inp.A > 0)) W.push(['info', 'Enter the electrode area to calculate the surface coverage Γ.']);
    if (m === 'quasi' || m === 'irrev') {
      const r = res[m];
      if (!(inp.Duser > 0) && !Number.isFinite(r.D)) W.push(['warn', 'k⁰ needs D: enter A and C, or enter D directly.']);
    }
    // per-scan-rate values of the chosen model and their trend
    const r = res[m];
    let per = null;
    if (m === 'quasi' || m === 'irrev') per = { label: 'k⁰', unit: 'cm s⁻¹', vals: r.per.map(q => q.k0), tol: 1.5 };
    else if (m === 'surf' || m === 'thin') per = { label: 'k_s', unit: 's⁻¹', vals: r.per.map(q => q.ks), tol: 1.5 };
    else if (m === 'rev' && inp.A > 0 && inp.C > 0) per = { label: 'D', unit: 'cm² s⁻¹', vals: pts.map(p => (p.ifwd / (K * Math.sqrt(p.vs))) ** 2), tol: 1.3 };
    else if ((m === 'semi' || m === 'finite') && inp.A > 0) {
      const C = r.C, K0 = 0.4463 * n * F * inp.A * Math.sqrt(n * f);
      per = Number.isFinite(C)
        ? { label: 'D (apparent)', unit: 'cm² s⁻¹', vals: pts.map(p => ((p.ipa + p.ipc) / 2 / (K0 * Math.sqrt(p.vs)) / C) ** 2), tol: 2 }
        : { label: 'D^1/2·C', unit: 'mol cm⁻² s⁻¹ᐟ²', vals: pts.map(p => (p.ipa + p.ipc) / 2 / (K0 * Math.sqrt(p.vs))), tol: 1.4 };
    }
    out.perPoint = per;
    const hy = lin(pts.map(p => p.ipa + p.ipc), pts.map(p => p.dEp));
    out.RuMax = hy && hy.m > 0 ? hy.m : NaN;
    if (per) {
      const ok = per.vals.map((v, k) => [lv[k], v]).filter(([, v]) => Number.isFinite(v) && v > 0);
      if (ok.length >= 3) {
        const vmax = Math.max(...ok.map(o => o[1])), vmin = Math.min(...ok.map(o => o[1]));
        const tr = lin(ok.map(o => o[0]), ok.map(o => Math.log10(o[1])));
        const corr = tr ? Math.sign(tr.m) * Math.sqrt(Math.max(0, tr.r2)) : 0;
        per.ratio = vmax / vmin; per.slope = tr ? tr.m : NaN;
        if (m !== 'finite' && per.ratio > per.tol && Math.abs(corr) > 0.8) {
          const first = ok[0][1], last = ok[ok.length - 1][1];
          const pct = Math.round(100 * Math.abs(last - first) / first);
          if (tr.m < 0) {
            /* KPA PATCH CV-P4 { */
            W.push(['crit', `${per.label} falls by ${pct} % from the lowest to the highest scan rate, more than the accuracy of the method. These data do not show the cause. Possible causes, in no order: ${m === 'quasi' ? 'the interpolation of this method, which gives k⁰ up to about 30 % too low as n·ΔEp comes near 212 mV, without any resistance; ' : ''}uncompensated resistance (${Ru ? `R_u of ${Ru} Ω was entered and corrected` : `no R_u was entered${Number.isFinite(out.RuMax) ? `; if the whole increase of ΔEp were ohmic it would be about ${out.RuMax.toPrecision(2)} Ω, an upper limit and not a measurement` : ''}`}); charge transport through a film; a capacitive baseline at fast scans; the bandwidth of the potentiostat.`]);
            /* } KPA PATCH CV-P4 was: ["            W.push(['crit', `${per.label} falls by ${pct}% from the lowest to the highest scan rate, more than the accuracy of the method. Most likely cause: uncompensated resistance${Number.isFinite(out.RuMax) && !Ru ? ` (if the whole ΔEp increase were ohmic, R_u would be about ${out.RuMax.toPrecision(2)} Ω; measure it and enter it)` : ''}. Other causes: charge transport through a film, a capacitive baseline at fast scans, or potentiostat bandwidth.`]);"] */
          } else {
            W.push(['crit', `${per.label} rises by ${pct}% from the lowest to the highest scan rate. At low scan rates ΔEp is narrowed by thin-layer or radial diffusion, convection or adsorption; rely on the higher scan rates, or on a reference couple measured in the same cell.`]);
          }
        }
      }
    }
    return out;
  }
  return { findPeak, peakAt, analyze, psiOf, k0Irrev, MODELS, MODEL_SETS, F, R };
})();
/* ---------- end VERBATIM Kin ---------- */

const CHOICE = c => (c === 'avg' ? { mode: 'avg' } : c === undefined || c === null || c === 'last' ? { mode: 'last' } : { mode: 'n', n: +c });

/* Step 1 of the V3 app (rebuild): cycles and sweeps of each CV, both branches interpolated on a common grid.
   curves: [{v (mV/s), E (V), I, label?, cycle?: 'last'|'avg'|n}]
   opts: {smooth=1 (moving-average points), trim=0 (mV excluded at each vertex), eMin, eMax (V), step (mV), cycle='last'}
   -> {grid, items: [{v, label, pos, neg, pb, cycInfo}] sorted by v, notes} or {error, notes} */
function prepareCurves(curves, opts = {}) {
  const set = { smooth: 1, trim: 0, eMin: null, eMax: null, step: null, ...opts };
  const notes = [], good = [];
  // a missing cell (null, undefined, '' or text that is not a number) is a gap (NaN), never a measured 0
  const num = v => (typeof v === 'number' ? v : typeof v === 'string' && v.trim() !== '' ? Number(v.trim().replace(',', '.')) : NaN);
  curves.forEach((d, k) => {
    if (!(Number.isFinite(d.v) && d.v > 0)) throw new TypeError(`curve ${k}: scan rate v (mV/s) must be finite and > 0`);
    if (!d.E || !d.I || d.E.length !== d.I.length) throw new TypeError(`curve ${k}: E and I must have the same length`);
    const E = Float64Array.from(d.E, num), I = Float64Array.from(d.I, num);
    const gaps = [];
    for (let i = 0; i < E.length; i++) if (!Number.isFinite(E[i]) || !Number.isFinite(I[i])) gaps.push(i);
    if (gaps.length) notes.push(`${d.label ?? `curve ${k + 1}`}: ${gaps.length} missing or non-numeric value(s) left as gaps, not zeros (row ${gaps.slice(0, 5).join(', ')}${gaps.length > 5 ? '…' : ''}).`);
    const cycInfo = Dunn.cycleInfo(E);
    const pb = Dunn.prepare({ E, I, cycInfo }, set, CHOICE(d.cycle ?? set.cycle));
    if (!pb.pos || !pb.neg) { notes.push(`${d.label ?? `curve ${k + 1}`}: a positive-going and a negative-going sweep are both needed; this curve is skipped.`); return; }
    good.push({ v: d.v, label: d.label ?? `${d.v} mV/s`, pb, cycInfo });
  });
  if (good.length < 3) return { error: 'Fewer than 3 usable curves: each one needs a positive-going and a negative-going sweep.', notes };
  const grid = Dunn.buildGrid(good.map(g => g.pb), set);
  if (grid.error) return { error: grid.error, notes, grid };
  const items = good.map(g => ({
    ...g,
    pos: Float64Array.from(grid.E, e => Dunn.interpBranch(g.pb.pos, e)),
    neg: Float64Array.from(grid.E, e => Dunn.interpBranch(g.pb.neg, e)),
  })).sort((a, b) => a.v - b.v);
  return { grid, items, notes };
}

/* Dunn analysis (runAuto + computeResults). opts: {r2thr=0.98, minPts=5, selection (item indices; default automatic)}
   confirmed: at least minPts different rates, median R² (score) at or above r2thr, shares within 0-100 %; the same for a
   given selection as for the automatic one.
   -> {auto, sel, confirmed, fit: {pos, neg: {k1, k2, r2, b}}, contrib: [{v, aExp, aSurf, aDiff, surf %, diff %, diffFit %}], score} */
function dunn(prep, opts = {}) {
  if (prep.error) return { error: prep.error };
  const { items, grid } = prep, n = grid.E.length, r2thr = opts.r2thr ?? 0.98, minPts = opts.minPts ?? 5;
  const auto = Dunn.autoRange(items, n, r2thr, minPts);
  if (opts.selection) {
    const s0 = [...opts.selection];
    const badIdx = s0.filter(k => !(Number.isInteger(k) && k >= 0 && k < items.length));
    if (badIdx.length) return { error: `selection: no curve ${badIdx.join(', ')} (indices 0 to ${items.length - 1})`, auto };
    if (new Set(s0).size !== s0.length) return { error: 'selection: a curve is listed more than once', auto };
  }
  const sel = opts.selection ? [...opts.selection].sort((a, b) => items[a].v - items[b].v) : auto.selection.slice().sort((a, b) => a - b);
  // the fit needs independent scan rates: curves at the same rate count once
  const rates = new Set(sel.map(k => items[k].v)).size;
  if (rates < 3) return { error: `At least 3 different scan rates are needed (${rates} in the selection).`, auto };
  const fit = Dunn.fitAll(items, sel, n);
  const contrib = Dunn.contributions(grid.E, items, fit).map(c => ({ ...c, outside: !(c.surf >= 0 && c.surf <= 100) }));
  const warnings = [];
  if (rates < sel.length) warnings.push(`${sel.length - rates} curve(s) repeat a scan rate already in the selection`);
  const out = contrib.filter(c => c.outside);
  if (out.length) warnings.push(`k₁v and k₂v^½ have opposite signs at ${out.map(c => `${c.v} mV/s`).join(', ')}: the surface share ${out.map(c => `${c.surf.toFixed(1)} %`).join(', ')} is a signed decomposition, not a fraction between 0 and 100 %`);
  const score = Dunn.linearityScore(items, sel, n);
  if (opts.selection && !(score >= r2thr)) warnings.push(`the median R² of the selection is ${score.toFixed(3)}, below r2thr = ${r2thr}: the split is not confirmed`);
  const confirmed = (opts.selection ? rates >= minPts && score >= r2thr : auto.status === 'ok') && !out.length;
  return { auto, sel, rates, confirmed, fit, contrib, score, warnings };
}

/* Trasatti analysis (trRebuild + trCompute). opts: {mode='avg'|'pos'|'neg', thr=0.99, minPts=5, outer, total (item indices)}
   q* = |∫ i dE| / v (current unit x s); q_outer from q* vs v^-1/2 (high scan rates), q_total from 1/q* vs v^1/2 (low). */
function trasatti(prep, opts = {}) {
  if (prep.error) return { error: prep.error };
  const { items, grid } = prep, mode = opts.mode ?? 'avg', thr = opts.thr ?? 0.99, minPts = opts.minPts ?? 5;
  const q = Dunn.charges(grid.E, items, mode), vs = items.map(it => it.v);
  const data = { outer: { xs: items.map(it => 1 / Math.sqrt(it.v)), ys: q.slice() }, total: { xs: items.map(it => Math.sqrt(it.v)), ys: q.map(x => 1 / x) } };
  const auto = { outer: Dunn.autoLinear(data.outer.xs, data.outer.ys, vs, thr, minPts, 'high'), total: Dunn.autoLinear(data.total.xs, data.total.ys, vs, thr, minPts, 'low') };
  const idx = w => (opts[w] ? [...opts[w]] : auto[w].selection).slice().sort((a, b) => a - b);
  const fitOf = w => { const ii = idx(w); return Dunn.linfit(ii.map(k => data[w].xs[k]), ii.map(k => data[w].ys[k])); };
  const fo = fitOf('outer'), ft = fitOf('total');
  const qOuter = fo ? fo.c : NaN, qTotal = ft && ft.c > 0 ? 1 / ft.c : NaN;
  const flags = [];
  if (!(qOuter > 0)) flags.push('The q* vs v⁻¹ᐟ² intercept is zero or negative, so q_outer has no physical meaning with these points. Try higher scan rates for this fit.');
  if (!(ft && ft.c > 0)) flags.push('The 1/q* intercept is zero or negative, so q_total cannot be calculated. Try lower scan rates for this fit.');
  else if (qTotal < qOuter) flags.push('q_total is smaller than q_outer: the two fitting ranges are not consistent with each other.');
  return { q, data, auto, fo, ft, qOuter, qTotal, qInner: qTotal - qOuter, flags, idxO: idx('outer'), idxT: idx('total') };
}

/* direction of the first sweep of the cycle used (forwardDir of the V3 app) */
function forwardDir(it) {
  const ci = it.cycInfo, pk = it.pb.pick;
  if (pk.cycle && pk.cycle !== 'avg') return ci.seg.segs[ci.cycles[pk.cycle - 1].first].dir;
  if (ci.cycles.length) return ci.seg.segs[ci.cycles[0].first].dir;
  return ci.seg.segs.length ? ci.seg.segs[0].dir : 1;
}
/* sign convention of the files: +1 IUPAC (oxidation current positive), -1 US (knDetectSign of the V3 app) */
function detectSign(prep) {
  let pos = 0, neg = 0;
  for (const it of prep.items || []) {
    let sum = 0, scale = 0;
    for (let j = 0; j < it.pos.length; j++) { const d = it.pos[j] - it.neg[j]; if (Number.isFinite(d)) { sum += d; scale += Math.abs(it.pos[j]) + Math.abs(it.neg[j]); } }
    if (scale > 0 && Math.abs(sum) > 1e-3 * scale) { if (sum > 0) pos++; else neg++; }
  }
  return { sign: neg > pos ? -1 : 1, pos, neg, clear: pos + neg > 0 && Math.min(pos, neg) === 0 };
}
/* Peaks and kinetics of a CV series (knCompute with automatic peaks). opts: {ampFactor=1 (current unit -> A), lo, hi (V),
   base='linear'|'none', n=1, A (cm²), C (mM), T=25 (°C), Ru=0 (ohm), alpha, D (cm² s⁻¹), E0 (V), minPts=5,
   model, system='solution'|'insertion'|'film', mat, dPeak, exclude (item indices),
   peakDefinition='auto'|'curve'|'baseline' (Kin.findPeak: the top of the measured curve, or the highest point above the
   baseline; your choice), baseFrac=0.1 (part of the searched range, at the start of each sweep, for the baseline)}
   -> Kin.analyze result + {peaks, sign, peakDefinition: {requested, used, mixed}, qualified}.
   qualified is false when 'auto' read some peaks one way and some the other, or when a peak lies inside its own baseline
   range: ΔEp, E½, D and k⁰ are then exploratory (reasons in warnings). The tool does not choose for you. */
function kinetics(prep, opts = {}) {
  if (prep.error) return { error: prep.error };
  const def = opts.peakDefinition ?? 'auto', frac = opts.baseFrac ?? 0.1;
  if (!['auto', 'curve', 'baseline'].includes(def)) throw new RangeError(`peakDefinition must be 'auto', 'curve' or 'baseline', not ${def}`);
  if (!(typeof frac === 'number' && frac > 0 && frac < 1)) throw new RangeError('baseFrac must lie between 0 and 1');
  const af = opts.ampFactor ?? 1, { items, grid } = prep;
  let base = opts.base ?? 'linear';
  const glo = grid.E[0], ghi = grid.E[grid.E.length - 1];
  const lo = Number.isFinite(opts.lo) ? Math.max(glo, opts.lo) : glo, hi = Number.isFinite(opts.hi) ? Math.min(ghi, opts.hi) : ghi;
  const det = detectSign(prep), sg = det.sign, excl = new Set(opts.exclude || []);
  const peaksWith = bm => items.map(it => {
    const b = it.pb, l = Math.max(lo, b.pos.lo, b.neg.lo), h = Math.min(hi, b.pos.hi, b.neg.hi);
    const fp = e => Dunn.interpBranch(b.pos, e), fn = e => Dunn.interpBranch(b.neg, e);
    const pa = h > l ? Kin.findPeak(fp, l, h, 1, sg, bm, frac, def) : { valid: false, why: 'empty search range' };
    const pc = h > l ? Kin.findPeak(fn, l, h, -1, sg, bm, frac, def) : { valid: false, why: 'empty search range' };
    const fwd = forwardDir(it), isp = fwd > 0 ? sg * fp(b.pos.hi) : -sg * fn(b.neg.lo);
    return { it, pa, pc, fwd, isp: isp * af, ok: pa.valid && pc.valid, l, h };
  });
  let peaks = peaksWith(base);
  // review of CV-01 (M1): the default linear baseline of a peak is fitted at the start of its sweep. When the
  // vertex is close to the forward peak, the start of the reverse sweep is still the decaying forward current and
  // the extrapolated line moves the reverse peak. When the zero baseline (Nicholson) puts a peak more than
  // max(20 mV, ΔEp/4) away, and the forward peak lies near the vertex, the zero baseline is used and the switch is
  // reported.
  let baseNote = null;
  if (opts.base === undefined) {
    const zero = peaksWith('none');
    const moved = peaks.map((p, k) => {
      const z = zero[k];
      if (!(p.ok && z.ok)) return null;
      const tol = Math.max(0.02, Math.abs(z.pa.E - z.pc.E) / 4);
      // fix round 3 (#43 CV M1): only where the forward current is still high at the vertex (at least 30 % of the
      // forward peak, both read on the zero baseline), the case the switch is for; a peak whose current has died
      // away before the vertex, on a sloping background, keeps the linear baseline
      const b = p.it.pb, fpk = p.fwd > 0 ? z.pa : z.pc;
      const atV = p.fwd > 0 ? sg * Dunn.interpBranch(b.pos, b.pos.hi) : -sg * Dunn.interpBranch(b.neg, b.neg.lo);
      const near = Math.abs(fpk.h) > 0 && atV / Math.abs(fpk.h) >= 0.3;
      return near && (Math.abs(p.pc.E - z.pc.E) > tol || Math.abs(p.pa.E - z.pa.E) > tol) ? `${p.it.v} mV/s` : null;
    }).filter(Boolean);
    if (moved.length) {
      peaks = zero; base = 'none';
      baseNote = ['warn', `The linear baseline moves the peak position at ${moved.join(', ')} (the start of the sweep still carries the decaying current of the previous peak), so the zero baseline was used. Set base: 'linear' to keep the linear baseline.`];
    }
  }
  const pts = peaks.map((p, k) => ({ p, k })).filter(({ p, k }) => p.ok && !excl.has(k)).map(({ p, k }) => ({
    id: k, v: p.it.v, fwd: p.fwd, isp: p.isp, fwhma: p.pa.fwhm, fwhmc: p.pc.fwhm,
    Epa: p.pa.E, Epc: p.pc.E, ipa: p.pa.h * af, ipc: p.pc.h * af, ipa0: p.pa.h0 * af, ipc0: p.pc.h0 * af,
    qa: p.pa.area * af, qc: p.pc.area * af, srcA: 'auto', srcC: 'auto',
  }));
  const out = Kin.analyze({
    pts, n: opts.n ?? 1, A: opts.A ?? null, C: opts.C ?? null, T: opts.T ?? 25, Ru: opts.Ru ?? 0, alpha: opts.alpha ?? null,
    Duser: opts.D ?? null, E0: opts.E0 ?? null, minPts: opts.minPts ?? 5, model: opts.model, baseMode: base, dPeak: opts.dPeak,
    system: opts.system ?? 'solution', mat: opts.mat ?? {},
  });
  const used = peaks.filter((p, k) => p.ok && !excl.has(k)), defs = [...new Set(used.flatMap(p => [p.pa.def, p.pc.def]))], mixed = defs.length > 1, extra = baseNote ? [baseNote] : [];
  if (mixed) {
    const curve = used.filter(p => p.pa.def !== p.pc.def).map(p => `${p.it.v} mV/s`);
    extra.push(['crit', `Peak potentials are read in two ways: at the top of the measured curve for some peaks, at the highest point above the baseline for others${curve.length ? ` (within one pair at ${curve.join(', ')})` : ''}. ΔEp, E½, D and k⁰ mix them and are exploratory. Choose one definition for all peaks: peakDefinition 'curve' or 'baseline'.`]);
  }
  // a line through the peak itself is no baseline
  const inside = base === 'linear' ? used.filter(p => p.pa.E <= p.l + frac * (p.h - p.l) || p.pc.E >= p.h - frac * (p.h - p.l)) : [];
  if (inside.length) extra.push(['crit', `A peak lies inside the range its own baseline is fitted to (the first ${+(100 * frac).toPrecision(3)} % of the sweep) at ${inside.map(p => `${p.it.v} mV/s`).join(', ')}: its height and position are exploratory. Widen the searched range, lower baseFrac or use base: 'none'.`]);
  return { ...out, ...(extra.length ? { warnings: [...extra, ...(out.warnings || [])] } : {}), peakDefinition: { requested: def, used: defs, mixed }, baseFrac: frac, qualified: !mixed && !inside.length, peaks, lo, hi, sign: sg, det, base };
}


/* Storage performance (curSI, PU and computePerf of electrochemical-analysis V3.html, blocks "VERBATIM EA a-b"
   unchanged) on prepared curves: capacitance and capacity at each scan rate; with a 2-electrode cell also the single
   electrode capacitance, energy and power (Ragone). opts:
   {unit='mA' (A, mA, µA, nA, or a density 'A cm⁻²', 'mA cm⁻²', 'µA cm⁻²', 'A g⁻¹', 'mA g⁻¹'), normalized=false (current
   already divided by the sample amount, in the page's standard density of the sample kind: 'A g⁻¹' for mass, 'mA cm⁻²'
   for area, 'A cm⁻³' for volume; unit must then be that label or left out, anything else is refused (review #41 UI-01:
   the page code ignores the unit of a normalized current, so mA g⁻¹ read as A g⁻¹ gave capacitances ×1000; for another
   density pass it as unit with normalized false)), sample='mass'|'area'|'volume', scope='both'|'one'
   (2E: active material of both electrodes or one), setup='3E'|'2E', mode='avg'|'pos'|'neg', energy='half'|'int'}
   -> {rows: [{v, ce, q, C, Cel?, dt?, E?, P?}] in SI per denominator (C, F, J, W), si, U (display units), dU, two, one} | {error} */
const NORM_STD = { mass: 'A g⁻¹', area: 'mA cm⁻²', volume: 'A cm⁻³' };
function storagePerformance(prep, opts = {}) {
  if (prep.error) return { error: prep.error };
  let unit = opts.unit ?? 'mA';
  if (opts.normalized) {
    const kind = opts.sample ?? 'mass', std = NORM_STD[kind];
    if (!std) return { error: `unknown sample kind "${kind}": use mass, area or volume` };
    if (opts.unit !== undefined && opts.unit !== std)
      return { error: `a normalized current per ${kind} must be in ${std} (unit "${opts.unit}" given): convert it, or pass a density unit with normalized: false` };
    unit = 'A';   // the page code reads any current prefix here as its standard density
  }
  const S = { prep, units: { I: unit }, cur: { normalized: !!opts.normalized }, sample: { kind: opts.sample ?? 'mass', scope: opts.scope ?? 'both' },
    setup: opts.setup ?? '3E', pf: { mode: opts.mode ?? 'avg', energy: opts.energy ?? 'half' } };
  const curU = () => S.units.I;
/* VERBATIM EA 5891-5891 */
  const PFX = { A: 1, mA: 1e-3, 'µA': 1e-6, nA: 1e-9 };
/* end VERBATIM */
/* VERBATIM EA 6768-6808 */
  /* SI factor of the current values (A per unit of the denominator) and that denominator */
  function curSI() {
    const base = S.units.I;
    if (S.cur.normalized && PFX[base] !== undefined) return { a: S.sample.kind === 'area' ? 1e-3 : 1, denom: { mass: 'g', area: 'cm²', volume: 'cm³' }[S.sample.kind] };
    if (S.cur.normalized) return null;
    if (PFX[base] !== undefined) return { a: PFX[base], denom: null };
    const dens = { 'A cm⁻²': [1, 'cm²'], 'mA cm⁻²': [1e-3, 'cm²'], 'µA cm⁻²': [1e-6, 'cm²'], 'A g⁻¹': [1, 'g'], 'mA g⁻¹': [1e-3, 'g'] };
    return dens[base] ? { a: dens[base][0], denom: dens[base][1] } : null;
  }
  /* display units: [label, factor from SI per denominator] */
  const PU = {
    g: { q: ['C g⁻¹', 1], cap: ['mAh g⁻¹', 1 / 3.6], C: ['F g⁻¹', 1], E: ['Wh kg⁻¹', 1 / 3.6], P: ['W kg⁻¹', 1000] },
    'cm²': { q: ['mC cm⁻²', 1e3], cap: ['µAh cm⁻²', 1e3 / 3.6], C: ['mF cm⁻²', 1e3], E: ['µWh cm⁻²', 1e3 / 3.6], P: ['mW cm⁻²', 1e3] },
    'cm³': { q: ['C cm⁻³', 1], cap: ['mAh cm⁻³', 1 / 3.6], C: ['F cm⁻³', 1], E: ['mWh cm⁻³', 1 / 3.6], P: ['W cm⁻³', 1] },
    none: { q: ['mC', 1e3], cap: ['µAh', 1e3 / 3.6], C: ['mF', 1e3], E: ['µWh', 1e3 / 3.6], P: ['mW', 1e3] },
  };
  function computePerf() {
    if (!S.prep || S.prep.error) return null;
    const si = curSI();
    if (!si) return { error: `Capacitance needs a current in amperes (A, mA, µA, nA) or a current density. The current unit in step 1 is “${curU()}”.` };
    const { items, grid } = S.prep, E = grid.E, dU = E[E.length - 1] - E[0];
    const two = S.setup === '2E';
    const one = two && si.denom && S.sample.scope === 'one';
    const t = one ? 0.5 : 1;
    const ints = Dunn.sweepIntegrals(E, items);
    const rows = items.map((it, k) => {
      const vSI = it.v / 1000;
      const qPos = Math.abs(ints[k].pos) / vSI * si.a, qNeg = Math.abs(ints[k].neg) / vSI * si.a;
      const qm = S.pf.mode === 'pos' ? qPos : S.pf.mode === 'neg' ? qNeg : (qPos + qNeg) / 2;
      const r = { v: it.v, ce: qPos > 0 ? 100 * qNeg / qPos : NaN };
      if (!two) { r.q = qm; r.C = qm / dU; return r; }
      r.q = qm * t;
      r.C = r.q / dU;
      r.Cel = si.denom ? (one ? 2 * qm / dU : 4 * r.C) : 2 * r.C;
      r.dt = dU / vSI;
      r.E = S.pf.energy === 'int' ? t * si.a * ints[k].uNeg / vSI : 0.5 * r.C * dU * dU;
      r.P = r.E / r.dt;
      return r;
    });
    return { rows, si, U: PU[si.denom || 'none'], dU, two, one, E0: E[0], E1: E[E.length - 1] };
  }
/* end VERBATIM */
  return computePerf();
}

export { Dunn, Kin, prepareCurves, dunn, trasatti, kinetics, detectSign, forwardDir, storagePerformance };
