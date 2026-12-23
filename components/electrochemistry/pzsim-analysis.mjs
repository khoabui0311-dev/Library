// KPA-PZSIM-02: what a finished KPA-PZSIM-01 simulation says, and how far it can be trusted. Works on the `sim` object
// and the engine module of KPA-PZSIM-01, which is not changed or copied here.
//   sections of the stored fields on the cells of the solver (no interpolation), kymographs
//   voltage contributions: the leave-one-out runs of the original page, and an exact split of the potential along a path
//   simulation against measurement: the original's numbers, and residuals with stated alignment, window and weights
//   conservation of salt, liquid and charge; finer time steps of the mechanics; a refinement study of three or more levels
//   voltages the engine does not resolve (unresolvedVoltage); size of the electro-osmotic feedback it leaves out (feedback)
//   cost and memory of a run; why resolved double layers in 3D are not offered
// PORTED from Thuan PHAM, piezoionic-analysis-simulation V3 (used with the author's permission; no open-source license is
// asserted): FIELDS, flowAt, values, SPLIT, renderSplit, compareMeasured. Everything else is KPA code. SI units throughout.

const FC = 96485.33212, RG = 8.314462618, EPS0 = 8.8541878128e-12;
const fin = Number.isFinite, isNum = v => typeof v === 'number' && fin(v);
const need = (ok, text) => { if (!ok) throw new Error(text); };
const max = a => { let m = -Infinity; for (const v of a) if (v > m) m = v; return m; }, min = a => { let m = Infinity; for (const v of a) if (v < m) m = v; return m; };

/* ---------- fields on the cells ---------- */
/* key: [name, unit, kind]; kind 'seq' (a magnitude) or 'div' (a signed change) */
const FIELDS = {
  cp: ['Cation concentration', 'mol/m3', 'seq'], cm: ['Anion concentration', 'mol/m3', 'seq'],
  dcp: ['Cation concentration change', '%', 'div'], dcm: ['Anion concentration change', '%', 'div'],
  psi: ['Electric potential', 'V', 'div'], p: ['Liquid pressure', 'Pa', 'seq'], phi: ['Liquid fraction', '1', 'seq'], dphi: ['Liquid fraction change', '%', 'div'],
  rho: ['Space charge / F', 'mol/m3', 'div'], w: ['Liquid flux (Darcy velocity)', 'm/s', 'seq'], ic: ['Convection current, one component', 'A/m2', 'div'],
};
const hasPressure = sim => !!sim.mech() || sim.P.load.kind === 'gradient';
/* '' when a field exists in this simulation, else the reason */
function fieldProblem(sim, key) {
  if (!FIELDS[key]) return `unknown field ${key}: ${Object.keys(FIELDS).join(', ')}`;
  if (key === 'rho' && !sim.pnp) return 'thin double layers: the gel is electroneutral, there is no space charge to show';
  if (key === 'p' && !hasPressure(sim)) return 'no pressure in this model (flow, barodiffusion and compaction are off)';
  if ((key === 'w' || key === 'ic') && !(sim.mech() && sim.P.coupling.flow)) return 'the liquid does not flow in this model';
  return '';
}
/* the name of a field in this geometry: `ic` is one component of a vector, the one between the electrodes */
const nameOf = (sim, key) => (key === 'ic' ? `Convection current, ${sim.G.mode === '3d' ? 'along the strip' : 'upwards'}` : FIELDS[key][0]);
const fieldsOf = sim => Object.keys(FIELDS).filter(k => !fieldProblem(sim, k));
/* w = -k grad p between the centres of the neighbouring cells, and its component between the electrodes (the original's flowAt) */
function flowAt(sim, f) {
  const G = sim.G, p = f.p, N = G.N, k = sim.P.mech.k, three = G.mode === '3d', mag = new Float64Array(N), ic = new Float64Array(N), io = sim.P.ions;
  const d = (a, b, xa, xb) => (xb > xa ? (p[b] - p[a]) / (xb - xa) : 0);
  for (let q = 0; q < N; q++) {
    const i = G.ci[q], j = G.cj[q]; let g1 = 0, g2 = 0, g3 = 0;
    if (three) {
      const l = G.ck[q], i0 = Math.max(0, i - 1), i1 = Math.min(G.nx - 1, i + 1), j0 = Math.max(0, j - 1), j1 = Math.min(G.ny - 1, j + 1), l0 = Math.max(0, l - 1), l1 = Math.min(G.nz - 1, l + 1);
      g1 = d(G.cell(i0, j, l), G.cell(i1, j, l), G.xc[i0], G.xc[i1]); g2 = d(G.cell(i, j0, l), G.cell(i, j1, l), G.yc[j0], G.yc[j1]); g3 = d(G.cell(i, j, l0), G.cell(i, j, l1), G.zc[l0], G.zc[l1]);
    } else {
      const i0 = Math.max(0, i - 1), i1 = Math.min(G.nr - 1, i + 1), j0 = Math.max(0, j - 1), j1 = Math.min(G.nz - 1, j + 1);
      g1 = G.nr > 1 ? d(G.cell(i0, j), G.cell(i1, j), G.rc[i0], G.rc[i1]) : 0; g3 = d(G.cell(i, j0), G.cell(i, j1), G.zc[j0], G.zc[j1]);
    }
    mag[q] = k * Math.sqrt(g1 * g1 + g2 * g2 + g3 * g3);
    ic[q] = FC * ((io.hp ?? 1) * f.cp[q] - (io.hm ?? 1) * f.cm[q]) * -k * (three ? g1 : g3);
  }
  return { mag, ic };
}
/* one field at one stored step, one value per cell of the solver, in the unit of FIELDS */
function fieldValues(sim, key, step) {
  const why = fieldProblem(sim, key); need(!why, why); checkStep(sim, step);
  const f = sim.fields(step), rel = (a, b) => Float64Array.from(a, (v, i) => (v / b[i] - 1) * 100);
  switch (key) {
    case 'cp': case 'cm': case 'psi': case 'p': case 'phi': return f[key];
    case 'dcp': return rel(f.cp, sim.fields(0).cp);
    case 'dcm': return rel(f.cm, sim.fields(0).cm);
    case 'dphi': return rel(f.phi, sim.fields(0).phi);
    case 'rho': return f.rho.map(v => v / FC);
    case 'w': return flowAt(sim, f).mag;
    default: return flowAt(sim, f).ic;
  }
}
const checkStep = (sim, s) => need(Number.isInteger(s) && s >= 0 && s < sim.out.t.length, `step ${s} is not stored (0 to ${sim.out.t.length - 1})`);
/* the stored step nearest to a time; a time outside the simulation is refused */
function stepAt(sim, t) {
  const T = sim.out.t, end = T[T.length - 1]; need(isNum(t) && t >= 0 && t <= end * (1 + 1e-9), `the simulation runs from 0 to ${end} s (asked: ${t})`);
  let b = 0; for (let i = 1; i < T.length; i++) if (Math.abs(T[i] - t) < Math.abs(T[b] - t)) b = i; return b;
}
const VIEWS = { '1d': ['axis'], '2d': ['rz'], '3d': ['xz', 'xy'] };
const modeOf = sim => (sim.G.mode === '3d' ? '3d' : sim.G.nr === 1 ? '1d' : '2d');
const nearest = (c, v) => { let b = 0; for (let i = 1; i < c.length; i++) if (Math.abs(c[i] - v) < Math.abs(c[b] - v)) b = i; return b; };
/* the cells of a section: view 'axis' (1D) or 'rz' (2D): the whole cell; 'xz': along the strip at the width y (m, from the
   middle); 'xy': seen from above at the height z (m). y and z pick the layer of cells that holds them. */
