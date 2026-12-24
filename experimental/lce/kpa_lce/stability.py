"""Thermal-hold stability and programming comparison. Holds are declared by the owner, never inferred from a trace."""
import math

from ._library import tool
from .quantities import (LCEError, available, choice, interval, is_number, keys, number, result, unavailable, unit_rule,
                         weakest)

DEFINITIONS = {
    'hold_retention_v1': '100 · A / A_baseline at each cumulative hold time; the baseline entry is chosen by the owner.',
    'cold_length_change_v1': '100 · (L_cold − L_cold,baseline) / L_cold,baseline.',
    'interval_mean_rate_v1': 'Change of retention between two neighbouring included entries divided by the hold time between '
        'them. A mean over that interval; it says nothing about the path inside it.',
    'observed_time_slope_v1': 'Unweighted OLS slope (ANA-OLS-01) of retention against cumulative hold over the chosen range.',
    'threshold_bracket_v1': 'The two neighbouring included entries between which retention first falls below the threshold.',
    'hold_interpolation_estimate_v1': 'Straight line between two neighbouring included entries. An estimate, conditional on '
        'linear change in that interval. Never outside the measured range.',
    'programmed_strain_v1': '100 · (L_programmed − L_initial) / L_initial.',
    'strain_fixity_v1': '100 · (L_fixed − L_initial) / (L_programmed − L_initial).',
    'programming_recovery_v1': '100 · (L_programmed − L_recovered) / (L_programmed − L_initial).',
}
AXES = ('thermal_hold', 'cycle_count')


