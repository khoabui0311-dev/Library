// KPA-PIEZO-EIS-01: time scales and transport of a piezoionic cell from a circuit fit of its impedance: capacitance of a
// CPE (Brug, Hsu-Mansfeld), interface, cell and voltmeter time constants, conductivity, charge transfer per electrode,
// diffusion coefficient from a Warburg element, apparent diffusivities from transients, D+ and D- of a 1:1 salt.
// Ported from Thuan PHAM, piezoionic-analysis-simulation V3 (module Piezo: cpeC, eisTimes, apparent, interfaceOf, ionPair).
// Used with the author's permission, confirmed to the repository owner; no open-source license is asserted. The blocks
// marked "VERBATIM Piezo.mjs a-b" are lines a-b of sources/thuan-electrochemistry/modules/Piezo.mjs, unchanged. The rest is
// a KPA wrapper: it checks the inputs, says what each number rests on, and withholds what the inputs do not determine.
//
// Units of the wrappers (written in every returned item): R in ohm, C in F, Q in F s^(n-1), tau in s, lengths in cm, areas in
// cm2, sigma in S cm-1, concentrations in mol cm-3, every diffusion coefficient in m2 s-1. transientDiffusivity takes m and s.
// The verbatim functions give Warburg and ion diffusivities in cm2 s-1; the wrappers convert (1 cm2 s-1 = 1e-4 m2 s-1).

/* ---------- Thuan PHAM, module Piezo ---------- */
/* VERBATIM Piezo.mjs 3-3 */
  const fin = Number.isFinite;
/* end VERBATIM */
/* VERBATIM Piezo.mjs 7-14 */
  function quantile(a, q) {
    const b = Array.from(a).filter(fin).sort((x, y) => x - y);
    if (!b.length) return NaN;
    const p = (b.length - 1) * q, i = Math.floor(p), f = p - i;
    return i + 1 < b.length ? b[i] + f * (b[i + 1] - b[i]) : b[i];
  }
  const median = a => quantile(a, 0.5);

/* end VERBATIM */
/* VERBATIM Piezo.mjs 800-832 */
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
/* end VERBATIM */
/* VERBATIM Piezo.mjs 834-834 */
  const FC = 96485.332, RG = 8.314462618;
/* end VERBATIM */
/* VERBATIM Piezo.mjs 859-925 */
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
/* end VERBATIM */
/* ---------- end of Thuan PHAM's blocks; KPA wrapper ---------- */
const EPS0 = 8.8541878128e-14;                              // F cm-1, CODATA 2018
const CM2 = 1e-4;                                           // cm2 s-1 -> m2 s-1
const isPos = v => typeof v === 'number' && fin(v) && v > 0;
const bad = msg => ({ error: msg });

/* The circuits whose elements have one place each. The arc is R parallel to one CPE or C, a W or Ws may sit in the branch of R
   or in series. Two arcs, an arc followed by a CPE, and Wo are not here: see LIMITS. */
const Q_ = '(?:CPE|C)\\d+', ARC = `(R\\d+)(?:-((?:W|Ws)\\d+))?`;
const RE_BLOCK = new RegExp(`^(?:L\\d+-)?(R\\d+)-(${Q_})$`);
const RE_ARC = new RegExp(`^(?:L\\d+-)?(R\\d+)-p\\((?:${ARC},(${Q_})|(${Q_}),${ARC})\\)(?:-((?:W|Ws)\\d+))?$`);
/* what a circuit text allows: {model: 'blocking' | 'interface', roles: {Rb, Rp, Q}, W} or {error} */
function circuitRoles(text) {
  const t = String(text ?? '').replace(/\s+/g, '');
  const seen = t.match(/(?:CPE|Wo|Ws|[RCLW])\d+/g) || [], twice = seen.find((q, i) => seen.indexOf(q) !== i);
  if (twice) return bad(`${twice} stands twice in the circuit: one fitted value cannot be two elements`);
  let m = t.match(RE_BLOCK);
  if (m) return { model: 'blocking', roles: { Rb: m[1], Rp: '', Q: m[2] }, W: [] };
  m = t.match(RE_ARC);
  if (m) {
    const W = [m[3], m[7], m[8]].filter(Boolean);
    if (W.length > 1) return bad('two diffusion elements: which one belongs to the ions of the gel is not known');
    return { model: 'interface', roles: { Rb: m[1], Rp: m[2] || m[6], Q: m[4] || m[5] }, W };
  }
  if (/Wo\d/.test(t)) return bad('a finite-space Warburg element (Wo, reflecting boundary) has no confirmed diffusion length in a cell with two electrodes');
  if ((t.match(/p\(/g) || []).length > 1) return bad('two arcs: which of them is the interface, and whether the other belongs to the gel, does not follow from the fit');
  if (/\)-(?:CPE|C)\d+$/.test(t)) return bad('an arc followed by a CPE or C: the arc may be the gel and the CPE the electrodes, so R in series is not the gel');
  return bad('supported circuits: R-CPE, R-C, R-p(R,CPE), R-p(R,C), with an L in front and one W or Ws');
}