function sectionCells(sim, view, at = null) {
  const G = sim.G, m = modeOf(sim); need(VIEWS[m].includes(view), `view ${view} does not exist for a ${m} cell: ${VIEWS[m].join(', ')}`);
  if (view === 'axis' || view === 'rz') return { x: { name: 'Radius', edges: G.r, centres: G.rc }, y: { name: 'Height above the bottom', edges: G.z, centres: G.zc }, cell: (i, j) => G.cell(i, j), plane: view === 'rz' ? 'the half section from the axis to the edge' : 'the thickness of the layer', at: null };
  const e = view === 'xz' ? G.y : G.z; need(isNum(at) && at >= 0 && at <= e[e.length - 1] * (1 + 1e-9), `give the ${view === 'xz' ? 'distance from the middle of the width' : 'height'} of the section, 0 to ${e[e.length - 1]} m`);
  let l = e.length - 2; while (l > 0 && at < e[l]) l--;
  const y = view === 'xz' ? { name: 'Height above the bottom', edges: G.z, centres: G.zc } : { name: 'Distance from the middle of the width', edges: G.y, centres: G.yc };
  return { x: { name: 'Position along the strip', edges: G.x, centres: G.xc }, y, cell: view === 'xz' ? (i, k) => G.cell(i, l, k) : (i, j) => G.cell(i, j, l), plane: `${view === 'xz' ? 'y' : 'z'} from ${e[l]} to ${e[l + 1]} m`, at: { layer: l, from: e[l], to: e[l + 1] } };
}
/* -> { field, name, unit, kind, view, plane, step, t (s), q (Pa), V (V), x, y: {name, edges, centres (m)}, nx, ny,
   values (nx*ny, row by row from the bottom), cells (index of each value in the arrays of sim.fields), min, max, mesh } */
function section(sim, step, key, view, at = null) {
  const c = sectionCells(sim, view, at), v = fieldValues(sim, key, step), nx = c.x.centres.length, ny = c.y.centres.length, values = new Float64Array(nx * ny), cells = new Int32Array(nx * ny);
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) { const k = c.cell(i, j); cells[j * nx + i] = k; values[j * nx + i] = v[k]; }
  const [, unit, kind] = FIELDS[key], name = nameOf(sim, key), G = sim.G, o = sim.out;
  return { field: key, name, unit, kind, view, plane: c.plane, at: c.at, step, t: o.t[step], q: o.q[step], V: o.V[step], x: c.x, y: c.y, nx, ny, values, cells, min: min(values), max: max(values),
    mesh: { mode: modeOf(sim), cells: G.N, counts: G.mode === '3d' ? [G.nx, G.ny, G.nz] : [G.nr, G.nz], steps: o.t.length - 1 } };
}
/* one field along a line of cells at every stored step. 1D: the thickness; 2D: the axis; 3D: the bottom of the middle line.
   Rows are cells, columns are steps; tEdges bound each column by the times of the steps (a step holds from the one before it) */
function kymograph(sim, key) {
  const G = sim.G, three = G.mode === '3d', n = three ? G.nx : G.nz, S = sim.out.t.length, line = Array.from({ length: n }, (_, i) => (three ? G.cell(i, 0, 0) : G.cell(0, i))), values = new Float64Array(n * (S - 1));
  for (let s = 1; s < S; s++) { const v = fieldValues(sim, key, s); for (let i = 0; i < n; i++) values[i * (S - 1) + s - 1] = v[line[i]]; }
  const [, unit, kind] = FIELDS[key], name = nameOf(sim, key);
  return { field: key, name, unit, kind, view: 'time', plane: three ? 'the bottom of the gel on the middle line' : G.nr > 1 ? 'the axis' : 'the thickness of the layer', x: { name: 'Time', edges: Float64Array.from(sim.out.t), centres: Float64Array.from(sim.out.t).slice(1) }, y: three ? { name: 'Position along the strip', edges: G.x, centres: G.xc } : { name: 'Height above the bottom', edges: G.z, centres: G.zc }, nx: S - 1, ny: n, values, cells: line, min: min(values), max: max(values) };
}
/* lowest and highest value of a field over all cells and stored steps (one colour scale for a whole run) */
function runRange(sim, key) { let lo = Infinity, hi = -Infinity; for (let s = 0; s < sim.out.t.length; s++) for (const v of fieldValues(sim, key, s)) { if (v < lo) lo = v; if (v > hi) hi = v; } return { min: lo, max: hi }; }

/* ---------- voltage contributions 1: the same run without a mechanism (the original's SPLIT) ---------- */
/* works on the form of KPA-PZSIM-01 (caseParams). The difference made by one mechanism is not a share: mechanisms act on
   each other, so the differences need not add up. splitResult returns what is left as `remainder`. */
const MECHANISMS = {
  conv: { name: 'Convection by the liquid', why: q => (q.lkind === 'gradient' ? 'a given pressure difference has no flow' : q.coup.flow ? '' : 'the flow is switched off'), drop: q => { q.coup.flow = false; q.coup.compact = true; }, note: 'the run without it keeps the compaction: the liquid leaves and the ions stay' },
  baro: { name: 'Barodiffusion', why: q => (!q.coup.baro ? 'barodiffusion is switched off' : q.op !== 0 || q.om !== 0 ? '' : 'both molar volumes are zero'), drop: q => { q.coup.baro = false; }, note: '' },
  elec: { name: 'Electrode effects', why: q => (!(q.model === 'thin' || q.cfg === 'plane') ? 'resolved double layers have no electrode effects here' : q.kc || (q.iface === 'leak' && (q.sc || q.sp)) ? '' : 'no electrode effect is switched on'), drop: q => { q.sc = 0; q.sp = 0; q.kc = 0; }, note: 'potential against concentration, potential against pressure, capacitance against pressure' },
};
const mechanismsOf = form => Object.entries(MECHANISMS).map(([key, m]) => ({ key, name: m.name, note: m.note, why: m.why(form) }));
/* the form without the named mechanisms; one that is not in the model is refused by name */
function without(form, keys) {
  const q = JSON.parse(JSON.stringify(form)); need(keys.length > 0, 'choose at least one mechanism');
  for (const k of keys) { need(MECHANISMS[k], `unknown mechanism ${k}`); const w = MECHANISMS[k].why(form); need(!w, `${MECHANISMS[k].name}: ${w}`); }
  for (const k of keys) MECHANISMS[k].drop(q); return q;
}
/* full and runs[key]: { t, V }; none: the run without all of them (optional; needed to tell the interaction from the rest)
   -> { t, V, parts: [{ key, name, V }], remainder, interaction | null, peak: { step, t, V, parts, remainder } } */
