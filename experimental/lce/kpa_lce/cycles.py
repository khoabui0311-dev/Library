"""Cycle proposals (never final), owner confirmation, exclusions with original numbers, repeatability."""
import statistics

import numpy as np

from ._library import tool
from .quantities import LCEError, available, choice, interval, keys, number, result, unavailable, weakest

DEFINITIONS = {
    'cycle_proposal_thresholds_v2': 'An excursion runs from the last row at or below the cold threshold to the first row back at or below it. '
        'Every excursion that reaches count_from_c gets the next number, also when it is incomplete or misses the hot threshold; those are '
        'proposed as excluded, with the reason. Smaller ones are counted in a note. Rows without a temperature are skipped and reported.',
    'cycle_proposal_marker_v2': 'Each contiguous run of one integer marker value is one candidate with that number. '
        'Start and end are the first and last row of the run.',
    'hot_row_rules_v1': 'last_at_maximum: last row at the highest temperature. last_in_range: last row at or above the hot threshold (end of a hot '
        'hold). shortest_in_window, longest_in_window: first row with the smallest or largest length in the declared temperature window or time '
        'window from the cycle start. manual: a row chosen by the owner.',
    'cold_end_rules_v1': 'first_return: first row back at or below the cold threshold. end_of_dwell: last row at or below it before the next '
        'counted excursion. manual: a row chosen by the owner.',
    'cycle_repeatability_v2': 'Mean, sample SD (n − 1), CV and range of the cycle amplitudes of one specimen over the '
        'included cycles whose cold, hot-row and peak temperatures (and heating rate, if a tolerance is given) match the baseline cycle.',
    'cycle_retention_v1': '100 · A_k / A_baseline, A = contraction of the cycle in the chosen reference.',
    'cycle_amplitude_trend_v1': 'Unweighted OLS slope (ANA-OLS-01) of amplitude against original cycle number.',
    'between_specimen_v1': 'One value per specimen (mean of its cycles), then mean and sample SD (n − 1) with n = number '
        'of specimens.',
}
HOT_ROWS = ('last_at_maximum', 'last_in_range', 'shortest_in_window', 'longest_in_window')
COLD_ENDS = ('first_return', 'end_of_dwell')
UNEVEN = 0.1       # relative spread of a rate or duration that is reported when the owner gave no tolerance
PROPOSALS = ('temperature_thresholds', 'marker', 'manual')


def _hot_settings(hot_row, hot_window_c, hot_window_s, allowed):
    choice(hot_row, 'hot_row', allowed)
    by_length = hot_row.endswith('_in_window')
    if by_length != ((hot_window_c is not None) or (hot_window_s is not None)):
        raise LCEError(f'hot_row {hot_row}: ' + ('declare hot_window_c and/or hot_window_s, the window that is searched' if by_length else
                                                 'hot_window_c and hot_window_s belong to the length rules'))
    return {'hot_row': hot_row, **({'hot_window_c': list(interval(hot_window_c, 'hot_window_c'))} if hot_window_c is not None else {}),
            **({'hot_window_s': list(interval(hot_window_s, 'hot_window_s'))} if hot_window_s is not None else {})}


def _pick(track, o, first, last, start, hot, length):
    """The hot row among first..last by the declared rule: (row or None, reason)."""
    T, i = track.data['temperature'], np.arange(first, last + 1)
    i = i[~np.isnan(T[i])]
    if o['hot_row'] == 'last_at_maximum':
        return int(i[np.flatnonzero(T[i] == T[i].max())[-1]]), None
    if o['hot_row'] == 'last_in_range':
        i = i[T[i] >= hot]
        return (int(i[-1]), None) if len(i) else (None, 'no row at or above the hot threshold')
    if length is None:
        raise LCEError(f'hot_row {o["hot_row"]} needs a length source')
    i = i[~np.isnan(length[i])]
    if 'hot_window_c' in o:
        i = i[(T[i] >= o['hot_window_c'][0]) & (T[i] <= o['hot_window_c'][1])]
    if 'hot_window_s' in o:
        t = track.need('time')[0]
        i = i[(t[i] - t[start] >= o['hot_window_s'][0]) & (t[i] - t[start] <= o['hot_window_s'][1])]
    if not len(i):
        return None, 'no row with a length in the declared window'
    return int(i[np.argmin(length[i]) if o['hot_row'] == 'shortest_in_window' else np.argmax(length[i])]), None