def series(entries, settings):
    """Performance against cumulative hold time, or against cycle count; the two are never mixed.

    entries (in order): {'label', 'hold' | 'cycle_number', 'amplitude': result record or number in %, 'included', 'reason',
                         optional 'cold_length_mm', 'hold_temperature_c', 'cycles_before': cycles run since the baseline}
    settings: {'axis': 'thermal_hold', 'hold_kind': 'incremental'|'cumulative', 'hold_unit', 'baseline': label,
               optional 'fit_range_h', 'retention_thresholds_pct', 'estimate_at_h'}
    """
    axis = choice(settings.get('axis') if isinstance(settings, dict) else None, 'stability.axis', AXES)
    hold = axis == 'thermal_hold'
    keys(settings, 'stability', ('axis', 'baseline') + (('hold_kind', 'hold_unit') if hold else ()),
         ('condition_tolerance_c',) + (('fit_range_h', 'retention_thresholds_pct', 'estimate_at_h') if hold else ()))
    ctol = settings.get('condition_tolerance_c')
    ctol = None if ctol is None else number(ctol, 'stability.condition_tolerance_c', nonnegative=True)
    if hold:
        kind = choice(settings['hold_kind'], 'stability.hold_kind', ('incremental', 'cumulative'))
        to_h = unit_rule('time', settings['hold_unit'])[0] / 3600.0
    if not isinstance(entries, list) or len(entries) < 2:
        raise LCEError('stability: give at least two entries')
    rows, prior, warnings, labels = [], None, [], set()
    for e in entries:
        keys(e, 'stability entry', ('label', 'amplitude', 'included', 'reason', 'hold' if hold else 'cycle_number'),
             ('cold_length_mm', 'hold_temperature_c', 'cycles_before', 'conditions', 'hot_row_rule'))
        lab = e['label']
        if not isinstance(lab, str) or not lab.strip() or lab in labels:
            raise LCEError('stability: entry labels must be unique text')
        labels.add(lab)
        if type(e['included']) is not bool or (not e['included'] and not str(e['reason'] or '').strip()):
            raise LCEError(f'{lab}: state included true/false, and a reason when excluded')
        if hold:
            v = number(e['hold'], f'{lab}: hold', nonnegative=True) * to_h
            x = v if kind == 'cumulative' or prior is None else math.fsum((prior, v))
        else:
            if type(e['cycle_number']) is not int:
                raise LCEError(f'{lab}: cycle_number must be a whole number')
            x = float(e['cycle_number'])
        if prior is not None and not x > prior:
            raise LCEError(f'{lab}: the cumulative exposure must increase')
        prior = x
        A = e['amplitude']
        if is_number(A):
            A = result(A, '%', 'owner_value_v1', 'declared')
        elif not isinstance(A, dict) or 'state' not in A or A.get('unit') != '%':
            raise LCEError(f'{lab}: amplitude must be a number in % or a result record')
        rows.append({'label': lab, 'x': x, 'included': e['included'], 'reason': e['reason'] or '', 'amplitude': A,
                     'cold_length_mm': None if e.get('cold_length_mm') is None else
                     number(e['cold_length_mm'], f'{lab}: cold length', positive=True),
                     'hold_temperature_c': e.get('hold_temperature_c'), 'cycles_before': e.get('cycles_before'),
                     'conditions': dict(e.get('conditions') or {}), 'hot_row_rule': e.get('hot_row_rule')})
    base = next((r for r in rows if r['label'] == settings['baseline']), None)
    if base is None or not base['included'] or not available(base['amplitude']):
        raise LCEError('stability.baseline must name an included entry that has an amplitude')
    a0 = base['amplitude']['value']
    for r in rows:
        A, off = r['amplitude'], []
        # A cycle that was heated less contracts less: that is not a loss.
        for k in sorted(set(r['conditions']) | set(base['conditions'])) if r['included'] else ():
            a, b = r['conditions'].get(k), base['conditions'].get(k)
            if a is None or b is None:
                off.append(f'{k} temperature not recorded for both entries')
            elif abs(a - b) > (1.0 if ctol is None else ctol):
                off.append(f'{k} temperature {a:g} °C, baseline {b:g} °C')
        if r['included'] and r['hot_row_rule'] != base['hot_row_rule']:
            warnings.append(f'{r["label"]}: the hot row was chosen by another rule than in the baseline')
        if off and ctol is None:
            warnings.append(f'{r["label"]}: {"; ".join(off)}. The retention mixes this with the stability; set condition_tolerance_c to leave such entries out')
        r['retention'] = (unavailable('%', 'hold_retention_v1', 'Excluded: ' + r['reason']) if not r['included'] else
                          unavailable('%', 'hold_retention_v1', 'Not matched: ' + '; '.join(off)) if off and ctol is not None else
                          unavailable('%', 'hold_retention_v1', A['reason']) if not available(A) else
                          unavailable('%', 'hold_retention_v1', 'The baseline amplitude is not positive') if a0 <= 0 else
                          result(100 * A['value'] / a0, '%', 'hold_retention_v1', weakest('derived', A['state'], base['amplitude']['state'])))
        r['cold_length_change'] = result(100 * (r['cold_length_mm'] / base['cold_length_mm'] - 1), '%', 'cold_length_change_v1') \
            if r['cold_length_mm'] and base['cold_length_mm'] else unavailable('%', 'cold_length_change_v1', 'Cold length not given for both entries')
    used = [r for r in rows if available(r['retention'])]
    unit_x = 'h' if hold else 'cycle'
    out = {'axis': axis, 'x_unit': unit_x, 'baseline': base['label'], 'entries': rows, 'intervals': []}
    for p, q in zip(used, used[1:]):
        between = rows[rows.index(p) + 1:rows.index(q)]
        dx = q['x'] - p['x']
        out['intervals'].append({'from': p['label'], 'to': q['label'], 'width': dx,
                                 'rate': result((q['retention']['value'] - p['retention']['value']) / dx, f'%/{unit_x}',
                                                'interval_mean_rate_v1', weakest(p['retention']['state'], q['retention']['state'])),
                                 'spans_unused_entries': [r['label'] for r in between]})
    if hold:
        temps = {r['hold_temperature_c'] for r in used if r['hold_temperature_c'] is not None and r['x'] > 0}
        if len(temps) > 1:
            warnings.append(f'Hold temperatures differ ({", ".join(f"{t:g}" for t in sorted(temps))} °C): one axis of cumulative time mixes them')
        if any(r['hold_temperature_c'] is None for r in used if r['x'] > 0):
            warnings.append('A hold temperature is missing')
        if any(r['cycles_before'] for r in used):
            warnings.append('Actuation cycles were run between holds: loss can come from cycling as well as from the hold')
        widths = [i['width'] for i in out['intervals']]
        if len(widths) > 1 and max(widths) - min(widths) > 1e-9 * max(widths):
            warnings.append('Hold intervals are unequal: compare rates per hour, not losses per step')
        if settings.get('fit_range_h') is not None:
            lo, hi = interval(settings['fit_range_h'], 'stability.fit_range_h')
            sel = [r for r in used if lo <= r['x'] <= hi]
            if len(sel) >= 3:
                f = tool('kpa_ols').fit_xy([r['x'] for r in sel], [r['retention']['value'] for r in sel])
                out['slope'] = result(f['parameters']['slope'], '%/h', 'observed_time_slope_v1', 'derived',
                                      standard_error=f['parameters']['slope_se'], n=len(sel), range_h=[sel[0]['x'], sel[-1]['x']],
                                      note='Descriptive over this range; not a rate law or a lifetime')
            else:
                out['slope'] = unavailable('%/h', 'observed_time_slope_v1', 'Needs at least three used entries in the range')
        out['thresholds'] = []
        for th in settings.get('retention_thresholds_pct', []):
            th = number(th, 'retention threshold', positive=True)
            after = used[used.index(base):] if base in used else []
            hit = next(((p, q) for p, q in zip(after, after[1:]) if p['retention']['value'] >= th > q['retention']['value']), None)
            out['thresholds'].append({'threshold_pct': th, 'definition': 'threshold_bracket_v1',
                                      'between_h': None if hit is None else [hit[0]['x'], hit[1]['x']],
                                      'reason': None if hit else 'Retention does not fall below it at any measured hold'})
        out['estimates'] = []
        for t in settings.get('estimate_at_h', []):
            t, d = number(t, 'estimate time', nonnegative=True), 'hold_interpolation_estimate_v1'
            exact = next((r for r in used if r['x'] == t), None)
            pair = next(((p, q) for p, q in zip(used, used[1:]) if p['x'] < t < q['x']), None)
            if exact:
                est = dict(exact['retention'], note='Measured entry; no estimate needed')
            elif pair is None:
                est = unavailable('%', d, f'{t:g} h is outside the measured range; extrapolation is refused')
            elif rows.index(pair[1]) - rows.index(pair[0]) > 1:
                est = unavailable('%', d, 'An excluded or missing entry lies inside this interval')
            else:
                p, q = pair
                f = (t - p['x']) / (q['x'] - p['x'])
                est = result(p['retention']['value'] + f * (q['retention']['value'] - p['retention']['value']), '%', d, 'estimate',
                             assumption=f'linear change between {p["label"]} ({p["x"]:g} h) and {q["label"]} ({q["x"]:g} h)')
            out['estimates'].append({'at_h': t, 'retention': est})
    out['warnings'] = warnings
    return out


