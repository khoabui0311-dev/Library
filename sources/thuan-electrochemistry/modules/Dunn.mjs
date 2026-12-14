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
export { Dunn };