def _item(track, n, s, h, e, dwell, notes, reasons):
    rid = lambda k: None if k is None else track.row_ids[k]
    rows = {'start': rid(s), 'hot': rid(h), 'end': rid(e)}
    return {'number': int(n), **rows, 'included': not reasons, 'reason': '; '.join(reasons), 'notes': list(notes), 'dwell_end': rid(dwell),
            'proposed': {'number': int(n), **rows}}


def propose_from_temperature(track, *, cold_at_or_below_c, hot_at_or_above_c, hot_row, cold_end_row, count_from_c=None, first_number=1,
                             hot_window_c=None, hot_window_s=None, length=None):
    """Every counted excursion becomes one item with its own number. hot_row: see HOT_ROWS; cold_end_row: see COLD_ENDS.

    Both rules are required, because with thermal lag they give different contractions and recoveries.
    count_from_c: an excursion that peaks lower is noise around the cold state, not a cycle. Default: halfway between the thresholds.
    """
    cold, hot = number(cold_at_or_below_c, 'cold threshold'), number(hot_at_or_above_c, 'hot threshold')
    if not cold < hot:
        raise LCEError('The cold threshold must be below the hot threshold')
    o = _hot_settings(hot_row, hot_window_c, hot_window_s, HOT_ROWS)
    choice(cold_end_row, 'cold_end_row', COLD_ENDS)
    count = (cold + hot) / 2 if count_from_c is None else number(count_from_c, 'count_from_c')
    if not cold < count <= hot:
        raise LCEError('count_from_c must lie above the cold threshold and not above the hot threshold')
    if type(first_number) is not int or first_number < 1:
        raise LCEError('first_number must be a whole number of at least 1')
    T = track.need('temperature')[0]
    k = np.flatnonzero(~np.isnan(T))
    if not len(k):
        raise LCEError('The temperature column is empty')
    is_cold = T[k] <= cold
    cuts = np.flatnonzero(np.diff(is_cold)) + 1
    small, found = [], []
    for run in np.split(np.arange(len(k)), cuts):
        if is_cold[run[0]]:
            continue
        rows = k[run]
        if T[rows].max() < count:
            small.append(float(T[rows].max()))
        else:
            found.append((rows, None if run[0] == 0 else int(k[run[0] - 1]), None if run[-1] == len(k) - 1 else int(k[run[-1] + 1])))
    step = None
    if 'time' in track.data:
        dt = np.diff(track.data['time'])
        dt = dt[~np.isnan(dt)]
        step = float(np.median(dt)) if len(dt) else None
    items = []
    for m, (rows, s, back) in enumerate(found):
        top, reasons, notes, dwell = float(T[rows].max()), [], [], None
        if back is not None:
            stop = found[m + 1][1] if m + 1 < len(found) else int(k[np.flatnonzero(is_cold)[-1]])
            dwell = max(back, stop)
        e = back if cold_end_row == 'first_return' else dwell
        if s is None:
            reasons.append('incomplete: the file starts above the cold threshold')
        if back is None:
            reasons.append('incomplete: no return to the cold threshold')
        if top < hot:
            reasons.append(f'hot threshold not reached: peak {top:g} °C')
        # A length rule may look past the first cold row, because a slow specimen is shortest after the peak.
        h, why = (None, None) if reasons else _pick(track, o, int(rows[0]), e - 1, s, hot, length)
        if why:
            reasons.append(why)
        if h is None:
            h = int(rows[np.flatnonzero(T[rows] == top)[-1]])
        in_hot = T[rows] >= hot
        visits = int(in_hot[0]) + int((np.diff(in_hot.astype(int)) == 1).sum()) if top >= hot else 1
        if visits > 1:
            notes.append(f'the hot range was left and re-entered {visits - 1} time(s): check which part is the cycle')
        a, b = rows[0] if s is None else s, rows[-1] if back is None else back
        if np.isnan(T[a:b + 1]).any():
            notes.append(f'{int(np.isnan(T[a:b + 1]).sum())} row(s) without a temperature inside: a higher peak or a return to cold may be hidden')
        if step and b > a:
            dt = np.diff(track.data['time'][a:b + 1])
            if np.nanmax(np.append(dt, 0)) > 10 * step:
                notes.append(f'a time step of {np.nanmax(dt):g} s (typical {step:g} s) inside: another cycle may be hidden')
        items.append(_item(track, first_number + m, s, h, e, dwell, notes, reasons))
    notes = []
    if any(not c['included'] for c in items):
        notes.append(f'{sum(not c["included"] for c in items)} excursion(s) are proposed as excluded; they keep their numbers')
    if small:
        notes.append(f'{len(small)} smaller excursion(s) that peak below {count:g} °C are not numbered (highest {max(small):g} °C)')
    if np.isnan(T).any():
        notes.append(f'{int(np.isnan(T).sum())} row(s) without a temperature were skipped')
    if not items:
        notes.append('No excursion from the cold to the hot threshold was found')
    return {'method': 'temperature_thresholds', 'definition': 'cycle_proposal_thresholds_v2', 'confirmed': False,
            'settings': {'cold_at_or_below_c': cold, 'hot_at_or_above_c': hot, 'count_from_c': count, 'cold_end_row': cold_end_row,
                         'first_number': first_number, **o}, 'items': items, 'notes': notes}