PROGRAMMING = ('specimen_id', 'material_id', 'treatment', 'programming_temperature_c', 'dwell_h', 'initial_length_mm',
               'programmed_length_mm')


def programming(record):
    """Programmed strain, fixity and recovery from declared lengths. All strains use the initial length.

    Lengths: initial (before), programmed (held under load), fixed (after unloading), recovered (after the recovery step).
    """
    keys(record, 'programming', PROGRAMMING, ('fixed_length_mm', 'recovered_length_mm', 'programming_load_n', 'rest_h', 'notes'))
    for k in ('specimen_id', 'material_id', 'treatment'):
        if not isinstance(record[k], str) or not record[k].strip():
            raise LCEError(f'programming.{k} is required')
    number(record['programming_temperature_c'], 'programming_temperature_c')
    number(record['dwell_h'], 'dwell_h', nonnegative=True)
    L = {k: None if record.get(f'{k}_length_mm') is None else number(record[f'{k}_length_mm'], f'{k}_length_mm', positive=True)
         for k in ('initial', 'programmed', 'fixed', 'recovered')}
    d = L['programmed'] - L['initial']
    out = {**record, 'programmed_strain': result(100 * d / L['initial'], '%', 'programmed_strain_v1', reference='initial length')}
    for name, key, definition, f in (('fixity', 'fixed', 'strain_fixity_v1', lambda v: v - L['initial']),
                                     ('recovery', 'recovered', 'programming_recovery_v1', lambda v: L['programmed'] - v)):
        out[name] = (unavailable('%', definition, f'{key} length not given') if L[key] is None else
                     unavailable('%', definition, 'The programmed strain is zero') if d == 0 else
                     result(100 * f(L[key]) / d, '%', definition))
    return out


def compare_programming(reference, other, *, strain_tolerance_pct, temperature_tolerance_c, dwell_tolerance_h):
    """What differs between two treatments, and whether only the programming temperature differs."""
    if reference['material_id'] != other['material_id']:
        raise LCEError('Programming treatments can only be compared for the same material_id')
    tol = {'programmed strain (%)': number(strain_tolerance_pct, 'strain tolerance', nonnegative=True),
           'programming temperature (°C)': number(temperature_tolerance_c, 'temperature tolerance', nonnegative=True),
           'dwell (h)': number(dwell_tolerance_h, 'dwell tolerance', nonnegative=True)}
    get = {'programmed strain (%)': lambda r: r['programmed_strain']['value'],
           'programming temperature (°C)': lambda r: r['programming_temperature_c'], 'dwell (h)': lambda r: r['dwell_h']}
    diff = {k: get[k](other) - get[k](reference) for k in tol}
    changed = [k for k in tol if abs(diff[k]) > tol[k]]
    return {'reference': reference['specimen_id'], 'other': other['specimen_id'], 'material_id': reference['material_id'],
            'differences': diff, 'changed': changed, 'same_specimen': reference['specimen_id'] == other['specimen_id'],
            'warnings': ([f'{" and ".join(changed)} differ together: the effect cannot be assigned to one of them'] if len(changed) > 1 else [])
            + (['Same specimen: the second treatment carries the history of the first'] if reference['specimen_id'] == other['specimen_id'] else [])}