/* the source functions on plain values; W and Ws are named as in the circuit */
const kindOf = name => name.replace(/\d+$/, '');
function evaluate(P, roles, W, o) {
  return { ...eisTimes(P, roles, { k: o.k, Rin: o.Rin }), ...interfaceOf(P, roles, W.map(name => ({ name, k: kindOf(name) })), o) };
}

/* value and error of f(P, x) from the errors of its inputs: first order, central differences on the source functions. With one
   uncertain fitted parameter it is its standard error; with more, their correlations are not known here and the sum of the
   absolute terms is given: no correlation gives a larger first-order error. Independent errors (geometry) add in quadrature. */
function propagate(f, P, se, relExtra = 0) {
  const y = f(P); let s = 0, n = 0;
  for (const [k, e] of Object.entries(se)) {
    if (!(e > 0)) continue;
    const h = 1e-5 * P[k], d = (f({ ...P, [k]: P[k] + h }) - f({ ...P, [k]: P[k] - h })) / (2 * h);
    if (d !== 0) { s += Math.abs(d * e); n++; }
  }
  const g = Math.abs(y) * relExtra;
  return { value: y, se: n || g ? Math.hypot(s, g) : null, seKind: n > 1 ? 'upper-bound' : n || g ? 'standard-error' : 'none' };
}

/* From a circuit fit to time scales and transport. Nothing is guessed: a missing input leaves its quantities out by name.
   o: { circuit: 'R1-p(R2,CPE1)', params: {R1: {value, se | null, fixed}, 'CPE1.Q': ...} (keys of EIS-01),
        roles: {Rb, Rp, Q} as stated by the user, model: 'blocking' | 'interface' as stated by the user,
        fmin, fmax (Hz, the frequencies fitted),
        fit: {matches: true | false, notes: [text]}: whether the fitted curve matches the points, as judged by the program that
        fitted (EIS-01: a warning "residual ..." means false). false: every value is withheld, the parameters stay in inputs,
        cell: 'symmetric' (two equal electrodes) | 'other' (no value per electrode),
        k (cell constant, cm-1), ukRel (its relative standard error), Rin (ohm, voltmeter),
        Ae (cm2, one electrode), n (electrons), T (K), c (mol cm-3, the reacting species), couple: 'redox' | 'metal',
        spacing (cm, between the electrodes; for Ws) }
   -> { error } or { model, roles, inputs: [{key, value, se, fixed, unit, from}], items: [{id, label, value, unit, se, seKind, basis,
        equation, needs}], withheld: [{id, label, reason}], warnings, fApex, fCorner (R-CPE), extrapolated,
        ifGel: {sigma, permittivity (null for a CPE with n < 1)} | null (what the arc would mean if it were the gel; for comparison, not a result) }
   basis: 'derived' (follows from the circuit), 'exploratory' (rests on an assumption that the spectrum cannot check) */
