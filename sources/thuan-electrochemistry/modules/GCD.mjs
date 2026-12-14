import { Dunn } from "./Dunn.mjs";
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
    const maxCov = Math.max(...S.map(s => s.cov));
    const cycles = [];
    for (let i = 0; i + 1 < S.length; i++) {
      if (S[i].dir === chDir && S[i + 1].dir === -chDir) {
        const chFull = S[i].cov >= 0.8 * maxCov, disFull = S[i + 1].cov >= 0.8 * maxCov;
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
      if (cs >= 0 && ds > 0 && de > ds) { c.a0 = Math.max(lo, cs - 1); c.turn = ce; c.top = ds - 1; c.end = de; c.byI = true; }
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
    let kIR = top, drop = 0;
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
        const fast = dt > 0 ? dv / dt > 3 * med : dv > 0;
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
      ESR: opts.ir && I > 0 ? dVir / ((dis.rest > 0 ? 1 : 2) * I) : NaN,     // not measured when the IR detection is off
      i0: top, i1: end, ic0: a0, ic1: turn,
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
export { GCD };
