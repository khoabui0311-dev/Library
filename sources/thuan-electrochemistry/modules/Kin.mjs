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
  function findPeak(fn, lo, hi, dir, sgn, baseMode, frac) {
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
    if (kraw <= 0 || kraw >= E.length - 1 || (kraw !== best && (kraw === w0 || kraw === w1))) kraw = best;
    return { valid: true, ...describe(fn, sw, kraw, s, true) };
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
      if (inNic < inp.minPts) W.push(['warn', `Only ${inNic} scan rates fall in the Nicholson range (61 < n·ΔEp ≤ 212 mV); at least ${inp.minPts} are recommended.`]);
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
            W.push(['crit', `${per.label} falls by ${pct}% from the lowest to the highest scan rate, more than the accuracy of the method. Most likely cause: uncompensated resistance${Number.isFinite(out.RuMax) && !Ru ? ` (if the whole ΔEp increase were ohmic, R_u would be about ${out.RuMax.toPrecision(2)} Ω; measure it and enter it)` : ''}. Other causes: charge transport through a film, a capacitive baseline at fast scans, or potentiostat bandwidth.`]);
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
export { Kin };
