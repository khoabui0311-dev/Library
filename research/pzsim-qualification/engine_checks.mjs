// Further studies of KPA-PZSIM-01 (unchanged): node engine_checks.mjs pnp | wall | kc | sp. One line of JSON per run.
//  pnp   1D layer, blocking electrodes, drained at the top: resolved layers widened to L/lamD = ratio, against thin layers
//  wall  porosity change of the cell at the drained electrode, over its exact value (all of q/HA lost at once: 1), 60.3 s
//  kc    electrode whose capacitance follows the pressure (kC), with and without kC on the same mesh. Liquid leaves at that
//        electrode: p = 0 there, so the exact difference is 0 and what is printed is the error. Closed: the control
//  sp    the same for an electrode whose potential follows the pressure (s_p = 100 mV/MPa), with a leak. noleak: control
import * as Z from '../../components/electrochemistry/pzsim.mjs';
const base = { dim: '1d', drain: { side: false, free: false, top: true, bottom: false }, levels: '0.1', rest0: 0, rest: 0.01 }, end = (r, x) => r.t.findIndex(q => q >= x * (1 - 1e-9));
if (process.argv[2] === 'pnp') for (const ratio of [0, 10, 20, 50, 200, 1000, 1e4]) {
  const r = Z.simulate(Z.caseParams('charged', { ...base, nz: 160, iface: 'block', ...(ratio ? { model: 'pnp', ratio } : {}) }), { num: { rampSteps: 24, grow: 1.1 } }), v = x => r.V[end(r, x)] * 1e5;
  console.log(JSON.stringify({ ratio: ratio || 'thin', ramp: v(0.3), hold: v(60.3), capacitance: ratio ? r.sim.scales.eps / r.sim.scales.lamUse * 100 : 10, failed: r.failed }));
}
else if (process.argv[2] === 'kc') {
  const go = (name, o) => { const r = Z.simulate(Z.caseParams(name, { levels: '0.1', rest0: 0, rest: 0.01, ...o }), { num: { rampSteps: 24, grow: 1.1 } }); if (!r.ok) throw Error(r.failed); return [0.3, 60.3].map(t => r.V[end(r, t)] * 1e5); };
  const one = { dim: '1d', drain: base.drain }, on = k => ({ side: true, free: k === 3, top: k === 2, bottom: k === 3 }), pads = { kc: 0.05, u0: -150, rp: 1e5, cdl: 20 };
  const S = [...[40, 80, 320, 1280].map(nz => ['1d', 'open', 'eutecto', [nz], { ...one, nz }]), ...[40, 320].map(nz => ['1d', 'closed', 'eutecto', [nz], { dim: '1d', nz, drain: { ...base.drain, top: false, bottom: true } }]),
    ...[[15, 6], [30, 12], [60, 24]].flatMap(([nr, nz]) => [['2d', 'open', 'eutecto', [nr, nz], { nr, nz, drain: on(2) }], ['2d', 'closed', 'eutecto', [nr, nz], { nr, nz }]]), ...[[20, 4, 2], [40, 6, 4]].map(([nx, ny, nzp]) => ['3d', 'open', 'plane', [nx, ny, nzp], { nx, ny, nzp, ...pads, drain: on(3) }])];
  for (const [dim, electrode, name, mesh, o] of S) { const a = go(name, o), b = go(name, { ...o, kc: 0 }); console.log(JSON.stringify({ case: name, dim, electrode, mesh, ramp: a[0], hold: a[1], ramp_without_kC: b[0], hold_without_kC: b[1] })); }
}
else if (process.argv[2] === 'sp') {
  const go = (name, o) => { const r = Z.simulate(Z.caseParams(name, { levels: '0.1', rest0: 0, rest: 0.01, ...o }), { num: { rampSteps: 24, grow: 1.1 } }); if (!r.ok) throw Error(r.failed); return [0.3, 60.3].map(t => r.V[end(r, t)] * 1e5); };
  const on = (...k) => Object.fromEntries(['side', 'free', 'top', 'bottom'].map(x => [x, k.includes(x)])), e = { kc: 0, sp: 100 }, pads = { sp: 100, rp: 1e5, cdl: 20 };
  const S = [...[40, 80, 320, 1280].map(nz => ['1d', 'open', 'eutecto', [nz], { ...e, dim: '1d', nz, drain: on('top') }]), ...[40, 320].map(nz => ['1d', 'closed', 'eutecto', [nz], { ...e, dim: '1d', nz, drain: on('bottom') }]), ['1d', 'open, no leak', 'eutecto', [40], { ...e, dim: '1d', nz: 40, iface: 'block', drain: on('top') }], ['1d', 'open', 'charged', [40], { sp: 100, dim: '1d', nz: 40, drain: on('top') }],
    ...[[15, 6], [30, 12], [60, 24]].flatMap(([nr, nz]) => [['2d', 'open', 'eutecto', [nr, nz], { ...e, nr, nz, drain: on('side', 'top') }], ['2d', 'closed', 'eutecto', [nr, nz], { ...e, nr, nz }]]), ...[[20, 4, 2], [40, 6, 4]].map(([nx, ny, nzp]) => ['3d', 'open', 'plane', [nx, ny, nzp], { nx, ny, nzp, ...pads, drain: on('side', 'free', 'bottom') }])];
  for (const [dim, electrode, name, mesh, o] of S) { const a = go(name, o), b = go(name, { ...o, sp: 0 }); console.log(JSON.stringify({ case: name, dim, electrode, mesh, ramp: a[0], hold: a[1], ramp_without_sp: b[0], hold_without_sp: b[1] })); }
}
else for (const [nz, rampSteps, grow] of [[40, 24, 1.1], [160, 24, 1.1], [320, 24, 1.1], [640, 24, 1.1], [1280, 24, 1.1], [640, 96, 1.02], [640, 384, 1.02], [1280, 192, 1.01]]) {
  const r = Z.simulate(Z.caseParams('charged', { ...base, nz }), { num: { rampSteps, grow } }), f = r.sim.fields(end(r, 60.3)), i = r.sim.G.cell(0, nz - 1);
  console.log(JSON.stringify({ nz, rampSteps, grow, lost: (r.sim.P.ions.phi0 - f.phi[i]) * r.scales.HA / 100 }));
}
