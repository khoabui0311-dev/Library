"""Sample-level comparison under declared matched conditions, and figure-ready series."""
from .cycles import between_specimens
from .quantities import LCEError, keys, number

MATERIAL_CLASSES = ('LCE', 'LCE-TBD', 'LCE-no-TBD', 'IPN', 'other')


def compare(records, settings):
    """One metric across materials. Unmatched records are listed with the reason and kept out of the statistics.

    records: [{'specimen_id', 'sample_id', 'material_class', 'synthetic', 'conditions': {name: number},
               'cycles': [{'number', 'value', 'included', 'reason'}], 'source_sha256'}]
    settings: {'metric', 'unit', 'reference_conditions': {name: value}, 'tolerances': {name: tol}, 'cycles': 'all_included' | [numbers]}
    """
    keys(settings, 'compare', ('metric', 'unit', 'reference_conditions', 'tolerances', 'cycles'))
    ref, tol = settings['reference_conditions'], settings['tolerances']
    if not isinstance(ref, dict) or not isinstance(tol, dict) or set(ref) != set(tol) or not ref:
        raise LCEError('compare: give reference_conditions and a tolerance for each of them')
    ref = {k: number(v, f'compare.reference_conditions.{k}') for k, v in ref.items()}
    tol = {k: number(v, f'compare.tolerances.{k}', nonnegative=True) for k, v in tol.items()}
    want = settings['cycles']
    if want != 'all_included' and (not isinstance(want, list) or not want or any(type(n) is not int for n in want)):
        raise LCEError("compare.cycles must be 'all_included' or a list of original cycle numbers")
    ids = [r['specimen_id'] for r in records]
    if len(set(ids)) != len(ids):
        raise LCEError('A specimen appears twice; one record per specimen')
    groups, individual, unmatched, excluded, warnings = {}, [], [], [], []
    for r in records:
        keys(r, 'comparison record', ('specimen_id', 'sample_id', 'material_class', 'synthetic', 'conditions', 'cycles'),
             ('source_sha256', 'record_digest'))
        why = [f'{k} not recorded' if r['conditions'].get(k) is None else
               f'{k} = {r["conditions"][k]:g}, reference {ref[k]:g} ± {tol[k]:g}'
               for k in ref if r['conditions'].get(k) is None or abs(r['conditions'][k] - ref[k]) > tol[k]]
        excluded += [{'specimen_id': r['specimen_id'], 'number': c['number'], 'reason': c['reason']} for c in r['cycles'] if not c['included']]
        cyc = [c for c in r['cycles'] if c['included'] and c['value'] is not None and (want == 'all_included' or c['number'] in want)]
        if want != 'all_included':
            lost = sorted(set(want) - {c['number'] for c in cyc})
            if lost:
                why.append(f'cycle(s) {", ".join(map(str, lost))} not available')
        if not cyc:
            why.append('no usable cycle')
        if why:
            unmatched.append({'specimen_id': r['specimen_id'], 'material_class': r['material_class'], 'reason': '; '.join(dict.fromkeys(why))})
            continue
        individual += [{'specimen_id': r['specimen_id'], 'material_class': r['material_class'], 'cycle': c['number'], 'value': c['value']} for c in cyc]
        groups.setdefault(r['material_class'], []).append({'specimen_id': r['specimen_id'], 'values': [c['value'] for c in cyc]})
    if unmatched:
        warnings.append(f'{len(unmatched)} specimen(s) are not matched and are left out of the statistics')
    counts = {g: sorted({len(v['values']) for v in vs}) for g, vs in groups.items()}
    if len({n for c in counts.values() for n in c}) > 1:
        warnings.append('Specimens contribute different numbers of cycles; each specimen still counts once')
    if any(len(v) == 1 for v in groups.values()):
        warnings.append('A group with one specimen has no specimen-to-specimen SD')
    return {'metric': settings['metric'], 'unit': settings['unit'], 'reference_conditions': ref, 'tolerances': tol,
            'cycles': want, 'groups': {g: between_specimens(v, settings['unit']) for g, v in groups.items()},
            'individual': individual, 'unmatched': unmatched, 'excluded_cycles': excluded, 'warnings': warnings,
            'synthetic': any(r['synthetic'] for r in records),
            'note': 'Individual values and SD between specimens. No significance test is made.'}


def figure(fid, title, x, y, series, notes=(), synthetic=False):
    """Render specification plus data. 'connect': false means markers only: nothing was measured in between.

    series: [{'label', 'x', 'y', 'rows', 'segment', 'state', 'connect', 'included'}]
    """
    return {'figure_id': fid, 'title': title, 'x': dict(zip(('quantity', 'unit'), x)), 'y': dict(zip(('quantity', 'unit'), y)),
            'series': series, 'notes': list(notes) + (['Synthetic illustrative data'] if synthetic else [])}


def points(label, xs, ys, rows, state, included=None, connect=False):
    n = len(xs)
    return {'label': label, 'x': list(xs), 'y': list(ys), 'rows': list(rows), 'segment': list(range(n)) if not connect else [0] * n,
            'state': state, 'connect': connect, 'included': [True] * n if included is None else list(included)}
