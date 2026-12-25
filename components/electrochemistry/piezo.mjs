// KPA-PIEZO-01: piezoionic (mechano-electrical) recordings - voltage transients under step, pulse or periodic loading.
// Load channel to stress/strain, loading events from the load or from the voltage, baseline with superposition of the
// earlier responses, transient models (step, relax, rise-decay rd, rise-decay + plateau rdp) chosen by AICc, sensitivity
// (dV per kPa or per %), median time constants, fit of a whole recording, lock-in at the loading frequency (FFT, main
// frequency, harmonics), band-pass fit over frequency, time alignment of a separate load log; also the interface and
// transport helpers of the same app (Butler-Volmer polarisation fit, CV peaks at several scan rates, impedance times).
// Ported from Thuan PHAM, piezoionic-analysis-simulation V3 (modules Piezo and PzGlobal; UI functions chan, srcEvents,
// srcAnalysis, pooled, sensitivity, medTaus, gfOf, perOf, estimateShift, lsvFit, cvRes). Used with the author's
// permission, confirmed to the repository owner; no open-source license is asserted. The VERBATIM blocks are
// sources/thuan-electrochemistry/modules/{Piezo,PzGlobal}.mjs unchanged, without their export lines; stepProgram is
// "VERBATIM PZ 8323-8328" of the page (tests/echem-ui.test.mjs).
//
// Units: t in s, V in V, load in kPa (stress), N (force), % (strain), um (displacement) or V (analog); thickness L in mm,
// loaded area Aload in cm2; time constants in s; sensitivity in V per load unit. Electrochemistry: E/U in V, I in A,
// area in cm2, concentration in mmol/L, temperature in degC (converted as the app does).

