// The engine (KPA-PZSIM-01, unchanged) at a small load on several meshes: node engine_runs.mjs <case> <dim> <mech steps> <counts> [...]
// Load 0.1 kPa (linear response), results scaled to 10 kPa like the reference. One line of JSON per run.
import * as Z from '../../components/electrochemistry/pzsim.mjs';
import { mechanicsResponse } from '../../components/electrochemistry/pzsim-analysis.mjs';
const [name, dim, mech, ...meshes] = process.argv.slice(2);
for (const c of meshes) {
  const n = c.split('x').map(Number), t0 = Date.now(), mesh = dim === '1d' ? { dim, nz: n[0], drain: { side: false, free: false, top: true, bottom: false } } : dim === '2d' ? { nr: n[0], nz: n[1] } : { nx: n[0], ny: n[1], nzp: n[2] };
  const P = Z.engineParams(Z.caseParams(name, { levels: '0.1', rest0: 0, rest: 0.01, ...mesh })); P.num = { rampSteps: 24, grow: 1.1 }; if (+mech !== 8) P.mechM = mechanicsResponse(Z.PzSim, P, +mech);
  const s = Z.PzSim.create(P); let r; do r = s.run(1000); while (!r.done); const at = x => s.out.V[s.out.t.findIndex(q => q >= x * (1 - 1e-9))] * 1e5;
  console.log(JSON.stringify({ case: name, dim, mech: +mech, mesh: n, ramp: at(0.3), hold: at(60.3), failed: r.failed, seconds: (Date.now() - t0) / 1000 }));
}