def propose_from_marker(track, *, hot_row, hot_window_c=None, hot_window_s=None, length=None):
    o = _hot_settings(hot_row, hot_window_c, hot_window_s, tuple(r for r in HOT_ROWS if r != 'last_in_range'))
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
        top = int(run[np.flatnonzero(t == np.nanmax(t))[-1]])
        s, e, reasons = int(run[0]), int(run[-1]), []
        if top == s:
            s, reasons = None, ['incomplete: starts at its highest temperature']
        if top == e:
            e, reasons = None, reasons + ['incomplete: ends at its highest temperature']
        h, why = (top, None) if reasons else _pick(track, o, s + 1, e - 1, s, None, length)
        items.append(_item(track, k, s, top if h is None else h, e, e, [], reasons + ([why] if why else [])))
    if [c['number'] for c in items] != sorted(c['number'] for c in items):
        raise LCEError('Cycle markers do not increase through the file: ambiguous order')
    return {'method': 'marker', 'definition': 'cycle_proposal_marker_v2', 'confirmed': False, 'settings': o,
            'items': items, 'notes': []}


def confirm(proposal, *, confirmed_by, exclude=(), include=()):
    """Return a confirmed copy. exclude, include: [{'number': original number, 'reason': text}]. Numbers never change.

    include brings back a cycle that was proposed as excluded, for example a last cycle without a cold end.
    """
    if not isinstance(confirmed_by, str) or not confirmed_by.strip():
        raise LCEError('confirmed_by is required')
    out = {**proposal, 'items': [dict(c) for c in proposal['items']], 'confirmed': True, 'confirmed_by': confirmed_by.strip()}
    by = {c['number']: c for c in out['items']}
    for word, given in (('exclude', exclude), ('include', include)):
        for x in given:
            keys(x, word, ('number', 'reason'))
            if x['number'] not in by:
                raise LCEError(f'Cannot {word} cycle {x["number"]}: it is not in the selection')
            if not isinstance(x['reason'], str) or not x['reason'].strip():
                raise LCEError(f'Cycle {x["number"]}: to {word} it needs a reason')
            c = by[x['number']]
            if word == 'include' and c['start'] is None:
                raise LCEError(f'Cycle {x["number"]} has no cold start; it cannot be included')
            before = f'; {c["reason"]}' if c['reason'] else ''
            c.update(included=word == 'include', reason=x['reason'].strip() + (f' (included by the owner{before})' if word == 'include' else before))
    return out


def _rules(selection, c):
    """Which rule chose each row, from the rows as proposed. A row that was changed afterwards is 'manual'."""
    n, method, was = c['number'], selection['method'], c.get('proposed')
    if method == 'manual':
        return dict.fromkeys(('start', 'hot', 'end'), 'manual'), []
    if was is None:
        raise LCEError(f'Cycle {n}: the proposed rows are missing (older version, or added by hand). Propose again, or set the method to manual')
    keys(was, f'cycle {n} proposed', ('number', 'start', 'hot', 'end'))
    if was['number'] != n:
        raise LCEError(f'Cycle {n} was proposed as cycle {was["number"]}; keep the original numbers')
    o = selection.get('settings') or {}
    rule = {'start': 'last_cold_row', 'hot': o.get('hot_row', 'unknown'), 'end': o.get('cold_end_row', 'unknown')} if method != 'marker' else \
        {'start': 'marker', 'hot': o.get('hot_row', 'unknown'), 'end': 'marker'}
    edits = [f'{k} {was[k]} → {c[k]}' for k in rule if c[k] != was[k]]
    return {k: 'manual' if c[k] != was[k] else v for k, v in rule.items()}, edits