/* ---------- VERBATIM Piezo ---------- */
const Piezo = (() => {
  'use strict';
  const fin = Number.isFinite;
  const sum = a => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i]; return s; };
  const mean = a => (a.length ? sum(a) / a.length : NaN);
  const sd = a => { if (a.length < 2) return NaN; const m = mean(a); let s = 0; for (const v of a) s += (v - m) ** 2; return Math.sqrt(s / (a.length - 1)); };
  function quantile(a, q) {
    const b = Array.from(a).filter(fin).sort((x, y) => x - y);
    if (!b.length) return NaN;
    const p = (b.length - 1) * q, i = Math.floor(p), f = p - i;
    return i + 1 < b.length ? b[i] + f * (b[i + 1] - b[i]) : b[i];
  }
  const median = a => quantile(a, 0.5);

  /* ---------- columns and units ---------- */
  const low = s => String(s || '').trim().toLowerCase();
  /* the unit written in a header: "Ewe/V", "Voltage (mV)", "Load [kN]", "voltage_V", "time_s" */
  function unitOf(h) {
    const s = String(h || '').trim();
    const m = s.match(/[(\[]\s*([^)\]]+?)\s*[)\]]\s*$/) || s.match(/\/\s*([^/\s]+)\s*$/) || s.match(/_([A-Za-zµμ°%²\/]+)\s*$/) || s.match(/\s([A-Za-zµμ°%²\/]{1,6})\s*$/);
    return m ? m[1].trim() : '';
  }
  const baseOf = h => low(String(h || '').replace(/\s*[(\[][^)\]]*[)\]]\s*$/, '').replace(/\/[^/]*$/, m => (/^\/\s*[a-zµμ°%²]+\s*$/i.test(m) ? '' : m)).replace(/_([A-Za-zµμ°%²\/]+)$/, '')).replace(/_/g, ' ').replace(/\s+/g, ' ').trim();
  const U = {
    t: [[/^(s|sec|secs|second|seconds)$/i, 1], [/^ms$/i, 1e-3], [/^(min|mins|minute|minutes)$/i, 60], [/^(h|hr|hrs|hour|hours)$/i, 3600]],
    V: [[/^(µ|μ|u)v$/i, 1e-6], [/^mv$/i, 1e-3], [/^kv$/i, 1e3], [/^v(\s*vs\.?.*)?$/i, 1], [/^volts?$/i, 1]],
    F: [[/^n$/i, 1], [/^mn$/, 1e-3], [/^kn$/i, 1e3], [/^cn$/i, 1e-2], [/^(gf|g)$/i, 9.80665e-3], [/^(kgf|kg)$/i, 9.80665], [/^(lbf|lb|lbs)$/i, 4.448222]],
    P: [[/^pa$/i, 1e-3], [/^kpa$/i, 1], [/^mpa$/i, 1e3], [/^gpa$/i, 1e6], [/^bar$/i, 100], [/^mbar$/i, 0.1], [/^psi$/i, 6.894757], [/^atm$/i, 101.325],
        [/^n\s*\/\s*mm(2|²|\^2)$/i, 1e3], [/^n\s*\/\s*m(2|²|\^2)$/i, 1e-3], [/^kgf\s*\/\s*cm(2|²|\^2)$/i, 98.0665], [/^(torr|mmhg)$/i, 0.1333224]],
    D: [[/^m$/, 1e6], [/^mm$/i, 1e3], [/^(µ|μ|u)m$/i, 1], [/^nm$/i, 1e-3], [/^cm$/i, 1e4], [/^(in|inch)$/i, 25400]],
    S: [[/^%$/, 1], [/^(mm\/mm|m\/m|-|1)$/i, 100]],
    T: [[/^(°c|ºc|degc|c|deg c)$/i, 0], [/^k$/i, -273.15]],
  };
  const unitKind = u => { for (const k of ['V', 'F', 'P', 'D', 'S', 't', 'T']) for (const [re] of U[k]) if (re.test(u)) return k; return null; };
  const factor = (kind, u) => { for (const [re, f] of U[kind] || []) if (re.test(u)) return f; return null; };
  const DEF = { t: 1, V: 1, F: 1, P: 1, D: 1e3, S: 100, sV: 1, T: 0 };   // no unit written: s, V, N, kPa, mm, fraction, V, °C
  /* role of one column: t time, V voltage, sV voltage uncertainty, F force, P stress, D displacement, S strain, T temperature;
     pr ranks the candidates of one role (the highest is used by default) */
  function colRole(h, unitRow) {
    // EC-Lab writes an averaged quantity with the brackets around the name and the unit, "<Ewe/V>": read as "<Ewe>/V"
    h = String(h || '').trim().replace(/^<\s*([^<>/]+?)\s*\/\s*([^<>]+?)\s*>$/, '<$1>/$2');
    const b = baseOf(h), u = unitOf(h) || String(unitRow || '').trim(), uk = unitKind(u);
    if (!b && !u) return null;
    if (/^(mode|ox\/red|error|control changes|counter inc\.?|ns changes|pt|point|index|no\.?|#|cycle number|record|step|step index|cycle|ach|over|ierange|i range|q charge\/discharge|\(q-qo\)|control|control\/v\/ma|date|date time|datetime)$/.test(b)) return null;
    if (/^(<i>|i|im|current|idc|i\/ma|<i>\/ma)$/.test(b) || /current/.test(b)) return null;
    const mk = (role, pr, kind) => {
      const k = kind || role;
      let f = u ? factor(k === 'sV' ? 'V' : k, u) : null;
      if (f === null) f = DEF[k];
      return { role, pr, unit: u, f };
    };
    if (/^(time|t|elapsed time|test time|total time|run time|relative time|time elapsed|elapsed|zeit|temps|tiempo|time stamp|timestamp)$/.test(b) && uk !== 'V' && uk !== 'T') return mk('t', /^(test time|total time|elapsed time|time)$/.test(b) ? 5 : 4);
    if (/^(step time|time on step)$/.test(b)) return mk('t', 1);
    if (/^(sigma|σ|std|stdev|sd|unc|uncertainty|err|error|u|sigma v|voltage error|voltage sd|voltage uncertainty|σv|sigma voltage)$/.test(b) && uk === 'V') return mk('sV', 5, 'sV');
    if (/(uncert|std ?dev|stdev|\berror\b|sigma)/.test(b) && uk === 'V') return mk('sV', 4, 'sV');
    if (/^(temp|temperature|t sample|t cell|sample temperature|cell temperature)$/.test(b) || (b === 't' && uk === 'T')) return { role: 'T', pr: 3, unit: u, f: u && /^k$/i.test(u) ? -273.15 : 0, shift: true };
    if (/^(stress|pressure|p|σ|sigma|compressive stress|nominal stress|true stress|normal stress|applied pressure|applied stress|contrainte|pression)$/.test(b) && (uk === 'P' || !u)) return mk('P', 6);
    if (/(stress|pressure)/.test(b) && uk === 'P') return mk('P', 5);
    if (/^(force|load|f|fz|fn|normal force|axial force|standard force|compressive force|applied force|charge|kraft|effort)$/.test(b) && (uk === 'F' || (!u && b !== 'f'))) return mk('F', 5);
    if (/(force|load)/.test(b) && uk === 'F') return mk('F', 4);
    if (/^(strain|ε|epsilon|compressive strain|nominal strain|true strain|deformation %|déformation)$/.test(b)) return mk('S', 4);
    if (/^(displacement|disp|extension|position|deformation|compression|travel|z|stroke|crosshead|crosshead position|gap|indentation|depth|déplacement)$/.test(b) && (uk === 'D' || !u)) return mk('D', 4);
    if (/(displacement|extension|position|crosshead)/.test(b) && uk === 'D') return mk('D', 3);
    const vName = [[/^<?ewe>?$/, 7], [/^vf$/, 7], [/^(ocv|ocp|voc|eoc|e oc|e ocp|open circuit voltage|open circuit potential|ocv voltage)$/, 7],
      [/^(<?ecell>?|e cell|ecell|cell voltage|cell potential|voltage|potential|tension|spannung|u cell|v cell|vcell)$/, 6], [/^we\(1\)\.potential$/, 6],
      [/^(v|e|u|ewe-ece|vm)$/, 4], [/^(ece|<ece>)$/, 1]];
    for (const [re, pr] of vName) if (re.test(b) && (uk === 'V' || !u)) return mk('V', b === 'ewe-ece' ? 3 : pr);
    if (/(voltage|potential|ocv|ocp)/.test(b) && (uk === 'V' || !u)) return mk('V', 5);
    // an analog input of the potentiostat or a DAQ (a load cell read as a voltage): a load channel once calibrated
    if (/^(analog in ?\d*|analog input ?\d*|aux ?\d*|aux in ?\d*|ain ?\d*|ai ?\d+|dev\d+\/ai\d+|ext ?\d*|external ?\d*)$/.test(b)) return { role: 'A', pr: 2, unit: u, f: uk === 'V' ? factor('V', u) : 1 };
    // a channel named by the instrument (ch1, "dev1/ai0"): the unit tells
    if (uk === 'V') return mk('V', 2);
    if (uk === 'F') return mk('F', 3);
    if (uk === 'P') return mk('P', 4);
    if (uk === 'D' && u !== 'm') return mk('D', 2);
    return null;
  }
  const ROLE_NAME = { t: 'time', V: 'voltage', sV: 'voltage uncertainty', F: 'force', P: 'stress', D: 'displacement', S: 'strain', T: 'temperature', A: 'analog input' };
  const ROLE_UNIT = { t: 's', V: 'V', sV: 'V', F: 'N', P: 'kPa', D: 'µm', S: '%', T: '°C', A: 'V' };
  /* a date-time cell → ms (wall clock read as UTC), or NaN */
  function dateMs(v) {
    const s = String(v || '').trim();
    let m = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})[ T](\d{1,2}):(\d{2})(?::(\d{2}(?:[.,]\d+)?))?/);
    if (m) return Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], 0) + parseFloat((m[6] || '0').replace(',', '.')) * 1000;
    m = s.match(/^(\d{1,2})[/.](\d{1,2})[/.](\d{2,4})[ T,]+(\d{1,2}):(\d{2})(?::(\d{2}(?:[.,]\d+)?))?/);
    if (m) {
      let a = +m[1], b = +m[2], y = +m[3];
      if (y < 100) y += 2000;
      let mo = a, d = b;
      if (a > 12) { mo = b; d = a; }
      return Date.UTC(y, mo - 1, d, +m[4], +m[5], 0) + parseFloat((m[6] || '0').replace(',', '.')) * 1000;
    }
    return NaN;
  }
  const numOf = v => {
    if (typeof v === 'number') return fin(v) ? v : NaN;
    const t = String(v === null || v === undefined ? '' : v).trim().replace(/[−‒–]/g, '-').replace(/[\s  ]/g, '');
    if (!t || !/^[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+-]?\d+)?$/.test(t)) return NaN;
    return parseFloat(t.replace(',', '.'));
  };
  const hmsOf = v => {
    const m = String(v || '').trim().match(/^(?:(\d+)\s*(?:-|d(?:ays?)?,?\s*))?(\d+):(\d{1,2}):(\d{1,2}(?:[.,]\d+)?)$/i);
    return m ? (m[1] ? +m[1] * 86400 : 0) + +m[2] * 3600 + +m[3] * 60 + parseFloat(m[4].replace(',', '.')) : NaN;
  };
  /* a labelled table (header + rows of cells) → { t, cols: [{ i, name, role, pr, unit, f, data }], abs, dtNote }
     time in s from the first row; abs = start (ms) when the time column holds dates. No time column: opt.dt (s) per row. */
  function readTable(header, rows, opt = {}) {
    const units = opt.units || [];
    const cols = header.map((h, i) => ({ i, name: String(h || '').trim(), ...(colRole(h, units[i]) || { role: null, pr: 0 }) }));
    // the time column: the best ranked; date-time text is accepted
    const tc = cols.filter(c => c.role === 't').sort((a, b) => b.pr - a.pr)[0];
    let iDate = -1;
    if (!tc) iDate = header.findIndex((h, i) => /date|stamp|clock|heure/i.test(h) && rows.slice(0, 5).some(r => fin(dateMs(r[i]))));
    const n = rows.length;
    const t = new Float64Array(n);
    let abs = null, a0 = null, how = '';
    for (let r = 0; r < n; r++) {
      const row = rows[r];
      let v;
      if (tc) { v = numOf(row[tc.i]); if (fin(v)) v *= tc.f; else { v = hmsOf(row[tc.i]); if (!fin(v)) { const d = dateMs(row[tc.i]); if (fin(d)) { if (a0 === null) a0 = d; v = (d - a0) / 1000; } } } }
      else if (iDate >= 0) { const d = dateMs(row[iDate]); if (fin(d)) { if (a0 === null) a0 = d; v = (d - a0) / 1000; } else v = NaN; }
      else v = r * (opt.dt || 1);
      t[r] = v;
    }
    if (a0 !== null) abs = a0;
    how = tc ? `time from ${tc.name}` : iDate >= 0 ? `time from the dates in ${header[iDate]}` : `no time column: one row every ${opt.dt || 1} s`;
    const out = [];
    for (const c of cols) {
      if (!c.role || c.role === 't' || (tc && c.i === tc.i)) continue;
      const d = new Float64Array(n);
      let ok = 0;
      for (let r = 0; r < n; r++) { const v = numOf(rows[r][c.i]); d[r] = c.role === 'T' ? v + c.f : v * c.f; if (fin(v)) ok++; }
      if (ok >= Math.max(3, n * 0.5)) out.push({ ...c, data: d });
    }
    // rows with a time are kept, in time order
    const keep = [];
    for (let r = 0; r < n; r++) if (fin(t[r])) keep.push(r);
    let sorted = true;
    for (let k = 1; k < keep.length; k++) if (t[keep[k]] < t[keep[k - 1]]) { sorted = false; break; }
    if (!sorted) keep.sort((a, b) => t[a] - t[b]);
    const pick = arr => Float64Array.from(keep, r => arr[r]);
    const tt = pick(t), t0 = tt.length ? tt[0] : 0;
    for (let k = 0; k < tt.length; k++) tt[k] -= t0;
    if (abs !== null) abs += t0 * 1000;
    out.forEach(c => { c.data = pick(c.data); });
    return { t: tt, cols: out, abs, how, t0, timeCol: tc ? tc.name : iDate >= 0 ? header[iDate] : null };
  }
  /* the default columns: the best voltage, the best load channel (stress > force > strain > displacement), the uncertainty */
  function defaults(cols) {
    const best = role => { const c = cols.filter(x => x.role === role).sort((a, b) => b.pr - a.pr)[0]; return c ? cols.indexOf(c) : -1; };
    let m = -1;
    for (const r of ['P', 'F', 'S', 'D', 'A']) { m = best(r); if (m >= 0) break; }
    return { v: best('V'), m, s: best('sV') };
  }
  const dtOf = t => { const d = []; for (let i = 1; i < Math.min(t.length, 5001); i++) d.push(t[i] - t[i - 1]); return median(d.filter(v => v > 0)); };

  /* ---------- small numerics ---------- */
  function interp(tx, y, t) {          // y(t) on the grid tx (sorted), NaN outside
    const n = tx.length;
    if (!n || !(t >= tx[0] && t <= tx[n - 1])) return NaN;
    let lo = 0, hi = n - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (tx[m] <= t) lo = m; else hi = m; }
    const u = tx[hi] > tx[lo] ? (t - tx[lo]) / (tx[hi] - tx[lo]) : 0;
    return y[lo] + u * (y[hi] - y[lo]);
  }
  /* y of another clock on the time grid t: ys(ts + shift) */
  function resample(ts, ys, t, shift) {
    const out = new Float64Array(t.length);
    let j = 0;
    const n = ts.length;
    for (let i = 0; i < t.length; i++) {
      const x = t[i] - shift;
      if (!(x >= ts[0] && x <= ts[n - 1])) { out[i] = NaN; continue; }
      while (j < n - 2 && ts[j + 1] < x) j++;
      while (j > 0 && ts[j] > x) j--;
      const u = ts[j + 1] > ts[j] ? (x - ts[j]) / (ts[j + 1] - ts[j]) : 0;
      out[i] = ys[j] + u * (ys[j + 1] - ys[j]);
    }
    return out;
  }
  /* centred moving average over k points (k odd), NaN-tolerant */
  function smooth(y, k) {
    const n = y.length, h = Math.max(0, (k | 0) >> 1), out = new Float64Array(n);
    if (!h) return Float64Array.from(y);
    let s = 0, c = 0;
    const add = (v, sgn) => { if (fin(v)) { s += sgn * v; c += sgn; } };
    for (let i = 0; i < Math.min(n, h); i++) add(y[i], 1);
    for (let i = 0; i < n; i++) {
      if (i + h < n) add(y[i + h], 1);
      if (i - h - 1 >= 0) add(y[i - h - 1], -1);
      out[i] = c > 0 ? s / c : NaN;
    }
    return out;
  }
  /* noise of a signal from successive differences (robust) */
  function noiseOf(y) {
    const d = [];
    for (let i = 1; i < y.length; i++) if (fin(y[i]) && fin(y[i - 1])) d.push(Math.abs(y[i] - y[i - 1]));
    if (d.length > 20000) { const s = []; const st = d.length / 20000; for (let k = 0; k < 20000; k++) s.push(d[Math.floor(k * st)]); return 1.4826 * median(s) / Math.SQRT2; }
    return 1.4826 * median(d) / Math.SQRT2;
  }
  /* least squares on columns X (array of arrays), weights w; returns coefficients, covariance, ssr */
  function lsq(X, y, w) {
    const k = X.length, n = y.length;
    const A = Array.from({ length: k }, () => new Float64Array(k)), b = new Float64Array(k);
    for (let i = 0; i < n; i++) {
      const wi = w ? w[i] : 1;
      if (!fin(y[i]) || !(wi > 0)) continue;
      for (let a = 0; a < k; a++) { const xa = X[a][i] * wi; b[a] += xa * y[i]; for (let c = a; c < k; c++) A[a][c] += xa * X[c][i]; }
    }
    for (let a = 0; a < k; a++) for (let c = 0; c < a; c++) A[a][c] = A[c][a];
    const inv = invert(A.map(r => Array.from(r)));
    if (!inv) return null;
    const p = inv.map(r => r.reduce((s, v, j) => s + v * b[j], 0));
    let ssr = 0, m = 0;
    for (let i = 0; i < n; i++) { const wi = w ? w[i] : 1; if (!fin(y[i]) || !(wi > 0)) continue; let f = 0; for (let a = 0; a < k; a++) f += p[a] * X[a][i]; ssr += wi * (y[i] - f) ** 2; m++; }
    const s2 = m > k ? ssr / (m - k) : NaN;
    return { p, cov: inv.map(r => r.map(v => v * s2)), ssr, n: m };
  }
  function invert(A) {
    const n = A.length, M = A.map((r, i) => [...r, ...Array.from({ length: n }, (_, j) => (i === j ? 1 : 0))]);
    for (let c = 0; c < n; c++) {
      let p = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
      if (!(Math.abs(M[p][c]) > 1e-300)) return null;
      [M[c], M[p]] = [M[p], M[c]];
      const d = M[c][c];
      for (let j = 0; j < 2 * n; j++) M[c][j] /= d;
      for (let r = 0; r < n; r++) if (r !== c) { const f = M[r][c]; if (f) for (let j = 0; j < 2 * n; j++) M[r][j] -= f * M[c][j]; }
    }
    return M.map(r => r.slice(n));
  }
  function solve(A, b) { const inv = invert(A); return inv ? inv.map(r => r.reduce((s, v, j) => s + v * b[j], 0)) : null; }
  /* Levenberg–Marquardt on residuals fun(p) → array */
  function lm(fun, p0, o = {}) {
    let p = p0.slice(), r = fun(p), ssr = sumsq(r), lam = 1e-3;
    const np = p.length, iters = o.iters || 200;
    const jac = q => { const J = []; for (let k = 0; k < np; k++) { const h = 1e-6 * Math.max(1, Math.abs(q[k])), qq = q.slice(); qq[k] += h; const r2 = fun(qq); J.push(r2.map((v, i) => (v - r[i]) / h)); } return J; };
    let J = jac(p);
    for (let it = 0; it < iters; it++) {
      const A = [], g = [];
      for (let a = 0; a < np; a++) { A.push([]); let s = 0; for (let i = 0; i < r.length; i++) s += J[a][i] * r[i]; g.push(s); for (let b = 0; b < np; b++) { let t = 0; for (let i = 0; i < r.length; i++) t += J[a][i] * J[b][i]; A[a].push(t); } }
      let improved = false;
      for (let tries = 0; tries < 14; tries++) {
        const M = A.map((row, a) => row.map((v, b) => (a === b ? v * (1 + lam) + 1e-12 : v)));
        const d = solve(M, g.map(v => -v));
        if (!d || !d.every(fin)) { lam *= 10; continue; }
        const pn = p.map((v, k) => v + d[k]), rn = fun(pn), sn = sumsq(rn);
        if (fin(sn) && sn < ssr) { const rel = (ssr - sn) / Math.max(ssr, 1e-300); p = pn; r = rn; ssr = sn; lam = Math.max(lam / 10, 1e-12); improved = true; if (rel < 1e-10) it = iters; break; }
        lam *= 10;
      }
      if (!improved) break;
      J = jac(p);
    }
    const A = [];
    for (let a = 0; a < np; a++) { A.push([]); for (let b = 0; b < np; b++) { let t = 0; for (let i = 0; i < r.length; i++) t += J[a][i] * J[b][i]; A[a].push(t); } }
    const inv = invert(A), dof = r.length - np, s2 = dof > 0 ? ssr / dof : NaN;
    return { p, ssr, cov: inv ? inv.map(row => row.map(v => v * s2)) : null, n: r.length, dof };
  }
  function sumsq(r) { let s = 0; for (const v of r) s += v * v; return s; }
  const aicc = (ssr, n, k) => (ssr > 0 && n > k + 1 ? n * Math.log(ssr / n) + 2 * k + (2 * k * (k + 1)) / (n - k - 1) : NaN);

  /* ---------- loading events ---------- */
  /* rest level and polarity of the load channel: the test starts unloaded; compression may be written negative */
  function polarity(t, m) {
    const n = m.length, head = [];
    for (let i = 0; i < n && (t[i] - t[0] <= Math.max(1, (t[n - 1] - t[0]) * 0.03) || head.length < 5); i++) if (fin(m[i])) head.push(m[i]);
    const rest = median(head), lo = quantile(m, 0.005), hi = quantile(m, 0.995);
    const sign = Math.abs(lo - rest) > Math.abs(hi - rest) * 1.2 ? -1 : 1;
    return { rest, sign, lo, hi };
  }
  /* transitions of a channel: where it changes by more than δ within a window win (s). Slow drifts (creep of the
     load, settling of the voltage) are slower than δ per window and are not taken for events.
     returns [{ i0, i1, t0 (10 % of the change), t50, t1 (90 %), before, after, peak, kind: 'up'|'down'|'pulse' }] */
  function transitions(t, y, opt = {}) {
    const n = y.length;
    if (n < 10) return { list: [], noise: NaN, delta: NaN };
    const dt = dtOf(t);
    const ys = smooth(y, opt.k || Math.min(31, 2 * Math.round(0.05 / (dt || 1)) + 1));
    const noise = noiseOf(y), span = quantile(ys, 0.995) - quantile(ys, 0.005);
    const win = Math.max(opt.win || 2, 3 * dt);
    const delta = Math.max((opt.thr ?? 0.05) * span, (opt.nsig || 8) * noise, opt.minDelta || 0);
    // change over the window, two pointers
    const act = new Uint8Array(n);
    let j = 0;
    for (let i = 0; i < n; i++) {
      while (j < i && t[i] - t[j] > win) j++;
      const a = ys[i], b = ys[j];
      if (fin(a) && fin(b) && Math.abs(a - b) > delta) act[i] = 1;
    }
    // runs of active points, gaps shorter than the window joined
    const runs = [];
    for (let i = 0; i < n; i++) {
      if (!act[i]) continue;
      if (runs.length && t[i] - t[runs[runs.length - 1][1]] <= win) runs[runs.length - 1][1] = i;
      else runs.push([i, i]);
    }
    const idxAt = tt => { let lo = 0, hi = n - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; if (t[m] <= tt) lo = m; else hi = m; } return t[hi] <= tt ? hi : lo; };
    const levelOver = (ta, tb) => { const a = idxAt(Math.max(t[0], ta)), b = idxAt(Math.min(t[n - 1], tb)); const v = []; for (let i = a; i <= b; i++) if (fin(ys[i])) v.push(ys[i]); return v.length ? median(v) : NaN; };
    const list = [];
    let prevEnd = t[0];
    runs.forEach(([a, b], k) => {
      const tA = Math.max(prevEnd, t[a] - win), tB = t[b];
      const nextStart = k + 1 < runs.length ? t[runs[k + 1][0]] - win : t[n - 1];
      const pre = Math.max(Math.min(opt.pre || 2, (tA - prevEnd) * 0.9), dt * 3);
      const post = Math.max(Math.min(opt.post || 2, (nextStart - tB) * 0.9), dt * 3);
      const before = levelOver(tA - pre, tA), after = levelOver(tB, tB + post);
      if (!fin(before) || !fin(after)) { prevEnd = tB; return; }
      // the extreme between: a pulse goes away and back
      const ia = idxAt(tA), ib = idxAt(tB);
      let ex = before, iex = ia;
      for (let i = ia; i <= ib; i++) if (fin(ys[i]) && Math.abs(ys[i] - before) > Math.abs(ex - before)) { ex = ys[i]; iex = i; }
      const net = after - before;
      const pulse = Math.abs(net) < 0.5 * Math.abs(ex - before) && Math.abs(ex - before) > delta;
      if (!pulse && Math.abs(net) < delta * 0.75) { prevEnd = tB; return; }
      const target = pulse ? ex : after;
      const cross = (f, from, to) => { const lev = before + f * (target - before), up = target > before; for (let i = from; i <= to; i++) if (fin(ys[i]) && (up ? ys[i] >= lev : ys[i] <= lev)) return i > from && fin(ys[i - 1]) && ys[i] !== ys[i - 1] ? t[i - 1] + (lev - ys[i - 1]) / (ys[i] - ys[i - 1]) * (t[i] - t[i - 1]) : t[i]; return NaN; };
      const tEnd = pulse ? t[iex] : tB;
      const t10 = cross(0.1, ia, idxAt(tEnd)), t50 = cross(0.5, ia, idxAt(tEnd)), t90 = cross(0.9, ia, idxAt(tEnd));
      let tBack = NaN;
      if (pulse) {   // back down: the 50 % crossing after the extreme
        const lev = before + 0.5 * (ex - before), up = ex > before;
        for (let i = iex; i <= Math.min(n - 1, ib + Math.round(win / dt)); i++) if (fin(ys[i]) && (up ? ys[i] <= lev : ys[i] >= lev)) { tBack = i > 0 && ys[i] !== ys[i - 1] ? t[i - 1] + (lev - ys[i - 1]) / (ys[i] - ys[i - 1]) * (t[i] - t[i - 1]) : t[i]; break; }
      }
      // a linear ramp from ts lasting R s crosses 10 % at ts + 0.1 R and 90 % at ts + 0.9 R
      const a10 = fin(t10) ? t10 : tA, R = fin(t90) && t90 > a10 ? (t90 - a10) / 0.8 : 0;
      list.push({ i0: ia, i1: ib, t10: a10, t50: fin(t50) ? t50 : a10, t90: fin(t90) ? t90 : a10, ts: a10 - 0.1 * R, R, D: pulse && fin(tBack) && fin(t50) ? Math.max(0, tBack - t50) : 0,
        before, after, peak: ex, tPeak: t[iex], kind: pulse ? 'pulse' : net > 0 ? 'up' : 'down' });
      prevEnd = tB;
    });
    return { list, noise, delta, win, span };
  }
  /* loading events from the load channel m (already in its canonical unit) */
  function eventsFromLoad(t, m, opt = {}) {
    const pol = polarity(t, m);
    const y = Float64Array.from(m, v => (v - pol.rest) * pol.sign);
    const tr = transitions(t, y, opt);
    const ev = tr.list.map(e => ({ ts: e.ts, R: e.R, D: e.D, t50: e.t50, type: e.kind === 'up' ? 'press' : e.kind === 'down' ? 'release' : 'pulse',
      from: e.before, to: e.kind === 'pulse' ? e.peak : e.after, dX: (e.kind === 'pulse' ? e.peak : e.after) - e.before, src: 'load' }));
    return { events: ev, pol, noise: tr.noise, delta: tr.delta, win: tr.win, y };
  }
  /* events from sharp changes of the voltage itself (no load channel). The first jump's sign is taken as a press. */
  function eventsFromVoltage(t, V, opt = {}) {
    const tr = transitions(t, V, { ...opt, thr: opt.thr ?? 0.03, nsig: opt.nsig || 10 });
    // a jump of the voltage followed by a decay is a "pulse" for the detector: its sign is the direction
    const sgn = e => Math.sign((e.kind === 'pulse' ? e.peak : e.after) - e.before);
    const first = tr.list.length ? sgn(tr.list[0]) * (opt.firstSign || 1) : 1;
    const ev = tr.list.map(e => ({ ts: e.ts, R: 0, D: 0, t50: e.t50, type: sgn(e) === first ? 'press' : 'release', from: NaN, to: NaN, dX: NaN, src: 'voltage' }));
    return { events: ev, noise: tr.noise, delta: tr.delta, win: tr.win };
  }

  /* ---------- baseline and the response of one event ---------- */
  /* V on [tStart − pre, tStart): mean or straight line; 'auto' takes the line when its slope is clearly not zero */
  function baseline(t, V, i0, opt = {}) {
    const tStart = t[i0], pre = opt.pre || 10;
    const xs = [], ys = [];
    for (let i = i0 - 1; i >= 0 && t[i] >= tStart - pre; i--) if (fin(V[i])) { xs.push(t[i] - tStart); ys.push(V[i]); }
    if (xs.length < 2) return { kind: 'none', a: fin(V[Math.max(0, i0 - 1)]) ? V[Math.max(0, i0 - 1)] : V[i0], b: 0, n: xs.length, at: x => NaN };
    const m = mean(ys);
    let kind = opt.kind || 'auto', a = m, b = 0, seB = NaN;
    if (kind !== 'mean' && xs.length >= 5) {
      const L = lsq([xs.map(() => 1), xs], ys);
      if (L) {
        seB = Math.sqrt(Math.abs(L.cov[1][1]));
        const sig = Math.abs(L.p[1]) > 3 * seB && xs.length >= 20;
        if (kind === 'line' || (kind === 'auto' && sig)) { a = L.p[0]; b = L.p[1]; kind = 'line'; } else kind = 'mean';
      } else kind = 'mean';
    } else kind = 'mean';
    const noise = sd(ys.map((v, k) => v - (a + b * xs[k])));
    return { kind, a, b, seB, n: xs.length, pre: Math.min(pre, -Math.min(...xs)), noise, at: tt => a + b * (tt - tStart) };
  }
  const idxAtOf = (t, tt) => { const n = t.length; if (tt <= t[0]) return 0; if (tt >= t[n - 1]) return n - 1; let lo = 0, hi = n - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; if (t[m] < tt) lo = m; else hi = m; } return hi; };
  /* the response of one event: time from the start of the load change tt (s), ΔV (V), the baseline and the window.
     tail(t) (optional) is the continuation of the earlier responses, removed first (linear superposition). */
  function response(t, V, ev, opt = {}) {
    const i0 = idxAtOf(t, ev.ts), tail = opt.tail;
    const pre = Math.max(opt.minPre || 0, Math.min(opt.pre || 10, ev.ts - (opt.after ?? -Infinity)));
    const ia = Math.max(0, idxAtOf(t, ev.ts - pre) - 1);
    const tEnd = Math.min(ev.tNext ?? Infinity, opt.maxWin ? ev.ts + opt.maxWin : Infinity, t[t.length - 1]);
    let i1 = idxAtOf(t, tEnd);
    if (t[i1] > tEnd && i1 > i0) i1--;
    i1 = Math.max(i1, i0);
    const W = new Float64Array(i1 - ia + 1);
    for (let i = ia; i <= i1; i++) W[i - ia] = V[i] - (tail ? tail(t[i]) : 0);
    const ts = t.subarray ? t.subarray(ia, i1 + 1) : t.slice(ia, i1 + 1);
    const base = baseline(ts, W, i0 - ia, { ...opt, pre });
    const n = i1 - i0 + 1;
    const tt = new Float64Array(n), dv = new Float64Array(n);
    for (let k = 0; k < n; k++) { tt[k] = t[i0 + k] - ev.ts; dv[k] = W[i0 - ia + k] - base.at(t[i0 + k]); }
    return { tt, dv, base, i0, i1, tEnd, pre };
  }
  /* peak, end level and area of a response; the peak is read on a lightly smoothed curve */
  function shape(tt, dv, sign) {
    const n = tt.length;
    if (n < 3) return null;
    const k = Math.max(1, Math.min(21, Math.round(n / 200) * 2 + 1));
    const s = smooth(dv, k);
    let ip = 0;
    for (let i = 0; i < n; i++) if (fin(s[i]) && (sign ? sign * s[i] > sign * s[ip] : Math.abs(s[i]) > Math.abs(s[ip]))) ip = i;
    const tail = [];
    for (let i = Math.floor(n * 0.9); i < n; i++) if (fin(dv[i])) tail.push(dv[i]);
    let area = 0;
    for (let i = 1; i < n; i++) if (fin(dv[i]) && fin(dv[i - 1])) area += 0.5 * (dv[i] + dv[i - 1]) * (tt[i] - tt[i - 1]);
    return { vPeak: s[ip], tPeak: tt[ip], vEnd: mean(tail), area, ip };
  }

  /* ---------- transient models ---------- */
  /* each model is a sum of terms c·e^(−t/τ) (τ = ∞: a constant) switched on at t = 0 */
  const TERMS = {
    step: P => [[P.A, Infinity], [-P.A, P.tau]],
    relax: P => [[P.B, Infinity], [P.A, P.tau]],
    rd: P => [[P.A, P.taud], [-P.A, P.taur]],
    rdp: P => [[P.A, P.taud], [-P.A, P.taur], [P.B, Infinity], [-P.B, P.taur]],
  };
  /* the step response (R = 0), or the response to a linear ramp of R s that starts at t = 0 (the step response
     convolved with the ramp: a linear system loaded in R s) */
  function evalTerms(T, t, R) {
    if (!(t > 0)) return 0;
    let s = 0;
    if (!(R > 0)) { for (const [c, tau] of T) s += tau === Infinity ? c : c * Math.exp(-t / tau); return s; }
    const m = Math.min(t, R);
    for (const [c, tau] of T) {
      if (tau === Infinity) { s += c * m / R; continue; }
      const x = m / tau;
      s += c * tau / R * (x < 1 ? Math.exp(-t / tau) * Math.expm1(x) : Math.exp(-(t - m) / tau) - Math.exp(-t / tau));
    }
    return s;
  }
  /* one event: a load change with a ramp of R s, or a pulse of D s (a press then a release of the same size) */
  const evalEvent = (T, t, R, D) => (D > 0 ? evalTerms(T, t, R) - evalTerms(T, t - D, R) : evalTerms(T, t, R));
  const MODELS = {
    step: { k: 2, keys: ['A', 'tau'] }, relax: { k: 3, keys: ['B', 'A', 'tau'] }, rd: { k: 3, keys: ['A', 'taur', 'taud'] }, rdp: { k: 4, keys: ['A', 'taur', 'taud', 'B'] },
  };
  for (const m in MODELS) MODELS[m].f = (t, P) => evalTerms(TERMS[m](P), t, 0);
  const ex = x => Math.exp(x);
  /* parameters ↔ fit variables: τ in log, τd = τr (1 + e^q) so that τd > τr */
  const toP = {
    step: q => ({ A: q[0], tau: ex(q[1]) }),
    relax: q => ({ B: q[0], A: q[1], tau: ex(q[2]) }),
    rd: q => ({ A: q[0], taur: ex(q[1]), taud: ex(q[1]) * (1 + ex(q[2])) }),
    rdp: q => ({ A: q[0], taur: ex(q[1]), taud: ex(q[1]) * (1 + ex(q[2])), B: q[3] }),
  };
  const toQ = {
    step: p => [p.A, Math.log(p.tau)],
    relax: p => [p.B, p.A, Math.log(p.tau)],
    rd: p => [p.A, Math.log(p.taur), Math.log(Math.max(p.taud / p.taur - 1, 1e-6))],
    rdp: p => [p.A, Math.log(p.taur), Math.log(Math.max(p.taud / p.taur - 1, 1e-6)), p.B],
  };
  /* bins of the response on a log time axis (equal weight per decade) or a linear one; sigma per point optional */
  function bins(tt, dv, o = {}) {
    const n = tt.length, out = { t: [], y: [], w: [], c: [] };
    let tmin = Infinity;
    for (let i = 0; i < n; i++) if (tt[i] > 0 && tt[i] < tmin) tmin = tt[i];
    const tmax = tt[n - 1];
    if (!(tmax > 0) || !fin(tmin)) return out;
    const nb = o.n || 160;
    const log = o.weight !== 'linear';
    const edge = k => (log ? tmin * Math.pow(tmax / tmin, k / nb) : tmin + (tmax - tmin) * k / nb);
    let k = 0, st = 0, sy = 0, sw = 0, c = 0, ss = 0;
    const flush = () => { if (c) { out.t.push(st / c); out.y.push(sy / c); out.c.push(c); out.w.push(o.sig ? Math.sqrt(ss) / c : NaN); } st = sy = sw = ss = 0; c = 0; };
    for (let i = 0; i < n; i++) {
      if (!(tt[i] > 0) || !fin(dv[i])) continue;
      while (k < nb && tt[i] > edge(k + 1) * (1 + 1e-12)) { flush(); k++; }
      st += tt[i]; sy += dv[i]; c++;
      if (o.sig) ss += o.sig[i] ** 2;
    }
    flush();
    return out;
  }
  /* starting values from the shape of the response */
  function guesses(model, b) {
    const n = b.t.length, T = b.t[n - 1];
    let ip = 0;
    for (let i = 0; i < n; i++) if (Math.abs(b.y[i]) > Math.abs(b.y[ip])) ip = i;
    const vp = b.y[ip], tp = Math.max(b.t[ip], b.t[0]);
    const tail = b.y.slice(Math.floor(n * 0.85)), vEnd = mean(tail);
    const cross = (from, lev, dir) => { for (let i = from; i < n; i++) if (dir * (b.y[i] - lev) <= 0) return b.t[i]; return NaN; };
    let tDec = cross(ip, vEnd + (vp - vEnd) * 0.37, Math.sign(vp - vEnd) || 1);
    if (!fin(tDec) || tDec <= tp) tDec = Math.max(tp * 5, T / 2);
    const t63 = (() => { for (let i = 0; i < n; i++) if (Math.abs(b.y[i]) >= 0.63 * Math.abs(vEnd || vp)) return b.t[i]; return T / 3; })();
    const G = [];
    const scales = [1, 0.25, 4];
    if (model === 'step') for (const s of scales) G.push({ A: vEnd || vp, tau: Math.max(t63 * s, b.t[0] * 0.5) });
    if (model === 'relax') { const a0 = b.y[0] - vEnd; for (const s of scales) G.push({ B: vEnd, A: a0 || vp, tau: Math.max((tDec - b.t[0]) * s, b.t[0] * 0.5) }); }
    if (model === 'rd' || model === 'rdp') {
      for (const sr of [1, 0.2, 3]) for (const sd2 of [1, 0.3, 3]) {
        const taur = Math.max(tp / 3 * sr, b.t[0] * 0.3), taud = Math.max((tDec - tp) * sd2 + tp, taur * 1.5);
        const tpk = Math.log(taud / taur) / (1 / taur - 1 / taud), shp = Math.exp(-tpk / taud) - Math.exp(-tpk / taur);
        const B = model === 'rdp' ? vEnd : 0;
        G.push({ A: (vp - B) / (shp || 1), taur, taud, B });
      }
    }
    return G;
  }
  /* fit one model to the binned response; residuals divided by the bin's sigma when there is one */
  function fitModel(model, b, R, D, delay) {
    const M = MODELS[model], n = b.t.length, nk = M.k + (delay ? 1 : 0);
    const F = (t, P) => evalEvent(TERMS[model](P), t - (P.delay || 0), R, D);
    if (n < nk + 3) return { model, error: 'too few points' };
    const wt = b.w.every(fin) && b.w.every(v => v > 0) ? b.w : null;
    const toPd = q => { const P = toP[model](q); if (delay) P.delay = q[M.k]; return P; };
    const fun = q => { const P = toPd(q), r = new Array(n); for (let i = 0; i < n; i++) { const v = (F(b.t[i], P) - b.y[i]) / (wt ? wt[i] : 1); r[i] = fin(v) ? v : 1e6; } return r; };
    let best = null;
    const dly = delay ? [0, -0.5 * (R || 0) - b.t[0], Math.min(0.5, b.t[n - 1] * 0.05)] : [null];
    for (const g of guesses(model, b)) for (const d0 of dly) {
      const q0 = toQ[model](g);
      if (d0 !== null) q0.push(d0);
      if (!q0.every(fin)) continue;
      const r = lm(fun, q0, { iters: 150 });
      if (!best || r.ssr < best.ssr) best = r;
      if (d0 !== null && !delay) break;
    }
    if (!best) return { model, error: 'the fit failed' };
    const P = toPd(best.p), se = {};
    // standard errors through the change of variables (numerical)
    if (best.cov) {
      const keys = delay ? [...M.keys, 'delay'] : M.keys, h = 1e-6;
      const J = keys.map(key => best.p.map((q, j) => { const qq = best.p.slice(); qq[j] += h * Math.max(1, Math.abs(q)); return (toPd(qq)[key] - P[key]) / (h * Math.max(1, Math.abs(q))); }));
      keys.forEach((key, a) => { let v = 0; for (let i = 0; i < J[a].length; i++) for (let j = 0; j < J[a].length; j++) v += J[a][i] * best.cov[i][j] * J[a][j]; se[key] = Math.sqrt(Math.abs(v)); });
    }
    const ssrPlain = wt ? b.y.reduce((s, y, i) => s + (F(b.t[i], P) - y) ** 2, 0) : best.ssr;
    return { model, P, se, ssr: best.ssr, ssrPlain, n, k: nk, aicc: aicc(best.ssr, n, nk), chi2: wt ? best.ssr / Math.max(1, n - nk) : NaN };
  }
  /* the peak of a fitted model */
  function modelPeak(model, P, T) {
    if (model === 'rd' || model === 'rdp') {
      if (model === 'rd' || Math.abs(P.B) < 1e-15) { const tp = Math.log(P.taud / P.taur) / (1 / P.taur - 1 / P.taud); return { t: tp, v: MODELS[model].f(tp, P) }; }
      // with a sustained level: scan
      let bt = 0, bv = 0;
      for (let k = 1; k <= 400; k++) { const tt = Math.min(T, P.taud * 8) * k / 400, v = MODELS[model].f(tt, P); if (Math.abs(v) > Math.abs(bv)) { bv = v; bt = tt; } }
      return { t: bt, v: bv };
    }
    if (model === 'relax') return Math.abs(P.A + P.B) >= Math.abs(P.B) ? { t: 0, v: P.A + P.B } : { t: T, v: MODELS.relax.f(T, P) };
    return { t: T, v: MODELS.step.f(T, P) };
  }
  /* all models on one response; 'auto' keeps the lowest AICc */
  function fitResponse(tt, dv, opt = {}) {
    const b = bins(tt, dv, { weight: opt.weight, n: opt.nb, sig: opt.sig });
    const which = opt.model && opt.model !== 'auto' ? [opt.model] : ['step', 'relax', 'rd', 'rdp'];
    const all = {};
    const R = opt.R || 0, D = opt.D || 0;
    for (const m of which) all[m] = fitModel(m, b, R, D, !!opt.delay);
    const ok = which.filter(m => !all[m].error && fin(all[m].aicc));
    if (!ok.length) return { error: (all[which[0]] && all[which[0]].error) || 'the fit failed', b, all };
    const best = ok.reduce((a, m) => (all[m].aicc < all[a].aicc ? m : a), ok[0]);
    const amin = all[best].aicc, wsum = ok.reduce((s, m) => s + Math.exp(-(all[m].aicc - amin) / 2), 0);
    ok.forEach(m => { all[m].weight = Math.exp(-(all[m].aicc - amin) / 2) / wsum; all[m].dAicc = all[m].aicc - amin; });
    const F = all[best];
    // goodness on all the points of the window
    const T = TERMS[best](F.P), dl = F.P.delay || 0, f = t => evalEvent(T, t - dl, R, D);
    let ss = 0, st = 0, c = 0;
    const my = mean(Array.from(dv).filter(fin));
    for (let i = 0; i < tt.length; i++) if (tt[i] >= 0 && fin(dv[i])) { ss += (dv[i] - f(tt[i])) ** 2; st += (dv[i] - my) ** 2; c++; }
    const pk = modelPeak(best, F.P, tt[tt.length - 1]);
    return { model: best, P: F.P, se: F.se, aicc: F.aicc, chi2: F.chi2, rmse: Math.sqrt(ss / Math.max(1, c)), r2: st > 0 ? 1 - ss / st : NaN, peak: pk, all, b, R, D, delay: dl, terms: T, at: f };
  }
  const evalModel = (model, P, t, R, D) => evalEvent(TERMS[model](P), t, R || 0, D || 0);

  /* all the events of one recording, in time order. base: 'super' (the earlier fitted responses are removed before the
     baseline is taken: linear superposition), 'line', 'mean' or 'auto' (mean or line on the raw voltage).
     events: [{ ts, R, D, include }]; unticked events end the windows but are neither fitted nor removed. */
  function analyze(t, V, events, opt = {}) {
    const evs = events.slice().sort((a, b) => a.ts - b.ts);
    evs.forEach((e, k) => { e.tNext = k + 1 < evs.length ? evs[k + 1].ts : Infinity; });
    const done = [];
    const out = [];
    const sup = opt.base === 'super';
    const tailAt = tt => { let s = 0; for (const d of done) if (tt > d.ts) s += evalEvent(d.T, tt - d.ts, d.R, d.D); return s; };
    let prevEnd = -Infinity;
    for (const e of evs) {
      if (e.include === false) { out.push({ ev: e, skipped: true }); prevEnd = e.ts + (e.R || 0) + (e.D || 0); continue; }
      const kind = sup ? (opt.drift || 'auto') : opt.base;
      const r = response(t, V, e, { pre: opt.pre, maxWin: opt.maxWin, kind, tail: sup && done.length ? tailAt : null, after: prevEnd, minPre: opt.minPre });
      const sh = shape(r.tt, r.dv, opt.sign);
      let F = null;
      if (r.tt.length >= 8) {
        let sig = null;
        if (opt.sig) { sig = new Float64Array(r.tt.length); for (let k = 0; k < sig.length; k++) sig[k] = opt.sig[r.i0 + k]; }
        F = fitResponse(r.tt, r.dv, { model: opt.model, weight: opt.weight, R: e.R, D: e.D, sig, nb: opt.nb, delay: opt.delay });
      }
      if (sup && F && !F.error) done.push({ ts: e.ts + (F.delay || 0), T: F.terms, R: e.R || 0, D: e.D || 0 });
      out.push({ ev: e, r, sh, F });
      prevEnd = e.ts + (e.R || 0) + (e.D || 0);
    }
    return out;
  }

  /* ---------- sensitivity ---------- */
  /* ΔV against Δσ (signed): a line through the origin, a free line, and a power law |ΔV| = k |Δσ|^m */
  function sensitivity(pts) {
    const p = pts.filter(q => fin(q.x) && fin(q.y) && q.x !== 0);
    if (!p.length) return null;
    const sxx = sum(p.map(q => q.x * q.x)), sxy = sum(p.map(q => q.x * q.y));
    const S = sxy / sxx, res = p.map(q => q.y - S * q.x), ssr = sumsq(res);
    const n = p.length, seS = n > 1 ? Math.sqrt(ssr / (n - 1) / sxx) : NaN;
    const my = mean(p.map(q => q.y)), sst = sum(p.map(q => (q.y - my) ** 2));
    const out = { n, S, seS, r2: sst > 0 ? 1 - ssr / sst : NaN };
    if (n >= 3) {
      const L = lsq([p.map(() => 1), p.map(q => q.x)], p.map(q => q.y));
      if (L) out.line = { b: L.p[0], S: L.p[1], seB: Math.sqrt(Math.abs(L.cov[0][0])), seS: Math.sqrt(Math.abs(L.cov[1][1])) };
      const xs = new Set(p.map(q => +Math.abs(q.x).toPrecision(3)));
      const pos = p.filter(q => q.y * Math.sign(S || 1) * Math.sign(q.x) > 0);
      if (xs.size >= 3 && pos.length >= 3) {
        const P = lsq([pos.map(() => 1), pos.map(q => Math.log(Math.abs(q.x)))], pos.map(q => Math.log(Math.abs(q.y))));
        if (P) out.power = { k: Math.exp(P.p[0]), m: P.p[1], seM: Math.sqrt(Math.abs(P.cov[1][1])), n: pos.length };
      }
    }
    return out;
  }
  /* trend of a quantity over the events: relative change per event and coefficient of variation */
  function trend(y) {
    const p = y.map((v, i) => [i + 1, v]).filter(q => fin(q[1]));
    if (p.length < 3) return null;
    const L = lsq([p.map(() => 1), p.map(q => q[0])], p.map(q => q[1]));
    const m = mean(p.map(q => q[1]));
    return { mean: m, cv: Math.abs(sd(p.map(q => q[1])) / m) * 100, slope: L ? L.p[1] : NaN, seSlope: L ? Math.sqrt(Math.abs(L.cov[1][1])) : NaN, perEvent: L ? L.p[1] / m * 100 : NaN, n: p.length };
  }

  /* ---------- periodic loading: lock-in at the loading frequency ---------- */
  function fft(re, im) {
    const n = re.length;
    for (let i = 1, j = 0; i < n; i++) { let bit = n >> 1; for (; j & bit; bit >>= 1) j ^= bit; j ^= bit; if (i < j) { [re[i], re[j]] = [re[j], re[i]]; [im[i], im[j]] = [im[j], im[i]]; } }
    for (let len = 2; len <= n; len <<= 1) {
      const a = -2 * Math.PI / len, wr = Math.cos(a), wi = Math.sin(a);
      for (let i = 0; i < n; i += len) {
        let cr = 1, ci = 0;
        for (let k = 0; k < len / 2; k++) {
          const ur = re[i + k], ui = im[i + k], vr = re[i + k + len / 2] * cr - im[i + k + len / 2] * ci, vi = re[i + k + len / 2] * ci + im[i + k + len / 2] * cr;
          re[i + k] = ur + vr; im[i + k] = ui + vi; re[i + k + len / 2] = ur - vr; im[i + k + len / 2] = ui - vi;
          const nr = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = nr;
        }
      }
    }
  }
  /* evenly spaced copy of y(t) with N points (power of two) over [ta, tb] */
  function grid(t, y, ta, tb, N) {
    const out = new Float64Array(N), dt = (tb - ta) / (N - 1);
    let j = 0;
    for (let k = 0; k < N; k++) {
      const x = ta + k * dt;
      while (j < t.length - 2 && t[j + 1] < x) j++;
      const u = t[j + 1] > t[j] ? (x - t[j]) / (t[j + 1] - t[j]) : 0;
      const v = y[j] + Math.max(0, Math.min(1, u)) * (y[j + 1] - y[j]);
      out[k] = fin(v) ? v : 0;
    }
    return { y: out, dt };
  }
  /* the main frequency of a signal (Hz), from the spectrum of the detrended signal, refined by a parabola */
  function mainFreq(t, y) {
    const n = t.length, T = t[n - 1] - t[0];
    if (n < 16 || !(T > 0)) return NaN;
    const N = Math.min(1 << 16, Math.max(1024, 1 << Math.ceil(Math.log2(Math.min(n, 65536)))));
    const g = grid(t, y, t[0], t[n - 1], N);
    const m = mean(g.y);
    const re = new Float64Array(N * 2), im = new Float64Array(N * 2);
    for (let k = 0; k < N; k++) { const w = 0.5 - 0.5 * Math.cos(2 * Math.PI * k / (N - 1)); re[k] = (g.y[k] - m) * w; }
    fft(re, im);
    const M = N * 2;
    let best = 2, bp = 0;
    const pw = k => re[k] * re[k] + im[k] * im[k];
    for (let k = 2; k < M / 2; k++) { const p = pw(k); if (p > bp) { bp = p; best = k; } }
    const a = Math.sqrt(pw(best - 1)), b = Math.sqrt(pw(best)), c = Math.sqrt(pw(best + 1));
    const d = (a - c) / (2 * (a - 2 * b + c) || 1);
    return (best + (fin(d) ? d : 0)) / (M * g.dt);
  }
  /* amplitude and phase at f (and harmonics 2, 3) over whole cycles, with an offset and a quadratic drift */
  function lockin(t, y, f, ta, tb) {
    const idx = [];
    for (let i = 0; i < t.length; i++) if (t[i] >= ta && t[i] <= tb && fin(y[i])) idx.push(i);
    if (idx.length < 12) return null;
    const tm = (ta + tb) / 2, w = 2 * Math.PI * f;
    const tx = idx.map(i => t[i] - tm), yy = idx.map(i => y[i]);
    const X = [tx.map(() => 1), tx.map(v => v / (tb - ta)), tx.map(v => (v / (tb - ta)) ** 2)];
    for (const h of [1, 2, 3]) { X.push(tx.map(v => Math.sin(h * w * v))); X.push(tx.map(v => Math.cos(h * w * v))); }
    const L = lsq(X, yy);
    if (!L) return null;
    const amp = h => Math.hypot(L.p[1 + 2 * h], L.p[2 + 2 * h]);
    // a sin(ωt) + b cos(ωt) = R sin(ωt + φ), φ = atan2(b, a), on the clock centred at tm
    const ph = Math.atan2(L.p[4], L.p[3]);
    const se = Math.sqrt(Math.abs(L.cov[3][3] + L.cov[4][4]) / 2);
    const my = mean(yy);
    let ss = 0;
    for (const v of yy) ss += (v - my) ** 2;
    return { amp: amp(1), phase: ph, seAmp: se, h2: amp(2), h3: amp(3), thd: Math.hypot(amp(2), amp(3)) / amp(1), r2: ss > 0 ? 1 - L.ssr / ss : NaN, p: L.p, tm, n: idx.length,
      base: tt => { const s2 = (tt - tm) / (tb - ta); return L.p[0] + L.p[1] * s2 + L.p[2] * s2 * s2; },
      at: tt => { const v = tt - tm, s = v / (tb - ta); let o = L.p[0] + L.p[1] * s + L.p[2] * s * s; for (const h of [1, 2, 3]) o += L.p[1 + 2 * h] * Math.sin(h * w * v) + L.p[2 + 2 * h] * Math.cos(h * w * v); return o; } };
  }
  const wrap = d => { let x = d; while (x > 180) x -= 360; while (x <= -180) x += 360; return x; };
  /* periodic response of one recording: f from the load channel (or opt.f), whole cycles after opt.skip cycles */
  function periodic(t, V, M, opt = {}) {
    const ok = [];
    for (let i = 0; i < t.length; i++) if (fin(M[i]) && fin(V[i])) ok.push(i);
    if (ok.length < 32) return { error: 'too few points with both the voltage and the load' };
    const tt = Float64Array.from(ok, i => t[i]), mm = Float64Array.from(ok, i => M[i]), vv = Float64Array.from(ok, i => V[i]);
    let f = opt.f > 0 ? opt.f : mainFreq(tt, mm);
    if (!(f > 0)) return { error: 'no loading frequency was found' };
    const T = tt[tt.length - 1] - tt[0];
    const skip = Math.max(0, opt.skip ?? 1);
    let nc = Math.floor(T * f + 1e-6) - skip;
    if (nc < 2) { nc = Math.floor(T * f + 1e-6); if (nc < 2) return { error: `less than two loading cycles (${(T * f).toFixed(1)} at ${f.toPrecision(3)} Hz)` }; }
    const ta = tt[tt.length - 1] - nc / f, tb = tt[tt.length - 1];
    const ta2 = tb - Math.floor((tb - ta) * f + 1e-6) / f;
    const Lm = lockin(tt, mm, f, ta2, tb), Lv = lockin(tt, vv, f, ta2, tb);
    if (!Lm || !Lv) return { error: 'the lock-in fit failed' };
    const dphi = wrap((Lv.phase - Lm.phase) * 180 / Math.PI);
    return { f, cycles: Math.round((tb - ta2) * f), ta: ta2, tb, M1: Lm.amp, V1: Lv.amp, seV1: Lv.seAmp, S: Lv.amp / Lm.amp, phase: dphi, thdV: Lv.thd, thdM: Lm.thd, r2V: Lv.r2, r2M: Lm.r2, fitV: Lv, fitM: Lm,
      tauLag: dphi < 0 && dphi > -90 ? Math.tan(-dphi * Math.PI / 180) / (2 * Math.PI * f) : NaN };
  }
  /* frequency response of the rise–decay transient, per unit of load: H(jω) = a jω (1/τr − 1/τd) / ((jω + 1/τd)(jω + 1/τr)).
     a = A/Δσ of the step response A (e^(−t/τd) − e^(−t/τr)). Returns [|H|, phase in degrees]. */
  function hRD(a, taur, taud, f) {
    const w = 2 * Math.PI * f, k = 1 / taur - 1 / taud;
    // numerator jωk a; denominator (1/τd + jω)(1/τr + jω)
    const dr = 1 / (taud * taur) - w * w, di = w * (1 / taud + 1 / taur);
    const nr = 0, ni = w * k * a;
    const d2 = dr * dr + di * di;
    const re = (nr * dr + ni * di) / d2, im = (ni * dr - nr * di) / d2;
    return [Math.hypot(re, im), Math.atan2(im, re) * 180 / Math.PI, re, im];
  }
  /* fit of the band-pass response to periodic results [{ f, S, phase }] (S signed by the phase) */
  function fitBandpass(pts) {
    const p = pts.filter(q => fin(q.f) && fin(q.S) && fin(q.phase));
    if (p.length < 3) return null;
    const z = p.map(q => [q.S * Math.cos(q.phase * Math.PI / 180), q.S * Math.sin(q.phase * Math.PI / 180)]);
    const scale = Math.max(...p.map(q => q.S));
    const fun = q => { const a = q[0], taur = Math.exp(q[1]), taud = taur * (1 + Math.exp(q[2])); const r = []; p.forEach((pt, i) => { const h = hRD(a, taur, taud, pt.f); r.push((h[2] - z[i][0]) / scale, (h[3] - z[i][1]) / scale); }); return r; };
    const fs = p.map(q => q.f), fmid = Math.sqrt(Math.min(...fs) * Math.max(...fs));
    let best = null;
    for (const s1 of [0.1, 1, 10]) for (const s2 of [0.1, 1, 10]) for (const sg of [1, -1]) {
      const taur = s1 / (2 * Math.PI * fmid * 3), taud = taur * (1 + 10 * s2);
      const r = lm(fun, [sg * scale * 2, Math.log(taur), Math.log(taud / taur - 1)], { iters: 200 });
      if (!best || r.ssr < best.ssr) best = r;
    }
    const a = best.p[0], taur = Math.exp(best.p[1]), taud = taur * (1 + Math.exp(best.p[2]));
    return { a, taur, taud, rms: Math.sqrt(best.ssr / best.n) * scale, n: p.length };
  }

  /* ---------- time alignment of a separate load log ---------- */
  /* the shift s (s) such that load(t − s) lines up with the voltage: maximum of the cross-correlation of the two
     rates of change (absolute values, so the sign of the response does not matter) */
  function alignShift(tv, V, tm, M, opt = {}) {
    const span = Math.max(tv[tv.length - 1] - tv[0], tm[tm.length - 1] - tm[0]);
    const maxLag = opt.maxLag || span * 0.5;
    const dt = Math.max(dtOf(tv), dtOf(tm), (span + 2 * maxLag) / 60000);
    const t0 = Math.min(tv[0], tm[0]) - maxLag, t1 = Math.max(tv[tv.length - 1], tm[tm.length - 1]) + maxLag;
    const N = 1 << Math.ceil(Math.log2((t1 - t0) / dt + 1));
    const env = (t, y) => {
      const g = new Float64Array(N);
      const k = Math.max(1, Math.round(0.5 / dt));
      for (let i = 0; i < N; i++) {
        const x = t0 + i * dt;
        const a = interp(t, y, x - dt * k), b = interp(t, y, x + dt * k);
        g[i] = fin(a) && fin(b) ? Math.abs(b - a) : 0;
      }
      const m = mean(g), s = sd(g) || 1;
      for (let i = 0; i < N; i++) g[i] = g[i] ? (g[i] - m) / s : 0;
      return g;
    };
    const gv = env(tv, V), gm = env(tm, M);
    const ar = Float64Array.from(gv), ai = new Float64Array(N), br = Float64Array.from(gm), bi = new Float64Array(N);
    fft(ar, ai); fft(br, bi);
    // corr[k] = Σ gv[i + k] gm[i]: conj(B)·A, inverse by conj trick
    const cr = new Float64Array(N), ci = new Float64Array(N);
    for (let k = 0; k < N; k++) { cr[k] = ar[k] * br[k] + ai[k] * bi[k]; ci[k] = -(ai[k] * br[k] - ar[k] * bi[k]); }
    fft(cr, ci);
    let best = 0, bv = -Infinity;
    const L = Math.round(maxLag / dt);
    for (let lag = -L; lag <= L; lag++) { const v = cr[(lag + N) % N] / N; if (v > bv) { bv = v; best = lag; } }
    const norm = Math.sqrt(sumsq(gv) * sumsq(gm)) || 1;
    return { shift: best * dt, corr: bv / norm, dt };
  }

  /* finer shift from the onsets: for each load change (time on the log's clock + shift), where the voltage first leaves
     its own baseline (4 σ for 3 points in a row) within ± span s. The response starts with the load change, so the
     median difference corrects the shift. */
  function refineShift(tv, V, onsets, shift, span = 2) {
    const d = [];
    for (const ts0 of onsets) {
      const ts = ts0 + shift;
      const a = idxAtOf(tv, ts - span - 5), b = idxAtOf(tv, ts - span), c = idxAtOf(tv, ts + span);
      if (b - a < 8 || c <= b) continue;
      const xs = [], ys = [];
      for (let i = a; i < b; i++) if (fin(V[i])) { xs.push(tv[i] - tv[b]); ys.push(V[i]); }
      const L = lsq([xs.map(() => 1), xs], ys);
      if (!L) continue;
      const res = ys.map((y, k) => y - L.p[0] - L.p[1] * xs[k]), sg = sd(res);
      if (!(sg > 0)) continue;
      let run = 0, at = NaN;
      for (let i = b; i <= c; i++) {
        const dv = V[i] - (L.p[0] + L.p[1] * (tv[i] - tv[b]));
        if (Math.abs(dv) > 4 * sg) { run++; if (run === 1) at = tv[i - 1 >= 0 ? i - 1 : i]; if (run >= 3) break; } else { run = 0; at = NaN; }
      }
      if (run >= 3 && fin(at)) d.push(at - ts);
    }
    if (!d.length) return { shift, n: 0 };
    const m = median(d);
    return { shift: shift + m, n: d.length, spread: quantile(d.map(v => Math.abs(v - m)), 0.5) };
  }

  /* ---------- impedance: time scales from a circuit fit ---------- */
  /* C of a CPE in a Brug or Hsu–Mansfeld sense: C = Q^(1/n) R^((1−n)/n) */
  const cpeC = (Q, n, R) => (fin(Q) && fin(n) && R > 0 ? Math.pow(Q, 1 / n) * Math.pow(R, (1 - n) / n) : NaN);
  /* roles: { Rb, Rp, Q (a CPE or C name) }, P: fitted values (Memb.fitCustom keys: R1, R2, CPE1.Q, CPE1.n, C1 …) */
  function eisTimes(P, roles, geo = {}) {
    const Rb = roles.Rb ? P[roles.Rb] : NaN, Rp = roles.Rp ? P[roles.Rp] : NaN;
    let Q = NaN, n = 1;
    if (roles.Q) { if (/^C\d/.test(roles.Q)) { Q = P[roles.Q]; n = 1; } else { Q = P[`${roles.Q}.Q`]; n = P[`${roles.Q}.n`]; } }
    const out = { Rb, Rp, Q, n };
    // interface: Hsu–Mansfeld with R_p; blocking (no R_p): Brug with R_b
    out.Cint = fin(Rp) ? cpeC(Q, n, Rp) : NaN;
    out.tauInt = fin(Rp) && fin(Q) ? Math.pow(Rp * Q, 1 / n) : NaN;
    const Rpar = fin(Rp) ? 1 / (1 / Rb + 1 / Rp) : Rb;
    out.Cdl = cpeC(Q, n, Rpar);
    out.tauCell = Rb * out.Cdl;
    if (geo.k > 0 && Rb > 0) out.sigma = geo.k / Rb;                                // S/cm with the cell constant in cm⁻¹
    else if (geo.L > 0 && geo.A > 0 && Rb > 0) out.sigma = geo.L / (Rb * geo.A);   // S/cm with L in cm and A in cm²
    if (geo.Rin > 0) out.tauMeas = geo.Rin * (fin(out.Cdl) ? out.Cdl : out.Cint);
    return out;
  }

  /* ---------- physical reading of the time constants (orders of magnitude) ---------- */
  /* L: thickness (m), ell: drainage length (m); returns apparent diffusivities (m² s⁻¹) */
  function apparent(taur, taud, L, ell) {
    return {
      Dpor: ell > 0 && taur > 0 ? ell * ell / taur : NaN,                    // poroelastic: τ ≈ ℓ²/D_p
      Dion: L > 0 && taud > 0 ? L * L / (Math.PI * Math.PI * taud) : NaN,    // diffusion across the thickness: τ = L²/(π²D)
      Dpor2: L > 0 && taur > 0 ? L * L / taur : NaN,
    };
  }

  /* ===================== the electrode/gel interface and the transport of the ions =====================
     Units: lengths in cm, areas in cm², concentrations in mol cm⁻³, currents in A, current densities in A cm⁻²,
     rate constants in cm s⁻¹, diffusion coefficients in cm² s⁻¹ (m² s⁻¹ = 10⁻⁴ × cm² s⁻¹). */
  const FC = 96485.332, RG = 8.314462618;
  const linFit = (xs, ys) => {
    const n = xs.length;
    if (n < 2) return null;
    let mx = 0, my = 0;
    for (let i = 0; i < n; i++) { mx += xs[i]; my += ys[i]; }
    mx /= n; my /= n;
    let sxx = 0, sxy = 0, syy = 0;
    for (let i = 0; i < n; i++) { const dx = xs[i] - mx, dy = ys[i] - my; sxx += dx * dx; sxy += dx * dy; syy += dy * dy; }
    if (!(sxx > 0)) return null;
    const m = sxy / sxx, c = my - m * mx;
    let ss = 0;
    for (let i = 0; i < n; i++) ss += (ys[i] - m * xs[i] - c) ** 2;
    return { m, c, r2: syy > 0 ? 1 - ss / syy : 1, n, se: n > 2 ? Math.sqrt(ss / (n - 2) / sxx) : NaN };
  };
  const linOrigin = (xs, ys) => {
    let sxy = 0, sxx = 0, syy = 0;
    for (let i = 0; i < xs.length; i++) { sxy += xs[i] * ys[i]; sxx += xs[i] * xs[i]; syy += ys[i] * ys[i]; }
    if (!(sxx > 0)) return null;
    const m = sxy / sxx;
    let ss = 0;
    for (let i = 0; i < xs.length; i++) ss += (ys[i] - m * xs[i]) ** 2;
    return { m, r2: syy > 0 ? 1 - ss / syy : 1, n: xs.length, se: xs.length > 1 ? Math.sqrt(ss / (xs.length - 1) / sxx) : NaN };
  };

  /* one interface of a symmetric two-electrode cell from an impedance fit: the cell holds two identical interfaces in
     series, so each electrode has R_p/2 and twice the cell's capacitance.
     P: fitted values; roles { Rb, Rp, Q }; leaves [{ name, k }] of the circuit;
     o: { Ae (cm²), k (cell constant, cm⁻¹), n, c (mol cm⁻³, the electroactive species), T (K), couple 'metal'|'redox',
          half (cm, half the electrode spacing), fmin (Hz, lowest frequency measured), Rin (Ω) } */
  function interfaceOf(P, roles, leaves, o = {}) {
    const tm = eisTimes(P, roles, { k: o.k, Rin: o.Rin });
    const T = o.T || 298.15, RT = RG * T, n = o.n || 1, Ae = o.Ae > 0 ? o.Ae : NaN, c = o.c > 0 ? o.c : NaN;
    const out = { ...tm, Ae, n, T };
    const blocking = !(tm.Rp > 0);
    out.blocking = blocking;
    out.Ccell = blocking ? tm.Cdl : tm.Cint;               // F, the cell (two interfaces in series)
    out.Ce = 2 * out.Ccell;                                 // F, one electrode
    out.CdlA = out.Ce / Ae;                                 // F cm⁻², one electrode
    out.Rct = blocking ? NaN : tm.Rp / 2;                   // Ω, one electrode
    out.rct = out.Rct * Ae;                                 // Ω cm²
    out.tauCt = out.Rct * out.Ce;                           // s (= R_p C of the cell)
    out.j0 = RT / (n * FC * out.rct);                       // A cm⁻²
    out.k0 = out.j0 / (n * FC * c);                         // cm s⁻¹, with c_O = c_R = c (or the ion and its metal)
    // how much of the arc the spectrum shows: ωτ at the lowest frequency (1: the top of the arc)
    out.wtMin = !blocking && o.fmin > 0 ? 2 * Math.PI * o.fmin * tm.tauInt : NaN;
    out.extrap = out.wtMin > 1;                             // the top of the arc is not reached: R_p is extrapolated
    // Warburg elements: semi-infinite σ_W → D with c; finite (Wo, Ws) τ = δ²/D with δ = half the electrode spacing
    out.W = [];
    let zW = 0;
    for (const l of leaves || []) {
      if (l.k === 'W') {
        const sig = P[l.name] / 2;                          // Ω s^−½, one electrode
        const D = c > 0 && Ae > 0 && sig > 0 ? (o.couple === 'redox' ? Math.SQRT2 * RT / (n * n * FC * FC * Ae * c * sig) : RT / (Math.SQRT2 * n * n * FC * FC * Ae * c * sig)) ** 2 : NaN;
        out.W.push({ name: l.name, kind: 'W', sigma: sig, D });
        if (o.fmin > 0) zW = Math.max(zW, P[l.name] * Math.SQRT2 / Math.sqrt(2 * Math.PI * o.fmin));
      }
      if (l.k === 'Wo' || l.k === 'Ws') {
        const tau = P[`${l.name}.τ`], R = P[`${l.name}.R`];
        out.W.push({ name: l.name, kind: l.k, tau, R: R / 2, D: o.half > 0 && tau > 0 ? o.half * o.half / tau : NaN });
        zW = Math.max(zW, R);
      }
    }
    out.zW = zW;
    out.Dw = median(out.W.map(w => w.D).filter(fin));
    // the nature of the interface
    let cls;
    if (blocking) cls = 'blocking';
    else if (out.extrap && !(zW > 0)) cls = 'nearly';
    else if (zW > 0 && zW > tm.Rp) cls = 'diffusion';
    else if (!fin(out.j0)) cls = 'unknown';
    else if (out.j0 < 1e-6) cls = 'slow';
    else if (out.j0 < 1e-3) cls = 'quasi';
    else cls = 'fast';
    out.cls = cls;
    return out;
  }

  /* the two ionic diffusivities from an ambipolar D (a bulk relaxation) and the Nernst–Einstein sum (conductivity):
     D₊ + D₋ = σRT/(F² c x) (x: ionicity, the measured over the Nernst–Einstein conductivity), D_amb = 2D₊D₋/(D₊ + D₋).
     sigma in S cm⁻¹, cSalt in mol cm⁻³ → cm² s⁻¹. Which root belongs to which ion is not known from these two numbers. */
  function ionPair(Damb, sigma, cSalt, ionicity, T) {
    const sum = sigma > 0 && cSalt > 0 ? sigma * RG * (T || 298.15) / (FC * FC * cSalt * (ionicity > 0 ? ionicity : 1)) : NaN;
    const out = { sum, Damb };
    if (!(sum > 0) || !(Damb > 0)) return out;
    const disc = sum * sum - 2 * Damb * sum;              // (D₊ − D₋)² = sum² − 4 D₊D₋, D₊D₋ = D_amb sum / 2
    if (disc < 0) { out.error = 'too fast'; return out; }
    const r = Math.sqrt(disc);
    out.Dhi = (sum + r) / 2; out.Dlo = (sum - r) / 2;
    out.tHi = out.Dhi / sum; out.tLo = out.Dlo / sum;
    return out;
  }

  /* Butler–Volmer with mass transport, current density i (anodic positive) at overpotential η (V):
     i = i0 [(1 − i/i_la) e^((1−α) n f η) − (1 + i/i_lc) e^(−α n f η)]  (i_la, i_lc: anodic and cathodic limiting current
     densities, Infinity when none), solved for i. p: { i0, alpha, nf, ila, ilc } */
  function bvI(eta, p) {
    const a = Math.exp(Math.min(690, (1 - p.alpha) * p.nf * eta)), b = Math.exp(Math.min(690, -p.alpha * p.nf * eta));
    const la = fin(p.ila) && p.ila > 0 ? p.i0 * a / p.ila : 0, lc = fin(p.ilc) && p.ilc > 0 ? p.i0 * b / p.ilc : 0;
    return p.i0 * (a - b) / (1 + la + lc);
  }
  /* di/dη of bvI */
  function bvDI(eta, p) {
    const ka = (1 - p.alpha) * p.nf, kc = p.alpha * p.nf;
    const a = Math.exp(Math.min(690, ka * eta)), b = Math.exp(Math.min(690, -kc * eta));
    const la = fin(p.ila) && p.ila > 0 ? p.i0 * a / p.ila : 0, lc = fin(p.ilc) && p.ilc > 0 ? p.i0 * b / p.ilc : 0;
    const den = 1 + la + lc;
    return p.i0 * ((a * ka + b * kc) * den - (a - b) * (la * ka - lc * kc)) / (den * den);
  }
  /* η at current density i (the inverse; i(η) increases): ±Infinity beyond a limiting current. Safeguarded Newton. */
  function bvEta(i, p) {
    if (i === 0) return 0;
    if (!fin(i)) return NaN;
    if (fin(p.ila) && i >= p.ila) return Infinity;
    if (fin(p.ilc) && -i >= p.ilc) return -Infinity;
    let eta = Math.asinh(i / (2 * p.i0)) / (0.5 * p.nf);
    let lo = i > 0 ? 0 : -Infinity, hi = i > 0 ? Infinity : 0;
    // bracket: walk out from the guess until the current passes i
    let step = Math.max(1e-3, Math.abs(eta));
    if (i > 0) { let x = Math.max(eta, 1e-6); for (let k = 0; k < 200 && bvI(x, p) < i; k++) { lo = x; x += step; step *= 2; } hi = x; }
    else { let x = Math.min(eta, -1e-6); for (let k = 0; k < 200 && bvI(x, p) > i; k++) { hi = x; x -= step; step *= 2; } lo = x; }
    eta = Math.min(hi, Math.max(lo, eta));
    for (let it = 0; it < 100; it++) {
      const f = bvI(eta, p) - i;
      if (f < 0) lo = eta; else hi = eta;
      const d = bvDI(eta, p);
      let en = eta - f / d;
      if (!fin(en) || en <= lo || en >= hi) en = 0.5 * (lo + hi);
      if (Math.abs(en - eta) < 1e-13 + 1e-12 * Math.abs(eta)) return en;
      eta = en;
    }
    return eta;
  }
  /* the voltage of the cell at current I (A): symmetric two-electrode (anode +i, cathode −i, U = IR + η(i) − η(−i)) or
     three-electrode (E = E_eq + η(i) + I R_u). p: { cfg 'sym'|'three', Ae, R, Eeq, i0, alpha, nf, ila, ilc } */
  function cellU(I, p) {
    const i = I / p.Ae;
    if (p.cfg === 'three') return (p.Eeq || 0) + bvEta(i, p) + I * p.R;
    return I * p.R + bvEta(i, p) - bvEta(-i, p);
  }
  /* U and dU/dI together */
  function cellUD(I, p) {
    const i = I / p.Ae, ea = bvEta(i, p), da = 1 / bvDI(ea, p);
    if (p.cfg === 'three') return [(p.Eeq || 0) + ea + I * p.R, p.R + da / p.Ae];
    const ec = bvEta(-i, p);
    return [I * p.R + ea - ec, p.R + (da + 1 / bvDI(ec, p)) / p.Ae];
  }
  /* the current at voltage U (the inverse of cellU, increasing): safeguarded Newton between the limiting currents */
  function cellI(U, p, guess) {
    const sym = p.cfg !== 'three';
    const m = Math.min(fin(p.ila) ? p.ila : Infinity, fin(p.ilc) ? p.ilc : Infinity) * p.Ae;
    let lo = sym ? -m : (fin(p.ilc) ? -p.ilc * p.Ae : -Infinity), hi = sym ? m : (fin(p.ila) ? p.ila * p.Ae : Infinity);
    lo = fin(lo) ? lo * (1 - 1e-12) : lo; hi = fin(hi) ? hi * (1 - 1e-12) : hi;
    const g = I => cellU(I, p) - U;
    // a first guess from the linear response, then a finite bracket
    const Rlin = p.R + (sym ? 2 : 1) / (p.nf * p.i0 * p.Ae);
    let I = fin(guess) ? guess : (U - (sym ? 0 : p.Eeq || 0)) / Rlin;
    if (fin(lo) && I <= lo) I = 0.5 * lo; if (fin(hi) && I >= hi) I = 0.5 * hi;
    if (!fin(lo)) { let x = Math.min(I, -1e-15), st = Math.max(1e-15, Math.abs(x)); for (let k = 0; k < 400 && g(x) > 0; k++) { x -= st; st *= 2; } lo = x; }
    if (!fin(hi)) { let x = Math.max(I, 1e-15), st = Math.max(1e-15, Math.abs(x)); for (let k = 0; k < 400 && g(x) < 0; k++) { x += st; st *= 2; } hi = x; }
    if (g(lo) > 0) return lo;
    if (g(hi) < 0) return hi;
    I = Math.min(hi, Math.max(lo, I));
    for (let it = 0; it < 100; it++) {
      const ud = cellUD(I, p), f = ud[0] - U;
      if (f < 0) lo = I; else hi = I;
      let In = I - f / ud[1];
      if (!fin(In) || In <= lo || In >= hi) In = 0.5 * (lo + hi);
      if (Math.abs(In - I) < 1e-15 + 1e-11 * Math.abs(I)) return In;
      I = In;
    }
    return I;
  }
  /* fit of a polarisation curve (cell voltage U in V, current I in A).
     o: { cfg 'sym'|'three', Ae (cm²), n, T (K), R (Ω, fixed; NaN to fit), lim (bool: fit a limiting current),
          couple 'metal'|'redox' (metal: the dissolution of the electrode is never limited), alpha (fixed or NaN), Eeq } */
  function fitPol(U0, I0, o = {}) {
    const T = o.T || 298.15, n = o.n || 1, nf = n * FC / (RG * T), Ae = o.Ae > 0 ? o.Ae : 1, sym = o.cfg !== 'three';
    const idx = [];
    for (let i = 0; i < U0.length; i++) if (fin(U0[i]) && fin(I0[i])) idx.push(i);
    if (idx.length < 8) return { error: 'at least 8 points with a voltage and a current are needed' };
    // at most 250 points, in the order of the voltage (each solution starts the next)
    idx.sort((a, b) => U0[a] - U0[b]);
    const st = Math.max(1, Math.floor(idx.length / 250));
    const use = idx.filter((_, k) => k % st === 0);
    const U = use.map(i => U0[i]), I = use.map(i => I0[i]);
    // the equilibrium (three-electrode): the voltage where the current changes sign
    let Eeq = fin(o.Eeq) ? o.Eeq : 0;
    if (!sym && !fin(o.Eeq)) {
      const ord = U.map((u, k) => k).sort((a, b) => U[a] - U[b]);
      for (let k = 1; k < ord.length; k++) { const a = ord[k - 1], b = ord[k]; if (I[a] <= 0 && I[b] >= 0 && I[b] !== I[a]) { Eeq = U[a] + (U[b] - U[a]) * (0 - I[a]) / (I[b] - I[a]); break; } }
    }
    const x = U.map(u => u - (sym ? 0 : Eeq));
    const Imax = Math.max(...I.map(Math.abs));
    if (!(Imax > 0)) return { error: 'the current is zero' };
    // low-field slope: the polarisation resistance R_pol = dU/dI near zero current
    const span = Math.max(...x.map(Math.abs));
    let near = x.map((v, k) => k).filter(k => Math.abs(x[k]) < Math.max(0.01, 0.1 * span));
    if (near.length < 4) near = x.map((v, k) => k).sort((a, b) => Math.abs(x[a]) - Math.abs(x[b])).slice(0, Math.min(8, x.length));
    const lf = linFit(near.map(k => I[k]), near.map(k => x[k]));
    const Rpol = lf && lf.m > 0 ? lf.m : span / Imax;
    const Rfix = fin(o.R) && o.R >= 0 ? o.R : NaN;
    const RT = RG * T;
    const rct0 = Math.max(Rpol - (fin(Rfix) ? Rfix : 0), Rpol * 0.05) / (sym ? 2 : 1);
    const i00 = RT / (n * FC * rct0 * Ae);
    const fitA = !fin(o.alpha), fitR = !fin(Rfix), fitL = !!o.lim;
    const metal = o.couple !== 'redox';
    const unpack = q => {
      let k = 0;
      const i0 = Math.pow(10, q[k++]);
      const alpha = fitA ? (sym ? 0.02 + 0.48 / (1 + Math.exp(-q[k++])) : 0.02 + 0.96 / (1 + Math.exp(-q[k++]))) : o.alpha;
      const R = fitR ? Math.abs(q[k++]) : Rfix;
      const il = fitL ? Math.pow(10, q[k++]) : Infinity;
      return { cfg: sym ? 'sym' : 'three', Ae, R, Eeq, i0, alpha, nf, ila: metal ? Infinity : il, ilc: il };
    };
    // the residual in current at each measured voltage, against a noise of 0.5 % plus 0.1 % of the largest current
    const sI = I.map(i => 0.005 * Math.abs(i) + 0.001 * Imax);
    const resid = q => {
      const p = unpack(q), out = new Array(U.length);
      let prev = NaN;
      for (let k = 0; k < U.length; k++) { const im = cellI(U[k], p, prev); prev = im; out[k] = fin(im) ? (im - I[k]) / sI[k] : 1e6; }
      return out;
    };
    let best = null;
    const starts = fitA ? (sym ? [0.4, 0.15] : [0.5, 0.3, 0.7]) : [o.alpha];
    for (const a0 of starts) {
      for (const r0 of fitR ? [Rpol * 0.02, Rpol * 0.3] : [Rfix]) {
        const q0 = [Math.log10(i00)];
        if (fitA) { const u = sym ? (a0 - 0.02) / 0.48 : (a0 - 0.02) / 0.96; q0.push(Math.log(Math.min(0.999, Math.max(1e-3, u)) / (1 - Math.min(0.999, Math.max(1e-3, u))))); }
        if (fitR) q0.push(r0);
        if (fitL) q0.push(Math.log10(Imax / Ae * 1.6));
        const r = lm(resid, q0, { iters: 150 });
        if (fin(r.ssr) && (!best || r.ssr < best.ssr)) best = r;
      }
    }
    if (!best) return { error: 'the fit failed' };
    const p = unpack(best.p);
    // standard errors of i0 and α from the covariance of the fitted variables
    const se = {};
    if (best.cov) {
      let k = 0;
      se.logi0 = Math.sqrt(Math.abs(best.cov[k][k])); k++;
      if (fitA) { const s = Math.sqrt(Math.abs(best.cov[k][k])), u = 1 / (1 + Math.exp(-best.p[k])); se.alpha = s * (sym ? 0.48 : 0.96) * u * (1 - u); k++; }
      if (fitR) { se.R = Math.sqrt(Math.abs(best.cov[k][k])); k++; }
      if (fitL) { se.logil = Math.sqrt(Math.abs(best.cov[k][k])); k++; }
    }
    // goodness of fit on the current: the model current at each measured voltage
    let ss = 0, st2 = 0;
    const mu = I.reduce((a, b) => a + b, 0) / I.length;
    for (let k = 0; k < U.length; k++) { const im = cellI(U[k], p); ss += (im - I[k]) ** 2; st2 += (I[k] - mu) ** 2; }
    const ab = p.alpha * (1 - p.alpha);
    return {
      p, j0: p.i0, alpha: p.alpha, R: p.R, il: fitL ? p.ilc : NaN, Eeq: p.Eeq, se, Rpol, r2: st2 > 0 ? 1 - ss / st2 : NaN, rmse: Math.sqrt(ss / U.length), n: U.length,
      // Tafel slopes (V per decade): anodic 2.303/((1−α)nf), cathodic 2.303/(αnf); a symmetric cell sees their sum
      ba: Math.LN10 / ((1 - p.alpha) * nf), bc: Math.LN10 / (p.alpha * nf), bsym: Math.LN10 / (ab * nf),
      sym, fitA, fitR, fitL, U: (I2 => cellU(I2, p)), I: (U2 => cellI(U2, p)),
    };
  }
  /* D from the limiting current density of a symmetric cell: a linear profile across the spacing ℓ, from 0 at one
     electrode to 2c at the other, i_l = 2nFDc/ℓ. Without supporting electrolyte, migration can raise i_l up to twice. */
  const dFromLimit = (il, ell, n, c) => (il > 0 && ell > 0 && c > 0 ? il * ell / (2 * (n || 1) * FC * c) : NaN);

  /* ---------- cyclic voltammetry ---------- */
  /* monotone sweeps between turning points (hysteresis 2 % of the window): [{ a, b, dir }] */
  function sweepsOf(E) {
    const n = E.length, out = [];
    if (n < 10) return out;
    let lo = Infinity, hi = -Infinity;
    for (const e of E) { if (e < lo) lo = e; if (e > hi) hi = e; }
    const h = 0.02 * (hi - lo);
    if (!(h > 0)) return out;
    let a = 0, dir = 0, ext = 0;
    for (let k = 1; k < n; k++) {
      if (!dir) { if (Math.abs(E[k] - E[0]) > h) { dir = Math.sign(E[k] - E[0]); ext = k; } continue; }
      if ((E[k] - E[ext]) * dir >= 0) ext = k;
      else if (Math.abs(E[ext] - E[k]) > h) { out.push({ a, b: ext, dir }); a = ext; dir = -dir; ext = k; }
    }
    if (dir) out.push({ a, b: n - 1, dir });
    return out.filter(s => s.b - s.a >= 8);
  }
  /* the peak on one sweep: baseline a straight line through the first `frac` of the sweep (the capacitive current),
     sgn = +1 for the positive-going sweep (anodic peak), −1 for the negative-going one */
  function sweepPeak(E, I, s, frac = 0.12) {
    // (the first 2 % are left out: the turn of the sweep, where the current is still settling)
    const n = s.b - s.a + 1, nb = Math.max(4, Math.round(n * frac)), k0 = Math.min(Math.round(n * 0.02), nb - 4);
    const xs = [], ys = [];
    for (let k = Math.max(0, k0); k < nb; k++) { xs.push(E[s.a + k]); ys.push(I[s.a + k]); }
    const bl = linFit(xs, ys) || { m: 0, c: ys[0] };
    const y = k => s.dir * (I[k] - (bl.m * E[k] + bl.c));
    let best = -1, bv = -Infinity;
    for (let k = s.a; k <= s.b; k++) { const v = y(k); if (v > bv) { bv = v; best = k; } }
    const edge = Math.max(2, Math.round(n * 0.01));
    if (best < s.a + edge || best > s.b - edge || !(bv > 0)) return { valid: false, base: bl };
    // the potential: the extremum of the measured current near the corrected maximum, refined by a parabola
    let kr = best;
    const span = Math.max(3, Math.round(n * 0.03));
    for (let k = Math.max(s.a + 1, best - span); k <= Math.min(s.b - 1, best + span); k++) if (s.dir * I[k] > s.dir * I[kr]) kr = k;
    if (kr === Math.max(s.a + 1, best - span) || kr === Math.min(s.b - 1, best + span)) kr = best;
    // a parabola through the points within ±15 mV of the top (at least 3 on each side) averages the noise out
    let Ep = E[kr], top = I[kr];
    const ws = [];
    for (let k = s.a; k <= s.b; k++) if (Math.abs(E[k] - E[kr]) <= 0.015 || Math.abs(k - kr) <= 3) ws.push(k);
    if (ws.length >= 5) {
      const xs = ws.map(k => E[k] - E[kr]), X = [ws.map(() => 1), xs, xs.map(x => x * x)];
      const f = lsq(X, ws.map(k => s.dir * I[k]));
      if (f && f.p[2] < 0) { const xv = -f.p[1] / (2 * f.p[2]); if (Math.abs(xv) <= Math.max(...xs.map(Math.abs))) { Ep = E[kr] + xv; top = s.dir * (f.p[0] + f.p[1] * xv + f.p[2] * xv * xv); } }
    }
    return { valid: true, k: kr, E: Ep, ip: Math.abs(s.dir * (top - (bl.m * Ep + bl.c))), i0: top, base: bl };
  }
  /* the anodic and cathodic peaks of the last complete cycle */
  function cvPeaks(E, I) {
    const sw = sweepsOf(E);
    if (sw.length < 2) return { valid: false, why: 'one sweep only: a cycle (forward and back) is needed', sweeps: sw };
    // the last positive-going sweep and its neighbour going down
    let ia = -1;
    for (let k = sw.length - 1; k >= 0; k--) if (sw[k].dir > 0 && (sw[k + 1] && sw[k + 1].dir < 0 || sw[k - 1] && sw[k - 1].dir < 0)) { ia = k; break; }
    if (ia < 0) return { valid: false, why: 'no pair of sweeps', sweeps: sw };
    const ic = sw[ia + 1] && sw[ia + 1].dir < 0 ? ia + 1 : ia - 1;
    const pa = sweepPeak(E, I, sw[ia]), pc = sweepPeak(E, I, sw[ic]);
    const out = { sweeps: sw, sa: sw[ia], sc: sw[ic], pa, pc, fwd: ic > ia ? 1 : -1 };
    if (!pa.valid || !pc.valid) return { ...out, valid: false, why: !pa.valid ? 'no oxidation peak on the positive-going sweep' : 'no reduction peak on the negative-going sweep' };
    return { ...out, valid: true, Epa: pa.E, Epc: pc.E, ipa: pa.ip, ipc: pc.ip, ia0: pa.i0, ic0: pc.i0 };
  }
  /* Nicholson ψ from n·ΔEp (mV at 25 °C), Lavagnini et al. 2004, valid 61 < X ≤ 212 mV (kept for reference) */
  const psiOf = X => (-0.6288 + 0.0021 * X) / (1 - 0.017 * X);
  /* working curves computed with simCV (α = 0.5, switching far beyond the peaks): [log10 Λ, ip/ip_rev, n·ΔEp (mV, 25 °C)],
     Λ = k⁰/(D n f v)^½ (Matsuda and Ayabe; Nicholson's ψ = Λ/√π). They reproduce Nicholson's table (ψ = 0.5 → 105 mV,
     ψ = 0.1 → 212 mV, within the 1 mV of the peak reading) and the irreversible limits (ip/ip_rev = 0.4958 √α/0.4463, ΔEp + 59 mV per decade of v). */
  const WC = [[-2, 0.7859, 512.6], [-1.75, 0.7863, 453.2], [-1.5, 0.7876, 393.6], [-1.25, 0.7906, 334.2], [-1, 0.7978, 275.5], [-0.75, 0.8128, 219.1], [-0.5, 0.8389, 168.9],
    [-0.25, 0.8746, 129.1], [0, 0.912, 101.4], [0.25, 0.9433, 83.8], [0.5, 0.9656, 73.1], [0.75, 0.9799, 66.8], [1, 0.9885, 63.2], [1.25, 0.9936, 61.2], [1.5, 0.9965, 60], [1.75, 0.9982, 59.4], [2, 0.9991, 59]];
  /* log10 Λ from n·ΔEp (mV at 25 °C): Infinity when reversible (below 58 mV) */
  function logLambdaOfX(X) {
    if (!fin(X)) return NaN;
    if (X <= 59) return Infinity;
    if (X >= WC[0][2]) return WC[0][0] + (X - WC[0][2]) * (WC[1][0] - WC[0][0]) / (WC[1][2] - WC[0][2]);     // irreversible: −1 decade of Λ per 59.5 mV
    for (let k = 1; k < WC.length; k++) if (X >= WC[k][2]) { const a = WC[k - 1], b = WC[k]; return a[0] + (b[0] - a[0]) * (X - a[2]) / (b[2] - a[2]); }
    return WC[WC.length - 1][0];
  }
  /* ip/ip_rev at Λ (α = 0.5 computed; other α scaled to the irreversible limit 0.4958 √α/0.4463, with α the transfer
     coefficient of the peak's direction) */
  function ipRatio(L, alpha) {
    const lg = Math.log10(L);
    let K;
    if (!fin(lg) || lg >= WC[WC.length - 1][0]) K = lg === -Infinity ? WC[0][1] : WC[WC.length - 1][1] + (1 - WC[WC.length - 1][1]) * Math.min(1, Math.max(0, (lg - 2) / 1));
    else if (lg <= WC[0][0]) K = WC[0][1];
    else for (let k = 1; k < WC.length; k++) if (lg <= WC[k][0]) { const a = WC[k - 1], b = WC[k]; K = a[1] + (b[1] - a[1]) * (lg - a[0]) / (b[0] - a[0]); break; }
    const a = fin(alpha) ? alpha : 0.5, kIrr = 0.4958 * Math.sqrt(a) / 0.4463, k05 = 0.4958 * Math.SQRT1_2 / 0.4463;
    return 1 - (1 - K) * (1 - kIrr) / (1 - k05);
  }
  /* k⁰ from the separation of two totally irreversible peaks (Klingler–Kochi, exact for any α; Bard & Faulkner 6.3.11) */
  function k0Irrev(D, alpha, n, f, v, dEp) {
    const a = alpha, b = 1 - alpha, x = n * f;
    return Math.exp(0.780 + 0.5 * Math.log(D) - a * b * x * dEp + (b / 2) * Math.log(a * x * v) + (a / 2) * Math.log(b * x * v));
  }
  /* peaks at several scan rates → D (Randles–Ševčík with the kinetic correction of Matsuda and Ayabe) and k⁰
     (the working curve of ΔEp, Nicholson's method extended to irreversible peaks; Klingler–Kochi when α ≠ 0.5).
     pts: [{ v (V s⁻¹), Epa, Epc (V), ipa, ipc (A, magnitudes), ia0, ic0 (A, signed totals), fwd (+1: oxidation first) }]
     o: { n, A (cm²), c (mol cm⁻³), T (K), Ru (Ω), cfg 'three'|'sym', alpha (fixed or NaN), D (cm² s⁻¹, fixed or NaN) } */
  function cvAnalyze(pts0, o = {}) {
    const T = o.T || 298.15, n = o.n || 1, f = FC / (RG * T), Ru = o.Ru > 0 ? o.Ru : 0, sym = o.cfg === 'sym';
    const pts = pts0.filter(p => fin(p.v) && p.v > 0 && fin(p.Epa) && fin(p.Epc)).map(p => {
      // ohmic drop with the total current at each peak; a symmetric cell splits the rest over its two interfaces
      let Epa = p.Epa - (fin(p.ia0) ? p.ia0 : p.ipa) * Ru, Epc = p.Epc - (fin(p.ic0) ? p.ic0 : -p.ipc) * Ru, v = p.v;
      if (sym) { Epa /= 2; Epc /= 2; v /= 2; }
      const dEp = Epa - Epc, X = n * dEp * 1000 * 298.15 / T;
      return { ...p, EpaC: Epa, EpcC: Epc, vE: v, dEp, X, ifwd: p.fwd > 0 ? p.ipa : p.ipc, irev: p.fwd > 0 ? p.ipc : p.ipa, regime: X <= 63 ? 'rev' : X <= 212 ? 'quasi' : 'irrev', lgL: logLambdaOfX(X) };
    }).sort((a, b) => a.v - b.v);
    const out = { pts, n, T, f, sym, warnings: [] };
    if (pts.length < 2) { out.error = 'peaks at two scan rates at least are needed'; return out; }
    if (pts.some(p => p.dEp < -0.005)) out.warnings.push('order');
    out.b = (fit => (fit ? fit.m : NaN))(linFit(pts.map(p => Math.log10(p.vE)), pts.map(p => Math.log10(p.ifwd))));   // ip ∝ v^b
    // α: from the shift of the irreversible peaks with log v, |dEp/dlog v| = 2.303/(2 αn f); only well into the
    // irreversible regime (n·ΔEp above 250 mV, where the shift has reached its limiting slope) and at three scan rates
    const irr = pts.filter(p => p.X > 250);
    let alpha = fin(o.alpha) && o.alpha > 0 && o.alpha < 1 ? o.alpha : NaN, alphaHow = fin(alpha) ? 'typed' : '';
    if (!fin(alpha) && irr.length >= 3) {
      const sa = linFit(irr.map(p => Math.log10(p.vE)), irr.map(p => p.EpaC)), sc = linFit(irr.map(p => Math.log10(p.vE)), irr.map(p => p.EpcC));
      const an = sc && sc.m < 0 ? Math.LN10 / (2 * f * -sc.m) : NaN, bn = sa && sa.m > 0 ? Math.LN10 / (2 * f * sa.m) : NaN;
      if (fin(an) && fin(bn)) alpha = an / (an + bn); else if (fin(an) && an / n < 1) alpha = an / n; else if (fin(bn) && bn / n < 1) alpha = 1 - bn / n;
      if (fin(alpha)) { alpha = Math.min(0.9, Math.max(0.1, alpha)); alphaHow = 'peak shifts'; }
      out.an = an; out.bn = bn;
    }
    if (!fin(alpha)) { alpha = 0.5; alphaHow = 'assumed'; }
    out.alpha = alpha; out.alphaHow = alphaHow;
    const haveAC = o.A > 0 && o.c > 0, Dfix = fin(o.D) && o.D > 0 ? o.D : NaN;
    const RS = haveAC ? 0.4463 * n * FC * o.A * o.c * Math.sqrt(n * f) : NaN;       // ip_rev = RS (vD)^½
    const sv = pts.map(p => Math.sqrt(p.vE));
    // k⁰ at every scan rate for a given D
    const kAt = D => {
      pts.forEach(p => {
        p.k0 = NaN; p.k0min = NaN; p.eq = '';
        const s = Math.sqrt(D * n * f * p.vE);
        if (!fin(s)) return;
        if (p.X > 212 && Math.abs(alpha - 0.5) > 0.05) { p.k0 = k0Irrev(D, alpha, n, f, p.vE, p.dEp); p.eq = 'Klingler–Kochi'; }
        else if (fin(p.lgL)) { p.k0 = Math.pow(10, p.lgL) * s; p.eq = p.X <= 212 ? 'Nicholson' : 'working curve'; p.psi = Math.pow(10, p.lgL) / Math.sqrt(Math.PI); p.x = 1 / s; }
        else { p.k0min = Math.pow(10, WC[WC.length - 1][0]) * s; p.eq = 'reversible'; }
      });
      const kin = pts.filter(p => fin(p.k0));
      if (kin.length >= 2) { const fit = linOrigin(kin.map(p => 1 / Math.sqrt(D * n * f * p.vE)), kin.map(p => p.k0 / Math.sqrt(D * n * f * p.vE))); return { k0: fit ? fit.m : median(kin.map(p => p.k0)), fit, nk: kin.length }; }
      if (kin.length === 1) return { k0: kin[0].k0, nk: 1 };
      return { k0: NaN, k0min: Math.max(...pts.map(p => p.k0min).filter(fin)), nk: 0 };
    };
    let D = Dfix, K = null, rs = null, iters = 0;
    if (!fin(D) && haveAC) {
      rs = linOrigin(sv, pts.map(p => p.ifwd));
      D = rs ? (rs.m / RS) ** 2 : NaN;
      // correct the peak currents for slow kinetics (Matsuda–Ayabe) with the k⁰ found, until D settles
      for (iters = 0; iters < 12 && fin(D); iters++) {
        K = kAt(D);
        // the forward peak is governed by the transfer coefficient of its own direction: 1 − α for an oxidation
        const ratio = pts.map(p => (fin(K.k0) ? ipRatio(K.k0 / Math.sqrt(D * n * f * p.vE), p.fwd > 0 ? 1 - alpha : alpha) : 1));
        rs = linOrigin(sv, pts.map((p, k) => p.ifwd / ratio[k]));
        const Dn = rs ? (rs.m / RS) ** 2 : NaN;
        pts.forEach((p, k) => { p.K = ratio[k]; });
        if (!fin(Dn)) break;
        const ch = Math.abs(Dn / D - 1);
        D = Dn;
        if (ch < 1e-4) break;
      }
    }
    out.rs = rs; out.Drs = fin(Dfix) ? NaN : D; out.Duse = D; out.Dhow = fin(Dfix) ? 'typed' : haveAC ? 'Randles–Ševčík, corrected for the kinetics' : '';
    K = fin(D) ? kAt(D) : { k0: NaN, nk: 0 };
    out.k0 = K.k0; out.k0min = K.k0min; out.k0fit = K.fit;
    const ks = pts.map(p => p.k0).filter(fin);
    out.k0how = !fin(D) ? '' : ks.length ? [...new Set(pts.filter(p => fin(p.k0)).map(p => p.eq))].join(', ') : 'lower bound';
    out.k0spread = ks.length >= 2 ? Math.max(...ks) / Math.min(...ks) : NaN;
    out.Lmin = Math.min(...pts.map(p => p.lgL).filter(fin)); out.Lmax = Math.max(...pts.map(p => p.lgL).filter(fin));
    return out;
  }
  /* a digital cyclic voltammogram (examples and tests): O + n e⁻ ⇌ R, only R at c at the start (the first sweep goes
     positive and oxidises it), semi-infinite diffusion with D_O = D_R, Butler–Volmer kinetics, uncompensated resistance
     and double-layer capacitance. Implicit finite volumes on an expanding grid; the ohmic drop is solved at each step.
     o: { E0, k0, alpha, n, D, c, A, Ru, Cdl (F cm⁻²), Ei, Ef (switching), v (V s⁻¹), T, cycles, dE } → { t, E, I } */
  function simCV(o) {
    const T = o.T || 298.15, n = o.n || 1, nf = n * FC / (RG * T), D = o.D, c = o.c, A = o.A || 1, Ru = o.Ru || 0, Cd = (o.Cdl || 0) * A;
    const v = o.v, dE = o.dE || 0.5e-3, dt = dE / v, span = Math.abs(o.Ef - o.Ei), cyc = o.cycles || 1;
    const nSteps = Math.round(2 * span * cyc / dE);
    const delta = Math.sqrt(D / (nf * v));
    const h0 = delta / 40, g = 1.07, xmax = 6 * Math.sqrt(D * nSteps * dt) + 10 * delta;
    const x = [0];
    while (x[x.length - 1] < xmax) x.push(x[x.length - 1] + h0 * Math.pow(g, x.length - 1));
    const M = x.length, cR = new Float64Array(M).fill(c);
    const Vn = new Float64Array(M), hh = new Float64Array(M);
    for (let j = 0; j < M - 1; j++) hh[j] = x[j + 1] - x[j];
    for (let j = 0; j < M; j++) Vn[j] = j === 0 ? hh[0] / 2 : j === M - 1 ? hh[M - 2] / 2 : (hh[j - 1] + hh[j]) / 2;
    const aa = new Float64Array(M), bb = new Float64Array(M), cc = new Float64Array(M), dd = new Float64Array(M), sol = new Float64Array(M);
    // one implicit step at the true potential Ex: the new profile in sol, returns the faradaic current (A)
    const step = Ex => {
      const kox = o.k0 * Math.exp((1 - o.alpha) * nf * (Ex - o.E0)), kred = o.k0 * Math.exp(-o.alpha * nf * (Ex - o.E0));
      for (let j = 0; j < M; j++) {
        if (j === M - 1) { aa[j] = 0; bb[j] = 1; cc[j] = 0; dd[j] = c; continue; }
        const left = j > 0 ? D / hh[j - 1] : 0, right = D / hh[j];
        aa[j] = -left; cc[j] = -right; bb[j] = Vn[j] / dt + left + right; dd[j] = Vn[j] / dt * cR[j];
        if (j === 0) { bb[j] += kox + kred; dd[j] += kred * c; }
      }
      // Thomas
      for (let j = 1; j < M; j++) { const m = aa[j] / bb[j - 1]; bb[j] -= m * cc[j - 1]; dd[j] -= m * dd[j - 1]; }
      sol[M - 1] = dd[M - 1] / bb[M - 1];
      for (let j = M - 2; j >= 0; j--) sol[j] = (dd[j] - cc[j] * sol[j + 1]) / bb[j];
      const J = kox * sol[0] - kred * (c - sol[0]);         // mol cm⁻² s⁻¹ of R oxidised
      return n * FC * A * J;
    };
    const tOut = [], EOut = [], IOut = [];
    let Ex = o.Ei, Eprev = o.Ei;
    const dir0 = Math.sign(o.Ef - o.Ei);
    for (let s = 1; s <= nSteps; s++) {
      const tt = s * dt, ph = (s * dE) % (2 * span), Eapp = o.Ei + dir0 * (ph <= span ? ph : 2 * span - ph);
      // solve Ex + (iF(Ex) + Cd (Ex − Eprev)/dt) Ru = Eapp by the secant method
      const g2 = e => e + (step(e) + Cd * (e - Eprev) / dt) * Ru - Eapp;
      let e0 = Ex, e1 = Ex + (Eapp - Ex) * 0.5 + 1e-6, g0 = g2(e0), g1 = g2(e1);
      if (Ru > 0) for (let it = 0; it < 30 && Math.abs(g1) > 1e-9; it++) { const e2 = e1 - g1 * (e1 - e0) / (g1 - g0); e0 = e1; g0 = g1; e1 = e2; g1 = g2(e1); }
      else e1 = Eapp;
      const iF = step(e1);
      cR.set(sol);
      const iTot = iF + Cd * (e1 - Eprev) / dt;
      Eprev = e1; Ex = e1;
      tOut.push(tt); EOut.push(Eapp); IOut.push(iTot);
    }
    return { t: Float64Array.from(tOut), E: Float64Array.from(EOut), I: Float64Array.from(IOut) };
  }

  /* ---------- synthetic recordings (examples and tests) ---------- */
  function rng(seed) { let s = seed >>> 0 || 1; return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; }
  function gauss(r) { let u = 0, v = 0; while (u === 0) u = r(); v = r(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v); }
  /* the load (canonical unit, rest = 0) of a step program: [{ t, level }] reached with a linear ramp of o.ramp s */
  const stepLoad = (steps, ramp) => tt => {
    let lev = 0;
    for (const s of steps) { if (tt < s.t) break; const u = Math.min(1, (tt - s.t) / (ramp || 0.2)); lev = lev + (s.level - lev) * u; }
    return lev;
  };
  /* a recording: the voltage is the linear response to the load u(t), per unit load
     ΔV = a (x_d − x_r) + b (u − x_r), x = u high-passed with τ (x′ = u′ − x/τ): a step gives a (e^(−t/τd) − e^(−t/τr)) + b (1 − e^(−t/τr)) */
  function synth(o) {
    const r = rng(o.seed || 1), n = Math.round(o.T / o.dt) + 1;
    const t = new Float64Array(n), V = new Float64Array(n), M = new Float64Array(n);
    // the load is taken linear between samples and each exponential is integrated exactly over the step
    const m = o.model, ed = Math.exp(-o.dt / m.taud), er = Math.exp(-o.dt / m.taur);
    const gd = (1 - ed) * m.taud / o.dt, gr = (1 - er) * m.taur / o.dt;
    let xd = 0, xr = 0, uPrev = o.load(0);
    for (let i = 0; i < n; i++) {
      const tt = i * o.dt, u = o.load(tt);
      t[i] = tt;
      xd = xd * ed + (u - uPrev) * gd; xr = xr * er + (u - uPrev) * gr; uPrev = u;
      const v = (m.a || 0) * (xd - xr) + (m.b || 0) * (u - xr);
      V[i] = (o.v0 || 0) + v + (o.drift || 0) * tt + (o.drift2 || 0) * tt * tt + (o.noise || 0) * gauss(r);
      M[i] = u * (o.mScale || 1) * (o.mSign || 1) + (o.mOff || 0) + (o.mNoise || 0) * gauss(r);
    }
    return { t, V, M };
  }

  return { unitOf, baseOf, colRole, readTable, defaults, dtOf, ROLE_NAME, ROLE_UNIT, interp, resample, smooth, noiseOf, polarity, transitions, eventsFromLoad, eventsFromVoltage,
    baseline, response, shape, analyze, evalEvent, evalTerms, TERMS, MODELS, bins, fitModel, fitResponse, evalModel, modelPeak, sensitivity, trend, mainFreq, lockin, periodic, hRD, fitBandpass, alignShift, refineShift,
    cpeC, eisTimes, apparent, synth, stepLoad, rng, gauss, lsq, lm, mean, sd, median, quantile, dateMs, idxAtOf,
    FC, RG, linFit, linOrigin, interfaceOf, ionPair, bvI, bvEta, cellU, cellI, fitPol, dFromLimit, sweepsOf, sweepPeak, cvPeaks, psiOf, logLambdaOfX, ipRatio, k0Irrev, cvAnalyze, simCV };
})();
/* ---------- end VERBATIM Piezo ---------- */

