"""Free or constant-load thermal actuation: lengths, contraction, recovery, strain-temperature legs, hysteresis."""
import numpy as np

from .paths import CROSSING_RULES, Path, at_level, gap_limits, path_integral
from .quantities import (LCEError, available, choice, interval, keys, number, result, unavailable, weakest)

DEFINITIONS = {
    'actuation_amplitude_v1': 'Contraction amplitude 100 · (L_cold − L_hot) / L_ref in %, L_ref = L_cold (cold), L_hot (hot) '
        'or a declared fixed length. With the extension-positive convention the sign is reversed. Not clamped.',
    'state_length_endpoint_v1': 'Length in the chosen cold-start, hot or cold-end row.',
    'state_length_window_v1': 'Mean length of the rows of the leg whose temperature lies in the declared cold or hot window.',
    'strain_recovery_v1': '100 · (L_cold,end − L_hot) / (L_cold,start − L_hot).',
    'cold_end_drift_v1': '100 · (L_cold,end − L_cold,start) / L_cold,start.',
    'largest_change_v1': 'Amplitude formula with the length furthest from L_cold in the direction of the amplitude, searched over all recorded rows '
        'from the cycle start to the chosen cold end. With thermal lag it lies after the temperature peak.',
    'dwell_recovery_v1': 'strain_recovery_v1 and cold_end_drift_v1 with the length in the last row of the cold dwell.',
    'heating_rate_v1': '(T_peak − T_start) / (time from the start row to the first row at T_peak): a mean rate.',
    'cycle_time_v1': 'Time between two named rows of the cycle.',
    'cold_length_change_v1': '100 · (L_cold,k − L_cold,baseline) / L_cold,baseline.',
    'observed_transition_v1': 'Temperature at which a leg reaches the length L_cold + f · (L_hot − L_cold), with both lengths '
        'from the heating leg, so that heating and cooling are compared at the same length. Linear between adjacent rows.',
    'thermal_hysteresis_v1': 'T(heating) − T(cooling) at the same length.',
    'strain_hysteresis_v1': 'Strain on cooling − strain on heating at the same temperature, chosen sign convention.',
    'hysteresis_area_v1': 'Signed ∮ strain dT over start → hot → end in row order (trapezoid), %·°C. Only for a loop whose '
        'end temperature returns to the start within the declared tolerance.',
}
LIMITATIONS = [
    'Observed transition temperatures describe the length change only. They are not assigned to a nematic–isotropic '
    'transition, a glass transition or bond exchange.',
    'Single-row endpoints carry the noise of one reading; the window mean averages rows, not repeats.',
    'Thermal lag between the sensor and the specimen adds to the measured hysteresis.',
]


def _settings(s):
    keys(s, 'actuation', ('reference', 'positive', 'state_rule', 'gaps'),
         ('transition_fractions', 'crossing_rule', 'compare_at_temperatures_c', 'loop_closure_c', 'reversal_tolerance_c'))
    ref = s['reference']
    kind = choice(ref.get('kind') if isinstance(ref, dict) else None, 'actuation.reference.kind', ('cold', 'hot', 'fixed'))
    keys(ref, 'actuation.reference', ('kind',) + (('length_mm', 'description') if kind == 'fixed' else ()))
    fixed = number(ref['length_mm'], 'actuation.reference.length_mm', positive=True) if kind == 'fixed' else None
    rule = s['state_rule']
    rk = choice(rule.get('kind') if isinstance(rule, dict) else None, 'actuation.state_rule.kind', ('endpoint', 'window_mean'))
    keys(rule, 'actuation.state_rule', ('kind',) + (('cold_c', 'hot_c') if rk == 'window_mean' else ()))
    win = {k: interval(rule[k + '_c'], f'actuation.state_rule.{k}_c') for k in ('cold', 'hot')} if rk == 'window_mean' else None
    if win and win['cold'][1] >= win['hot'][0]:
        raise LCEError('actuation.state_rule: the cold window must end below the hot window')
    fr = [number(f, 'transition fraction') for f in s.get('transition_fractions', [])]
    if any(not 0 < f < 1 for f in fr) or len(set(fr)) != len(fr):
        raise LCEError('transition_fractions must be distinct and between 0 and 1')
    opt = lambda k: None if s.get(k) is None else number(s[k], f'actuation.{k}', nonnegative=True)
    return dict(kind=kind, fixed=fixed, sign=-1 if choice(s['positive'], 'actuation.positive', ('contraction', 'extension'))
                == 'contraction' else 1, windows=win, gaps=gap_limits(s['gaps']), fractions=fr,
                rule=choice(s.get('crossing_rule', 'unique'), 'actuation.crossing_rule', CROSSING_RULES),
                at=[number(t, 'comparison temperature') for t in s.get('compare_at_temperatures_c', [])],
                closure=opt('loop_closure_c'), reversal=opt('reversal_tolerance_c'))


