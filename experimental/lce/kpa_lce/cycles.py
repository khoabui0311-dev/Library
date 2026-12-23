"""Cycle proposals (never final), owner confirmation, exclusions with original numbers, repeatability."""
import statistics

import numpy as np

from ._library import tool
from .quantities import LCEError, available, choice, keys, number, result, unavailable, weakest

DEFINITIONS = {
    'cycle_proposal_thresholds_v1': 'Start = last row at or below the cold threshold before the hot threshold is reached; '
        'hot = last row at the highest temperature, or last row at or above the hot threshold (declared as hot_row); end = first row back at or below the cold threshold. '
        'Rows without a temperature are skipped and reported.',
    'cycle_proposal_marker_v1': 'Each contiguous run of one integer marker value is one candidate with that number. '
        'Start and end are the first and last row of the run; hot is the last row at its highest temperature.',
    'cycle_repeatability_v1': 'Mean, sample SD (n − 1), CV and range of the cycle amplitudes of one specimen over the '
        'included cycles whose cold and hot temperatures match the baseline cycle within the declared tolerance.',
    'cycle_retention_v1': '100 · A_k / A_baseline, A = contraction of the cycle in the chosen reference.',
    'cycle_amplitude_trend_v1': 'Unweighted OLS slope (ANA-OLS-01) of amplitude against original cycle number.',
    'between_specimen_v1': 'One value per specimen (mean of its cycles), then mean and sample SD (n − 1) with n = number '
        'of specimens.',
}
HOT_ROWS = ('last_at_maximum', 'last_in_range')
PROPOSALS = ('temperature_thresholds', 'marker', 'manual')


def _candidate(number_, ids, s, h, e, notes=()):
    return {'number': int(number_), 'start': ids[s], 'hot': ids[h], 'end': None if e is None else ids[e],
            'included': True, 'reason': '', 'notes': list(notes)}


def propose_from_temperature(track, *, cold_at_or_below_c, hot_at_or_above_c, hot_row, first_number=1):
    """hot_row: 'last_at_maximum' (last row at the highest temperature of the excursion) or 'last_in_range' (last row at or
    above the hot threshold; for a dwell. On a ramp without a dwell it lies below the peak when the threshold does)."""
    cold, hot = number(cold_at_or_below_c, 'cold threshold'), number(hot_at_or_above_c, 'hot threshold')
    if not cold < hot:
        raise LCEError('The cold threshold must be below the hot threshold')
    peak = choice(hot_row, 'hot_row', HOT_ROWS) == 'last_at_maximum'
    if type(first_number) is not int or first_number < 1:
        raise LCEError('first_number must be a whole number of at least 1')
    T = track.need('temperature')[0]
    items, start, last_hot, top, visits, was_hot, gaps = [], None, None, None, 0, False, 0
    for i, v in enumerate(T.tolist()):
        if v != v:
            gaps += 1
            continue
        if v <= cold:
            if start is not None and last_hot is not None:
                note = [f'the hot range was left and re-entered {visits - 1} time(s): check which part is the cycle'] \
                    if visits > 1 else []
                items.append(_candidate(first_number + len(items), track.row_ids, start, last_hot, i, note))
            start, last_hot, top, visits, was_hot = i, None, None, 0, False
        elif v >= hot:
            if start is not None:
                if not peak or top is None or v >= top:
                    last_hot, top = i, v
                visits += not was_hot
            was_hot = True
        else:
            was_hot = False
    notes = []
    if start is not None and last_hot is not None:
        items.append(_candidate(first_number + len(items), track.row_ids, start, last_hot, None,
                                ['incomplete: no return to the cold threshold']))
        notes.append('The last candidate has no cold end')
    if gaps:
        notes.append(f'{gaps} row(s) without a temperature were skipped')
    if not items:
        notes.append('No excursion from the cold to the hot threshold was found')
    return {'method': 'temperature_thresholds', 'definition': 'cycle_proposal_thresholds_v1', 'confirmed': False,
            'settings': {'cold_at_or_below_c': cold, 'hot_at_or_above_c': hot, 'hot_row': hot_row, 'first_number': first_number},
            'items': items, 'notes': notes}