def check_selection(track, selection):
    """Validated cycles with row positions and the rule behind each row. An unconfirmed selection is refused."""
    keys(selection, 'cycles', ('method', 'confirmed', 'items'),
         ('confirmed_by', 'definition', 'settings', 'notes', 'dataset_sha256'))
    choice(selection['method'], 'cycles.method', PROPOSALS)
    if selection['confirmed'] is not True or not str(selection.get('confirmed_by') or '').strip():
        raise LCEError('The cycles are only a proposal. Review them, then set confirmed and confirmed_by')
    if not isinstance(selection['items'], list) or not selection['items']:
        raise LCEError('Select at least one cycle')
    out, last_end, last_no = [], -1, 0
    for c in selection['items']:
        keys(c, 'cycle', ('number', 'start', 'hot', 'end', 'included', 'reason'), ('notes', 'proposed', 'dwell_end'))
        n = c['number']
        if type(n) is not int or n <= last_no:
            raise LCEError('Cycle numbers must be whole and increasing; keep the original numbers')
        if type(c['included']) is not bool or not isinstance(c['reason'], str) or (not c['included'] and not c['reason'].strip()):
            raise LCEError(f'Cycle {n}: state included true/false, and a reason when excluded')
        if c['start'] is None and c['included']:
            raise LCEError(f'Cycle {n}: a cycle without a cold start can only be kept as excluded')
        s, h, e = (None if c[k] is None else track.row(c[k], f'cycle {n} {k}') for k in ('start', 'hot', 'end'))
        known = [x for x in (s, h, e) if x is not None]
        if h is None or known != sorted(set(known)) or known[0] < last_end:
            raise LCEError(f'Cycle {n}: rows must satisfy start < hot < end and follow the previous cycle')
        rule, edits = _rules(selection, c)
        dwell = None if c.get('dwell_end') is None or e is None else track.row(c['dwell_end'], f'cycle {n} dwell_end')
        last_no, last_end = n, known[-1]
        out.append({'number': n, 's': s, 'h': h, 'e': e, 'included': c['included'], 'reason': c['reason'].strip(),
                    'start': c['start'], 'hot': c['hot'], 'end': c['end'], 'notes': list(c.get('notes', [])), 'rules': rule, 'edits': edits,
                    'dwell': None if dwell is None else max(dwell, e)})
    for c, after in zip(out, out[1:] + [None]):         # the cold dwell ends at the latest where the next cycle starts
        if c['e'] is not None and after and after['s'] is not None:
            c['dwell'] = after['s'] if c['dwell'] is None else max(c['e'], min(c['dwell'], after['s']))
    if not any(c['included'] for c in out):
        raise LCEError('Every cycle is excluded')
    return out