function impedanceTransport(o = {}) {
  const C = circuitRoles(o.circuit);
  if (C.error) return bad(C.error);
  if (o.model !== C.model) return bad(o.model ? `the circuit ${o.circuit} fits the model "${C.model}", not ${o.model}` : 'state the model: blocking or interface');
  const R = o.roles || {};
  for (const [q, what] of [['Rb', 'gel resistance'], ['Rp', 'interface resistance'], ['Q', 'electrode capacitance']]) {
    if ((R[q] || '') !== C.roles[q]) return bad(C.roles[q] ? `${what}: ${R[q] ? `${R[q]} is not` : 'state'} the element of ${o.circuit} in that place (${C.roles[q]})` : `${what}: a blocking circuit has none`);
  }
  if (!(isPos(o.fmin) && isPos(o.fmax) && o.fmin < o.fmax)) return bad('the frequency range of the fit (fmin, fmax in Hz) is needed');
  if (typeof o.fit?.matches !== 'boolean') return bad('does the fitted curve match the points? State fit: {matches: true or false}');
  if (o.cell !== 'symmetric' && o.cell !== 'other') return bad("state the cell: 'symmetric' (two equal electrodes) or 'other'");
  for (const q of ['k', 'Rin', 'Ae', 'n', 'T', 'c', 'spacing']) if (o[q] !== undefined && o[q] !== null && !isPos(o[q])) return bad(`${q} must be a number above zero (got ${o[q]})`);
  if (o.ukRel !== undefined && o.ukRel !== null && !(typeof o.ukRel === 'number' && fin(o.ukRel) && o.ukRel >= 0)) return bad('ukRel must be a relative error, zero or more');
  if (o.couple && !['redox', 'metal'].includes(o.couple)) return bad("couple is 'redox' or 'metal'");

  const Qkeys = kindOf(C.roles.Q) === 'C' ? [C.roles.Q] : [`${C.roles.Q}.Q`, `${C.roles.Q}.n`];
  const Wkeys = C.W.flatMap(w => (kindOf(w) === 'W' ? [w] : [`${w}.R`, `${w}.τ`]));
  const unit = k => (/\.n$/.test(k) ? '' : /\.Q$/.test(k) ? 'F s^(n−1)' : /\.τ$/.test(k) ? 's' : /^W\d/.test(k) ? 'Ω s^−½' : /^C\d/.test(k) ? 'F' : 'Ω');
  const inputs = [], P = {}, se = {}, open = new Map(), warnings = [], items = [], withheld = [];
  for (const k of [C.roles.Rb, C.roles.Rp, ...Qkeys, ...Wkeys].filter(Boolean)) {
    const p = o.params?.[k];
    if (!p || !isPos(p.value) || (/\.n$/.test(k) && p.value > 1)) return bad(`${k} ${!p || p.value === null || p.value === undefined ? 'is missing from the fit' : `= ${p.value} is not a possible value`}`);
    if (p.se !== null && p.se !== undefined && !(typeof p.se === 'number' && p.se >= 0 && fin(p.se))) return bad(`${k}: its standard error is not a number (use null when the fit gives none)`);
    P[k] = p.value; inputs.push({ key: k, value: p.value, se: p.fixed ? null : p.se ?? null, fixed: !!p.fixed, unit: unit(k), from: p.fixed ? 'fixed by the user' : 'fitted' });
    if (p.fixed) warnings.push(`${k} was fixed in the fit: its error is not in the ± of what follows from it.`);
    else if (p.se === null || p.se === undefined) open.set(k, `${k} is not determined by the fitted points`);
    else { se[k] = p.se; if (p.se > 0.5 * p.value) open.set(k, `${k} is only known within ± ${(100 * p.se / p.value).toFixed(0)} %`); }
  }
  const { Rb, Rp } = C.roles, isC = Qkeys.length === 1, need = { C: [Rb, ...(Rp ? [Rp] : []), ...Qkeys], hm: [Rp, ...Qkeys] };
  const sym = o.cell === 'symmetric', T = o.T, n = o.n;
  const args = { k: o.k, Rin: o.Rin, Ae: o.Ae, n, T, c: o.c, couple: o.couple, half: o.spacing ? o.spacing / 2 : undefined, fmin: o.fmin };
  const at = pick => Q => pick(evaluate(Q, C.roles, C.W, args));
  const miss = o.fit.matches ? null : `the fitted curve does not match the points${o.fit.notes?.length ? ` (${o.fit.notes.join('; ')})` : ''}`;
  const drop = (id, label, reason) => withheld.push({ id, label, reason });
  /* missing: [[condition that holds, what to enter]] */
  function item(id, label, u, keys, pick, basis, equation, missing = [], extra = 0) {
    if (miss) return drop(id, label, miss);
    const no = missing.filter(([have]) => !have).map(([, t]) => t);
    if (no.length) return drop(id, label, no.join('; '));
    const why = keys.map(k => open.get(k)).filter(Boolean);
    if (why.length) return drop(id, label, why.join('; '));
    const r = propagate(at(pick), P, Object.fromEntries(keys.filter(k => k in se).map(k => [k, se[k]])), extra);
    if (!fin(r.value) || !(r.value > 0)) return drop(id, label, 'the inputs give no finite value');
    items.push({ id, label, value: r.value, unit: u, se: r.se, seKind: r.seKind, basis, equation, needs: keys });
  }
  const area = [o.Ae > 0, 'enter the area of one electrode'], symN = [sym, 'only for two equal electrodes'], temp = [T > 0, 'enter the temperature'], el = [n > 0, 'enter the number of electrons'], conc = [o.c > 0, 'enter the concentration of the reacting species'], cpl = [!!o.couple, 'state the kind of reaction'];

  // how much of the arc was measured: an R_p from an arc whose top was not reached is an extrapolation
  const tm = evaluate(P, C.roles, C.W, args), fApex = Rp ? 1 / (2 * Math.PI * tm.tauInt) : null;
  // the same for R in series with a CPE or C: at the corner |Z| of the capacitance equals R
  const fCorner = Rp ? null : 1 / (2 * Math.PI * tm.tauCell), f0 = Rp ? fApex : fCorner, above = f0 > o.fmax, extrap = f0 < o.fmin || above;
  if (!Rp && fCorner < o.fmin) warnings.push(`The corner of ${Rb} and ${C.roles.Q} (${fCorner.toPrecision(3)} Hz) lies below the lowest frequency fitted (${o.fmin.toPrecision(3)} Hz): the points show ${Rb} but hardly the capacitance; what follows from it is extrapolated.`);
  if (!Rp && above) warnings.push(`The corner of ${Rb} and ${C.roles.Q} (${fCorner.toPrecision(3)} Hz) lies above the highest frequency fitted (${o.fmax.toPrecision(3)} Hz): ${Rb} is only a small part of the measured impedance; it and everything that follows from it are extrapolated.`);
  // the spectrum cannot tell which resistance is the gel: name the other reading with its numbers, without a limit and without a choice
  // a permittivity only from an ideal capacitance: Orazem et al. 2013 (doi 10.1149/2.033306jes) show that the one from a CPE
  // at the top of the arc must not be used for it
  const ideal = isC || P[Qkeys[1]] > 0.9999, ifGel = Rp && o.k > 0 ? { sigma: o.k / P[Rp], permittivity: ideal ? (isC ? tm.Q : tm.Cint) * o.k / EPS0 : null } : null;
  if (Rp) warnings.push(`That ${Rb} is the gel and the arc of ${Rp} the interface is your statement; the spectrum does not show it. ${Rb} also contains leads and contacts.${ifGel ? ` If the arc were the gel instead, its conductivity would be ${ifGel.sigma.toExponential(2)} S cm⁻¹${ifGel.permittivity ? ` and its relative permittivity ${ifGel.permittivity.toPrecision(3)}` : ''}: compare this with what is known of the gel.` : ''}`);
  if (Rp && tm.wtMin > 1) warnings.push(`The top of the arc (${fApex.toPrecision(3)} Hz) lies below the lowest frequency fitted (${o.fmin.toPrecision(3)} Hz): ${Rp} and everything that follows from it are extrapolated.`);
  if (Rp && fApex > o.fmax) warnings.push(`The top of the arc (${fApex.toPrecision(3)} Hz) lies above the highest frequency fitted (${o.fmax.toPrecision(3)} Hz): ${Rb} and ${Rp} are not separated by the data.`);
  const b = extrap ? 'exploratory' : 'derived', cb = !Rp && fCorner < o.fmin ? 'exploratory' : 'derived', hb = ideal ? b : 'exploratory';    // hb: rests on the Hsu–Mansfeld capacitance; cb: an ideal C, known from the low-frequency side

  item('sigma', 'Ionic conductivity σ', 'S cm⁻¹', [Rb], x => x.sigma, above ? 'exploratory' : 'derived', `σ = k/${Rb}`, [[o.k > 0, 'enter the geometry (cell constant)']], o.ukRel || 0);
  if (isC) item('C', 'Capacitance of the cell', 'F', Qkeys, x => x.Cdl, cb, C.roles.Q);
  else {
    if (Rp) item('Cint', 'Capacitance of the cell, Hsu–Mansfeld (time constants spread through a layer)', 'F', need.hm, x => x.Cint, hb, 'Q^(1/n) R_p^((1−n)/n)');
    item('Cdl', 'Capacitance of the cell, Brug (time constants spread along the electrode)', 'F', need.C, x => x.Cdl, b, Rp ? 'Q^(1/n) (1/R_b + 1/R_p)^((n−1)/n)' : 'Q^(1/n) R_b^((1−n)/n)');
    if (Rp && P[Qkeys[1]] < 1) warnings.push(`The two capacitances of the CPE differ by a factor ${(tm.Cint / tm.Cdl).toPrecision(2)}. The spectrum does not tell which reading holds, and the Hsu–Mansfeld one can be several times too large (Orazem et al. 2013).`);
  }
  if (Rp) item('tauInt', 'Interface time constant', 's', need.hm, x => x.tauInt, b, '(R_p Q)^(1/n)');
  item('tauCell', 'Charging of the double layers through the gel', 's', need.C, x => x.tauCell, b, isC ? 'R_b C' : 'R_b C_Brug');
  // against the exact time constant of R_b in series with R_p parallel to C, driven at constant voltage
  if (Rp && P[Rb] > 0.1 * P[Rp]) warnings.push(`R_b C is ${(100 * P[Rb] / P[Rp]).toFixed(0)} % above the charging time at constant voltage, (R_b parallel to R_p)·C, because ${Rp} is not much larger than ${Rb}.`);
  item('tauMeas', 'Discharge through the voltmeter', 's', isC ? Qkeys : need.C, x => x.tauMeas, isC && !Rp ? cb : b, isC ? 'R_in C' : 'R_in C_Brug', [[o.Rin > 0, 'enter the input resistance of the voltmeter']]);
  if (o.Rin > 0) {
    const real = (P[Rb] + o.Rin) * (Rp ? P[Rp] / (P[Rp] + P[Rb] + o.Rin) : 1);
    if (Math.abs(real / o.Rin - 1) > 0.1) warnings.push(`R_in C assumes R_b ≪ R_in${Rp ? ' ≪ R_p' : ''}. With this cell the double layers discharge ${real < o.Rin ? `${(o.Rin / real).toPrecision(3)} times faster${Rp ? ', through the interface as well' : ''}` : `${(real / o.Rin).toPrecision(3)} times slower`}.`);
  }
  // one electrode of a symmetric cell: half of R_p, twice the capacitance
  item('CdlA', 'Capacitance per area of one electrode', 'F cm⁻²', isC ? Qkeys : Rp ? need.hm : need.C, x => x.CdlA, isC ? cb : Rp ? hb : b, isC ? '2C/A' : Rp ? '2 C_Hsu–Mansfeld/A' : '2 C_Brug/A', [symN, area]);
  if (Rp) {
    item('rct', 'Resistance of one interface times its area', 'Ω cm²', [Rp], x => x.rct, b, 'R_p A/2', [symN, area]);
    item('j0', 'Exchange current density', 'A cm⁻²', [Rp], x => x.j0, 'exploratory', 'RT/(n F r_ct)', [symN, area, el, temp]);
    if (o.couple === 'metal') drop('k0', 'Rate constant k⁰', 'for a metal and its ion, j₀ = nFk⁰c holds only with a stated standard concentration and transfer coefficient; the source has neither');
    else item('k0', 'Rate constant k⁰', 'cm s⁻¹', [Rp], x => x.k0, 'exploratory', 'j₀/(n F c), both species at c', [symN, area, el, temp, conc, cpl]);
  }
  C.W.forEach((w, i) => {
    const pick = x => x.W[i].D * CM2;
    warnings.push(`${w}: D assumes that the reacting species moves by diffusion alone (another salt in excess).`);
    if (kindOf(w) === 'W') item('Dw', 'Diffusion coefficient of the reacting species', 'm² s⁻¹', [w], pick, 'exploratory', o.couple === 'metal' ? '[RT/(√2 n²F² A c σ_W)]², σ_W per electrode' : '[√2 RT/(n²F² A c σ_W)]², σ_W per electrode', [symN, area, el, temp, conc, cpl]);
    else item('Dw', 'Diffusion coefficient of the reacting species', 'm² s⁻¹', [`${w}.τ`], pick, 'exploratory', '(ℓ/2)²/τ, ℓ between the electrodes', [symN, [o.spacing > 0, 'enter the distance between the electrodes']]);
  });
  if (!sym) warnings.push('Values per electrode are given only for two equal electrodes.');
  const out = { circuit: o.circuit, model: C.model, roles: { ...C.roles }, inputs, items, withheld };
  if (miss) return { ...out, warnings: [`${miss[0].toUpperCase()}${miss.slice(1)}: no value is given. Look at the fit again: circuit, frequency range and left-out points are your choice.`], fApex: null, fCorner: null, extrapolated: null, ifGel: null };
  return { ...out, warnings: [...new Set(warnings)], fApex, fCorner, extrapolated: extrap, ifGel };
}