def propose_from_marker(track):
    m, T = track.need('cycle_marker', 'temperature')
    known = np.flatnonzero(~np.isnan(m))
    if not len(known):
        raise LCEError('The cycle marker column is empty')
    if np.any(m[known] != np.round(m[known])) or np.any(m[known] < 0):
        raise LCEError('Cycle markers must be whole numbers of at least 0 (0 = not in a cycle)')
    cuts = np.flatnonzero(np.diff(m[known]) != 0) + 1
    items, seen = [], set()
    for run in np.split(known, cuts):
        k = int(m[run[0]])
        if k == 0:
            continue
        if k in seen:
            raise LCEError(f'Cycle marker {k} appears in separate blocks: ambiguous cycle')
        seen.add(k)
        t = T[run]
        if np.isnan(t).all():
            raise LCEError(f'Cycle marker {k} has no temperature')
        h = int(run[np.flatnonzero(t == np.nanmax(t))[-1]])
        s, e, notes = int(run[0]), int(run[-1]), []
        if h == s:
            raise LCEError(f'Cycle marker {k} starts at its highest temperature: no heating leg')
        if h == e:
            e, notes = None, ['incomplete: ends at its highest temperature']
        items.append(_candidate(k, track.row_ids, s, h, e, notes))
    if [c['number'] for c in items] != sorted(c['number'] for c in items):
        raise LCEError('Cycle markers do not increase through the file: ambiguous order')
    return {'method': 'marker', 'definition': 'cycle_proposal_marker_v1', 'confirmed': False, 'settings': {},
            'items': items, 'notes': []}


def confirm(proposal, *, confirmed_by, exclude=()):
    """Return a confirmed copy. exclude: [{'number': original number, 'reason': text}]. Numbers never change."""
    if not isinstance(confirmed_by, str) or not confirmed_by.strip():
        raise LCEError('confirmed_by is required')
    out = {**proposal, 'items': [dict(c) for c in proposal['items']], 'confirmed': True, 'confirmed_by': confirmed_by.strip()}
    by = {c['number']: c for c in out['items']}
    for x in exclude:
        keys(x, 'exclude', ('number', 'reason'))
        if x['number'] not in by:
            raise LCEError(f'Cannot exclude cycle {x["number"]}: it is not in the selection')
        if not isinstance(x['reason'], str) or not x['reason'].strip():
            raise LCEError(f'Cycle {x["number"]}: an exclusion needs a reason')
        by[x['number']].update(included=False, reason=x['reason'].strip())
    return out


def check_selection(track, selection):
    """Validated cycles with row positions. An unconfirmed selection is refused."""
    keys(selection, 'cycles', ('method', 'confirmed', 'items'),
         ('confirmed_by', 'definition', 'settings', 'notes', 'dataset_sha256'))
    choice(selection['method'], 'cycles.method', PROPOSALS)
    if selection['confirmed'] is not True or not str(selection.get('confirmed_by') or '').strip():
        raise LCEError('The cycles are only a proposal. Review them, then set confirmed and confirmed_by')
    if not isinstance(selection['items'], list) or not selection['items']:
        raise LCEError('Select at least one cycle')
    out, last_end, last_no = [], -1, 0
    for c in selection['items']:
        keys(c, 'cycle', ('number', 'start', 'hot', 'end', 'included', 'reason'), ('notes',))
        n = c['number']
        if type(n) is not int or n <= last_no:
            raise LCEError('Cycle numbers must be whole and increasing; keep the original numbers')
        if type(c['included']) is not bool or not isinstance(c['reason'], str) or (not c['included'] and not c['reason'].strip()):
            raise LCEError(f'Cycle {n}: state included true/false, and a reason when excluded')
        s, h = track.row(c['start'], f'cycle {n} start'), track.row(c['hot'], f'cycle {n} hot')
        e = None if c['end'] is None else track.row(c['end'], f'cycle {n} end')
        if not (last_end <= s < h and (e is None or h < e)):
            raise LCEError(f'Cycle {n}: rows must satisfy start < hot < end and follow the previous cycle')
        last_no, last_end = n, h if e is None else e
        out.append({'number': n, 's': s, 'h': h, 'e': e, 'included': c['included'], 'reason': c['reason'].strip(),
                    'start': c['start'], 'hot': c['hot'], 'end': c['end'], 'notes': list(c.get('notes', []))})
    if not any(c['included'] for c in out):
        raise LCEError('Every cycle is excluded')
    return out


def _spread(values, unit, definition, states, basis, **extra):
    st = weakest('derived', *states)
    n = len(values)
    return {'n': n, 'basis': basis,
            'mean': result(statistics.fmean(values), unit, definition, st, **extra),
            'sd': result(statistics.stdev(values), unit, definition, st, basis=basis) if n > 1 else
            unavailable(unit, definition, 'n = 1: no standard deviation'),
            'min': min(values), 'max': max(values)}