def selection_warnings(track, cycles, thermal=True):
    """Edited rows, numbers that are missing, and warm excursions that no listed cycle covers."""
    out = [f'Cycle {c["number"]}: rows changed by hand ({"; ".join(c["edits"])})' for c in cycles if c['edits']]
    have = [c['number'] for c in cycles]
    lost = sorted(set(range(have[0], have[-1] + 1)) - set(have))
    if lost:
        out.append(f'Cycle number(s) {", ".join(map(str, lost))} are not in the selection')
    ends = [c for c in cycles if c['s'] is not None and c['included']]
    if not thermal or 'temperature' not in track.data:
        return out
    T = track.data['temperature']
    lo, hi = np.nanmedian(np.append(T[[c['s'] for c in ends]], np.nan)), np.nanmedian(np.append(T[[c['h'] for c in ends]], np.nan))
    if not hi > lo:
        return out
    spans = ([] if cycles[0]['s'] is None else [(0, cycles[0]['s'])]) + [(a['e'] + 1, b['s']) for a, b in zip(cycles, cycles[1:]) if a['e'] is not None and b['s'] is not None] + \
        ([(cycles[-1]['e'] + 1, len(T))] if cycles[-1]['e'] is not None else [])
    for a, b in spans:
        k = np.arange(a, b)
        k = k[~np.isnan(T[k])]
        if len(k) and T[k].max() > (lo + hi) / 2:
            i = int(k[T[k].argmax()])
            out.append(f'An excursion to {T[i]:g} °C near {track.row_ids[i]} is not in the selection: check the cycle numbers and list it as excluded')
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
    {'baseline_cycle': int, 'cold_tolerance_c': >0, 'hot_tolerance_c': >0, optional 'rate_tolerance_pct': >0 for the heating rate}
    """
    keys(settings, 'repeatability', ('baseline_cycle', 'cold_tolerance_c', 'hot_tolerance_c'), ('rate_tolerance_pct',))
    rate_tol = settings.get('rate_tolerance_pct')
    rate_tol = None if rate_tol is None else number(rate_tol, 'repeatability.rate_tolerance_pct', positive=True)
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
            for k, name, key in (('cold', 'cold', 'cold_temperature'), ('hot', 'hot', 'hot_temperature'), ('hot', 'peak', 'peak_temperature')):
                if not (available(c.get(key)) and available(base.get(key))):
                    row['unmatched_because'].append(f'{name} temperature not available')
                elif abs(c[key]['value'] - base[key]['value']) > tol[k]:
                    row['unmatched_because'].append(f'{name} temperature differs from cycle {base["number"]} by '
                                                    f'{c[key]["value"] - base[key]["value"]:+.3g} °C')
            if rate_tol is not None:
                r, r0 = c.get('heating_rate'), base.get('heating_rate')
                if not (available(r) and available(r0)):
                    row['unmatched_because'].append('heating rate not available')
                elif abs(r['value'] - r0['value']) > rate_tol / 100 * abs(r0['value']):
                    row['unmatched_because'].append(f'heating rate {r["value"]:.3g} °C/min, cycle {base["number"]}: {r0["value"]:.3g} °C/min')
            if c['row_rules']['hot'] != base['row_rules']['hot']:
                row['hot_row_rule_differs'] = [c['row_rules']['hot'], base['row_rules']['hot']]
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
    d = 'cycle_repeatability_v2'
    basis = 'cycles of one specimen (within-specimen); not independent specimens'
    vals = [c['amplitude']['value'] for c in matched]
    out = {'definition': d, 'baseline_cycle': base['number'], 'tolerances_c': tol, 'cycles': rows,
           'n_recorded': len(cycles), 'n_included': sum(c['included'] for c in cycles),
           'matched_cycles': [c['number'] for c in matched],
           'excluded': [{'number': c['number'], 'reason': c['reason']} for c in cycles if not c['included']],
           'unmatched': [{'number': r['number'], 'reason': '; '.join(r['unmatched_because'])} for r in rows
                         if r['included'] and not r['matched']],
           'amplitude': _spread(vals, '%', d, [c['amplitude']['state'] for c in matched], basis)}
    out['warnings'] = []
    if out['unmatched']:
        out['warnings'].append(f'{len(out["unmatched"])} included cycle(s) do not match the baseline conditions and are left out of the statistics')
    for key, name in (('heating_rate', 'heating rate'), ('time_to_hot', 'time from the start to the hot row')):
        v = [c[key]['value'] for c in matched if available(c.get(key))]
        if len(v) > 1 and max(v) - min(v) > UNEVEN * max(map(abs, v)) and (key != 'heating_rate' or rate_tol is None):
            out['warnings'].append(f'The matched cycles differ in {name} ({min(v):.3g} to {max(v):.3g} {matched[0][key]["unit"]}). With thermal lag '
                                   'this changes the contraction, so the SD is not repeatability alone')
    other = [r['number'] for r in rows if r['matched'] and 'hot_row_rule_differs' in r]
    if other:
        out['warnings'].append(f'Cycle(s) {", ".join(map(str, other))} use another hot-row rule than the baseline cycle')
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
    """records: [{'specimen_id', 'values': [cycle values], optional 'sample_id', 'states'}]. n counts specimens, never cycles.

    Specimens cut from one sample are listed together, with statistics that count each sample once.
    """
    if not records:
        raise LCEError('No specimens to summarise')
    ids = [r['specimen_id'] for r in records]
    if len(set(ids)) != len(ids):
        raise LCEError('A specimen appears twice: combine its cycles first; repeated cycles are not specimens')
    per = [{'specimen_id': r['specimen_id'], 'sample_id': r.get('sample_id'), 'n_cycles': len(r['values']),
            'mean': statistics.fmean([number(v, 'cycle value') for v in r['values']])} for r in records if r['values']]
    if len(per) != len(records):
        raise LCEError('Every specimen needs at least one value')
    states, d = [x for r in records for x in r.get('states', [])], 'between_specimen_v1'
    out = {'specimens': per, **_spread([p['mean'] for p in per], unit, d, states, 'specimens (one mean value each)')}
    samples = {}
    for p in per:
        samples.setdefault(p['sample_id'] or p['specimen_id'], []).append(p)
    out['n_samples'], out['samples'] = len(samples), {k: [p['specimen_id'] for p in v] for k, v in samples.items()}
    if len(samples) < len(per):
        out['between_samples'] = _spread([statistics.fmean(p['mean'] for p in v) for v in samples.values()], unit, d, states,
                                         'samples (one mean value each)')
    return out