def _state_value(track, L, T, a, b, row, window, base, which):
    """Length and temperature of one thermal state, as (length record, temperature record)."""
    dl = 'state_length_endpoint_v1' if window is None else 'state_length_window_v1'
    if window is None:
        out = []
        for v, unit, st in ((L, 'mm', base), (T, '°C', track.origin['temperature'])):
            out.append(unavailable(unit, dl, f'{which} row {track.row_ids[row]} is empty or masked') if np.isnan(v[row])
                       else result(v[row], unit, dl, st, rows=[track.row_ids[row]]))
        return out
    i = np.arange(a, b + 1)
    i = i[(T[i] >= window[0]) & (T[i] <= window[1]) & ~np.isnan(L[i])]
    if not len(i):
        why = f'No complete row with {window[0]:g}–{window[1]:g} °C in the {which} part of the cycle'
        return unavailable('mm', dl, why), unavailable('°C', dl, why)
    extra = dict(n_rows=len(i), rows=[track.row_ids[i[0]], track.row_ids[i[-1]]])
    sd = float(np.std(L[i], ddof=1)) if len(i) > 1 else None
    return (result(L[i].mean(), 'mm', dl, weakest(base, track.origin['temperature'], 'derived'), row_scatter_sd=sd, **extra),
            result(T[i].mean(), '°C', dl, weakest(track.origin['temperature'], 'derived'), **extra))


def _reversal(T, idx, up, tol, leg):
    """Largest move against the leg direction, compared with the declared tolerance."""
    if tol is None or len(idx) < 2:
        return []
    v = T[idx] if up else -T[idx]
    back = float((np.maximum.accumulate(v) - v).max())
    return [f'{leg} leg: temperature reverses by up to {back:.3g} °C'] if back > tol else []


LAG_SHARE = 0.01      # the largest change must exceed the chosen one by this share of itself before a warning is given
PEAK_GAP_C = 2.0       # a hot row this far below the peak gives a warning unless reversal_tolerance_c is set


def _peak_and_lag(track, row, o, c, full, length, T, warn, st0):
    """Peak temperature, heating rate, and the largest length change, which thermal lag moves away from the peak."""
    s, h, last, ids = c['s'], c['h'], full.last, track.row_ids
    k = np.arange(s, last + 1)
    k = k[~np.isnan(T[k])]
    Ts = track.origin['temperature']
    top = k[T[k] == T[k].max()] if len(k) else k
    row['peak_temperature'] = result(T[top[-1]], '°C', 'measured_extremum_v1', Ts, row=ids[top[-1]]) if len(top) else \
        unavailable('°C', 'measured_extremum_v1', 'No temperature in the cycle')
    t = track.data.get('time')
    if t is not None:
        ts = track.origin['time']
        dt = t[top[0]] - t[s] if len(top) else np.nan
        row['heating_rate'] = result(60 * (T[top[0]] - T[s]) / dt, '°C/min', 'heating_rate_v1', weakest('derived', Ts, ts)) if dt > 0 and T[s] == T[s] else \
            unavailable('°C/min', 'heating_rate_v1', 'Start or peak has no time or temperature')
        row['time_to_hot'] = result(t[h] - t[s], 's', 'cycle_time_v1', weakest('derived', ts)) if t[h] == t[h] and t[s] == t[s] else \
            unavailable('s', 'cycle_time_v1', 'The start or the hot row has no time')
    limit = PEAK_GAP_C if o['reversal'] is None else o['reversal']
    if len(top) and T[h] == T[h] and T[top[-1]] - T[h] > limit:
        warn.append(f'the hot row {ids[h]} is {T[top[-1]] - T[h]:.3g} °C below the peak ({T[top[-1]]:g} °C, {ids[top[-1]]})')
    d, cold, hot = 'largest_change_v1', row['cold_length'], row['hot_length']
    if not (available(cold) and available(hot)) or not len(full.idx):
        row['largest_change'] = unavailable('%', d, 'Needs the cold and the hot length')
        return
    lc, lh = cold['value'], hot['value']
    v = length[full.idx]
    i = int(full.idx[v.argmin() if lh < lc or lh == lc and lc - v.min() >= v.max() - lc else v.argmax()])
    le = float(length[i])
    if abs(le - lc) < abs(lh - lc):        # a window mean can lie outside a single row only through noise
        le, i = lh, h
    ref = {'cold': lc, 'hot': le, 'fixed': o['fixed']}[o['kind']]
    st = weakest('derived', cold['state'], st0)
    after = None if t is None or not (t[i] == t[i] and t[h] == t[h]) else float(t[i] - t[h])
    row['largest_change'] = result(o['sign'] * 100 * (le - lc) / ref, '%', d, st, reference=o['kind'],
                                   row=ids[i], length_mm=le, temperature_c=None if np.isnan(T[i]) else float(T[i]), seconds_after_hot_row=after)
    row['contraction']['largest_cold'] = result(100 * (lc - le) / lc, '%', d, st, reference='cold', row=ids[i])
    if abs(le - lh) > LAG_SHARE * abs(le - lc):
        warn.append(f'the largest length change, {row["largest_change"]["value"]:.4g} %, is at {ids[i]}'
                    + ('' if after is None else f', {abs(after):g} s {"after" if after > 0 else "before"} the hot row') +
                    f'; the hot row {ids[h]} ({c["rules"]["hot"]}) gives {row["amplitude"]["value"]:.4g} %')


