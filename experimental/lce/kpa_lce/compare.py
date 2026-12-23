"""Specimen comparison: every contributing cycle must meet the declared conditions and share one basis. Figure-ready series."""
from .cycles import between_specimens
from .quantities import LCEError, keys, number

MATERIAL_CLASSES = ('LCE', 'LCE-TBD', 'LCE-no-TBD', 'IPN', 'other')
UNEVEN, UNEVEN_C = 0.1, 2.0     # spread of a condition nobody asked about that is still reported: 10 %, or 2 °C


def _duplicates(used):
    """Refuse one recording under two specimen IDs. used: [(specimen_id, cycle)]. Returns warnings for shared files."""
    seen, warnings = {}, []
    for sid, c in used:
        d = c.get('data') or {}
        if d.get('cycle_sha256'):
            other = seen.setdefault(('cycle', d['cycle_sha256']), sid)
            if other != sid:
                raise LCEError(f'Specimens {other} and {sid} hold the same recorded values (cycle {c["number"]} of {sid}). One recording is one '
                               'specimen; remove the copy')
        for kind in ('file_column', 'column_sha256'):
            if d.get(kind) is None:
                continue
            for other, a, b in seen.setdefault((kind, str(d[kind])), []):
                if other != sid and a <= d['rows'][1] and d['rows'][0] <= b:
                    raise LCEError(f'Specimens {other} and {sid} use the same rows of the same recorded column. One recording is one specimen; '
                                   'remove the copy')
                if other != sid and kind == 'file_column':
                    warnings.append(f'Specimens {other} and {sid} are different rows of one recorded column: check that they are two specimens')
            seen[(kind, str(d[kind]))].append((sid, *d['rows']))
    return list(dict.fromkeys(warnings))