/* ---------- VERBATIM PzGlobal ---------- */
const PzGlobal = (() => {
  'use strict';
  const fin = Number.isFinite;

  /* z_i = ∫_{t0}^{t_i} e^{−(t_i − s)/τ} dX(s), X linear between samples */
  function filt(t, X, tau, out) {
    const n = t.length, z = out || new Float64Array(n);
    z[0] = 0;
    for (let i = 1; i < n; i++) {
      const dt = t[i] - t[i - 1], dX = X[i] - X[i - 1];
      if (!(dt > 0)) { z[i] = z[i - 1] + dX; continue; }
      const r = dt / tau, e = Math.exp(-r);
      z[i] = z[i - 1] * e + dX * (r > 1e-8 ? (1 - e) / r : 1 - r / 2);
    }
    return z;
  }
  /* weighted least squares on the columns (sampled at idx); returns coefficients, ssr, the normal matrix inverse */
  function lsq(cols, y, idx) {
    const k = cols.length, A = Array.from({ length: k }, () => new Float64Array(k)), b = new Float64Array(k);
    for (const i of idx) {
      for (let a = 0; a < k; a++) { const xa = cols[a][i]; b[a] += xa * y[i]; for (let c = a; c < k; c++) A[a][c] += xa * cols[c][i]; }
    }
    for (let a = 0; a < k; a++) for (let c = 0; c < a; c++) A[a][c] = A[c][a];
    // scale the columns for the inversion
    const s = Array.from({ length: k }, (_, a) => (A[a][a] > 0 ? 1 / Math.sqrt(A[a][a]) : 1));
    const M = A.map((r, a) => Array.from(r, (v, c) => v * s[a] * s[c]));
    const inv = invert(M);
    if (!inv) return null;
    const Ai = inv.map((r, a) => r.map((v, c) => v * s[a] * s[c]));
    const p = Ai.map(r => r.reduce((acc, v, j) => acc + v * b[j], 0));
    let ssr = 0;
    for (const i of idx) { let f = 0; for (let a = 0; a < k; a++) f += p[a] * cols[a][i]; ssr += (y[i] - f) ** 2; }
    return { p, ssr, Ai };
  }
  function invert(A) {
    const n = A.length, M = A.map((r, i) => [...r, ...Array.from({ length: n }, (_, j) => (i === j ? 1 : 0))]);
    for (let c = 0; c < n; c++) {
      let p = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
      if (!(Math.abs(M[p][c]) > 1e-12)) return null;
      [M[c], M[p]] = [M[p], M[c]];
      const d = M[c][c];
      for (let j = 0; j < 2 * n; j++) M[c][j] /= d;
      for (let r = 0; r < n; r++) if (r !== c) { const f = M[r][c]; if (f) for (let j = 0; j < 2 * n; j++) M[r][j] -= f * M[c][j]; }
    }
    return M.map(r => r.slice(n));
  }
  function nelder(f, x0, step, iters = 300) {
    const n = x0.length;
    let S = [x0.slice()];
    for (let i = 0; i < n; i++) { const x = x0.slice(); x[i] += step[i]; S.push(x); }
    let F = S.map(f);
    for (let it = 0; it < iters; it++) {
      const ord = F.map((v, i) => i).sort((a, b) => F[a] - F[b]);
      S = ord.map(i => S[i]); F = ord.map(i => F[i]);
      if (Math.abs(F[n] - F[0]) <= 1e-10 * Math.abs(F[0]) + 1e-300 && it > 20) break;
      const c = Array.from({ length: n }, (_, j) => S.slice(0, n).reduce((s, x) => s + x[j], 0) / n);
      const at = k => c.map((v, j) => v + k * (S[n][j] - v));
      const xr = at(-1), fr = f(xr);
      if (fr < F[0]) { const xe = at(-2), fe = f(xe); if (fe < fr) { S[n] = xe; F[n] = fe; } else { S[n] = xr; F[n] = fr; } continue; }
      if (fr < F[n - 1]) { S[n] = xr; F[n] = fr; continue; }
      const xc = fr < F[n] ? at(-0.5) : at(0.5), fc = f(xc);
      if (fc < Math.min(fr, F[n])) { S[n] = xc; F[n] = fc; continue; }
      for (let i = 1; i <= n; i++) { S[i] = S[i].map((v, j) => S[0][j] + 0.5 * (v - S[0][j])); F[i] = f(S[i]); }
    }
    let b = 0;
    for (let i = 1; i <= n; i++) if (F[i] < F[b]) b = i;
    return { x: S[b], f: F[b] };
  }
  const NPAR = { rd: 2, rdp: 2, rd2: 3 };
  /* the peak of a step response a(e^{−t/τd} − e^{−t/τr}) + b(1 − e^{−t/τr}) (+ a2 term), and when it happens */
  function stepPeak(P) {
    const g = t => P.a * (Math.exp(-t / P.taud) - Math.exp(-t / P.taur)) + (P.b || 0) * (1 - Math.exp(-t / P.taur)) + (P.a2 ? P.a2 * (Math.exp(-t / P.taud2) - Math.exp(-t / P.taur)) : 0);
    const hi = 10 * Math.max(P.taud, P.taud2 || 0, P.taur);
    let best = 0, tb = 0;
    for (let k = 1; k <= 600; k++) { const t = P.taur * 1e-2 * Math.pow(hi / (P.taur * 1e-2), k / 600), v = g(t); if (Math.abs(v) > Math.abs(best)) { best = v; tb = t; } }
    return { v: best, t: tb, end: g(1e3 * hi) };
  }

  /* t (s), V (V), X (load, any unit; null to build it from the events), o: { events: [{ ts, R, dX }], perEvent, models,
     drift: 0 | 1 | 2, maxPts } */
  function fitRecording(t, V, X, o = {}) {
    const n = t.length;
    if (n < 20) return { error: 'too few points' };
    const t0 = t[0], span = t[n - 1] - t0;
    let dtm = span / (n - 1);
    // the load: measured (lightly smoothed, from its first value) or rebuilt from the events
    let Xc;
    if (X) {
      Xc = new Float64Array(n);
      let last = 0;
      for (let i = 0; i < n; i++) { const v = X[i]; Xc[i] = fin(v) ? v : last; if (fin(v)) last = v; }
      const w = 2, sm = new Float64Array(n);
      for (let i = 0; i < n; i++) { let s = 0, m = 0; for (let j = Math.max(0, i - w); j <= Math.min(n - 1, i + w); j++) { s += Xc[j]; m++; } sm[i] = s / m; }
      const x0 = sm[0];
      for (let i = 0; i < n; i++) Xc[i] = sm[i] - x0;
    } else {
      const ev = (o.events || []).filter(e => fin(e.dX));
      if (!ev.length) return { error: 'no load and no load change in the events' };
      Xc = new Float64Array(n);
      for (const e of ev) { const R = Math.max(e.R || 0, dtm); for (let i = 0; i < n; i++) { const u = (t[i] - e.ts) / R; Xc[i] += e.dX * (u <= 0 ? 0 : u >= 1 ? 1 : u); } }
    }
    let xr = 0;
    for (let i = 0; i < n; i++) xr = Math.max(xr, Math.abs(Xc[i]));
    if (!(xr > 0)) return { error: 'the load does not change' };
    // the loads of each event (per-event amplitudes): the load changes from the start of the event to the next one
    const evs = (o.events || []).filter(e => fin(e.ts)).sort((a, b) => a.ts - b.ts);
    const per = !!o.perEvent && evs.length >= 2;
    let parts = null;
    if (per) {
      // boundaries a little before each event start; the pieces add up to the whole load
      const bnd = evs.map((e, k) => (k ? e.ts - Math.min(1, 0.25 * (e.ts - evs[k - 1].ts)) : -Infinity));
      const first = v => { let i = 0; while (i < n && t[i] < v) i++; return i; };
      parts = evs.map((e, k) => {
        const ia = first(bnd[k]), ib = k + 1 < evs.length ? first(bnd[k + 1]) : n, base = ia > 0 ? Xc[ia - 1] : 0;
        const Xk = new Float64Array(n);
        for (let i = ia; i < n; i++) Xk[i] = (i < ib ? Xc[i] : Xc[ib - 1]) - base;
        return Xk;
      });
    }
    // the points of the least squares
    const drift = o.drift === undefined ? 1 : o.drift;
    /* a working grid: every point up to maxPts, else every st-th point (the load is linear between kept points) */
    function grid(st) {
      const keep = [];
      for (let i = 0; i < n; i += st) keep.push(i);
      if (keep[keep.length - 1] !== n - 1) keep.push(n - 1);
      const sub = a => Float64Array.from(keep, i => a[i]);
      const tg = sub(t), tn = Float64Array.from(tg, v => (v - t0) / span - 0.5);
      const baseCols = [new Float64Array(tg.length).fill(1)];
      if (drift >= 1) baseCols.push(tn);
      if (drift >= 2) baseCols.push(Float64Array.from(tn, v => v * v - 1 / 12));
      return { keep, t: tg, V: sub(V), X: sub(Xc), parts: parts ? parts.map(sub) : null, baseCols, zc: new Map() };
    }
    const maxPts = o.maxPts || 6000, W = grid(Math.max(1, Math.ceil(n / maxPts)));
    const idx = [];
    for (let i = 0; i < W.t.length; i++) if (fin(W.V[i])) idx.push(i);
    const tauLo = Math.max(2 * dtm, 1e-4), tauHi = 3 * span;
    const clampT = v => Math.min(tauHi, Math.max(tauLo, v));
    const zOf = (Gd, Xs, key, tau) => { const k = `${key}|${tau.toPrecision(7)}`; let z = Gd.zc.get(k); if (!z) { z = filt(Gd.t, Xs, tau); if (Gd.zc.size > 400) Gd.zc.clear(); Gd.zc.set(k, z); } return z; };
    function cols(model, taus, Gd = W) {
      const [tr, td, td2] = taus, cs = [], names = [];
      const Xc = Gd.X, baseCols = Gd.baseCols, zOfG = (Xs, key, tau) => zOf(Gd, Xs, key, tau);
      const sources = per ? Gd.parts.map((Xk, k) => [Xk, `e${k}`]) : [[Xc, 'all']];
      for (const [Xs, key] of sources) {
        const zr = zOfG(Xs, key, tr), zd = zOfG(Xs, key, td);
        cs.push(Float64Array.from(zd, (v, i) => v - zr[i])); names.push(per ? `a_${key}` : 'a');
        if (model === 'rd2') { const zd2 = zOfG(Xs, key, td2); cs.push(Float64Array.from(zd2, (v, i) => v - zr[i])); names.push(per ? `a2_${key}` : 'a2'); }
      }
      if (model === 'rdp') { const zr = zOfG(Xc, 'all', tr); cs.push(Float64Array.from(Xc, (v, i) => v - zr[i])); names.push('b'); }
      return { cs: [...cs, ...baseCols], names: [...names, ...baseCols.map((_, k) => `c${k}`)] };
    }
    const tausOf = (model, th) => { const v = th.map(x => clampT(Math.exp(x))).sort((a, b) => a - b); return v; };
    function ssrOf(model, th) {
      const taus = tausOf(model, th);
      for (let k = 1; k < taus.length; k++) if (taus[k] / taus[k - 1] < 1.02) return Infinity;
      const c = cols(model, taus), r = lsq(c.cs, W.V, idx);
      if (!r) return Infinity;
      // two decays: both of the same sign (else it is one rise–decay with a distorted rise)
      if (model === 'rd2' && !per && r.p[0] * r.p[1] < 0) return Infinity;
      return r.ssr;
    }
    const models = o.models || ['rd', 'rdp', 'rd2'];
    const out = {};
    let bestRd = null;
    for (const model of models) {
      const np = NPAR[model];
      // a grid for the start
      const G = 9, lo = Math.log(tauLo), hi = Math.log(tauHi);
      let start = null, fs = Infinity;
      if (np === 2) {
        for (let a = 0; a < G; a++) for (let b = a + 1; b < G + 2; b++) {
          const th = [lo + (hi - lo) * (a + 0.5) / (G + 1), lo + (hi - lo) * (b + 0.5) / (G + 2)];
          const f = ssrOf(model, th);
          if (f < fs) { fs = f; start = th; }
        }
      } else {
        const base = bestRd ? [Math.log(bestRd.taur), Math.log(bestRd.taud)] : [lo + (hi - lo) * 0.2, lo + (hi - lo) * 0.5];
        for (let b = 0; b < G; b++) {
          const th = [base[0], base[1], lo + (hi - lo) * (b + 0.5) / G];
          const f = ssrOf(model, th);
          if (f < fs) { fs = f; start = th; }
        }
      }
      if (!start) { out[model] = { error: 'no fit' }; continue; }
      const nm = nelder(th => ssrOf(model, th), start, start.map(() => 0.4), 400);
      const nm2 = nelder(th => ssrOf(model, th), nm.x, nm.x.map(() => 0.1), 300);
      const th = nm2.f <= nm.f ? nm2.x : nm.x;
      const taus = tausOf(model, th), c = cols(model, taus), r = lsq(c.cs, W.V, idx);
      if (!r) { out[model] = { error: 'singular' }; continue; }
      const m = idx.length, k = c.cs.length + np;
      const aicc = m * Math.log(r.ssr / m) + 2 * k + (m - k - 1 > 0 ? 2 * k * (k + 1) / (m - k - 1) : Infinity);
      const P = { taur: taus[0], taud: taus[1] };
      if (model === 'rd2') P.taud2 = taus[2];
      c.names.forEach((nm_, j) => { P[nm_] = r.p[j]; });
      // standard errors: the Jacobian in (ln τ, linear coefficients) on the sampled points
      const fAt = (tauv) => { const cc = cols(model, tauv); return idx.map(i => cc.cs.reduce((s, col, j) => s + r.p[j] * col[i], 0)); };
      const f0 = fAt(taus), J = [];
      for (let q = 0; q < np; q++) { const tv = taus.slice(), h = 1e-4; tv[q] *= Math.exp(h); const f1 = fAt(tv); J.push(f1.map((v, i) => (v - f0[i]) / h)); }
      c.cs.forEach(col => J.push(idx.map(i => col[i])));
      const kk = J.length, A = Array.from({ length: kk }, (_, a) => Array.from({ length: kk }, (_, b) => J[a].reduce((s, v, i) => s + v * J[b][i], 0)));
      const sA = A.map((row, a) => (row[a] > 0 ? 1 / Math.sqrt(row[a]) : 1));
      const inv = invert(A.map((row, a) => row.map((v, b) => v * sA[a] * sA[b])));
      const s2 = r.ssr / Math.max(1, m - k), se = {};
      if (inv) {
        ['taur', 'taud', 'taud2'].slice(0, np).forEach((nm_, q) => { se[nm_] = P[nm_] * Math.sqrt(Math.max(0, inv[q][q] * sA[q] * sA[q] * s2)); });
        c.names.forEach((nm_, j) => { const q = np + j; se[nm_] = Math.sqrt(Math.max(0, inv[q][q] * sA[q] * sA[q] * s2)); });
      }
      let sv = 0, mv = 0;
      for (const i of idx) mv += W.V[i];
      mv /= m;
      for (const i of idx) sv += (W.V[i] - mv) ** 2;
      out[model] = { model, P, se, ssr: r.ssr, rms: Math.sqrt(r.ssr / m), r2: 1 - r.ssr / sv, aicc, n: m, k, cols: c, taus, p: r.p };
      if (model === 'rd') bestRd = P;
    }
    const ok = Object.values(out).filter(x => !x.error);
    if (!ok.length) return { error: 'no model could be fitted' };
    const amin = Math.min(...ok.map(x => x.aicc)), wsum = ok.reduce((s, x) => s + Math.exp(-(x.aicc - amin) / 2), 0);
    ok.forEach(x => { x.dAicc = x.aicc - amin; x.weight = Math.exp(-x.dAicc / 2) / wsum; });
    const want = o.model && out[o.model] && !out[o.model].error ? out[o.model] : ok.reduce((a, b) => (b.aicc < a.aicc ? b : a));
    // the fitted curve at every point, the baseline, and the response of each event
    const fit = new Float64Array(n), base = new Float64Array(n);
    const full = cols(want.model, want.taus, grid(1));
    full.cs.forEach((col, j) => { const pj = want.p[j], isBase = want.cols.names[j].startsWith('c'); for (let i = 0; i < n; i++) { fit[i] += pj * col[i]; if (isBase) base[i] += pj * col[i]; } });
    const P = want.P;
    const shared = { taur: P.taur, taud: P.taud, taud2: P.taud2 };
    let amps = null, pk;
    if (per) {
      amps = evs.map((e, k) => {
        const a = P[`a_e${k}`], a2 = P[`a2_e${k}`] || 0, pkk = stepPeak({ ...shared, a, a2, b: P.b || 0 });
        return { ts: e.ts, dX: e.dX, a, sea: want.se[`a_e${k}`], peakPerLoad: pkk.v, peak: fin(e.dX) ? pkk.v * e.dX : NaN };
      });
      const usable = amps.filter(x => fin(x.dX) && Math.abs(x.dX) > 0);
      const num = usable.reduce((s, x) => s + x.peak * x.dX, 0), den = usable.reduce((s, x) => s + x.dX * x.dX, 0);
      pk = { v: den > 0 ? num / den : NaN, t: stepPeak({ ...shared, a: 1, b: 0 }).t };
    } else pk = stepPeak({ ...shared, a: P.a, a2: P.a2 || 0, b: P.b || 0 });
    return {
      model: want.model, P, se: want.se, r2: want.r2, rms: want.rms, n: want.n, aicc: want.aicc, perEvent: per,
      cmp: ok.map(x => ({ model: x.model, aicc: x.aicc, dAicc: x.dAicc, weight: x.weight, r2: x.r2, rms: x.rms, P: x.P, se: x.se })),
      fit, base, X: Xc, amps, peakPerLoad: pk.v, tPeak: pk.t, sustainedPerLoad: P.b || 0, idx,
    };
  }
  return { filt, fitRecording, stepPeak, nelder };
})();
/* ---------- end VERBATIM PzGlobal ---------- */