function splitResult(full, runs, none = null) {
  const t = Float64Array.from(full.t), V = Float64Array.from(full.V), n = t.length;
  const on = R => { need(R.t[0] <= t[0] && R.t[R.t.length - 1] >= t[n - 1] * (1 - 1e-9), 'a run without a mechanism does not cover the time of the full run'); return interpolate(R.t, R.V, t); };
  const parts = Object.entries(runs).map(([key, R]) => { const w = on(R); return { key, name: MECHANISMS[key]?.name || key, V: V.map((v, j) => v - w[j]) }; }); need(parts.length > 0, 'no mechanism was left out');
  const remainder = V.map((v, j) => v - parts.reduce((s, q) => s + q.V[j], 0)), V0 = none ? on(none) : null, interaction = V0 && remainder.map((v, j) => v - V0[j]);
  let ip = 0; for (let j = 0; j < n; j++) if (Math.abs(V[j]) > Math.abs(V[ip])) ip = j;
  return { t, V, parts, remainder, interaction, peak: { step: ip, t: t[ip], V: V[ip], parts: parts.map(q => ({ key: q.key, V: q.V[ip] })), remainder: remainder[ip], interaction: interaction && interaction[ip] } };
}

/* ---------- voltage contributions 2: the potential along a path, split exactly ---------- */
/* Across a face the solver's flux of ion i is N = phi_f (v cbar - D (cQ - cP)/d), with v = h w/phi_f - D (z dpsi + Om dp/RT)/d and
   cbar = cP + theta (cQ - cP), theta = (1 - B(x))/x, x = v d/D (B: Bernoulli). It is an identity of the Scharfetter-Gummel
   flux, so i/F = sum z N gives dpsi of the face as a sum of four terms with nothing left over:
     convection (streaming), diffusion (junction), barodiffusion, and the ohmic drop of the current that flows.
   So the sum gives V by construction, and what is left at the half cells of the electrodes is counted as ohmic: a small
   `closure` shows that the bookkeeping is complete, not that a term is right. The terms are tested against closed forms, and
   against ohmic = 0 in 1D at open circuit.
   Along a path from the reference to the floating electrode they add up, with the change of the two double layers, to V.
   1D: the path is unique. 2D, 3D: the sum is the same for every path, the terms are not: they belong to the path. */
const theta = x => { const a = Math.abs(x); if (a < 1e-4) return 0.5 - x / 12; const b = x > 700 ? 0 : x / Math.expm1(x); return (1 - b) / x; };
const TERMS = { convection: 'Streaming (ions carried by the liquid)', diffusion: 'Diffusion (junction potential)', baro: 'Barodiffusion', ohmic: 'Ohmic drop of the current', layerRef: 'Double layer, reference electrode', layerFloat: 'Double layer, floating electrode' };
/* where: 2D { r } (m); 3D { xRef, xFloat, y, z } (m): up from the reference pad at xRef, along at the height z, down at
   xFloat (pads), or straight from end to end (end electrodes: y, z). -> { cells, from, to } boundary faces' indices */
function electrodePath(sim, where = {}) {
  const G = sim.G, g = sim.P.geom, m = modeOf(sim), bf = (cell, kind) => { for (let b = 0; b < G.bP.length; b++) if (G.bP[b] === cell && G.bK[b] === kind) return b; return -1; };
  if (m !== '3d') {
    let i = 0;
    if (m === '2d') { need(isNum(where.r) && where.r >= 0 && where.r <= G.R, `give the radius of the path, 0 to ${G.R} m`); i = nearest(G.rc, where.r); need(G.rc[i] < Math.min(g.Ret ?? G.R, G.R) && G.rc[i] < Math.min(g.Reb ?? G.R, G.R), 'the path must start and end on an electrode: choose a smaller radius'); }
    return { cells: Array.from({ length: G.nz }, (_, j) => G.cell(i, j)), from: bf(G.cell(i, 0), 'bottom'), to: bf(G.cell(i, G.nz - 1), 'top'), label: m === '1d' ? 'across the layer' : `straight up at r = ${G.rc[i]} m`, unique: m === '1d' };
  }
  for (const k of ['y', 'z']) need(isNum(where[k]) && where[k] >= 0, `give ${k} of the path (m)`);
  const j = nearest(G.yc, where.y), k = nearest(G.zc, where.z), cells = [];
  if (g.eType === 'ends') { for (let i = 0; i < G.nx; i++) cells.push(G.cell(i, j, k)); return { cells, from: bf(cells[0], 'end0'), to: bf(cells[cells.length - 1], 'end1'), label: `along the strip at y = ${G.yc[j]} m, z = ${G.zc[k]} m`, unique: false }; }
  for (const q of ['xRef', 'xFloat']) need(isNum(where[q]), `give ${q}, a position over a pad (m)`);
  const pad = Math.min(g.padL, g.Lx * 0.45), a = nearest(G.xc, where.xRef), b = nearest(G.xc, where.xFloat); need(G.xc[a] < pad && G.xc[b] > g.Lx - pad, `xRef must lie on the left pad (0 to ${pad} m) and xFloat on the right one (${g.Lx - pad} to ${g.Lx} m)`);
  for (let l = 0; l <= k; l++) cells.push(G.cell(a, j, l)); for (let i = a + 1; i <= b; i++) cells.push(G.cell(i, j, k)); for (let l = k - 1; l >= 0; l--) cells.push(G.cell(b, j, l));
  return { cells, from: bf(cells[0], 'bottom'), to: bf(cells[cells.length - 1], 'bottom'), label: `from the left pad at x = ${G.xc[a]} m, along at y = ${G.yc[j]} m and z = ${G.zc[k]} m, to the right pad at x = ${G.xc[b]} m`, unique: false };
}
function faceMap(G) { if (!faceMap.c.has(G)) { const m = new Map(); for (let f = 0; f < G.fP.length; f++) m.set(G.fP[f] * G.N + G.fQ[f], f); faceMap.c.set(G, m); } return faceMap.c.get(G); }
faceMap.c = new WeakMap();
/* the terms at one stored step (V) -> { terms, sum, V, closure (sum - V), current: density through the path's faces (A/m2) } */
function pathTerms(sim, step, path) {
  need(!sim.pnp, 'the split along a path is defined for thin double layers: in resolved ones diffusion and conduction cancel inside the layer and neither is a contribution to the voltage');
  checkStep(sim, step); need(step > 0, 'the first stored step is the state at rest'); need(path.from >= 0 && path.to >= 0, 'the path does not touch both electrodes');
  const G = sim.G, P = sim.P, io = P.ions, cp = P.coupling || {}, f = sim.fields(step), T = io.T || 298.15, VT = RG * T / FC, RT = RG * T, flow = cp.flow && sim.mech(), grad = P.load.kind === 'gradient', baro = !!cp.baro;
  const M = faceMap(G), terms = { convection: 0, diffusion: 0, baro: 0, ohmic: 0, layerRef: 0, layerFloat: 0 }, current = [];
  const ion = [{ z: 1, D: io.Dp, O: baro ? io.Op : 0, h: cp.flow ? io.hp : 1, c: f.cp }, { z: -1, D: io.Dm, O: baro ? io.Om : 0, h: cp.flow ? io.hm : 1, c: f.cm }];
  for (let n = 1; n < path.cells.length; n++) {
    const a = path.cells[n - 1], b = path.cells[n], ab = M.get(a * G.N + b), e = ab ?? M.get(b * G.N + a); need(e !== undefined, 'the path jumps between cells that do not touch');
    const s = ab === undefined ? -1 : 1, A = G.fP[e], B = G.fQ[e], d = G.fD[e], phf = 0.5 * (f.phi[A] + f.phi[B]), dps = (f.psi[B] - f.psi[A]) / VT, dp = f.p[B] - f.p[A], w = flow && !grad ? -P.mech.k * dp / d : 0, dpr = (baro || grad ? dp : 0) / RT;
    let S = 0, cv = 0, df = 0, br = 0, i = 0;
    for (const q of ion) {
      const v = q.h * w / phf - q.D * (q.z * dps + q.O * dpr) / d, cbar = q.c[A] + theta(v * d / q.D) * (q.c[B] - q.c[A]), g = phf * q.D / d;
      S += g * cbar; cv += q.z * q.h * w * cbar; df -= q.z * g * (q.c[B] - q.c[A]); br -= q.z * g * cbar * q.O * dpr; i += q.z * phf * (v * cbar - q.D * (q.c[B] - q.c[A]) / d);
    }
    const u = s * VT / S; terms.convection += u * cv; terms.diffusion += u * df; terms.baro += u * br; terms.ohmic -= u * i; current.push(s * FC * i);
  }
  const xdl = sim.out.xdl[step], V = sim.out.V[step];
  // half cells at the electrodes: only a current makes a drop there; wall potential = potential of the metal + double layer
  terms.ohmic += f.psi[path.cells[0]] - xdl[path.from] + (V + xdl[path.to] - f.psi[path.cells[path.cells.length - 1]]);
  terms.layerRef = xdl[path.from]; terms.layerFloat = -xdl[path.to];
  const sum = Object.values(terms).reduce((x, y) => x + y, 0);
  return { terms, sum, V, closure: sum - V, current };
}
/* 2D with electrodes over both faces: the mean of pathTerms over all vertical paths, weighted by area. Every path gives V, so
   the mean does; the two layer terms then hold only the net charge of an electrode, which is zero at open circuit. */
