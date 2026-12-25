"""benchmark.png from engine.json and reference.json"""
import json
import pathlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
here = pathlib.Path(__file__).parent
E, R = [json.loads((here/f'{n}.json').read_text()) for n in ('engine', 'reference')]
C, INK, SUB = ['#257de0', '#f47230', '#00b894'], '#191919', '#666666'
plt.rcParams.update({'font.size': 9, 'text.color': INK, 'axes.labelcolor': SUB, 'xtick.color': SUB, 'ytick.color': SUB, 'axes.edgecolor': '#cccccc', 'axes.spines.top': False, 'axes.spines.right': False, 'axes.titlelocation': 'left', 'axes.titlesize': 10, 'legend.frameon': False})
fig, ax = plt.subplots(2, 3, figsize=(13, 7.6), constrained_layout=True)
err = lambda runs, ref, k: [100*abs(r[k]/ref[k]-1) for r in runs]
def panel(a, dim, key, axis, title, xlabel):
    for c, name in zip(C, ('charged', 'neutral')):
        runs = [r for r in E['runs'] if r['dim'] == dim and r['case'] == name and r['mech'] == 32]; ref = R[key][name]; x = [r['mesh'][axis] for r in runs]
        a.loglog(x, err(runs, ref, 'ramp'), '-o', color=c, lw=2, ms=6, label=f'{name}, end of the 0.3 s ramp'); a.loglog(x, err(runs, ref, 'hold'), '--s', color=c, lw=1.5, ms=5, mfc='white', label=f'{name}, after 60 s of hold')
    a.set(title=title, xlabel=xlabel, ylabel='difference from the reference (%)'); a.set_ylim(1e-3, 100); a.set_xticks(x, x); a.minorticks_off(); a.grid(axis='y', color='#eeeeee'); a.legend(fontsize=8, loc='lower left')
panel(ax[0, 0], '1d', 'layer', 0, '1D layer, drained electrode', 'cells through the thickness')
panel(ax[0, 1], '2d', 'disc', 0, '2D disc', 'cells along the radius (thickness: 0.4 of them)')
a = ax[0, 2]; runs = [r for r in E['runs'] if r['dim'] == '3d']; x = [r['mesh'][0] for r in runs]
a.plot(x, [r['ramp'] for r in runs], '-o', color=C[0], lw=2, ms=6, label='engine, end of the ramp'); a.plot(x, [r['hold'] for r in runs], '--s', color=C[0], lw=1.5, ms=5, mfc='white', label='engine, after 60 s of hold')
for i, r in enumerate(R['strip']):
    for k, m in (('ramp', 'o'), ('hold', 's')):
        a.plot([x[-1]*(1.15+.12*i)], [r[k]], m, color=C[1], mfc=C[1] if k == 'ramp' else 'white', ms=6, label=f'reference, {"end of the ramp" if k == "ramp" else "after 60 s of hold"} (coarse to fine)' if i == 0 else None)
a.set(title='3D strip: neither solution has settled', xlabel='engine: cells along the strip', ylabel='voltage at 10 kPa (mV)'); a.set_ylim(0, .3); a.grid(axis='y', color='#eeeeee'); a.legend(fontsize=8)
a = ax[1, 0]; q = [r for r in E['resolved_layers'] if r['ratio'] != 'thin']; thin = E['resolved_layers'][0]
a.loglog([r['ratio'] for r in q], [r['ramp'] for r in q], '-o', color=C[0], lw=2, ms=6, label='end of the ramp'); a.loglog([r['ratio'] for r in q], [r['hold'] for r in q], '--s', color=C[0], lw=1.5, ms=5, mfc='white', label='after 60 s of hold')
a.axhline(thin['ramp'], color=SUB, lw=1); a.text(10, thin['ramp']*1.15, 'thin layers, same cell', color=SUB, fontsize=8); a.set(title='Resolved layers, 1D: widened layers lose the voltage', xlabel='thickness over Debye length, L/λ (page default: 20)', ylabel='voltage at 10 kPa (mV)'); a.set_ylim(.005, 300); a.legend(fontsize=8, loc='lower right')
a = ax[1, 1]; w = E['drained_wall']; m = [r for r in w if r['rampSteps'] == 24]; f = [r for r in w if r['rampSteps'] > 100]
a.semilogx([r['nz'] for r in m], [r['lost'] for r in m], '-o', color=C[0], lw=2, ms=6, label='default time steps'); a.semilogx([r['nz'] for r in f], [r['lost'] for r in f], 'D', color=C[1], ms=6, label='8 to 16 times finer time steps')
a.axhline(1, color=SUB, lw=1); a.text(40, 1.02, 'exact', color=SUB, fontsize=8); a.set(title='Porosity lost at a drained electrode, 1D', xlabel='cells through the thickness', ylabel='share of the exact value'); a.set_ylim(0, 1.15); a.legend(fontsize=8)
a = ax[1, 2]; g = [r for r in E['runs'] if r['dim'] == '2d' and r['mesh'][0] == 60]; names = ['charged', 'neutral', 'eutecto']
for c, s, o in ((C[0], 8, -.17), (C[1], 32, .17)):
    v = [next(r for r in g if r['case'] == n and r['mech'] == s) if any(r['case'] == n and r['mech'] == s for r in g) else None for n in names]; h = [100*(r['hold']/R['disc'][n]['hold']-1) if r else float('nan') for r, n in zip(v, names)]
    b = a.bar([i+o for i in range(3)], h, .3, color=c, label=f'{s} mechanics steps per doubling'+(' (engine default)' if s == 8 else ''))
    a.bar_label(b, [f'{x:+.1f} %' if x == x else 'not run' for x in h], fontsize=8, color=INK, padding=2)
a.axhline(0, color='#cccccc', lw=1); a.set_xticks(range(3), names); a.set(title='2D, 60 × 24 cells: hold voltage and mechanics time step', ylabel='difference from the reference (%)'); a.margins(y=.18); a.legend(fontsize=8)
fig.suptitle('KPA-PZSIM-01 against an independent finite-element solution of the same equations (simulated, small load, scaled to 10 kPa)', x=.005, ha='left', fontsize=11)
fig.savefig(here/'benchmark.png', dpi=160)