const fin = Number.isFinite;

/* the load channel in its working unit (chan): role 'P' stress (kPa), 'F' force (N; kPa with Aload), 'S' strain (%),
   'D' displacement (um; % with the thickness L in mm), 'A' analog (V; N with cal in N/V, kPa with Aload too).
   -> {X, xk: 'stress'|'force'|'strain'|'disp'|'analog', xu, note} */
function loadChannel(M, role, { Aload = null, L = null, cal = null } = {}) {
  const A = fin(Aload) && Aload > 0 ? Aload : NaN, Lmm = fin(L) && L > 0 ? L : NaN;
  if (role === 'P') return { X: Float64Array.from(M), xk: 'stress', xu: 'kPa', note: '' };
  if (role === 'F') return A > 0 ? { X: Float64Array.from(M, v => v * 10 / A), xk: 'stress', xu: 'kPa', note: '' } : { X: Float64Array.from(M), xk: 'force', xu: 'N', note: 'Enter the loaded area to work in kPa.' };
  if (role === 'S') return { X: Float64Array.from(M), xk: 'strain', xu: '%', note: '' };
  if (role === 'D') return Lmm > 0 ? { X: Float64Array.from(M, v => v / (Lmm * 10)), xk: 'strain', xu: '%', note: '' } : { X: Float64Array.from(M), xk: 'disp', xu: 'µm', note: 'Enter the thickness to work in strain (%).' };
  if (role === 'A') {
    if (cal > 0 && A > 0) return { X: Float64Array.from(M, v => v * cal * 10 / A), xk: 'stress', xu: 'kPa', note: '' };
    if (cal > 0) return { X: Float64Array.from(M, v => v * cal), xk: 'force', xu: 'N', note: 'Enter the loaded area to work in kPa.' };
    return { X: Float64Array.from(M), xk: 'analog', xu: 'V', note: 'Enter the calibration of the analog load channel (N per V).' };
  }
  throw new Error(`unknown load role ${role}: use P, F, S, D or A`);
}

