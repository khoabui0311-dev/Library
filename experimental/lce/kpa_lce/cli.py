"""Offline command line: demo, inspect, propose, confirm, analyze, check, show, compare, render, benchmark."""
import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
import warnings
from pathlib import Path

from . import VERSION, compare as cmp, cycles as cyc, pipeline, record, synthetic
from ._library import code_digest, tool
from .quantities import LCEError, available, keys

HOT = {'peak': 'last_at_maximum', 'hold-end': 'last_in_range', 'shortest': 'shortest_in_window', 'longest': 'longest_in_window'}
COLD_END = {'first-return': 'first_return', 'dwell-end': 'end_of_dwell'}
# metric: (analysis, unit, value of one cycle, names of the row rules that define it)
METRICS = {
    'contraction_cold_pct': ('actuation', '%', lambda c: c['contraction'].get('cold'), ('hot',)),
    'contraction_hot_pct': ('actuation', '%', lambda c: c['contraction'].get('hot'), ('hot',)),
    'largest_contraction_cold_pct': ('actuation', '%', lambda c: c['contraction'].get('largest_cold'), ('end',)),
    'recovery_pct': ('actuation', '%', lambda c: c['recovery'], ('hot', 'end')),
    'dwell_recovery_pct': ('actuation', '%', lambda c: (c.get('cold_dwell') or {}).get('recovery'), ('hot',)),
    'output_density_kj_m3': ('work', 'kJ/m³', lambda c: c['start_to_turn'].get('output_density'), ('hot',)),
    'loop_output_density_kj_m3': ('work', 'kJ/m³', lambda c: c['loop'].get('output_density'), ('end',)),
    'blocking_stress_mpa': ('blocking', 'MPa', None, ()),
}
CYCLE_CONDITIONS = {'hot_temperature': 'hot_temperature_c', 'cold_temperature': 'cold_temperature_c', 'peak_temperature': 'peak_temperature_c',
                    'heating_rate': 'heating_rate_c_per_min', 'time_to_hot': 'time_to_hot_s'}