def _dwell(track, row, c, length, T, warn, base):
    """Recovery at the end of the recorded cold dwell, beside the value at the chosen cold end."""
    k = c['dwell']
    if k is None or c['e'] is None:
        row['cold_dwell'] = None
        return
    L, _ = _state_value(track, length, T, None, None, k, None, base, 'cold-dwell end')
    cold, hot, d = row['cold_length'], row['hot_length'], 'dwell_recovery_v1'
    out = row['cold_dwell'] = {'row': track.row_ids[k], 'length': L}
    t = track.data.get('time')
    if t is not None and not np.isnan(t[[c['e'], k]]).any():
        out['seconds_after_cold_end'] = float(t[k] - t[c['e']])
    if not (available(L) and available(cold) and available(hot)) or cold['value'] == hot['value']:
        out['recovery'] = out['drift'] = unavailable('%', d, 'Needs the cold, hot and dwell-end lengths, and a length change')
        return
    lc, lh, le, st = cold['value'], hot['value'], L['value'], weakest('derived', L['state'], cold['state'], hot['state'])
    out['recovery'] = result(100 * (le - lh) / (lc - lh), '%', d, st)
    out['drift'] = result(100 * (le - lc) / lc, '%', d, st)
    if available(row['recovery']) and abs(out['recovery']['value'] - row['recovery']['value']) > 100 * LAG_SHARE:
        warn.append(f'the length still changed during the cold dwell: recovery {row["recovery"]["value"]:.4g} % at {track.row_ids[c["e"]]} '
                    f'({c["rules"]["end"]}), {out["recovery"]["value"]:.4g} % at the end of the dwell ({track.row_ids[k]})')


def _without_start(track, c, length, T, base):
    """An excluded excursion whose cold start was not recorded: kept in the list, nothing is calculated from it."""
    why = 'No cold start was recorded'
    hot, Th = _state_value(track, length, T, None, None, c['h'], None, base, 'hot')
    row = {k: c[k] for k in ('number', 'included', 'reason', 'start', 'hot', 'end')}
    row.update(row_rules=c['rules'], complete=False, hot_length=hot, hot_temperature=Th, contraction={}, direction=None, transition=[],
               at_temperature=[], gaps={'count': 0, 'examples': [], 'rows_without_data': 0}, warnings=list(c['notes']))
    for k, u, d in (('cold_length', 'mm', 'state_length_endpoint_v1'), ('cold_end_length', 'mm', 'state_length_endpoint_v1'),
                    ('cold_temperature', '°C', 'state_length_endpoint_v1'), ('cold_end_temperature', '°C', 'state_length_endpoint_v1'),
                    ('amplitude', '%', 'actuation_amplitude_v1'), ('length_change', 'mm', 'actuation_amplitude_v1'),
                    ('largest_change', '%', 'largest_change_v1'), ('recovery', '%', 'strain_recovery_v1'), ('cold_end_drift', '%', 'cold_end_drift_v1'),
                    ('peak_temperature', '°C', 'measured_extremum_v1'), ('hysteresis_area', '%·°C', 'hysteresis_area_v1')):
        row[k] = unavailable(u, d, why)
    return row