/* Apparent diffusivities if a time constant of the voltage is set by transport over a stated length (m, s -> m2 s-1).
   decay: D = L²/(π² τ_d), slowest relaxation between two walls a distance L apart; rise: D_p ~ ℓ²/τ_r, an order of magnitude.
   o: {taud, seTaud, L, taur, seTaur, ell} */
function transientDiffusivity(o = {}) {
  for (const q of ['taud', 'L', 'taur', 'ell']) if (o[q] !== undefined && o[q] !== null && !isPos(o[q])) return bad(`${q} must be a number above zero (got ${o[q]})`);
  for (const q of ['seTaud', 'seTaur']) if (o[q] !== undefined && o[q] !== null && !(typeof o[q] === 'number' && fin(o[q]) && o[q] >= 0)) return bad(`${q} must be a standard error, zero or more`);
  const items = [], withheld = [], a = apparent(o.taur ?? NaN, o.taud ?? NaN, o.L ?? NaN, o.ell ?? NaN);
  const add = (id, label, v, s, tau, equation, reason) => (fin(v) ? items.push({ id, label, value: v, unit: 'm² s⁻¹', se: s > 0 ? v * s / tau : null, seKind: s > 0 ? 'standard-error' : 'none', basis: 'exploratory', equation }) : withheld.push({ id, label, reason }));
  add('Damb', 'Apparent salt diffusivity from the decay', a.Dion, o.seTaud, o.taud, 'L²/(π² τ_d)', 'enter τ_d and the distance the ions cross');
  add('Dpor', 'Apparent poroelastic diffusivity from the rise (order of magnitude)', a.Dpor, o.seTaur, o.taur, 'ℓ²/τ_r', 'enter τ_r and the drainage length');
  return { items, withheld, warnings: items.length ? ['These numbers are diffusivities only if transport over the stated length sets the time constant. Check with another thickness: the time must grow with its square.'] : [] };
}