/* the units the wrapper accepts, to s, V, kPa, N, µm and % (the working units of the Piezo block). Case matters where a
   prefix does (mPa is not MPa, mN is not MN); a unit not listed is refused rather than read as the working unit (review #33
   PZ-H2: the Piezo block reads "mPa" as MPa and keeps "µs" and "µε" in s and as a fraction). */
const UNIT_STRICT = {
  t: [[/^(s|sec|secs|second|seconds)$/i, 1], [/^(ms|msec)$/, 1e-3], [/^(µs|μs|us)$/, 1e-6], [/^ns$/, 1e-9], [/^(min|mins|minute|minutes)$/i, 60], [/^(h|hr|hrs|hour|hours)$/i, 3600]],
  V: [[/^(µ|μ|u)[vV]$/, 1e-6], [/^m[vV]$/, 1e-3], [/^[kK][vV]$/, 1e3], [/^[vV](\s*vs\.?.*)?$/, 1], [/^volts?$/i, 1]],
  P: [[/^[pP][aA]$/, 1e-3], [/^[kK][pP][aA]$/, 1], [/^M[pP][aA]$/, 1e3], [/^m[pP][aA]$/, 1e-6], [/^[gG][pP][aA]$/, 1e6], [/^bar$/i, 100], [/^mbar$/, 0.1],
      [/^psi$/i, 6.894757], [/^atm$/i, 101.325], [/^[nN]\s*\/\s*mm(2|²|\^2)$/, 1e3], [/^[nN]\s*\/\s*m(2|²|\^2)$/, 1e-3], [/^kgf\s*\/\s*cm(2|²|\^2)$/i, 98.0665],
      [/^(torr|mmhg|mmHg)$/i, 0.1333224]],
  F: [[/^[nN]$/, 1], [/^mN$/, 1e-3], [/^[kK][nN]$/, 1e3], [/^MN$/, 1e6], [/^c[nN]$/, 1e-2], [/^(gf|g)$/i, 9.80665e-3], [/^(kgf|kg)$/i, 9.80665], [/^(lbf|lb|lbs)$/i, 4.448222]],
  D: [[/^m$/, 1e6], [/^mm$/, 1e3], [/^(µ|μ|u)m$/, 1], [/^nm$/, 1e-3], [/^cm$/, 1e4], [/^(in|inch)$/i, 25400]],
  S: [[/^%$/, 1], [/^(mm\/mm|m\/m|-|1)$/i, 100], [/^(µε|με|ue|µstrain|microstrain)$/i, 1e-4], [/^(mε|mstrain|millistrain)$/i, 0.1]],
};
UNIT_STRICT.sV = UNIT_STRICT.V;
const strictFactor = (role, u) => { for (const [re, f] of UNIT_STRICT[role] || []) if (re.test(u)) return f; return null; };