def analyze(track, length, length_state, cycles, settings):
    """Per-cycle results for cycles from cycles.check_selection. Returns (rows, figure curves).

    Excluded cycles are calculated and kept with their reason; they are simply marked, never dropped.
    """
    o = _settings(settings)
    T = track.need('temperature')[0]
    has_t = 'time' in track.data
    base, Ts = track.state(base=length_state), track.origin['temperature']
    rows, curves = [], []
    for c in cycles:
        s, h, e = c['s'], c['h'], c['e']
        if s is None:
            rows.append(_without_start(track, c, length, T, base))
            continue
        W = o['windows'] or {'cold': None, 'hot': None}
        cold, Tc = _state_value(track, L=length, T=T, a=s, b=h, row=s, window=W['cold'], base=base, which='cold-start')
        hot, Th = _state_value(track, length, T, s, h if e is None else e, h, W['hot'], base, 'hot')
        if e is None:
            why = 'Incomplete cycle: no cold end'
            end, Te = unavailable('mm', cold['definition'], why), unavailable('°C', cold['definition'], why)
        else:
            end, Te = _state_value(track, length, T, h, e, e, W['cold'], base, 'cold-end')
        warn = list(c['notes'])
        row = {k: c[k] for k in ('number', 'included', 'reason', 'start', 'hot', 'end')}
        row.update(row_rules=c['rules'], complete=e is not None, cold_length=cold, hot_length=hot, cold_end_length=end,
                   cold_temperature=Tc, hot_temperature=Th, cold_end_temperature=Te)
        for q in (Tc, Te):
            if available(Th) and available(q) and not Th['value'] > q['value']:
                if c['included']:
                    raise LCEError(f'Cycle {c["number"]}: the hot state is not warmer than its cold states')
                warn.append('the hot state is not warmer than its cold states')
                break

        d = 'actuation_amplitude_v1'
        if available(cold) and available(hot):
            lc, lh = cold['value'], hot['value']
            st = weakest('derived', cold['state'], hot['state'])
            refs = {'cold': lc, 'hot': lh, 'fixed': o['fixed']}
            lref = refs[o['kind']]
            sg = -o['sign']
            row['amplitude'] = result(sg * 100 * (lc - lh) / lref, '%', d, st, reference=o['kind'], reference_length_mm=lref,
                                      positive='contraction' if sg > 0 else 'extension')
            row['contraction'] = {k: result(100 * (lc - lh) / v, '%', d, st, reference=k)
                                  for k, v in refs.items() if v is not None}
            row['length_change'] = result(lh - lc, 'mm', d, st)
            row['direction'] = 'contracts on heating' if lh < lc else 'extends on heating' if lh > lc else 'no net change'
        else:
            lref = o['fixed'] if o['kind'] == 'fixed' else None
            why = next(q['reason'] for q in (cold, hot) if not available(q))
            row['amplitude'] = unavailable('%', d, why)
            row['contraction'], row['length_change'], row['direction'] = {}, unavailable('mm', d, why), None

        if available(end) and available(cold) and available(hot):
            le, st = end['value'], weakest('derived', cold['state'], hot['state'], end['state'])
            row['recovery'] = result(100 * (le - lh) / (lc - lh), '%', 'strain_recovery_v1', st) if lc != lh else \
                unavailable('%', 'strain_recovery_v1', 'No length change on heating')
            row['cold_end_drift'] = result(100 * (le - lc) / lc, '%', 'cold_end_drift_v1', st)
        else:
            why = next(q['reason'] for q in (end, cold, hot) if not available(q))
            row['recovery'] = unavailable('%', 'strain_recovery_v1', why)
            row['cold_end_drift'] = unavailable('%', 'cold_end_drift_v1', why)

        last = h if e is None else e
        full = Path(track, s, last, (T, length), o['gaps'])
        if len(full.idx):
            v = length[full.idx]
            row['extrema'] = {n: {'length': result(length[i], 'mm', 'measured_extremum_v1', length_state),
                                  'temperature': result(T[i], '°C', 'measured_extremum_v1', track.origin['temperature']),
                                  'row': track.row_ids[i]}
                              for n, i in (('shortest', int(full.idx[v.argmin()])), ('longest', int(full.idx[v.argmax()])))}
            row['temperature_range_c'] = [float(T[full.idx].min()), float(T[full.idx].max())]
        _peak_and_lag(track, row, o, c, full, length, T, warn, st0=base)
        _dwell(track, row, c, length, T, warn, base)
        row['gaps'] = {'count': full.n_gaps, 'examples': full.gap_list(5), 'rows_without_data': full.dropped}
        if full.n_gaps:
            warn.append(f'{full.n_gaps} gap(s) in the cycle')
        if has_t and not np.isnan(track.data['time'][[s, last]]).any():
            row['duration_s'] = float(track.data['time'][last] - track.data['time'][s])

        heat = Path(track, s, h, (T, length), o['gaps'])
        cool = Path(track, h, e, (T, length), o['gaps']) if e is not None else None
        warn += _reversal(T, heat.idx, True, o['reversal'], 'heating')
        if cool is not None:
            warn += _reversal(T, cool.idx, False, o['reversal'], 'cooling')

        # Observed transition temperatures and their thermal hysteresis, at equal length.
        row['transition'] = []
        for f in o['fractions']:
            dt, rec = 'observed_transition_v1', {'fraction': f}
            if not (available(cold) and available(hot)) or cold['value'] == hot['value']:
                rec.update({k: unavailable('°C', dt, 'No length change on heating') for k in ('heating', 'cooling')})
            else:
                level = cold['value'] + f * (hot['value'] - cold['value'])
                rec['length_mm'] = level
                for name, p in (('heating', heat), ('cooling', cool)):
                    q = unavailable('°C', dt, 'Incomplete cycle: no cooling leg') if p is None else \
                        at_level(p, length, T, level, '°C', dt, o['rule'])
                    rec[name] = result(q['value'], '°C', dt, weakest(q['state'], base, Ts), rows=q['rows'],
                                       n_crossings=q['n_crossings']) if available(q) else q
            ok = available(rec['heating']) and available(rec['cooling'])
            rec['hysteresis'] = result(rec['heating']['value'] - rec['cooling']['value'], '°C', 'thermal_hysteresis_v1',
                                       weakest(rec['heating']['state'], rec['cooling']['state'])) if ok else \
                unavailable('°C', 'thermal_hysteresis_v1', 'Needs the temperature on both legs')
            row['transition'].append(rec)

        eps = None if lref is None else o['sign'] * 100 * (length - lref) / lref
        row['at_temperature'] = []
        for t in o['at']:
            rec, dt = {'temperature_c': t}, 'strain_at_temperature_v1'
            for name, p in (('heating', heat), ('cooling', cool)):
                q = unavailable('%', dt, 'No strain reference' if eps is None else 'Incomplete cycle: no cooling leg') \
                    if p is None or eps is None else at_level(p, T, eps, t, '%', dt, o['rule'])
                rec[name] = result(q['value'], '%', dt, weakest(q['state'], base, Ts), rows=q['rows']) if available(q) else q
            ok = available(rec['heating']) and available(rec['cooling'])
            rec['hysteresis'] = result(rec['cooling']['value'] - rec['heating']['value'], '%', 'strain_hysteresis_v1',
                                       weakest(rec['heating']['state'], rec['cooling']['state'])) if ok else \
                unavailable('%', 'strain_hysteresis_v1', 'Needs the strain on both legs at this temperature')
            row['at_temperature'].append(rec)

        da = 'hysteresis_area_v1'
        if o['closure'] is None:
            area = unavailable('%·°C', da, 'No loop_closure_c tolerance was declared')
        elif e is None:
            area = unavailable('%·°C', da, 'Partial loop: no cooling leg back to the cold state')
        elif eps is None or not full.complete():
            area = unavailable('%·°C', da, 'The loop has gaps or empty end rows')
        elif abs(T[e] - T[s]) > o['closure']:
            area = unavailable('%·°C', da, f'Partial loop: the end is {T[e] - T[s]:+.3g} °C from the start temperature')
        else:
            area = result(path_integral(T, eps, full.idx)[0], '%·°C', da, weakest('derived', base, Ts),
                          strain_closure_pct=float(eps[e] - eps[s]))
        row['hysteresis_area'] = area
        row['warnings'] = warn
        rows.append(row)
        if eps is not None:
            for name, p in (('heating', heat), ('cooling', cool)):
                if p is not None and len(p.idx):
                    curves.append({'cycle': c['number'], 'leg': name, 'included': c['included'], 'x': T[p.idx],
                                   'y': eps[p.idx], 'rows': [track.row_ids[i] for i in p.idx], 'segment': p.segments(),
                                   'state': weakest('derived', base, Ts)})
    return rows, curves