def _write(path, obj, replace):
    p = Path(path)
    if p.exists() and not replace:
        raise LCEError(f'{p} exists. Choose another name or pass --replace')
    p.write_bytes((json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8'))
    print(f'Wrote {p}')


def comparison_record(rec, metric):
    """One comparison record from one saved result: value, conditions, basis and data fingerprint of every cycle.

    Estimates and extrapolated values are not compared.
    """
    if metric not in METRICS:
        raise LCEError(f'metric must be one of: {", ".join(METRICS)}')
    part, _, get, rules = METRICS[metric]
    m, R = rec['manifest'], rec['results']
    if part not in R:
        raise LCEError(f'{m["dataset_id"]}: the result has no {part} analysis')
    P, prints, cond = R[part], m['fingerprints'], dict(m['conditions'])
    basis = {'measurement_kind': m['measurement_kind']}

    def entry(n, q, included, reason, **kw):
        bad = 'no value for this metric' if not q else q.get('reason') if not available(q) else \
            f'{q["state"]} values are not compared' if q['state'] in ('estimate', 'extrapolated') else None
        own = {'definition': q['definition']} if q else {}
        return {'number': n, 'value': None if bad else q['value'], 'state': 'derived' if bad else q['state'], 'included': included,
                'reason': reason if not included else bad or '', 'conditions': kw['conditions'], 'basis': {**kw['basis'], **own}, 'data': kw['data']}
    if part == 'blocking':
        basis.update(statistic=P['statistic'], area_configuration=P['area'].get('configuration', 'not given'),
                     held_length='declared' if P['length_change_in_window_pct'] is None else
                     'checked from the held row' if 'held_from_row' in P else 'checked in the window')
        own = {'programmed_strain_pct': P['programmed_strain']['value']} if available(P['programmed_strain']) else {}
        if 'window_temperature_c' in P:
            own.update(zip(('window_lowest_c', 'window_highest_c'), P['window_temperature_c']))
        rows = [entry(0, P['stress'], True, '', conditions=own, basis={}, data=prints['blocking'])]
    else:
        act = {c['number']: c for c in R.get('actuation', {}).get('cycles', [])}
        sel = m['cycle_selection']
        o = sel.get('settings') or {}
        window = ''.join(f' {k[11:]} {o[k][0]:g} to {o[k][1]:g}' for k in ('hot_window_c', 'hot_window_s') if k in o)
        cfg = m['config']
        if part == 'actuation':
            basis.update(state_rule=json.dumps(cfg['analyses']['actuation']['state_rule'], sort_keys=True), length_source=cfg['length_source']['source'])
        else:
            basis.update(work_path=P['path'], reference_configuration=P.get('reference_configuration', 'not given'), load=P.get('force', 'measured'))
        rows = []
        for c in P['cycles']:
            a = act.get(c['number'], {})
            own = {name: a[k]['value'] for k, name in CYCLE_CONDITIONS.items()
                   if available(a.get(k)) and a[k]['state'] not in ('estimate', 'extrapolated')}
            b = {f'{"hot row" if k == "hot" else "cold end"} rule': (r := c['row_rules'][k]) + (window if r.endswith('_in_window') else '') for k in rules}
            if metric.startswith('loop'):
                b['loop'] = 'closed' if available(c['hysteresis']) else 'open'
            rows.append(entry(c['number'], get(c), c['included'], c['reason'], conditions=own, basis=b, data=prints['cycles'].get(str(c['number']))))
    s = m['specimen']
    return {'specimen_id': s['specimen_id'], 'sample_id': s['sample_id'], 'material_class': s['material_class'], 'synthetic': s['synthetic'],
            'conditions': cond, 'basis': basis, 'cycles': rows, 'source_sha256': [x['sha256'] for x in m['sources']], 'record_digest': rec['record_sha256']}


def run_compare(cfg, base, out_dir=None):
    extra = ('reference_basis', 'accept_basis_differences')
    keys(cfg, 'compare config', ('schema', 'records', 'metric', 'reference_conditions', 'tolerances', 'cycles'), extra)
    if cfg['schema'] != 'kpa-lce-compare-1' or cfg['metric'] not in METRICS:
        raise LCEError(f'compare: schema kpa-lce-compare-1 and a metric from {", ".join(METRICS)} are required')
    recs, old, doubt = [], [], []
    for r in cfg['records']:
        bad = record.damaged_files(Path(base)/r)
        if bad:
            raise LCEError(f'{r}: the result folder is damaged: {"; ".join(bad)}')
        rec = record.reopen(Path(base)/r)
        if rec['manifest']['tool']['code_sha256'] != code_digest():
            old.append(r)
        doubt += [f'{r}: {w}' for w in record.doubtful_headers(rec)]
        recs.append({**comparison_record(rec, cfg['metric']), 'record': r})
    unit = METRICS[cfg['metric']][1]
    out = cmp.compare(recs, {'metric': cfg['metric'], 'unit': unit, **{k: cfg[k] for k in ('reference_conditions', 'tolerances', 'cycles', *extra) if k in cfg}})
    if old:
        out['warnings'].append(f'Made with another version of the analysis code: {", ".join(old)}. Analyze them again')
    out['warnings'] += doubt
    out['inputs'] = [{k: r[k] for k in ('record', 'specimen_id', 'sample_id', 'source_sha256', 'record_digest')} for r in recs]
    out['records_relative_to'] = os.path.relpath(base, out_dir or base).replace(os.sep, '/')
    out['tool_version'], out['code_sha256'] = VERSION, code_digest()
    names = list(out['groups'])
    series = [cmp.points(g, [names.index(g) + 1] * len(v['specimens']), [p['mean'] for p in v['specimens']],
                         [p['specimen_id'] for p in v['specimens']], v['mean']['state']) for g, v in out['groups'].items()]
    out['figure'] = cmp.figure('comparison', cfg['metric'], ('Material (1 = ' + ', '.join(f'{n}' for n in names[:1]) + ' ...)', '1'),
                               (cfg['metric'], unit), series, ['One point per specimen (mean of its cycles)', 'x order: ' + ', '.join(names)], out['synthetic'])
    out['comparison_sha256'] = tool('kpa_table_import').digest(out)
    return out


def render(folder, dpi=200):
    """Quick look at every figure with the Library overlay tool (KPA-OVERLAY-01). Gaps stay open; points stay points."""
    folder = Path(folder)
    rec = record.reopen(folder)
    import csv
    overlay = tool('kpa_overlay_plot').overlay
    (folder/'preview').mkdir(exist_ok=True)
    made = []
    for f in pipeline.load_json(folder/'figures.json')['figures']:
        with open(folder/f['data'], encoding='utf-8-sig', newline='') as fh:
            rows = list(csv.reader(fh))[1:]
        data = []
        for s in f['series']:
            x, y, prev = [], [], None
            for r in rows:
                if r[0] != s['label'] or r[7] != 'True':
                    continue
                if prev is not None and r[4] != prev:
                    x.append(x[-1])
                    y.append(None)
                x.append(float(r[2]))
                y.append(float(r[3]))
                prev = r[4]
            if x:
                if len(x) == 1:         # the plot tool needs two entries; the second is an empty one
                    x, y = x * 2, y + [None]
                data.append(({'x': x, 'y': y, 'label': s['label']}, s['connect']))
        if not data:
            continue
        path = folder/'preview'/f'{f["figure_id"]}.png'
        lab = lambda a: a['quantity'] + ('' if a['unit'] == '1' else f' ({a["unit"]})')
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)    # the tool's own first draft with a very long legend, replaced below
            _, fig, ax = overlay([d for d, _ in data], xlabel=lab(f['x']), ylabel=lab(f['y']), output=path, dpi=dpi)
        for line, (_, connect) in zip(ax.get_lines(), data):
            if not connect:
                line.set(linestyle='none', marker='o', markersize=3)
        if ax.get_legend() is not None:
            ax.get_legend().remove()
        if 1 < len(data) <= 8:
            ax.legend(frameon=False, fontsize=7)
        fig.savefig(path, dpi=dpi)
        made.append(path)
    for w in record.doubtful_headers(rec):
        print('warning:', w)
    print(f'{len(made)} preview(s) of record {rec["record_sha256"][:12]} in {folder/"preview"}')
    return made


def benchmark(sizes, folder=None):
    """Wall time and size of the whole path import → analyze → save → reopen on synthetic cycles. One run per size."""
    out = []
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        for n in sizes:
            d = Path(tmp)/str(n)
            d.mkdir()
            per_leg = 50
            k = max(1, round((n - 1) / (2 * per_leg)))
            raw = synthetic.cycles_csv([0.3] * k, per_leg=per_leg, force=0.05).encode()
            (d/'b.csv').write_bytes(raw)
            cfg = synthetic.config('bench', 'b.csv', synthetic.TTL + [synthetic.FORCE], kind='constant_load',
                                   length_source={'source': 'length'}, analyses={'actuation': synthetic.ACTUATION})
            if k > 1:
                cfg['analyses']['repeatability'] = {'baseline_cycle': 1, 'cold_tolerance_c': 1, 'hot_tolerance_c': 1}
            t = [time.perf_counter()]
            p = pipeline.propose(cfg, d, method='temperature', cold_at_or_below_c=31, hot_at_or_above_c=119, hot_row='last_at_maximum',
                                 cold_end_row='first_return')
            cfg['cycles'] = cyc.confirm(p, confirmed_by='benchmark')
            t.append(time.perf_counter())
            rec, figs = pipeline.analyze(cfg, d)
            t.append(time.perf_counter())
            sizes_ = record.save(rec, figs, d/'out')
            t.append(time.perf_counter())
            assert record.reopen(d/'out') == rec
            t.append(time.perf_counter())
            s = [b - a for a, b in zip(t, t[1:])]
            out.append({'rows': raw.count(b'\n') - 1, 'cycles': k, 'propose_s': round(s[0], 3), 'analyze_s': round(s[1], 3), 'save_s': round(s[2], 3),
                        'reopen_s': round(s[3], 3), 'total_s': round(sum(s), 3), 'raw_bytes': len(raw), 'output_bytes': sum(sizes_.values()),
                        'result_json_bytes': sizes_['result.json'], 'context_bytes': sizes_['context.txt'],
                        'context_vs_raw': round(sizes_['context.txt'] / len(raw), 5)})
    return out


def _parser():
    p = argparse.ArgumentParser(prog='kpa_lce', description=f'KPA LCE analysis {VERSION}. Offline. Experimental: check results before use.')
    sub = p.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('demo', help='write synthetic example data and configs')
    c.add_argument('folder')
    c.add_argument('--run', action='store_true', help='also propose, confirm, analyze and compare everything')
    c = sub.add_parser('inspect', help='show the first lines, size and SHA-256 of a text file')
    c.add_argument('file')
    c.add_argument('--encoding', default='utf-8')
    c = sub.add_parser('propose', help='propose cycles for review')
    c.add_argument('config')
    c.add_argument('--out', required=True)
    c.add_argument('--marker', action='store_true', help='use the cycle_marker column')
    c.add_argument('--cold', type=float, help='cold threshold in °C')
    c.add_argument('--hot', type=float, help='hot threshold in °C')
    c.add_argument('--hot-row', choices=tuple(HOT), help='required: peak (last row at the peak temperature), hold-end (last row above --hot), '
                   'shortest or longest (length in --hot-window-c or --hot-window-s)')
    c.add_argument('--cold-end-row', choices=tuple(COLD_END), help='required: first-return (first row back at --cold) or dwell-end (last row before the next cycle)')
    c.add_argument('--hot-window-c', type=float, nargs=2, metavar=('LOW', 'HIGH'), help='temperature window for shortest and longest, °C')
    c.add_argument('--hot-window-s', type=float, nargs=2, metavar=('LOW', 'HIGH'), help='time window from the cycle start for shortest and longest, s')
    c.add_argument('--count-from', type=float, help='an excursion that peaks at or above this gets a number (default: halfway between --cold and --hot)')
    c.add_argument('--first-number', type=int, default=1)
    c.add_argument('--replace', action='store_true')
    c = sub.add_parser('confirm', help='confirm reviewed cycles; exclusions keep the original numbers')
    c.add_argument('cycles')
    c.add_argument('--by', required=True)
    c.add_argument('--exclude', action='append', default=[], metavar='N=REASON')
    c.add_argument('--include', action='append', default=[], metavar='N=REASON', help='bring back a cycle that was proposed as excluded')
    c = sub.add_parser('analyze', help='run the analyses in a config and save a result folder')
    c.add_argument('config')
    c.add_argument('--out', required=True)
    c.add_argument('--replace', action='store_true')
    c = sub.add_parser('check', help='is a saved result or comparison current, stale or damaged?')
    c.add_argument('result', help='result folder, or comparison file')
    c.add_argument('--data', help='folder of the config, which the source paths refer to')
    c.add_argument('--config')
    c = sub.add_parser('show', help='print the short summary of a saved result')
    c.add_argument('result')
    c = sub.add_parser('compare', help='compare saved results of different specimens')
    c.add_argument('config')
    c.add_argument('--out', required=True)
    c.add_argument('--replace', action='store_true')
    c = sub.add_parser('render', help='PNG previews (needs matplotlib)')
    c.add_argument('result')
    c = sub.add_parser('benchmark', help='time synthetic data on this computer')
    c.add_argument('--rows', type=int, nargs='+', default=[1000, 10000, 100000])
    return p


def _demo_run(d, names):
    ex = {'cycles20': [{'number': 1, 'reason': 'conditioning cycle'}, {'number': 11, 'reason': 'specimen touched during the run'}]}
    for n in ['cycles20', 'holds', 'blocked', 'joule'] + names:
        cfg = pipeline.load_json(d/f'{n}.config.json')
        sel = cfg.get('cycles')
        if sel:
            lone = {k: v for k, v in cfg.items() if k != 'cycles'}
            hot = 100
            p = pipeline.propose(lone, d, method='temperature', cold_at_or_below_c=30.5, hot_at_or_above_c=hot, hot_row='last_at_maximum',
                                 cold_end_row='first_return') if n != 'joule' else {
                'method': 'manual', 'confirmed': False, 'items': [{'number': 1, 'start': 'record-2', 'hot': 'record-72', 'end': 'record-142',
                                                                  'included': True, 'reason': ''}]}
            # The demo confirms by itself because its data are synthetic. Real cycles are for the user to review.
            _write(d/sel['file'], cyc.confirm(p, confirmed_by='synthetic demo', exclude=ex.get(n, [])), True)
        rec, figs = pipeline.analyze(cfg, d)
        record.save(rec, figs, d/'results'/n, replace=True)
        print(f'{n}: {rec["qualification"]["status"]}, {len(rec["warnings"])} warning(s)')
    _write(d/'results'/'comparison.json', run_compare(pipeline.load_json(d/'compare.json'), d, d/'results'), True)


def run(argv=None):
    a = _parser().parse_args(argv)
    if a.cmd == 'demo':
        d = Path(a.folder)
        if d.exists() and any(d.iterdir()):
            raise LCEError(f'{d} is not empty')
        files, names = synthetic.write_demo(d)
        print(f'Wrote {len(files)} synthetic files to {d}')
        if a.run:
            _demo_run(d, names)
    elif a.cmd == 'inspect':
        raw = Path(a.file).read_bytes()
        print(f'{a.file}: {len(raw)} bytes, sha256 {hashlib.sha256(raw).hexdigest()}')
        try:
            lines = raw.decode(a.encoding).splitlines()
        except UnicodeDecodeError as exc:
            raise LCEError(f'Not readable as {a.encoding}; try --encoding utf-16 or cp1252 (Excel files: map them by sheet and bounds)') from exc
        print(f'{len(lines)} lines. In results, line N is row record-N (when no cell contains a line break)')
        for i, line in enumerate(lines[:8], 1):
            print(f'{i:>4}  {line[:200]}')
    elif a.cmd == 'propose':
        cfg = pipeline.load_json(a.config)
        cfg.pop('cycles', None)
        if a.hot_row is None:
            raise LCEError('Give --hot-row: with thermal lag, the peak temperature and the largest contraction are different rows. See propose --help')
        kw = dict(hot_row=HOT[a.hot_row], hot_window_c=a.hot_window_c, hot_window_s=a.hot_window_s)
        if a.marker:
            if any(x is not None for x in (a.cold, a.hot, a.cold_end_row, a.count_from)):
                raise LCEError('Use either --marker or --cold, --hot and --cold-end-row; the marker block sets the cold end')
            p = pipeline.propose(cfg, Path(a.config).parent, method='marker', **kw)
        else:
            if a.cold is None or a.hot is None or a.cold_end_row is None:
                raise LCEError('Give --cold, --hot and --cold-end-row, or --marker')
            p = pipeline.propose(cfg, Path(a.config).parent, method='temperature', cold_at_or_below_c=a.cold, hot_at_or_above_c=a.hot,
                                 cold_end_row=COLD_END[a.cold_end_row], count_from_c=a.count_from, first_number=a.first_number, **kw)
        print('  rules: ' + ', '.join(f'{k} {v}' for k, v in p['settings'].items()))
        for c in p['items']:
            print(f'  cycle {c["number"]}: {c["start"] or "no start"} → {c["hot"]} → {c["end"] or "no end"}'
                  + ('' if c['included'] else f'  EXCLUDED: {c["reason"]}') + (f'  ! {"; ".join(c["notes"])}' if c['notes'] else ''))
        for n in p['notes']:
            print('  note:', n)
        _write(a.out, p, a.replace)
        print('This is a proposal. Review it, then run confirm.')
    elif a.cmd == 'confirm':
        def pairs(given, flag):
            out = []
            for e in given:
                n, sep, why = e.partition('=')
                if not sep or not n.strip().isdigit():
                    raise LCEError(f'--{flag} needs NUMBER=REASON, for example --{flag} "11=grip slipped"')
                out.append({'number': int(n), 'reason': why})
            return out
        done = cyc.confirm(pipeline.load_json(a.cycles), confirmed_by=a.by, exclude=pairs(a.exclude, 'exclude'), include=pairs(a.include, 'include'))
        for c in done['items']:
            for line in cyc._rules(done, c)[1]:
                print(f'  cycle {c["number"]}: changed by hand: {line}')
        _write(a.cycles, done, True)
    elif a.cmd == 'analyze':
        rec, figs = pipeline.analyze(pipeline.load_json(a.config), Path(a.config).parent)
        sizes = record.save(rec, figs, a.out, replace=a.replace)
        print(record.context(rec))
        print(f'Saved {len(sizes)} files in {a.out}. Open cycles.csv and summary.csv in Excel.')
    elif a.cmd == 'check':
        if Path(a.result).is_file():
            r = record.check_comparison(a.result)
        elif a.data is None:
            raise LCEError('Give --data, the folder of the config')
        else:
            r = record.check(a.result, a.data, a.config)
        print(r['status'], *('- ' + x for x in r['reasons']), *('- not checked: ' + x for x in r['not_checked']), sep='\n')
        return 0 if r['status'] == 'current' else 1
    elif a.cmd == 'show':
        rec = record.reopen(a.result)
        print(record.context(rec))
        for w in record.doubtful_headers(rec):
            print('warning:', w)
    elif a.cmd == 'compare':
        out = run_compare(pipeline.load_json(a.config), Path(a.config).parent, Path(a.out).parent)
        for g, v in out['groups'].items():
            sd = v['sd']['value']
            print(f'{g}: mean {v["mean"]["value"]:.4g} {out["unit"]}, SD {"n/a" if sd is None else f"{sd:.3g}"}, n = {v["n"]} specimen(s) from '
                  f'{v["n_samples"]} sample(s)')
        print('basis: ' + ', '.join(f'{k} = {v}' for k, v in out['basis'].items()))
        for u in out['unmatched']:
            print(f'not matched: {u["specimen_id"]}: {u["reason"]}')
        for w in out['warnings']:
            print('warning:', w)
        _write(a.out, out, a.replace)
    elif a.cmd == 'render':
        render(a.result)
    else:
        print(json.dumps(benchmark(a.rows), indent=1))
    return 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, 'reconfigure'):       # Windows consoles may use a code page without ° or →
            s.reconfigure(encoding='utf-8', errors='replace')
    try:
        return run(argv)
    except (LCEError, ValueError, OSError) as exc:
        print(f'Stopped: {exc}', file=sys.stderr)
        return 2