/* a recording from a labelled table: time, the best voltage, load and voltage-uncertainty columns (readTable, defaults)
   -> {t, V, M, mRole, sig, cols, names, dt, how, abs, warnings} (M null without a load column) | {error}.
   A written unit that is not supported is refused ({error, column, unit}). The time must increase from row to row: a time
   that goes back (a reset of the clock, a second acquisition block) or repeats is refused with the rows where it happens
   ({error, resets, repeats}), so separate blocks are never interleaved (review #33 PZ-H3). order: 'sort' sorts by time
   instead, as the Piezo block does, and returns the row of every sample (order) with a warning. */
function readRecording(header, rows, opt = {}) {
  const warnings = [], units = opt.units || [];
  const roles = header.map((h, i) => Piezo.colRole(h, units[i]));
  const ti = roles.reduce((best, c, i) => c?.role === 't' && (best < 0 || c.pr > roles[best].pr) ? i : best, -1);
  // Only numeric cells carry the header scale. The table parser converts
  // clock and date strings to seconds itself, before sorting and rebasing.
  let factor = 1;
  if (ti >= 0 && roles[ti].unit) {
    const { unit, f } = roles[ti], scale = strictFactor('t', unit);
    if (scale === null) return { error: 'the time unit "' + unit + '" is not supported', column: header[ti], unit };
    factor = scale / f;
  }
  const tagged = rows.map((row, k) => {
    const r = Array.from({ length: header.length }, (_, j) => row[j]);
    if (factor !== 1) {
      const token = String(r[ti] ?? '').replace(/[−‒–]/g, '-').replace(/\s/g, '').replace(',', '.');
      if (/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(token)) r[ti] = Number(token) * factor;
    }
    return [...r, k];
  });
  const T = Piezo.readTable([...header, '__row__ (V)'], tagged, opt);
  const pc = T.cols.find(c => c.i === header.length);
  T.cols = T.cols.filter(c => c !== pc);
  const d = Piezo.defaults(T.cols);
  if (d.v < 0) return { error: 'no voltage column was found', cols: T.cols };
  const order = pc ? Array.from(pc.data) : [];
  if (order.length < rows.length) {
    const kept = new Set(order);
    warnings.push('missing time at rows ' + rows.map((_, i) => i).filter(i => !kept.has(i)).join(', '));
  }
  if (pc && opt.order !== 'sort') {
    const raw = order.map((r, k) => [r, T.t[k]]).sort((a, b) => a[0] - b[0]);
    const resets = [], repeats = [];
    for (let k = 1; k < raw.length; k++) { if (raw[k][1] < raw[k - 1][1]) resets.push(raw[k][0]); else if (raw[k][1] === raw[k - 1][1]) repeats.push(raw[k][0]); }
    if (resets.length || repeats.length)
      return { error: `the time ${resets.length ? 'goes back' : 'repeats'} at row ${(resets.length ? resets : repeats)[0]} (rows counted from 0 below the header): `
        + 'split the acquisition blocks, or pass {order: \'sort\'} to sort by time', resets, repeats, cols: T.cols };
  }
  if (opt.order === 'sort' && order.some((r, k) => k && r < order[k - 1])) warnings.push('rows sorted by time: order gives the row of every sample');
  // units: refuse one that is not supported, correct the factor where the Piezo block reads the prefix wrong
  const scaled = c => {
    if (!c || !c.unit) return c ? { c, k: 1 } : { c: null, k: 1 };
    const role = c.role === 'A' ? 'V' : c.role;
    if (!role) return { c, k: 1 };
    const g = strictFactor(role, c.unit);
    if (g === null) return { err: `the unit "${c.unit}" of ${c.name} is not supported`, c };
    return { c, k: c.f ? g / c.f : 1 };
  };
  const cv = scaled(T.cols[d.v]), cm = scaled(d.m >= 0 ? T.cols[d.m] : null), cs = scaled(d.s >= 0 ? T.cols[d.s] : null);
  for (const x of [cv, cm, cs]) if (x.err) return { error: x.err, column: x.c.name, unit: x.c.unit, cols: T.cols };
  // a load or voltage column left out because its unit is not recognised is named, not dropped silently
  header.forEach((h, i) => {
    const u = Piezo.unitOf(h) || String(units[i] || '').trim();
    if (u && !Piezo.colRole(h, units[i]) && /(stress|pressure|force|load|strain|displacement|extension|voltage|potential)/.test(Piezo.baseOf(h)))
      warnings.push(`column ${String(h).trim()} left out: its unit "${u}" is not recognised`);
  });
  const sign = opt.sign || 1;
  const t = T.t;
  const out = { t, V: Float64Array.from(cv.c.data, v => v * sign * cv.k), M: cm.c ? (cm.k === 1 ? cm.c.data : Float64Array.from(cm.c.data, v => v * cm.k)) : null,
    mRole: cm.c ? cm.c.role : null, sig: cs.c ? (cs.k === 1 ? cs.c.data : Float64Array.from(cs.c.data, v => v * cs.k)) : null,
    cols: T.cols, names: { V: cv.c.name, M: cm.c ? cm.c.name : null, sig: cs.c ? cs.c.name : null }, dt: Piezo.dtOf(t), how: T.how, abs: T.abs, warnings };
  if (opt.order === 'sort') out.order = order;
  return out;
}