function meanTerms(sim, step) {
  const G = sim.G, g = sim.P.geom; need(modeOf(sim) === '2d', 'the mean over all paths exists for the disc (2D) only'); need((g.Ret ?? G.R) >= G.R && (g.Reb ?? G.R) >= G.R, 'the mean over all paths needs electrodes that cover both faces');
  const out = Object.fromEntries(Object.keys(TERMS).map(k => [k, 0])), lo = { ...out }, hi = { ...out }; let sum = 0;
  for (let i = 0; i < G.nr; i++) { const q = pathTerms(sim, step, electrodePath(sim, { r: G.rc[i] })), w = (G.r[i + 1] ** 2 - G.r[i] ** 2) / G.R ** 2; for (const k of Object.keys(out)) { const v = q.terms[k]; out[k] += w * v; lo[k] = i ? Math.min(lo[k], v) : v; hi[k] = i ? Math.max(hi[k], v) : v; } sum += w * q.sum; }
  return { terms: out, lowest: lo, highest: hi, sum, V: sim.out.V[step], closure: sum - sim.out.V[step], paths: G.nr };
}

/* ---------- simulation against measurement ---------- */
/* y(t) on an increasing grid, linear; NaN outside */
function interpolate(tx, y, t) {
  const n = tx.length, one = x => { if (!(x >= tx[0] && x <= tx[n - 1])) return NaN; let lo = 0, hi = n - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; if (tx[m] <= x) lo = m; else hi = m; } return tx[hi] > tx[lo] ? y[lo] + (y[hi] - y[lo]) * (x - tx[lo]) / (tx[hi] - tx[lo]) : y[lo]; };
  return typeof t === 'number' ? one(t) : Float64Array.from(t, one);
}
const inOrder = (t, V, what) => { need(t && V && t.length === V.length && t.length > 0, `${what}: t and V must have the same length`); for (let i = 0; i < t.length; i++) { need(isNum(t[i]) && isNum(V[i]), `${what}: row ${i} has no number`); need(!i || t[i] > t[i - 1], `${what}: the time does not increase at row ${i}`); } };
/* compareMeasured of the original page: the recording, shifted and taken from its value at t0 (the end of the first phase of
   the load), against every time step of the simulation, all steps counted alike. Kept to reproduce the original numbers:
   the steps crowd into the ramps, so its rms and scale follow the ramps more than the holds. */