def repeatability(cycles, settings):
    """cycles: output rows of actuation.analyze (one specimen). settings:
    {'baseline_cycle': int, 'cold_tolerance_c': >0, 'hot_tolerance_c': >0}
    """
    keys(settings, 'repeatability', ('baseline_cycle', 'cold_tolerance_c', 'hot_tolerance_c'))
    tol = {k: number(settings[k + '_tolerance_c'], f'repeatability.{k}_tolerance_c', positive=True) for k in ('cold', 'hot')}
    base = next((c for c in cycles if c['number'] == settings['baseline_cycle']), None)
    if base is None or not base['included']:
        raise LCEError(f'Baseline cycle {settings["baseline_cycle"]} is not an included cycle')
    if not available(base['amplitude']):
        raise LCEError('The baseline cycle has no amplitude: ' + base['amplitude']['reason'])
    a0, l0 = base['amplitude']['value'], base['cold_length']['value']
    rows, matched = [], []
    for c in cycles:
        row = {'number': c['number'], 'included': c['included'], 'reason': c['reason'], 'matched': None, 'unmatched_because': []}
        A = c['amplitude']
        row['amplitude'] = A
        if c['included'] and available(A):
            for k, key in (('cold', 'cold_temperature'), ('hot', 'hot_temperature')):
                if not (available(c[key]) and available(base[key])):
                    row['unmatched_because'].append(f'{k} temperature not available')
                elif abs(c[key]['value'] - base[key]['value']) > tol[k]:
                    row['unmatched_because'].append(f'{k} temperature differs from cycle {base["number"]} by '
                                                    f'{c[key]["value"] - base[key]["value"]:+.3g} °C')
            row['matched'] = not row['unmatched_because']
            if a0 > 0:
                row['retention'] = result(100 * A['value'] / a0, '%', 'cycle_retention_v1', A['state'], baseline_cycle=base['number'])
            else:
                row['retention'] = unavailable('%', 'cycle_retention_v1', 'The baseline amplitude is not positive')
            row['cold_length_change'] = result(100 * (c['cold_length']['value'] - l0) / l0, '%', 'cold_length_change_v1',
                                               c['cold_length']['state'], baseline_cycle=base['number'])
            if row['matched']:
                matched.append(c)
        elif c['included']:
            row['matched'] = False
            row['unmatched_because'].append('no amplitude: ' + A['reason'])
        rows.append(row)
    d = 'cycle_repeatability_v1'
    basis = 'cycles of one specimen (within-specimen); not independent specimens'
    vals = [c['amplitude']['value'] for c in matched]
    out = {'definition': d, 'baseline_cycle': base['number'], 'tolerances_c': tol, 'cycles': rows,
           'n_recorded': len(cycles), 'n_included': sum(c['included'] for c in cycles),
           'matched_cycles': [c['number'] for c in matched],
           'excluded': [{'number': c['number'], 'reason': c['reason']} for c in cycles if not c['included']],
           'unmatched': [{'number': r['number'], 'reason': '; '.join(r['unmatched_because'])} for r in rows
                         if r['included'] and not r['matched']],
           'amplitude': _spread(vals, '%', d, [c['amplitude']['state'] for c in matched], basis)}
    sd, mean = out['amplitude']['sd'], out['amplitude']['mean']['value']
    out['amplitude']['cv'] = result(100 * sd['value'] / abs(mean), '%', d, sd['state']) if available(sd) and mean else \
        unavailable('%', d, 'Needs at least two cycles and a nonzero mean')
    rec = [c['recovery']['value'] for c in matched if available(c['recovery'])]
    out['recovery'] = _spread(rec, '%', 'strain_recovery_v1', ['derived'], basis) if rec else None
    if len(matched) >= 3:
        fit = tool('kpa_ols').fit_xy([c['number'] for c in matched], vals)
        out['trend'] = result(fit['parameters']['slope'], '%/cycle', 'cycle_amplitude_trend_v1',
                              standard_error=fit['parameters']['slope_se'], n=len(matched), note='Descriptive over the '
                              'matched cycles; successive cycles are not independent, so the standard error is optimistic')
    else:
        out['trend'] = unavailable('%/cycle', 'cycle_amplitude_trend_v1', 'Needs at least three matched cycles')
    return out


def between_specimens(records, unit='%'):
    """records: [{'specimen_id', 'values': [cycle values]}]. n is the number of specimens, never of cycles."""
    if not records:
        raise LCEError('No specimens to summarise')
    ids = [r['specimen_id'] for r in records]
    if len(set(ids)) != len(ids):
        raise LCEError('A specimen appears twice: combine its cycles first; repeated cycles are not specimens')
    per = [{'specimen_id': r['specimen_id'], 'n_cycles': len(r['values']),
            'mean': statistics.fmean([number(v, 'cycle value') for v in r['values']])} for r in records if r['values']]
    if len(per) != len(records):
        raise LCEError('Every specimen needs at least one value')
    return {'specimens': per, **_spread([p['mean'] for p in per], unit, 'between_specimen_v1', [],
                                        'independent specimens (one mean value each)')}