/* loading events (srcEvents without the per-event edits). from: 'load' (needs X; falls back to 'volt'), 'volt' or 'manual'
   (manual: [{ts, type: 'press'|'release'|'pulse'}]). thrL, thrV in % of the span; win (s); first: sign of a press for 'volt';
   dx: the load change to give events that have none (signed by their type).
   -> {list: [{ts, R, D, t50, type, dX, src, include}], mode, pol, delta, warnings} */
function detectEvents(t, V, X, { from = 'load', thrL = 5, thrV = 3, win = 2, first = 1, manual = [], dx = null } = {}) {
  const mode = from === 'load' && !X ? 'volt' : from;
  let raw;
  if (mode === 'load') { const r = Piezo.eventsFromLoad(t, X, { thr: thrL / 100, win }); raw = { list: r.events, mode, pol: r.pol, delta: r.delta }; }
  else if (mode === 'volt') { const r = Piezo.eventsFromVoltage(t, V, { thr: thrV / 100, win, firstSign: first }); raw = { list: r.events, mode, delta: r.delta }; }
  else raw = { list: manual.map(m => ({ ts: m.ts, R: 0, D: 0, type: m.type, dX: NaN, src: 'manual' })), mode };
  const list = raw.list.map(e => {
    let dX = e.dX;
    if (!fin(dX) && fin(dx)) dX = Math.abs(dx) * (e.type === 'release' ? -1 : 1);
    if (fin(dX) && e.src !== 'load') dX = Math.abs(dX) * (e.type === 'release' ? -1 : 1);
    return { ...e, dX, include: true };
  }).sort((a, b) => a.ts - b.ts);
  // a step resolved by a few samples: its start is known to about one sample only (review #33 PZ-M2)
  const warnings = [], notes = [], dtv = Piezo.dtOf(t);
  if (mode !== 'manual' && fin(dtv) && list.some(e => e.type !== 'pulse' && !(e.R > 3.5 * dtv)))
    warnings.push(`a load change takes ${mode === 'volt' ? 'an unknown time' : '3 samples or less'}: its start is known to about one sample (${+dtv.toPrecision(3)} s), `
      + 'which biases a rise time shorter than about 20 samples (tau_r +7 % for tau_r = 10 samples on ideal steps); type the event times or sample faster');
  // the load is averaged over `avg` samples before a change is timed. A change shorter than 5 windows is read too long:
  // its 10 % and 90 % points lie in the rounded ends (of relative height window / (2 R)).
  if (mode === 'load' && fin(dtv)) {
    const avg = Math.min(31, 2 * Math.round(0.05 / dtv) + 1), w = avg * dtv, short = list.filter(e => e.type !== 'pulse' && e.R > 0 && e.R < 5 * w);
    raw.avgWindow = w;
    if (avg > 1 && short.length) notes.push(`${short.length} load change(s) last less than 5 averaging windows (${+w.toPrecision(3)} s each): their duration R is an upper limit, e.g. 0.05 s is read as 0.12 to 0.15 s at 100 samples/s`);
  }
  return { ...raw, list, warnings, notes };
}

/* the response of every event (srcAnalysis + pooled): base 'super' | 'line' | 'mean' | 'auto'; drift 'auto' | 'mean' |
   'line' (super only); pre (s); model 'auto' | 'step' | 'relax' | 'rd' | 'rdp'; weight 'log' | 'lin'; delay (fit a delay).
   -> [{n, ev, o: {r, sh, F} | null}] in time order (o null for a skipped or unfitted event). sh.vPeak is an average over
   sh.nAvg samples (up to 21), which lowers a sharp peak (by 10 % for tau_r 50 ms, tau_d 0.3 s at 100 samples/s, more for shorter ones); sh.vTop is the largest
   single sample in that average, unaveraged, which noise raises. F.peak is calculated for a sudden load (F.peak.basis). */
function analyzeEvents(t, V, events, { base = 'super', pre = 10, drift = 'auto', model = 'auto', weight = 'log', maxWin = null, delay = false, sig = null, dt = null } = {}) {
  const dtv = fin(dt) ? dt : Piezo.dtOf(t);
  const A = Piezo.analyze(t, V, events.map(e => ({ ...e })), { base, drift, pre, model, weight, maxWin, delay, sig, minPre: 3 * (dtv || 0) });
  for (const { sh, r, F, ev } of A) {
    if (sh) {
      const h = (nAvg => (nAvg - 1) / 2)(sh.nAvg = Math.max(1, Math.min(21, Math.round(r.tt.length / 200) * 2 + 1)));     // as in Piezo.shape
      let top = NaN;
      for (let i = Math.max(0, sh.ip - h); i <= Math.min(r.dv.length - 1, sh.ip + h); i++) if (fin(r.dv[i]) && !(Math.abs(top) >= Math.abs(r.dv[i]))) top = r.dv[i];
      sh.vTop = top;
    }
    if (F && F.peak) F.peak.basis = 'sudden load change' + (ev.R > 0 ? `: the fitted response without the ${+ev.R.toPrecision(3)} s of the change, higher and earlier than the curve` : '');
  }
  return A.map((o, k) => ({ n: k + 1, ev: o.ev, o: o.skipped ? null : o }));
}
const peakOf = (r, peak) => (!r.o ? NaN : peak === 'fit' && r.o.F && !r.o.F.error ? r.o.F.peak.v : r.o.sh ? r.o.sh.vPeak : NaN);
/* sensitivity of the peak voltage to the load change, per group (all but pulses, presses, releases, pulses);
   peak 'data' (the measured peak) or 'fit' (the fitted model's) -> {all, press, release, pulse, n} of Piezo.sensitivity */
function sensitivitySummary(rows, { peak = 'data' } = {}) {
  const ok = rows.filter(r => r.ev.include !== false && r.o && fin(r.ev.dX) && fin(peakOf(r, peak)));
  if (!ok.length) return null;
  const pts = sel => ok.filter(sel).map(r => ({ x: r.ev.dX, y: peakOf(r, peak) }));
  return { all: Piezo.sensitivity(pts(r => r.ev.type !== 'pulse')), press: Piezo.sensitivity(pts(r => r.ev.type === 'press')),
    release: Piezo.sensitivity(pts(r => r.ev.type === 'release')), pulse: Piezo.sensitivity(pts(r => r.ev.type === 'pulse')), n: ok.length };
}
/* median time constants of the fitted events (medTaus) -> {n, nRd, taur, taud, tau, taurIqr, taudIqr, B, a (A per load)} */
function medianTaus(rows) {
  const F = rows.filter(r => r.ev.include !== false && r.o && r.o.F && !r.o.F.error).map(r => r.o.F);
  const rd = F.filter(f => f.model === 'rd' || f.model === 'rdp');
  const q = (a, p) => Piezo.quantile(a, p);
  const taur = rd.map(f => f.P.taur), taud = rd.map(f => f.P.taud), tau = F.filter(f => f.model === 'step' || f.model === 'relax').map(f => f.P.tau);
  return { n: F.length, nRd: rd.length, taur: q(taur, 0.5), taud: q(taud, 0.5), tau: q(tau, 0.5), taurIqr: [q(taur, 0.25), q(taur, 0.75)], taudIqr: [q(taud, 0.25), q(taud, 0.75)],
    B: rd.filter(f => f.model === 'rdp').length,
    a: Piezo.median(rows.filter(r => r.ev.include !== false && r.o && r.o.F && (r.o.F.model === 'rd' || r.o.F.model === 'rdp') && fin(r.ev.dX) && r.ev.type !== 'pulse').map(r => r.o.F.P.A / r.ev.dX)) };
}

/* one fit of the whole recording (gfOf): the load (rest removed, sign made positive) or the events' load changes drive
   a linear response model; amp 'one' (one amplitude) or 'each' (one per event); model 'auto' or a PzGlobal model name */
function fitWholeRecording(t, V, X, events, { model = 'auto', amp = 'one', drift = 1 } = {}) {
  const evs = events.filter(e => e.include !== false);
  if (!X && !evs.some(e => fin(e.dX))) return { error: 'noload' };
  try {
    let Xw = X;
    if (Xw) { const pol = Piezo.polarity(t, Xw); Xw = Float64Array.from(Xw, v => (v - pol.rest) * pol.sign); }
    return PzGlobal.fitRecording(t, V, Xw, { events: evs.map(e => ({ ts: e.ts, R: e.R, dX: e.dX })), perEvent: amp === 'each', model: model === 'auto' ? null : model, drift });
  } catch (e) { return { error: e.message }; }
}

/* periodic loading (perOf): lock-in of the voltage and the load at the loading frequency over whole cycles.
   S = V1/M1 and the phase are defined only when the load harmonic M1 is resolved: M1 at least minSnr times its standard
   error and above the rounding of the load, with 4 samples per cycle at least; otherwise {error, status: 'undefined',
   f, M1, seM1, V1} and no sensitivity (review #33 PZ-H1: a constant or zero load gave S = 1.8e13 or Infinity). */