function compareOriginal(sim, meas, { shift, t0 }) {
  const o = sim, m = meas, v0 = interpolate(m.t, m.V, Math.max(m.t[0], t0 - shift)); if (!fin(v0)) return null;
  let ss = 0, ms = 0, mm = 0, n = 0, pkS = 0, pkM = 0, sm = 0, smm = 0;
  for (let j = 0; j < o.t.length; j++) {
    const tm = o.t[j] - shift; if (tm < m.t[0] || tm > m.t[m.t.length - 1]) continue;
    const vm = interpolate(m.t, m.V, tm) - v0, vs = o.V[j]; if (!fin(vm)) continue;
    ss += vs * vs; ms += vm * vs; mm += vm * vm; sm += vs; smm += vm; n++; pkS = Math.max(pkS, Math.abs(vs)); pkM = Math.max(pkM, Math.abs(vm));
  }
  if (n < 5 || !(ss > 0) || !(mm > 0)) return null;
  const k = ms / ss, rms = Math.sqrt(Math.max(0, mm - 2 * k * ms + k * k * ss) / n), rmsRaw = Math.sqrt((mm - 2 * ms + ss) / n), cov = ms / n - (sm / n) * (smm / n), r = cov / Math.sqrt((ss / n - (sm / n) ** 2) * (mm / n - (smm / n) ** 2));
  return { k, rms, rmsRaw, r, pkS, pkM, ratio: pkS / pkM, n };
}
const WEIGHTS = { points: 'every measured point counts the same', time: 'every second counts the same (each point weighs half the time to its neighbours)' };
const ALIGN = { none: 'as recorded', value: 'a stated rest voltage is taken off', at: 'the recording is taken from its value at a stated time', fit: 'the offset that fits best is taken off (one fitted number)' };
/* a stretch without points under weights of time: the user states what it counts */
const GAPS = { span: 'the two points beside a stretch without points stand for all of its time', cut: 'a stretch without points longer than a stated time counts nothing' };
/* residuals = measured - simulated at the measured times inside the window; the simulation is read between its steps.
   opts, all to be stated by the caller, nothing is assumed: shift (s, added to the time of the recording), window [from, to]
   (s, on the clock of the simulation), weights 'points'|'time', align 'none'|'value'|'at'|'fit' with value (V) or at (s, clock of
   the simulation), scale true|false (also fit one factor on the simulation); with weights 'time' also gaps 'span'|'cut', and with
   'cut' gapMax (s). leftAfter: for each point of the recording the rows left out before the next one, only reported.
   Nothing is filled in.
   -> { n, t, measured (V, shifted and aligned), simulated (V, times the factor), residual, w, rms, bias, worst: { t, V }, R2, r,
        offset (V, what was taken off), k (factor or 1), fitted (count), span (V),
        weighting: { sum, largest: { w, t, timesMedian }, zero (points without weight), covered [first, last point] (s), left (rows
          left out between the points of the window), stretches: up to 5 longest between neighbouring points { from, to, length, left, share: part of
          the whole weight that comes from this stretch (null with weights 'points'), counted } } }
   rms, bias, R2, r and the fitted numbers use the normalised weights w (sum 1); worst looks at points with a weight. */
function score(sim, meas, opts = {}) {
  inOrder(meas.t, meas.V, 'recording'); inOrder(sim.t, sim.V, 'simulation');
  const { shift, window: W, weights, align, scale } = opts;
  need(isNum(shift), 'state the time shift (s)'); need(Array.isArray(W) && W.length === 2 && W.every(isNum) && W[1] > W[0], 'state the window as two times (s), the second later than the first');
  need(WEIGHTS[weights], `state the weights: ${Object.keys(WEIGHTS).join(' or ')}`); need(ALIGN[align], `state the alignment: ${Object.keys(ALIGN).join(', ')}`); need(typeof scale === 'boolean', 'state whether a factor is fitted');
  if (weights === 'time') { need(GAPS[opts.gaps], `state what a stretch without points counts: ${Object.keys(GAPS).join(' or ')}`); if (opts.gaps === 'cut') need(isNum(opts.gapMax) && opts.gapMax > 0, 'state the longest time between two points that still counts (s)'); }
  need(W[0] >= sim.t[0] && W[1] <= sim.t[sim.t.length - 1] * (1 + 1e-9), `the window must lie inside the simulation, ${sim.t[0]} to ${sim.t[sim.t.length - 1]} s`);
  need(!opts.leftAfter || opts.leftAfter.length === meas.t.length, 'leftAfter needs one number for each point of the recording');
  const t = [], raw = [], after = []; for (let i = 0; i < meas.t.length; i++) { const x = meas.t[i] + shift; if (x >= W[0] && x <= W[1]) { t.push(x); raw.push(meas.V[i]); after.push(opts.leftAfter ? opts.leftAfter[i] : 0); } }
  need(t.length >= 5, `only ${t.length} measured points lie in the window; at least 5 are needed`);
  const n = t.length, s = interpolate(sim.t, sim.V, Float64Array.from(t, x => Math.min(x, sim.t[sim.t.length - 1]))), w = new Float64Array(n);
  const kept = d => weights !== 'time' || opts.gaps === 'span' || d <= opts.gapMax * (1 + 1e-9);
  if (weights === 'points') w.fill(1 / n);
  else { let all = 0; for (let i = 1; i < n; i++) { const d = t[i] - t[i - 1]; if (kept(d)) { all += d; w[i - 1] += d / 2; w[i] += d / 2; } } need(all > 0, 'every stretch between two points is longer than the stated time: nothing is left to compare'); for (let i = 0; i < n; i++) w[i] /= all; }
  const zero = w.reduce((c, v) => c + (v === 0), 0); need(n - zero >= 5, `only ${n - zero} points have a weight; at least 5 are needed`);
  const avg = a => { let q = 0; for (let i = 0; i < n; i++) q += w[i] * a(i); return q; };
  let offset = 0, k = 1;
  if (align === 'value') { need(isNum(opts.value), 'state the rest voltage (V)'); offset = opts.value; }
  if (align === 'at') { need(isNum(opts.at), 'state the time of the reference (s)'); offset = interpolate(meas.t, meas.V, opts.at - shift); need(fin(offset), 'the recording has no value at the time of the reference'); }
  const ms = avg(i => s[i]), mv = avg(i => raw[i]);
  if (align === 'fit' && scale) { const vv = avg(i => (s[i] - ms) ** 2); need(vv > 0, 'the simulated voltage does not change in the window: no factor can be fitted'); k = avg(i => (s[i] - ms) * (raw[i] - mv)) / vv; offset = mv - k * ms; }
  else if (align === 'fit') offset = mv - ms;
  else if (scale) { const vv = avg(i => s[i] ** 2); need(vv > 0, 'the simulated voltage is zero in the window: no factor can be fitted'); k = avg(i => s[i] * (raw[i] - offset)) / vv; }
  const measured = Float64Array.from(raw, v => v - offset), simulated = s.map(v => k * v), residual = measured.map((v, i) => v - simulated[i]);
  const mm = avg(i => measured[i]), sst = avg(i => (measured[i] - mm) ** 2), sse = avg(i => residual[i] ** 2), sm = avg(i => simulated[i]), vs = avg(i => (simulated[i] - sm) ** 2), cov = avg(i => (simulated[i] - sm) * (measured[i] - mm));
  let iw = -1, big = 0; for (let i = 0; i < n; i++) { if (w[i] > 0 && (iw < 0 || Math.abs(residual[i]) > Math.abs(residual[iw]))) iw = i; if (w[i] > w[big]) big = i; }
  const total = t.reduce((q, x, i) => q + (i && kept(x - t[i - 1]) ? x - t[i - 1] : 0), 0), order = Float64Array.from(w).sort(), median = (order[(n - 1) >> 1] + order[n >> 1]) / 2;
  const stretches = Array.from({ length: n - 1 }, (_, i) => ({ from: t[i], to: t[i + 1], length: t[i + 1] - t[i], left: after[i] })).sort((p, q) => q.length - p.length).slice(0, 5).map(q => ({ ...q, share: weights === 'points' ? null : kept(q.length) ? q.length / total : 0, counted: kept(q.length) }));
  const weighting = { sum: w.reduce((p, q) => p + q, 0), largest: { w: w[big], t: t[big], timesMedian: median > 0 ? w[big] / median : NaN }, zero, covered: [t[0], t[n - 1]], left: after.slice(0, -1).reduce((p, q) => p + q, 0), stretches };
  return { n, t: Float64Array.from(t), measured, simulated, residual, w, rms: Math.sqrt(sse), bias: avg(i => residual[i]), worst: { t: t[iw], V: residual[iw] }, R2: sst > 0 ? 1 - sse / sst : NaN, r: sst > 0 && vs > 0 ? cov / Math.sqrt(sst * vs) : NaN, offset, k, fitted: (align === 'fit') + scale, span: max(measured) - min(measured), weighting };
}

