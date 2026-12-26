"""gather the run records: collect.py <folder with 1d, 2d, 3d, pnp, wall, kc, sp .jsonl> -> engine.json"""
import json
import pathlib
import sys
here = pathlib.Path(__file__).parent
read = lambda n: [json.loads(x) for x in (pathlib.Path(sys.argv[1])/f'{n}.jsonl').read_text().splitlines() if x.strip()]
out = {'what': 'KPA-PZSIM-01, unchanged; 0.1 kPa in 0.3 s, held 60 s; ramp and hold in mV scaled to 10 kPa', 'runs': read('1d')+read('2d')+read('3d'), 'resolved_layers': read('pnp'), 'drained_wall': read('wall'), 'pressure_electrode': read('kc'), 'pressure_potential': read('sp')}
(here/'engine.json').write_text(json.dumps(out, indent=0)+'\n')