function periodicResponse(t, V, X, { skip = 1, f = null, minSnr = 5 } = {}) {
  if (!X) return { error: 'no load channel' };
  const r = Piezo.periodic(t, V, X, { skip, f });
  if (r.error) return r;
  const paired = Array.from(t).filter((v, k) => v >= r.ta && v <= r.tb && fin(X[k]) && fin(V[k]));
  const dt = Piezo.dtOf(paired), seM1 = r.fitM.seAmp;
  let big = 0;
  for (const v of X) if (fin(v)) big = Math.max(big, Math.abs(v));
  const base = { status: 'undefined', f: r.f, M1: r.M1, seM1, V1: r.V1 };
  if (!(1 / (r.f * dt) >= 4) || paired.length < 4 * r.cycles) return { ...base, error: `the loading frequency ${r.f.toPrecision(3)} Hz has fewer than 4 samples per cycle` };
  // fix round 3 (R44-5): a hole of more than a quarter cycle in the window leaves part of the waveform unsampled
  let gap = 0;
  const pt = paired.slice().sort((a, b) => a - b);
  for (let k = 1; k < pt.length; k++) gap = Math.max(gap, pt[k] - pt[k - 1]);
  if (!(gap <= 0.25 / r.f)) return { ...base, error: `the fit window has a gap of ${gap.toPrecision(3)} s, more than a quarter of a loading cycle` };
  if (!(r.M1 > 1e-9 * big) || !(r.M1 >= minSnr * seM1))
    return { ...base, error: 'no load harmonic is resolved at the loading frequency: the sensitivity and the phase are undefined' };
  return { ...r, seM1, snrM: seM1 > 0 ? r.M1 / seM1 : Infinity, status: 'ok' };
}

/* time shift of a separate load log (estimateShift): cross-correlation, then the onsets, then (iter times) the median
   fitted delay of the events. tv, V: the voltage recording; tm, M: the log, M in its working unit; base (s): a shift
   known from the clocks (start of the log minus start of the recording). -> {shift (s, total), corr, n, events, delays,
   status: 'events' (onsets matched) | 'correlation' (cross-correlation only, corr >= minCorr)}, or {error, status:
   'undetermined', shift: NaN} when no onset matched and the correlation is below minCorr */
function alignLoadLog(tv, V, tm, M, { thrL = 5, win = 2, pre = 10, drift = 'auto', base = 0, iter = 2, minCorr = 0.5 } = {}) {
  const span = Math.max(tv[tv.length - 1], tm[tm.length - 1]);
  const al = Piezo.alignShift(tv, V, tm, M, { maxLag: span * 0.5 });
  const pol = Piezo.polarity(tm, M);
  const y = Float64Array.from(M, v => (v - pol.rest) * pol.sign);
  const on = Piezo.eventsFromLoad(tm, y, { thr: thrL / 100, win }).events.map(e => e.ts);
  const rf = Piezo.refineShift(tv, V, on, al.shift);
  // no onset in the log matched in the voltage and no clear correlation: there is nothing to align on (review #33 PZ-M1)
  if (!rf.n && !(al.corr >= minCorr))
    return { error: on.length ? 'no loading event of the log was found in the voltage, and the correlation is weak: the shift is not determined'
      : 'the load log has no loading event: the shift is not determined', status: 'undetermined', shift: NaN, corr: al.corr, n: 0, events: on.length, delays: [] };
  let shift = +(rf.shift - base).toFixed(3);
  const delays = [];
  for (let it = 0; it < iter; it++) {
    const X = Piezo.resample(tm, M, tv, base + shift);
    const E = detectEvents(tv, V, X, { from: 'load', thrL, win });
    if (E.mode !== 'load' || E.list.length < 2) break;
    const A = Piezo.analyze(tv, V, E.list.map(e => ({ ...e })), { base: 'super', drift, pre, model: 'auto', weight: 'log', delay: true });
    const d = Piezo.median(A.filter(o => o.F && !o.F.error && fin(o.F.delay)).map(o => o.F.delay));
    if (!fin(d)) break;
    shift = +(shift + d).toFixed(3); delays.push(d);
    if (Math.abs(d) < 0.005) break;
  }
  return { shift: base + shift, corr: al.corr, n: rf.n, events: on.length, delays, status: rf.n ? 'events' : 'correlation' };
}

/* Butler-Volmer polarisation fit (lsvFit): U (V), I (A); cfg 'sym' (two identical electrodes) or 'three'; Ae (cm2);
   n; T_C (degC); R (ohm, fixed; NaN to fit); lim (fit a limiting current); couple 'metal'|'redox'; alpha (NaN to fit).
   Piezo.fitPol thins the data to every k-th point after sorting by U, k = floor(N / 250): so between 250 and 499 points
   are kept once N >= 250 (its comment says "at most 250"). n is the number used, nIn the number given.
   Checks added to the fit (review #33 PZ-Q-H1, Q-L1, Q-L3), reported in warnings with the text in notes:
   - Compare with a fast interface, using both residual and nominal current
     scales (Δχ² > J0_DCHI2 = 25 on the residual scale, calibrated below, and > 4 on the nominal scale). j0Fit/Rfit retain the unconstrained result.
     The fast interface is also taken as a straight line with its own weighted intercept, not tied to the interpolated
     Eeq (slope 1/R when R is given): j0 is NaN when the fit does not beat that line by the same two margins, and R is
     then the line's. With lim, the fast interface is also fitted with its own R, limiting currents (anodic and cathodic
     apart, three electrodes) and equilibrium voltage, in the transport law of the fit; j0 must beat it by the same margins.
     That fit is in transportLimit {R, ila, ilc, Eeq, dChi2, dChi2Nominal}: exploratory, its R holds any kinetic
     resistance. A j0 that passes is distinguishable from an instant interface under this law, not proven right.
     When j0 is NaN, the fields named in 'unconstrained' (j0Fit, Rfit, alpha, ba, bc, p, I()...) describe the rejected fit.
     j0Lower is a conservative necessary bound, not a confidence interval.
     It allows any alpha, nonnegative R and finite or infinite limiting current.
   - 'alpha-bound': alpha at a bound of its range (0.02, or 0.98 for three electrodes); se.alpha is dropped.
   - 'linear-regime': the largest kinetic overpotential is below RT/nF: alpha and the Tafel slopes are not determined
     (se.alpha is dropped). When R is fitted too, only R plus the kinetic resistance is determined: j0 is NaN
     ('j0-undetermined'), R is that sum, and j0Fit/Rfit keep the unconstrained result.
   - 'no-se': the covariance is singular (often a symmetric cell with alpha at 0.5, the edge of its range): se is null.
   - 'decimated': fewer points were used than given. */
// the Δχ² (on the fit's own residual scale) by which the fit must beat the ohmic line of a fast interface. Calibrated in
// fix round 3 (R44-1): with 4, 7 of 340 pure-resistor fixtures (41 points, 0.5 % noise) kept a finite j0; the largest
// null value seen was 15.7, so 25 leaves none, while identifiable controls give 1e5 and more. A kinetic resistance about
// 13 % of R is at the edge (6 of 40 withheld).
const J0_DCHI2 = 25;
function polarizationFit(U, I, { cfg = 'sym', Ae = 1, n = 1, T_C = 25, R = NaN, lim = true, couple = 'redox', alpha = NaN } = {}) {
  const r = Piezo.fitPol(U, I, { cfg, Ae: Ae > 0 ? Ae : 1, n, T: T_C + 273.15, R, lim, couple, alpha });
  if (r.error) return r;
  const warnings = [], notes = {};
  const warn = (k, txt) => { warnings.push(k); notes[k] = txt; };
  const out = { ...r, se: { ...r.se }, status: 'ok', warnings, notes };
  // the points and weights of fitPol, again
  const idx = [];
  for (let i = 0; i < U.length; i++) if (fin(U[i]) && fin(I[i])) idx.push(i);
  out.nIn = idx.length;
  idx.sort((a, b) => U[a] - U[b]);
  const st = Math.max(1, Math.floor(idx.length / 250)), use = idx.filter((_, k) => k % st === 0);
  const Uu = use.map(i => U[i]), Iu = use.map(i => I[i]);
  if (use.length < idx.length) warn('decimated', `${use.length} of ${idx.length} points used (every ${st}th after sorting by voltage)`);
  const Imax = Math.max(...Iu.map(Math.abs)), sI = Iu.map(i => 0.005 * Math.abs(i) + 0.001 * Imax);
  const ssrOf = p => { let s = 0, prev = NaN; for (let k = 0; k < Uu.length; k++) { const im = Piezo.cellI(Uu[k], p, prev); prev = im; s += fin(im) ? ((im - Iu[k]) / sI[k]) ** 2 : 1e12; } return s; };
  const p0 = r.p, ss0 = ssrOf(p0);
  const npar = 1 + (r.fitA ? 1 : 0) + (r.fitR ? 1 : 0) + (r.fitL ? 1 : 0);
  const s2 = Math.max(ss0 / Math.max(1, Uu.length - npar), 1e-300);
  // the profile in j0: R refitted (golden section) when it is fitted, alpha and the limiting current kept
  const prof = i0 => {
    if (!r.fitR) return { ss: ssrOf({ ...p0, i0 }), R: p0.R };
    let a = 0, b = 1.5 * Math.max(r.Rpol, p0.R) + 1e-12;
    const g = 0.6180339887498949, f = R2 => ssrOf({ ...p0, i0, R: R2 });
    let c = b - g * (b - a), d = a + g * (b - a), fc = f(c), fd = f(d);
    for (let k = 0; k < 60 && b - a > 1e-9 * (Math.abs(c) + 1e-12); k++) {
      if (fc < fd) { b = d; d = c; fd = fc; c = b - g * (b - a); fc = f(c); } else { a = c; c = d; fc = fd; d = a + g * (b - a); fd = f(d); }
    }
    return fc < fd ? { ss: fc, R: c } : { ss: fd, R: d };
  };
  // The infinite-kinetics, unlimited-current model is an ohmic line.
  // Fit conductance analytically with the same weights and equilibrium.
  const volts = Uu.map(u => u - (r.sym ? 0 : p0.Eeq));
  const xy = volts.reduce((a, v, k) => a + v * Iu[k] / sI[k] ** 2, 0);
  const xx = volts.reduce((a, v, k) => a + (v / sI[k]) ** 2, 0);
  const inf = { R: xx / xy, ss: Infinity };
  if (r.fitR && xy > 0) inf.ss = volts.reduce((a, v, k) => a + ((v / inf.R - Iu[k]) / sI[k]) ** 2, 0);
  if (r.fitL || !r.fitR || !fin(inf.ss)) {
    const fast = prof(p0.i0 * 1e4);
    if (fast.ss < inf.ss) Object.assign(inf, fast);
  }
  // The same ohmic limit as a straight line with its own weighted intercept. Eeq is interpolated between the two noisy
  // points around zero current; the reference above inherits its error, and the kinetics can then win only by absorbing
  // it (#68 review, B1). Slope fixed at 1/R when R is given.
  const w = sI.map(q => q ** -2), wsum = f => volts.reduce((a, v, k) => a + w[k] * f(v, Iu[k]), 0);
  const W0 = wsum(() => 1), vm = wsum(v => v) / W0, im = wsum((v, i) => i) / W0;
  const G = r.fitR ? wsum((v, i) => (v - vm) * (i - im)) / wsum(v => (v - vm) ** 2) : 1 / r.R;
  const line = { R: 1 / G, ss: G > 0 && fin(G) ? wsum((v, i) => (i - im - G * (v - vm)) ** 2) : Infinity };
  const beats = q => (q.ss - ss0) / s2 > J0_DCHI2 && q.ss - ss0 > 4;
  if (!beats(line) || line.ss < inf.ss) Object.assign(inf, { R: line.R, ss: Math.min(inf.ss, line.ss) });
  // The same fast interface when a limiting current is fitted: the transport law already chosen with lim and couple, with
  // R, the equilibrium voltage and the limiting currents of its own (anodic and cathodic apart, where the cell shows
  // both). Keeping the limiting current of the kinetic fit (above) let a fast interface that reaches its limiting
  // current look like slow kinetics (open point of #68).
  let transport = null;
  if (r.fitL) {
    const i0 = 1e4 * Math.max(p0.i0, Imax / p0.Ae);       // so large that its own resistance is negligible
    const two = !r.sym && fin(p0.ila), iR = two ? 3 : 2;
    const at = q => ({ shift: q[0] / p0.nf, p: { ...p0, i0, R: r.fitR ? Math.abs(q[iR]) * r.Rpol : p0.R, ilc: 10 ** q[1], ila: fin(p0.ila) ? 10 ** q[two ? 2 : 1] : Infinity } });
    const res = q => { const m = at(q); let prev = NaN; return Uu.map((u, k) => { prev = Piezo.cellI(u - m.shift, m.p, prev); return fin(prev) ? (prev - Iu[k]) / sI[k] : 1e6; }); };
    // largest current on each side: the starting values lie just above it
    const c0 = Math.log10(Math.max(...Iu.map(i => (two ? -i : Math.abs(i))), 1e-3 * Imax) / p0.Ae), a0 = Math.log10(Math.max(...Iu, 1e-3 * Imax) / p0.Ae);
    for (const x of [1.02, 1.6, 10]) for (const y of r.fitR ? [0.3, 0.9] : [0]) {
      const lx = Math.log10(x), t = Piezo.lm(res, [0, c0 + lx, ...(two ? [a0 + lx] : []), ...(r.fitR ? [y] : [])], { iters: 60 });
      if (fin(t.ssr) && (!transport || t.ssr < transport.ss)) { const m = at(t.p); transport = { ss: t.ssr, R: m.p.R, ila: m.p.ila, ilc: m.p.ilc, Eeq: r.sym ? m.shift : p0.Eeq + m.shift }; }
    }
  }
  const byTransport = !!transport && !beats(transport) && beats(line);
  // A straight line that is not beaten stays the description: it needs no limiting current.
  if (transport && beats(line) && (!beats(transport) || transport.ss < inf.ss)) Object.assign(inf, { R: transport.R, ss: Math.min(inf.ss, transport.ss) });
  if (transport) out.transportLimit = { R: transport.R, ila: transport.ila, ilc: transport.ilc, Eeq: transport.Eeq, dChi2: (transport.ss - ss0) / s2, dChi2Nominal: transport.ss - ss0 };
  out.dChi2Inf = (inf.ss - ss0) / s2;
  out.dChi2Nominal = inf.ss - ss0;
  // the largest kinetic overpotential (the ohmic drop removed), per electrode for a symmetric cell
  let etaMax = 0;
  for (let k = 0; k < Uu.length; k++) etaMax = Math.max(etaMax, Math.abs((Uu[k] - (r.sym ? 0 : p0.Eeq) - Iu[k] * (fin(p0.R) ? p0.R : 0)) / (r.sym ? 2 : 1)));
  out.etaMax = etaMax;
  // Below RT/nF Butler-Volmer is linear to first order: with alpha and R both fitted, only the sum of R and the kinetic
  // resistance is known, whatever the fit statistic says (F-PM-2). With R or alpha given, the fit statistic decides alone.
  const linear = r.fitA && etaMax * p0.nf < 1, sumOnly = r.fitR && linear;
  const resolved = beats(inf);
  // Do not turn a small residual variance into confidence in curvature
  // below the current noise scale already used by the fitter.
  if (!resolved || sumOnly) {
    // At any admissible alpha, |i| <= Ae*j0*expm1(nF*|U-Eeq|/RT).
    // Passive series and transport losses can only tighten this envelope.
    // Each standardized residual is bounded by the total residual norm.
    const budget = Math.sqrt(ss0 + 4 * Math.max(1, s2));
    let lower = 0;
    for (let k = 0; k < volts.length; k++) {
      const gain = p0.Ae * Math.expm1(p0.nf * Math.abs(volts[k]));
      if (gain > 0) lower = Math.max(lower, (Math.abs(Iu[k]) - budget * sI[k]) / gain);
    }
    Object.assign(out, { j0: NaN, j0Fit: r.j0, j0Lower: lower || NaN, status: lower ? 'j0-lower-bound' : 'j0-undetermined',
      Rfit: r.R, R: r.fitR ? inf.R : r.R });
    out.unconstrained = ['j0Fit', 'Rfit', 'alpha', 'il', 'ba', 'bc', 'bsym', 'p', 'U', 'I', 'r2', 'rmse'];
    // The local covariance belongs to the unconstrained fit, not the limit.
    out.se = {};
    warn('j0-undetermined', (sumOnly ? 'The kinetic overpotential stays below RT/nF: only the sum of R and the kinetic resistance is determined, not j0. R is that sum. '
      : 'Kinetics are unresolved against a fast interface' + (byTransport ? ' that reaches a limiting current: transport and R alone describe the data as well. '
        : beats(line) ? '. ' : ': a straight line describes the data as well. ') +
        (!r.fitR ? 'R is the given value. ' : byTransport ? 'R belongs to that description and holds any kinetic resistance. ' : beats(line) ? 'R is the limiting estimate. ' : 'R is the slope of that line. ')) +
      (lower ? 'j0Lower is a conservative current-envelope bound in A cm-2. ' : 'No positive bound is resolved. ') +
      'j0Fit, Rfit, alpha, ba, bc, p and I() are the unconstrained fit, not results.');
  }
  // alpha at a bound of its range
  if (r.fitA) {
    const hi = r.sym ? 0.5 : 0.98;
    if (p0.alpha - 0.02 < 1e-3 || (!r.sym && hi - p0.alpha < 1e-3)) { delete out.se.alpha; warn('alpha-bound', `alpha sits at a bound of its range (${p0.alpha.toFixed(3)}): it is not determined`); }
  }
  if (linear) {
    delete out.se.alpha;
    warn('linear-regime', `the kinetic overpotential stays below RT/nF (${(etaMax * 1000).toPrecision(2)} mV): alpha and the Tafel slopes are not determined`);
  }
  if (!Object.keys(out.se).length) { out.se = null; warn('no-se', 'no standard errors: singular covariance or unresolved parameters'); }
  return out;
}

/* voltammograms at several scan rates (cvRes): items [{v (mV/s), E (V), I (A)}]; peaks of the last cycle of each, then
   D (Randles-Sevcik with the kinetic correction) and k0. c_mM in mmol/L, A in cm2, Ru (ohm), T_C (degC).
   -> cvAnalyze's result: pts is the analysed list (per rate dEp, X, regime, k0, eq, K), peaks the raw peaks (review #33
   PZ-Q-L2: the raw list used to overwrite pts). Codes added to warnings, with their text in notes (PZ-Q-M1, Q-M2):
   'ru-currents' when Ru is given and the largest ip·Ru exceeds 0.1 RT/nF (only the peak potentials are corrected, the
   lowered peak currents are not: D -9 % and k0 -13 % at ip·Ru = 1.15 RT/F against an independent oracle);
   'kk-bias' when a k0 comes from Klingler-Kochi (alpha not 0.5): +8 to +11 % against the same oracle. */
function cvRateSeries(items, { n = 1, A = 1, c_mM = NaN, T_C = 25, Ru = 0, cfg = 'three', alpha = NaN } = {}) {
  const peaks = [];
  items.forEach((it, id) => { if (!(it.v > 0)) return; const pk = Piezo.cvPeaks(it.E, it.I); if (pk.valid) peaks.push({ v: it.v / 1000, Epa: pk.Epa, Epc: pk.Epc, ipa: pk.ipa, ipc: pk.ipc, ia0: pk.ia0, ic0: pk.ic0, fwd: pk.fwd, id }); });
  const out = Piezo.cvAnalyze(peaks, { n, A, c: c_mM > 0 ? c_mM * 1e-6 : NaN, T: T_C + 273.15, Ru, cfg, alpha: fin(alpha) ? alpha : NaN });
  out.peaks = peaks;
  out.notes = {};
  const RTnF = Piezo.RG * (T_C + 273.15) / (n * Piezo.FC);
  if (Ru > 0 && peaks.length) {
    const ipRu = Math.max(...peaks.map(p => Math.max(Math.abs(p.ipa), Math.abs(p.ipc)))) * Ru;
    out.ipRuMax = ipRu;
    if (ipRu > 0.1 * RTnF) {
      out.warnings.push('ru-currents');
      out.notes['ru-currents'] = `the largest ip·Ru is ${(ipRu * 1000).toPrecision(2)} mV (${(ipRu / RTnF).toPrecision(2)} RT/nF): Ru corrects the peak potentials only, `
        + 'not the peak currents it lowers, so D and k0 read low (about -9 % and -13 % at 1.15 RT/F)';
    }
  }
  if ((out.pts || []).some(p => p.eq === 'Klingler–Kochi')) {
    out.warnings.push('kk-bias');
    out.notes['kk-bias'] = 'k0 from Klingler-Kochi (alpha not 0.5) reads 8 to 11 % high against an independent simulation: the reverse peak does not start from a uniform solution';
  }
  return out;
}


/* Load-step program of the examples (stepProgram of piezoionic-analysis-simulation V3.html, "VERBATIM PZ 8323-8328"
   unchanged): levels held `hold` s each with `rest` s at zero between them, from t0 -> {st: [{t, level}], end};
   st is what Piezo.stepLoad takes. */
/* VERBATIM PZ 8323-8328 */
  function stepProgram(levels, hold, rest, t0) {
    const st = [];
    let t = t0;
    for (const L of levels) { st.push({ t, level: L }); st.push({ t: t + hold, level: 0 }); t += hold + rest; }
    return { st, end: t };
  }
/* end VERBATIM */

export { stepProgram, Piezo, PzGlobal, loadChannel, readRecording, detectEvents, analyzeEvents, sensitivitySummary, medianTaus, fitWholeRecording,
  periodicResponse, alignLoadLog, polarizationFit, cvRateSeries };