/* ---------- conservation ---------- */
/* balances from the stored steps, recomputed from the model equations and not from the solver's residuals.
   salt: change of the co-ion in the gel against what left with the liquid and through the electrodes; liquid: the same for the
   liquid; charge: current into one electrode + the other + the voltmeter. Each error is relative to `scale`. The stored fields are
   single precision (6e-8), so an inventory balance cannot be better than about 1e-7 of the inventory, nor the currents
   better than `rounding` (the potential step at the wall times the conductance of half a cell). strain: liquid fraction from
   the flow against the one from the compression of the network, two results of different discretisations: it shrinks when the mesh and the time steps are refined together. */
function conservation(sim) {
  const G = sim.G, P = sim.P, o = sim.out, io = P.ions, T = io.T, VT = RG * T / FC, flow = P.coupling.flow && P.load.kind !== 'gradient' && !!sim.mech(), S = o.t.length, zco = sim.zco, h = flow ? (zco > 0 ? io.hp : io.hm) : 1;
  const g = P.geom, three = G.mode === '3d', dr = g.drain || {}, nB = G.bP.length, el = new Int8Array(nB), out = new Uint8Array(nB), pad = three && g.eType !== 'ends' ? Math.min(g.padL, g.Lx * 0.45) : 0, tol = three ? 1e-9 * g.Lx : 0;
  for (let b = 0; b < nB; b++) {
    const k = G.bK[b];
    if (three) { if (g.eType === 'ends') el[b] = k === 'end1' ? 1 : k === 'end0' ? 2 : 0; else if (k === 'bottom') el[b] = G.bX[b] >= g.Lx - pad - tol ? 1 : G.bX[b] <= pad + tol ? 2 : 0; out[b] = +!!(el[b] ? dr.bottom : k === 'top' ? ((G.bX[b] - g.x0) ** 2 + G.bY[b] ** 2 <= g.a * g.a ? dr.top : dr.free) : k === 'bottom' ? false : dr.side); }
    else { const one = G.nr === 1, R = G.R; if (k === 'top' && (one || G.bR[b] < Math.min(g.Ret ?? R, R))) el[b] = 1; if (k === 'bottom' && (one || G.bR[b] < Math.min(g.Reb ?? R, R))) el[b] = 2; out[b] = +!!(k === 'side' ? !one && dr.side : el[b] === 1 ? dr.top : el[b] === 2 ? dr.bottom : dr.free); }
  }
  let volume = 0; for (const v of G.vol) volume += v;
  const inv = f => { let c = 0, l = 0; const cc = zco > 0 ? f.cp : f.cm; for (let k = 0; k < G.N; k++) { c += f.phi[k] * cc[k] * G.vol[k]; l += f.phi[k] * G.vol[k]; } return { c, l }; };
  let f0 = sim.fields(0), a0 = inv(f0), gone = 0, left = 0, saltErr = 0, liqErr = 0, chErr = 0, chScale = 0, chRound = 0, strain = 0, strainMax = 0; const c0 = a0.c, l0 = a0.l;
  for (let s = 1; s < S; s++) {
    const f = sim.fields(s), dt = o.t[s] - o.t[s - 1], cc = zco > 0 ? f.cp : f.cm; let I1 = 0, I2 = 0, rd = 0;
    for (let b = 0; b < nB; b++) {
      const k = G.bP[b], A = G.bA[b];
      if (flow && out[b]) { const w = P.mech.k * f.p[k] / G.bH[b]; left += w * A * dt; gone += h * w * (w > 0 ? cc[k] : io.c0) * A * dt; }
      if (el[b] && !sim.pnp) { const sig = FC * FC * f.phi[k] * (io.Dp * f.cp[k] + io.Dm * f.cm[k]) / (RG * T), j = sig / G.bH[b] * (f.psi[k] - (el[b] === 1 ? o.V[s] : 0) - o.xdl[s][b]); gone += zco * j / (2 * FC) * A * dt; rd += sig / G.bH[b] * A * 6e-8 * (Math.abs(f.psi[k]) + Math.abs(o.xdl[s][b])); if (el[b] === 1) I1 += j * A; else I2 += j * A; chScale = Math.max(chScale, Math.abs(j) * A); }
    }
    chRound = Math.max(chRound, rd); const a = inv(f); saltErr = Math.max(saltErr, Math.abs(a.c - c0 + gone) / c0); liqErr = Math.max(liqErr, flow ? Math.abs(a.l - l0 + left) / l0 : 0);
    if (!sim.pnp) chErr = Math.max(chErr, Math.abs(I1 + I2), Math.abs(I1 - o.V[s] / (P.elec.Rin > 0 ? P.elec.Rin : Infinity)));
    if (flow) { let e = 0, m = 0; for (let k = 0; k < G.N; k++) { e += Math.abs(f.phi[k] - io.phi0 - f.ev[k]) * G.vol[k]; m += Math.abs(f.ev[k]) * G.vol[k]; } strain = Math.max(strain, e / volume); strainMax = Math.max(strainMax, m / volume); }
  }
  return { steps: S - 1, salt: { error: saltErr, scale: 'salt in the gel at the start', inventory: c0 }, liquid: flow ? { error: liqErr, scale: 'liquid in the gel at the start', left: left / l0 } : null,
    charge: sim.pnp ? null : { error: chErr, unit: 'A', rounding: chRound, largestFaceCurrent: chScale }, strain: flow ? { error: strainMax > 0 ? strain / strainMax : 0, scale: 'largest mean compression' } : null, newton: { most: max(o.iters), tolerance: 1e-10 } };
}

/* ---------- finer time steps of the mechanics ---------- */
/* The engine marches the unit response with 8 implicit steps per doubling of the time; nothing in its settings changes that.
   dt enters its equations only as dt*k, so the unchanged generator gives any sequence of steps when k is set before each of its
   levels. With 8 this returns the engine's own response to rounding. Put the result in P.mechM. steps: 8, 16, 24, 32... */