def compare(records, settings):
    """One metric across materials. Every value that is not used is listed with its reason.

    records: [{'specimen_id', 'sample_id', 'material_class', 'synthetic', 'conditions': {name: number}, 'basis': {name: text},
               'cycles': [{'number', 'value', 'included', 'reason', 'conditions': {name: number}, 'basis': {name: text}, 'data': fingerprint}]}]
    A condition of the cycle replaces the declared condition with the same name.
    settings: {'metric', 'unit', 'reference_conditions': {name: value}, 'tolerances': {name: tol}, 'cycles': 'all_included' | [numbers],
               optional 'reference_basis': {name: text}, 'accept_basis_differences': {name: reason}}
    """
    keys(settings, 'compare', ('metric', 'unit', 'reference_conditions', 'tolerances', 'cycles'), ('reference_basis', 'accept_basis_differences'))
    ref, tol = settings['reference_conditions'], settings['tolerances']
    if not isinstance(ref, dict) or not isinstance(tol, dict) or set(ref) != set(tol) or not ref:
        raise LCEError('compare: give reference_conditions and a tolerance for each of them')
    ref = {k: number(v, f'compare.reference_conditions.{k}') for k, v in ref.items()}
    tol = {k: number(v, f'compare.tolerances.{k}', nonnegative=True) for k, v in tol.items()}
    want, need, accept = settings['cycles'], settings.get('reference_basis') or {}, settings.get('accept_basis_differences') or {}
    if want != 'all_included' and (not isinstance(want, list) or not want or any(type(n) is not int for n in want)):
        raise LCEError("compare.cycles must be 'all_included' or a list of original cycle numbers")
    if any(not isinstance(v, str) or not v.strip() for v in accept.values()):
        raise LCEError('compare.accept_basis_differences: give a reason for each name')
    ids = [r['specimen_id'] for r in records]
    if len(set(ids)) != len(ids):
        raise LCEError('A specimen appears twice; one record per specimen')
    kept, unmatched, dropped, warnings, replaced = [], [], [], [], set()
    for r in records:
        keys(r, 'comparison record', ('specimen_id', 'sample_id', 'material_class', 'synthetic', 'conditions', 'basis', 'cycles'),
             ('source_sha256', 'record_digest', 'record'))
        good, lost = [], []
        for c in r['cycles']:
            keys(c, 'comparison cycle', ('number', 'value', 'included', 'reason', 'conditions', 'basis'), ('data', 'state'))
            cond, basis = {**r['conditions'], **c['conditions']}, {**r['basis'], **c['basis']}
            replaced |= {k for k in set(r['conditions']) & set(c['conditions']) if r['conditions'][k] != c['conditions'][k]}
            why = []
            if not c['included']:
                why.append('excluded: ' + c['reason'])
            elif want != 'all_included' and c['number'] not in want:
                why.append('not among the requested cycles')
            elif c['value'] is None:
                why.append(c['reason'] or 'no usable value')
            else:
                why += [f'{k} not recorded' if cond.get(k) is None else f'{k} = {cond[k]:g}, reference {ref[k]:g} ± {tol[k]:g}'
                        for k in ref if cond.get(k) is None or abs(cond[k] - ref[k]) > tol[k]]
                why += [f'{k} is {basis.get(k)!r}, not {v!r}' for k, v in need.items() if basis.get(k) != v]
            row = {'number': c['number'], 'value': c['value'], 'state': c.get('state', 'derived'), 'conditions': cond, 'basis': basis, 'data': c.get('data')}
            if why:
                lost.append((c['number'], c['value'], '; '.join(why)))
            else:
                good.append(row)
        gone = [] if want == 'all_included' else sorted(set(want) - {c['number'] for c in good})
        if gone or not good:
            text = [f'cycle {n}: {w}' for n, _, w in lost if want == 'all_included' or n in want] + \
                [f'cycle {n}: not in the record' for n in gone if n not in {x[0] for x in lost}]
            unmatched.append({'specimen_id': r['specimen_id'], 'sample_id': r['sample_id'], 'material_class': r['material_class'],
                              'reason': '; '.join(text) or 'no cycles'})
            lost += [(c['number'], c['value'], 'the specimen is not matched') for c in good]
            good = []
        dropped += [{'specimen_id': r['specimen_id'], 'number': n, 'value': v, 'reason': w} for n, v, w in sorted(lost, key=lambda x: x[0])]
        if good:
            kept.append((r, good))
    used = [(r['specimen_id'], c) for r, cs in kept for c in cs]
    warnings += _duplicates(used)
    # One basis for all values, unless the owner accepts a named difference with a reason.
    basis, mixed = {}, {}
    for k in sorted({k for _, c in used for k in c['basis']}):
        seen = {}
        for sid, c in used:
            seen.setdefault(str(c['basis'].get(k, 'not recorded')), []).append(f'{sid} cycle {c["number"]}' if c['number'] else sid)
        if len(seen) == 1:
            basis[k] = next(iter(seen))
        elif k in accept:
            basis[k] = sorted(seen)
            warnings.append(f'Different {k} accepted by the owner ({", ".join(sorted(seen))}): {accept[k].strip()}')
        else:
            mixed[k] = seen
    if mixed:
        raise LCEError('The values are not the same quantity: ' + '; '.join(
            f'{k}: ' + ', '.join(f'{v} ({x[0]}{" and others" if len(x) > 1 else ""})' for v, x in seen.items()) for k, seen in mixed.items())
            + '. Choose one with reference_basis, or accept a difference with a reason in accept_basis_differences')
    unchecked = {}
    for k in sorted({k for _, c in used for k in c['conditions']} - set(ref)):
        v = [c['conditions'].get(k) for _, c in used]
        known = [x for x in v if x is not None]
        unchecked[k] = {'min': min(known), 'max': max(known), 'missing': len(v) - len(known)} if known else None
        if known and max(known) - min(known) > (UNEVEN_C if k.endswith('_c') else UNEVEN * max(map(abs, known))):
            warnings.append(f'{k} is not a declared condition but ranges from {min(known):g} to {max(known):g}')
        elif known and len(known) < len(v):
            warnings.append(f'{k} is recorded for some values only')
    if replaced:
        warnings.append(f'{", ".join(sorted(replaced))}: the value of each cycle was used instead of the declared one')
    groups = {}
    for r, cs in kept:
        groups.setdefault(r['material_class'], []).append({'specimen_id': r['specimen_id'], 'sample_id': r['sample_id'],
                                                           'values': [c['value'] for c in cs], 'states': [c['state'] for c in cs]})
    individual = [{'specimen_id': r['specimen_id'], 'sample_id': r['sample_id'], 'material_class': r['material_class'], 'cycle': c['number'],
                   'value': c['value'], 'conditions': c['conditions']} for r, cs in kept for c in cs]
    if unmatched:
        warnings.append(f'{len(unmatched)} specimen(s) are not matched and are left out of the statistics')
    part = sum(d['reason'].startswith(('excluded', 'not among', 'the specimen')) is False for d in dropped)
    if part:
        warnings.append(f'{part} value(s) do not meet the conditions or are not available; see excluded_values')
    counts = {g: sorted({len(v['values']) for v in vs}) for g, vs in groups.items()}
    if len({n for c in counts.values() for n in c}) > 1:
        warnings.append('Specimens contribute different numbers of cycles; each specimen still counts once')
    if any(len(v) == 1 for v in groups.values()):
        warnings.append('A group with one specimen has no specimen-to-specimen SD')
    out = {}
    for g, v in groups.items():
        out[g] = between_specimens(v, settings['unit'])
        if out[g]['n_samples'] < out[g]['n']:
            warnings.append(f'{g}: {out[g]["n"]} specimens come from {out[g]["n_samples"]} sample(s); the SD between specimens does not show the '
                            'variation between independently made samples')
    return {'metric': settings['metric'], 'unit': settings['unit'], 'reference_conditions': ref, 'tolerances': tol,
            'cycles': want, 'basis': basis, 'reference_basis': need, 'accepted_differences': accept, 'unchecked_conditions': unchecked,
            'groups': out, 'individual': individual, 'unmatched': unmatched, 'excluded_values': dropped, 'warnings': warnings,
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