/* D₊ and D₋ of a dissolved 1:1 salt from its ambipolar D and its conductivity.
   o: {Damb (m2 s-1), seDamb, sigma (S cm-1), seSigma, cSalt (mol cm-3), ionicity (measured over Nernst–Einstein conductivity),
       T (K), salt: '1:1'} -> {error} or {sum, items, withheld, warnings, ratio (Damb over its largest possible value, sum/2)} */
function ionDiffusivities(o = {}) {
  if (o.salt !== '1:1') return bad("only for one dissolved 1:1 salt: state salt: '1:1'");
  for (const [q, t] of [['Damb', 'the ambipolar diffusion coefficient'], ['sigma', 'the conductivity'], ['cSalt', 'the salt concentration'], ['ionicity', 'the ionicity (1 only if the ions move independently)'], ['T', 'the temperature']]) if (!isPos(o[q])) return bad(`enter ${t}: a number above zero`);
  for (const q of ['seDamb', 'seSigma']) if (o[q] !== undefined && o[q] !== null && !(typeof o[q] === 'number' && fin(o[q]) && o[q] >= 0)) return bad(`${q} must be a standard error, zero or more`);
  const f = P => ionPair(P.Damb / CM2, P.sigma, o.cSalt, o.ionicity, o.T), P = { Damb: o.Damb, sigma: o.sigma }, r = f(P);
  const items = [], withheld = [], warnings = [], sD = o.seDamb > 0 ? o.seDamb : 0, sS = o.seSigma > 0 ? o.seSigma : 0, max = r.sum / 2;
  // the two inputs come from different experiments: independent errors
  const add = (id, label, u, pick, k, equation) => {
    const y = pick(r), d = key => { const h = 1e-6 * P[key]; const v = (pick(f({ ...P, [key]: P[key] + h })) - pick(f({ ...P, [key]: P[key] - h }))) / (2 * h); return v; };
    const e = Math.hypot(sD ? d('Damb') * sD : 0, sS ? d('sigma') * sS : 0) * k;
    items.push({ id, label, value: y * k, unit: u, se: e > 0 && fin(e) ? e : null, seKind: e > 0 && fin(e) ? 'standard-error' : 'none', basis: 'exploratory', equation });
  };
  add('Dsum', 'D₊ + D₋ (Nernst–Einstein)', 'm² s⁻¹', x => x.sum, CM2, 'σRT/(F² c x)');
  const ratio = o.Damb / CM2 / max, edge = Math.hypot(sD / o.Damb, sS / o.sigma), split = [['Dhi', 'Diffusion coefficient of the faster ion'], ['Dlo', 'Diffusion coefficient of the slower ion'], ['tHi', 'Transport number of the faster ion'], ['tLo', 'Transport number of the slower ion']];
  const refuse = reason => split.forEach(([id, label]) => withheld.push({ id, label, reason }));
  if (r.error) refuse(`no pair of ions gives both numbers: the ambipolar D is ${ratio.toPrecision(3)} times its largest possible value, (D₊ + D₋)/2`);
  else if (edge > 0 && ratio * (1 + 2 * edge) >= 1) refuse('within two standard errors of the limit D₊ = D₋, where the split is not determined');
  else {
    const eq = 'roots of D² − ΣD·D + ΣD·D_amb/2 = 0';
    split.forEach(([id, label], i) => add(id, label, i < 2 ? 'm² s⁻¹' : '', x => x[id], i < 2 ? CM2 : 1, i < 2 ? eq : 'D/ΣD'));
    const gain = Math.abs((ionPair(o.Damb / CM2 * (1 - 1e-6), o.sigma, o.cSalt, o.ionicity, o.T).tLo - r.tLo) / r.tLo) / 1e-6;
    if (gain > 3) warnings.push(`The split is close to its limit: 1 % in the ambipolar D changes the transport number of the slower ion by ${gain.toPrecision(2)} %.`);
    warnings.push('These two numbers do not tell which ion is the faster one.');
  }
  if (!sD || !sS) warnings.push(`No standard error for ${[!sD && 'the ambipolar D', !sS && 'the conductivity'].filter(Boolean).join(' and ')}: the ± values leave it out.`);
  if (o.ionicity > 1) warnings.push('An ionicity above 1 means a conductivity above Nernst–Einstein; the split assumes independent ions.');
  warnings.push('Holds for a dilute, single 1:1 salt in a neutral gel. Fixed charges, ion pairs and other salts are not in these equations.');
  return { items, withheld, warnings, ratio };
}

/* what is not offered, and why (shown by apps as "blocked") */
const LIMITS = [
  ['Two arcs, or an arc followed by a CPE', 'the fit does not say which element is the gel and which the interface'],
  ['Wo (finite space, reflecting)', 'the source uses half the electrode spacing; a current through two electrodes gives a transmitting mid-plane (Ws), so the length for Wo is the thickness of a storage layer that is not known'],
  ['k⁰ of a metal and its ion', 'needs a standard concentration and a transfer coefficient that the source does not ask for'],
  ['Names of the interface (blocking, slow, quasi-reversible, fast)', 'the limits 1e-6 and 1e-3 A cm⁻² in the source have no reference; the source also says "blocking" when R_p is missing'],
  ['Cells with two different electrodes', 'one impedance spectrum gives only their sum'],
];

export { circuitRoles, impedanceTransport, transientDiffusivity, ionDiffusivities, LIMITS, cpeC, eisTimes, apparent, interfaceOf, ionPair };
