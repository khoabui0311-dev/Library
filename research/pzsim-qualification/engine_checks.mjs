// Two further studies of KPA-PZSIM-01 (unchanged): node engine_checks.mjs pnp | wall. One line of JSON per run.
//  pnp   1D layer, blocking electrodes, drained at the top: resolved layers widened to L/lamD = ratio, against thin layers
//  wall  porosity change of the cell at the drained electrode, over its exact value (all of q/HA lost at once: 1), 60.3 s
import * as Z from '../../components/electrochemistry/pzsim.mjs';
const base = { dim: '1d', drain: { side: false, free: false, top: true, bottom: false }, levels: '0.1', rest0: 0, rest: 0.01 }, end = (r, x) => r.t.findIndex(q => q >= x * (1 - 1e-9));
if (process.argv[2] === 'pnp') for (const ratio of [0, 10, 20, 50, 200, 1000, 1e4]) {
  const r = Z.simulate(Z.caseParams('charged', { ...base, nz: 160, iface: 'block', ...(ratio ? { model: 'pnp', ratio } : {}) }), { num: { rampSteps: 24, grow: 1.1 } }), v = x => r.V[end(r, x)] * 1e5;
  console.log(JSON.stringify({ ratio: ratio || 'thin', ramp: v(0.3), hold: v(60.3), capacitance: ratio ? r.sim.scales.eps / r.sim.scales.lamUse * 100 : 10, failed: r.failed }));
}
else for (const [nz, rampSteps, grow] of [[40, 24, 1.1], [160, 24, 1.1], [320, 24, 1.1], [640, 24, 1.1], [1280, 24, 1.1], [640, 96, 1.02], [640, 384, 1.02], [1280, 192, 1.01]]) {
  const r = Z.simulate(Z.caseParams('charged', { ...base, nz }), { num: { rampSteps, grow } }), f = r.sim.fields(end(r, 60.3)), i = r.sim.G.cell(0, nz - 1);
  console.log(JSON.stringify({ nz, rampSteps, grow, lost: (r.sim.P.ions.phi0 - f.phi[i]) * r.scales.HA / 100 }));
}