function* mechanicsSteps(PzSim, P, steps, out) {
  need(Number.isInteger(steps) && steps >= 8 && steps % 8 === 0 && steps <= 128, 'the steps per doubling of the mechanics must be 8, 16, 24, ... up to 128');
  const probe = PzSim.create({ ...P, mechM: undefined }); if (!probe.needMech) { out.result = null; return; }
  const g = P.geom, G = probe.G, pr = probe.prog, three = g.mode === '3d', one = g.mode === '1d', R = g.R, dr = g.drain || {}, d = k => !!dr[k], rep = steps / 8, t0 = Math.min(pr.ramp / (2 * pr.K), pr.tEnd / 1e5), end = Math.max(pr.tEnd * 1.05, t0 * 16), tau = [];
  for (let t = 0, l = 0; t < end; l++) for (let r = 0; r < rep && t < end; r++) { const h = t0 / rep * 2 ** l; tau.push(h); t += 8 * h; }
  const m = { E: P.mech.E, nu: P.mech.nu, k: P.mech.k * tau[0], bonded: !!g.bonded, tmin: 1, tmax: 8 * (2 ** tau.length - 1) * (1 - 1e-9),
    ...(three ? { a: g.a, x0: g.x0, eType: g.eType, padL: g.eType !== 'ends' ? Math.min(g.padL, g.Lx * 0.45) : 0, drain: { side: d('side'), free: d('free'), top: d('top'), bottom: d('bottom') } }
      : { a: one ? R : Math.min(g.a ?? R, R), Ret: one ? R : Math.min(g.Ret ?? R, R), Reb: one ? R : Math.min(g.Reb ?? R, R), confined: one, drain: one ? { side: false, free: false, top: d('top'), bottom: d('bottom') } : { side: d('side'), free: d('free'), top: d('top'), bottom: d('bottom') } }) };
  const job = {}, gen = three ? PzSim.mechUnit3(G, m, job) : PzSim.mechUnit(G, m, job); if (three) gen.next();
  for (let l = 0; l < tau.length; l++) { m.k = P.mech.k * tau[l] / 2 ** l; need(!gen.next().done, 'the mechanics ended early'); yield (l + 1) / tau.length; }
  need(gen.next().done, 'the mechanics did not end'); const T = []; let t = 0; for (const h of tau) for (let s = 0; s < 8; s++) T.push(t += h);
  need(T.length === job.result.t.length, 'the steps of the mechanics do not match'); out.result = { ...job.result, t: Float64Array.from(T) };
}
function mechanicsResponse(PzSim, P, steps) { const out = {}; for (const _ of mechanicsSteps(PzSim, P, steps, out)); return out.result; }

/* ---------- refinement ---------- */
const CONVERGENCE = { few: 'not enough levels: at least three are needed', noise: 'no change above rounding', oscillating: 'the changes do not shrink in one direction: no error can be given', slow: 'the changes do not shrink: not converging on these meshes', order: 'the changes shrink, but not at a steady order between 0.4 and 3: the estimate is weak', steady: 'the changes shrink at a steady order: consistent with convergence on these levels' };
/* values: one number on 3 or more levels, coarse to fine; h: their cell or step sizes, any unit. For the last three levels the
   observed order p solves (f1-f2)/(f2-f3) = (h1^p-h2^p)/(h2^p-h3^p); band = 1.25 |f3 - extrapolated| (Roache's grid index).
   With 4 or more levels the order is computed for each triple and must agree within 0.5 to be called steady; with three it can
   only be 'order' or worse, as one order cannot show that it is steady. A band is an estimate for these levels, not a bound. */
function refinement(values, h) {
  need(values.length === h.length && values.every(isNum) && h.every(v => isNum(v) && v > 0), 'one number and one size per level are needed'); for (let i = 1; i < h.length; i++) need(h[i] < h[i - 1], 'the levels must go from coarse to fine');
  const n = values.length, steps = values.slice(1).map((v, i) => v - values[i]), base = { levels: n, changes: steps, order: null, orders: [], extrapolated: null, band: null, relative: null }; if (n < 3) return { ...base, verdict: 'few', text: CONVERGENCE.few };
  const say = (verdict, more = {}) => ({ ...base, ...more, verdict, text: CONVERGENCE[verdict] }), big = Math.max(...values.map(Math.abs)); if (steps.every(s => Math.abs(s) <= 1e-9 * big)) return say('noise');
  const orderOf = i => { const e = steps[i] / steps[i + 1], [a, b, c] = [h[i], h[i + 1], h[i + 2]], F = p => (a ** p - b ** p) / (b ** p - c ** p) - e; if (!(e > 0) || !fin(e)) return NaN; let lo = 0.01, hi = 12; if (F(lo) * F(hi) > 0) return NaN; for (let q = 0; q < 80; q++) { const m = (lo + hi) / 2; if (F(lo) * F(m) <= 0) hi = m; else lo = m; } return (lo + hi) / 2; };
  const last = steps.slice(-2), orders = steps.slice(1).map((_, i) => orderOf(i)); base.orders = orders;
  if (last[0] * last[1] <= 0) return say('oscillating'); const p = orders[orders.length - 1]; if (!fin(p)) return say('slow');
  const f3 = values[n - 1], ext = f3 + (f3 - values[n - 2]) * h[n - 1] ** p / (h[n - 2] ** p - h[n - 1] ** p), band = 1.25 * Math.abs(ext - f3), more = { order: p, extrapolated: ext, band, relative: band / Math.abs(f3) };
  const steady = n >= 4 && p >= 0.4 && p <= 3 && orders.slice(-2).every(q => fin(q) && Math.abs(q - p) <= 0.5); return say(steady ? 'steady' : 'order', more);
}
/* cells across the layer that drains during one ramp, sqrt(cv ramp) thick: below about 5 the voltage of the ramp follows the mesh */
function drainageLayer(sim) {
  const { cv } = sim.scales, G = sim.G; if (!sim.mech() || !(cv > 0)) return null; const depth = Math.sqrt(cv * sim.prog.ramp), h = G.mode === '3d' ? Math.max(G.x[1] - G.x[0], G.z[1] - G.z[0]) : G.nr > 1 ? Math.max(G.r[1] - G.r[0], G.z[1] - G.z[0]) : G.z[1] - G.z[0]; return { depth, cell: h, cells: depth / h };
}

/* ---------- what the engine does not resolve or leaves out ---------- */
/* An electrode that lets liquid out has p = 0 at its wall, so what follows the pressure there does nothing: neither the
   capacitance (kC) nor the potential (sp, which acts through the leak r_p). The engine takes the pressure of the centre of the
   last cell, not of the wall, and makes a voltage out of it. The cells would have to be much thinner than the layer drained
   during a ramp; until then a finer mesh changes the voltage at the end of a ramp little, so a mesh study does not show the
   error. Its size depends on the cell and is not estimated here. Not concerned: a closed electrode, a pressure that acts on
   the other electrode, sp without a leak, resolved layers, a given pressure difference, and no pressure at all (no coupling).
   P: the engine's parameters (sim.P) -> null, or { electrodes: ['top', 'bottom', 'pads' or 'ends'],
   causes: [{ key: 'kC' or 'sp', evidence: one measured case, not a correction }] } */
const EVIDENCE = {   // eutecto in 1D, drained at the top; hold: 60 s after the ramp. research/pzsim-qualification/README.md, limit 5
  kC: { case: 'eutecto', dim: '1d', drained: 'top', load: 1e4, ramp: 0.3, engine: [{ cells: 40, V: 0.346e-3 }, { cells: 80, V: 0.342e-3 }, { cells: 1280, V: 0.117e-3 }], independent: 0.0022e-3 },
  sp: { case: 'eutecto', dim: '1d', drained: 'top', load: 1e4, ramp: 0.3, sp: 1e-7, engine: [{ cells: 40, V: 0.0375e-3 }, { cells: 80, V: 0.0372e-3 }, { cells: 1280, V: 0.0169e-3 }], independent: 0.0022e-3, hold: { time: 60, cells: 40, V: 0.218e-3, independent: -0.0033e-3 } },
};
function unresolvedVoltage(P) {
  const el = P.elec || {}, g = P.geom, dr = g.drain || {}, cp = P.coupling || {}, three = g.mode === '3d'; if ((el.model === 'pnp' && !three) || P.load?.kind === 'gradient' || !(cp.flow || cp.baro || cp.compact)) return null;
  const causes = [...(el.kC ? ['kC'] : []), ...(el.sp && fin(el.rp) && el.rp > 0 ? ['sp'] : [])];
  const electrodes = three ? (dr.bottom ? [g.eType === 'ends' ? 'ends' : 'pads'] : []) : [...(dr.top ? ['top'] : []), ...(dr.bottom && el.pSide !== 'top' ? ['bottom'] : [])];
  return causes.length && electrodes.length ? { electrodes, causes: causes.map(key => ({ key, evidence: EVIDENCE[key] })) } : null;
}
/* The engine moves the liquid with the pressure alone, w = -k grad p. The liquid in a charged gel carries the charge
   rho = F(c+ - c-) per volume, so an electric field also pushes it: the balance of the forces on the liquid (friction w/k, as in
   Darcy's law) is w = -k(grad p + rho grad psi). With the current i = rho w - sigma grad psi = 0 (open circuit, no concentration
   gradient) this gives grad psi = -k rho grad p / (sigma + k rho^2), against the engine's -k rho grad p / sigma: smaller by 1 + N,
     N = k rho^2 / sigma,   and always |grad psi| < |grad p| / rho.
   This holds if k is the permeability without an electric field. A permeability measured with no current is k/(1 + N) and then
   gives a number below 1; inputs with a number of 1 or more cannot be such a permeability in this force balance.
   Local and linear, for the gel at rest, uniform, with both ions moving with the liquid (hp = hm = 1); no osmotic or Donnan
   stress. It says how large the left-out term is in the inputs; it is not a correction of a simulated voltage.
   P: the engine's parameters (SI) -> { N, k (m2/(Pa s)), rho (C/m3), sigma (S/m) } or { N: null, why } */
function feedback(P) {
  const io = P.ions, k = P.mech?.k, h = [io.hp ?? 1, io.hm ?? 1], cF = io.zF ? io.cF : 0, T = io.T || 298.15; if (!P.coupling?.flow || P.load?.kind === 'gradient') return { N: null, why: 'the liquid does not flow in this model' };
  if (h[0] !== 1 || h[1] !== 1) return { N: null, why: 'an ion is held back by the network (h is not 1): the force balance used for this number does not cover that' };
  const cp = io.c0 + (io.zF < 0 ? cF : 0), cm = io.c0 + (io.zF > 0 ? cF : 0), rho = FC * (cp - cm), sigma = FC * FC * io.phi0 * (io.Dp * cp + io.Dm * cm) / (RG * T); return { N: k * rho * rho / sigma, k, rho, sigma };
}

/* ---------- cost ---------- */
/* memory of the band matrices and stored steps, from the layouts of the engine (bytes), and the work of one factorisation */
function cost(counts, { mode, pnp = false, steps = 300 }) {
  const m = pnp ? 3 : 2, [a, b, c] = counts, N = mode === '3d' ? a * b * c : a * b, nf = mode === '3d' ? b * c : Math.min(a, b), kb = m * nf + m - 1, ions = 8 * m * N * (3 * kb + 1);
  const nN = mode === '3d' ? (a + 1) * (b + 1) * (c + 1) : (a + 1) * (b + 1), bw = mode === '3d' ? 4 * ((b + 1) * (c + 1) + c + 2) + 3 : 3 * (Math.min(a, b) + 2) + 2, mech = mode === '3d' ? 8 * 4 * nN * (bw + 1) : 8 * 3 * nN * (3 * bw + 1), store = 4 * (m + 1) * N * steps + 16 * N * 200;
  return { cells: N, unknowns: m * N, bytes: ions + mech + store, ions, mech, store, flopsPerFactor: 4 * m * N * kb * kb };
}

/* ---------- resolved double layers in 3D ---------- */
/* Not offered. This gives the reasons in numbers for one form of the in-plane strip: P in SI units (engineParams), lamD the true Debye length */
function resolvedLayers3D(PzSim, P, { ratio = null } = {}) {
  need(P.geom.mode === '3d', 'this is about the in-plane strip'); const io = P.ions, s = PzSim.scales(P), RT = RG * io.T, lam = ratio ? s.Lc / ratio : s.lamD, C = lam * 2 * FC * FC * io.c0 * io.phi0 / RT, size = Om => Math.cbrt(6 * Om / (Math.PI * 6.02214076e23));
  // cells that grow by 1.3 from lamD/3: both sides of the two pad edges, the thickness from the pads up, the width from the edge
  const g = P.geom, side = L => Math.ceil(Math.log(1 + 0.3 * L / (lam / 3)) / Math.log(1.3)), n = [2 * side(g.padL || g.Lx / 4) + 2 * side(s.Lc / 2), side(g.W / 2), side(g.H)], c = cost(n, { mode: '3d', pnp: true });
  const sx = [['no leak or reaction', fin(P.elec.rp) && P.elec.rp > 0], ['no potential that follows concentration or pressure', !!(P.elec.sc || P.elec.sp)], ['no capacitance that follows the pressure', !!P.elec.kC], ['no charge on the free gel surfaces next to the pads', true]].filter(x => x[1]).map(x => x[0]);
  return { offered: false, lamD: s.lamD, lamUsed: lam, capacitance: C, capacitanceStated: P.elec.Cdl, capacitanceFactor: C / P.elec.Cdl, ionSize: Math.max(size(io.Op), size(io.Om)), cells: n, cost: c, missing: sx };
}

export { FIELDS, VIEWS, fieldsOf, fieldProblem, fieldValues, stepAt, section, kymograph, runRange, MECHANISMS, mechanismsOf, without, splitResult, TERMS, electrodePath, pathTerms, meanTerms, interpolate, compareOriginal, WEIGHTS, GAPS, ALIGN, score, conservation, mechanicsSteps, mechanicsResponse, CONVERGENCE, refinement, drainageLayer, unresolvedVoltage, feedback, cost, resolvedLayers3D };
