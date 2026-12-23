"""Blocking force and stress, signed mechanical work and work density, and a clearly separate assumption-based estimate.

Units: N, mm, MPa. N·mm = mJ. MPa · (mm/mm) = MJ/m³ = 1000 kJ/m³.
"""
import math

import numpy as np

from .contract import CONFIGURATIONS, check_flags, cross_section
from .paths import Path, gap_limits, path_integral
from .quantities import (LCEError, available, choice, interval, keys, number, result, unavailable, weakest)

DEFINITIONS = {
    'force_zero_v1': 'F_net = F − F_zero, F_zero declared or the mean of rows the owner names as unloaded. Tension is positive.',
    'blocking_force_v1': 'Maximum or window mean of F_net in the declared time and temperature window at held length.',
    'blocking_force_increment_v1': 'Blocking force minus the preload.',
    'blocking_stress_v1': 'Engineering blocking stress F / A in MPa, A in the declared configuration.',
    'work_v1': 'W_on = ∫ F dL in row order (tension and elongation positive): work done on the specimen. '
               'Output work of the specimen = −W_on. Trapezoid between adjacent rows.',
    'work_density_v1': 'Work divided by A · L of one declared reference configuration.',
    'stress_strain_work_v1': '∫ σ dε in row order. Engineering σ with engineering ε of the same reference: per reference volume. '
                             'True σ with true ε: per current volume.',
    'loop_work_v1': 'Net ∫ F dL over a loop whose end length returns to the start within the declared tolerance; '
                    'positive = net mechanical work absorbed by the specimen. In a thermally driven loop this is not a dissipation measurement.',
    'blocked_free_estimate_v1': 'Assumption-based: ½ · σ_b · ε_free (linear stress–contraction line) or σ_b · ε_free (rectangle).',
}


LENGTH_SHARE = 0.02      # a declared reference length this far from the measured one is reported


def _refused(flags):
    return f'Refused: the owner flagged this test as {", ".join(flags)}' if flags else None


def _rows_or_value(track, F, spec, name):
    """A force that is declared, or the mean of named contiguous rows."""
    mode = choice(spec.get('mode') if isinstance(spec, dict) else None, f'{name}.mode', ('declared', 'rows'))
    if mode == 'declared':
        keys(spec, name, ('mode', 'force_n'))
        return number(spec['force_n'], f'{name}.force_n'), 'declared', None
    keys(spec, name, ('mode', 'first', 'last'))
    a, b = track.row(spec['first'], name), track.row(spec['last'], name)
    v = F[a:b + 1]
    v = v[~np.isnan(v)]
    if b < a or not len(v):
        raise LCEError(f'{name}: no force in rows {spec["first"]}–{spec["last"]}')
    return float(v.mean()), 'derived', {'rows': [spec['first'], spec['last']], 'n_rows': len(v),
                                        'row_scatter_sd_n': float(v.std(ddof=1)) if len(v) > 1 else None}


def blocking(track, settings, *, geometry=None, flags=(), measurement_kind, length=None):
    """Blocking force and engineering stress.

    settings: {'force_zero', 'preload', 'statistic': 'max'|'mean', 'time_window_s': [a, b], 'temperature_window_c': [lo, hi],
               'length_tolerance_pct', 'programmed_strain_pct' (number or None), 'gaps', optional 'u_force_n',
               'held_from_row': the row from which the length was held; default is the first preload row, if rows were named}
    """
    keys(settings, 'blocking', ('force_zero', 'preload', 'statistic', 'time_window_s', 'temperature_window_c',
                                'length_tolerance_pct', 'programmed_strain_pct', 'gaps'), ('u_force_n', 'held_from_row'))
    if measurement_kind != 'blocked':
        raise LCEError(f'Blocking stress needs a blocked (held-length) measurement; this one is declared {measurement_kind}')
    stat = choice(settings['statistic'], 'blocking.statistic', ('max', 'mean'))
    t, T, F = track.need('time', 'temperature', 'force')
    t0, t1 = interval(settings['time_window_s'], 'blocking.time_window_s')
    c0, c1 = interval(settings['temperature_window_c'], 'blocking.temperature_window_c')
    tol = number(settings['length_tolerance_pct'], 'blocking.length_tolerance_pct', nonnegative=True)
    gaps = gap_limits(settings['gaps'])
    prog = settings['programmed_strain_pct']
    prog = unavailable('%', 'programmed_strain_v1', 'Not recorded') if prog is None else \
        result(number(prog, 'blocking.programmed_strain_pct'), '%', 'programmed_strain_v1', 'declared')
    zero, zs, zinfo = _rows_or_value(track, F, settings['force_zero'], 'blocking.force_zero')
    pre, ps, pinfo = _rows_or_value(track, F, settings['preload'], 'blocking.preload')
    if ps == 'derived':
        pre -= zero       # rows carry the raw reading; a declared preload is already net
    area = cross_section(geometry)
    flags = check_flags(flags)
    out = {'area': area, 'programmed_strain': prog, 'statistic': stat, 'flags': flags, 'warnings': [],
           'force_zero': result(zero, 'N', 'force_zero_v1', zs, detail=zinfo),
           'preload': result(pre, 'N', 'force_zero_v1', ps, detail=pinfo)}
    i = np.flatnonzero((t >= t0) & (t <= t1) & (T >= c0) & (T <= c1) & ~np.isnan(F))
    if len(i):
        out['window_rows'] = [track.row_ids[i[0]], track.row_ids[i[-1]]]
        out['window_temperature_c'] = [float(T[i].min()), float(T[i].max())]
    why = _refused(flags) or ('' if len(i) else 'No complete row inside both the time and the temperature window')
    held = None
    if not why:
        if length is None:
            out['warnings'].append('No length column: the held length is declared, not checked')
        elif np.isnan(length[i]).any():
            why = 'The length has gaps in the window, so the held length cannot be checked'
        else:
            v = length[i]
            held = float(100 * (v.max() - v.min()) / v[0])
            if held > tol:
                why = f'Not blocked: the length changes by {held:.3g} % in the window (limit {tol:g} %)'
            named = settings.get('held_from_row') or (settings['preload'].get('first') if ps == 'derived' else None)
            a = track.row(named, 'blocking.held_from_row') if named else 0
            if a > i[0]:
                raise LCEError('blocking.held_from_row must not lie after the start of the window')
            w = length[a:i[-1] + 1]
            w = w[~np.isnan(w)]
            since = float(100 * (w.max() - w.min()) / w[0])
            if named:
                out['held_from_row'], out['length_change_since_held_pct'] = named, since
                if since > tol and not why:
                    why = f'Not blocked: the length changes by {since:.3g} % between {named} and the end of the window (limit {tol:g} %)'
            elif since > tol and not why:
                out['warnings'].append(f'The length changes by {since:.3g} % between the first row and the window. If the specimen was already held '
                                       'then, this is not a blocked test: name held_from_row')
    out['length_change_in_window_pct'] = held
    if why:
        for k, u, d in (('force', 'N', 'blocking_force_v1'), ('force_increment', 'N', 'blocking_force_increment_v1'),
                        ('stress', 'MPa', 'blocking_stress_v1'), ('stress_increment', 'MPa', 'blocking_stress_v1')):
            out[k] = unavailable(u, d, why)
        return out
    p = Path(track, int(i[0]), int(i[-1]), (t, T, F), gaps)
    if p.n_gaps:
        out['warnings'].append(f'{p.n_gaps} gap(s) in the window; a peak inside a gap would be missed')
    net = F[i] - zero
    if stat == 'max':
        k = int(np.argmax(net))
        val, where = float(net[k]), {'row': track.row_ids[i[k]], 'time_s': float(t[i[k]]), 'temperature_c': float(T[i[k]])}
        if k in (0, len(i) - 1):
            out['warnings'].append('The maximum lies on the edge of the window')
    else:
        val, where = float(net.mean()), {'rows': [track.row_ids[i[0]], track.row_ids[i[-1]]], 'n_rows': len(i),
                                         'row_scatter_sd_n': float(net.std(ddof=1)) if len(i) > 1 else None}
    if val <= 0:
        out['warnings'].append('The net force is not tensile: check the zero and the sign')
    fs = weakest('derived', track.origin['force'])
    out['force'] = result(val, 'N', 'blocking_force_v1', fs, at=where)
    out['force_increment'] = result(val - pre, 'N', 'blocking_force_increment_v1', fs)
    d = 'blocking_stress_v1'
    if not available(area):
        out['stress'] = out['stress_increment'] = unavailable('MPa', d, area['reason'])
        return out
    A = area['value']
    uF = settings.get('u_force_n')
    rel = None
    if uF is not None and area['relative_uncertainty'] is not None and val:
        rel = math.hypot(number(uF, 'blocking.u_force_n', nonnegative=True) / val, area['relative_uncertainty'])
    out['stress'] = result(val / A, 'MPa', d, fs, area_configuration=area['configuration'],
                           standard_uncertainty=None if rel is None else abs(rel * val / A),
                           uncertainty_basis=None if rel is None else 'force and dimensions as declared, taken as uncorrelated')
    out['stress_increment'] = result((val - pre) / A, 'MPa', d, fs, area_configuration=area['configuration'])
    out['geometry_sensitivity'] = {k: {'stress_change_pct_for_plus_1_pct': 100 * (1.01 ** -v['relative_sensitivity'] - 1),
                                       'relative_uncertainty': v['relative_uncertainty']} for k, v in area['dimensions'].items()}
    return out


def _leg(track, x, y, a, b, gaps, extra=()):
    p = Path(track, a, b, (x, y, *extra), gaps)
    if not p.complete():
        why = 'The first or last row of the leg is empty' if p.edge_gap() else p.gap_list(1)[0] if p.n_gaps else 'Fewer than two rows'
        return None, 'Work withheld: ' + why
    return path_integral(x, y, p.idx), None


def work(track, cycles, settings, *, length=None, length_state=None, geometry=None, flags=(), measurement_kind):
    """Signed mechanical work per confirmed cycle: start → turn, turn → end and the whole loop.

    The turning row is the 'hot' row of a thermal cycle, or the peak row of a load–unload test.

    settings: {'path': 'force_length', 'force': {'mode': 'column', 'force_zero': {...}} |
                                       {'mode': 'declared_constant', 'force_n': >0, 'confirmed': true},
               'reference_configuration', 'reference_length_mm' (number or None), 'loop_closure_mm', 'gaps'}
          or  {'path': 'stress_strain', 'measure': 'engineering'|'true', 'same_reference_confirmed': true,
               'strain_positive': 'elongation'|'contraction', 'loop_closure_strain', 'gaps'}
    """
    path = choice(settings.get('path') if isinstance(settings, dict) else None, 'work.path', ('force_length', 'stress_strain'))
    if measurement_kind == 'blocked':
        raise LCEError('A blocked test does no external work; use a constant-load or load–displacement measurement')
    if measurement_kind == 'free_actuation':
        raise LCEError('A free-actuation test has no measured load; mechanical work is not available from it')
    flags = check_flags(flags)
    out = {'path': path, 'flags': flags, 'warnings': [], 'cycles': []}
    if path == 'force_length':
        keys(settings, 'work', ('path', 'force', 'reference_configuration', 'reference_length_mm', 'loop_closure_mm', 'gaps'))
        if length is None:
            raise LCEError('work: a length source is required')
        f = settings['force']
        mode = choice(f.get('mode') if isinstance(f, dict) else None, 'work.force.mode', ('column', 'declared_constant'))
        if mode == 'column':
            keys(f, 'work.force', ('mode', 'force_zero'))
            raw = track.need('force')[0]
            zero, zs, info = _rows_or_value(track, raw, f['force_zero'], 'work.force.force_zero')
            y, state = raw - zero, weakest('derived', track.origin['force'], length_state)
            out['force_zero'] = result(zero, 'N', 'force_zero_v1', zs, detail=info)
        else:
            keys(f, 'work.force', ('mode', 'force_n', 'confirmed'))
            if f['confirmed'] is not True:
                raise LCEError('work.force: confirm that the load was constant during the whole cycle')
            y = np.full(len(track), number(f['force_n'], 'work.force.force_n', positive=True))
            state = weakest('declared', length_state)
            out['warnings'].append('The load is a declared constant, not a measured force')
        x, unit, tol = length, 'mJ', number(settings['loop_closure_mm'], 'work.loop_closure_mm', nonnegative=True)
        conf, area, L0 = choice(settings['reference_configuration'], 'work.reference_configuration', CONFIGURATIONS), \
            cross_section(geometry), settings['reference_length_mm']
        dd, vol = 'work_density_v1', None
        out['reference_configuration'], out['force'] = conf, 'measured' if mode == 'column' else 'declared constant'
        if not available(area):
            why = area['reason']
        elif area['configuration'] != conf:
            why = f'The area is for the {area["configuration"]} state but the reference configuration is {conf}'
        elif L0 is None:
            why = 'No reference length was given'
        else:
            L0 = number(L0, 'work.reference_length_mm', positive=True)
            gauge = geometry.get('gauge_length_mm')
            if gauge is not None and abs(number(gauge, 'geometry.gauge_length_mm', positive=True) - L0) > LENGTH_SHARE * L0:
                raise LCEError(f'work.reference_length_mm is {L0:g} mm but geometry.gauge_length_mm is {gauge:g} mm for the same {conf} state')
            vol, why = area['value'] * L0, None
            at = {'cold': 's', 'hot': 'h'}.get(conf)
            seen = [float(length[c[at]]) for c in cycles if at and c['included'] and not np.isnan(length[c[at]])]
            off = max(seen, key=lambda v: abs(v - L0), default=L0)
            if abs(off - L0) > LENGTH_SHARE * L0:
                out['warnings'].append(f'The reference length for the work density is {L0:g} mm, but the measured {conf} length reaches {off:.4g} mm: '
                                       f'the density changes by the factor {L0 / off:.3g} if the measured length is right')
        out['reference_volume'] = result(vol, 'mm³', dd, 'declared', configuration=conf) if vol else unavailable('mm³', dd, why)
        definition = 'work_v1'
    else:
        keys(settings, 'work', ('path', 'measure', 'same_reference_confirmed', 'strain_positive', 'loop_closure_strain', 'gaps'))
        measure = choice(settings['measure'], 'work.measure', ('engineering', 'true'))
        if settings['same_reference_confirmed'] is not True:
            raise LCEError('work: confirm that stress and strain use the same reference configuration')
        x, y = track.need('strain', 'stress')
        if choice(settings['strain_positive'], 'work.strain_positive', ('elongation', 'contraction')) == 'contraction':
            if measure == 'true':
                raise LCEError('work: true strain with contraction positive is ambiguous; export elongation-positive strain')
            x = -x
        state = track.state('strain', 'stress')
        unit, tol, definition = 'kJ/m³', number(settings['loop_closure_strain'], 'work.loop_closure_strain', nonnegative=True), 'stress_strain_work_v1'
        y, vol, why, dd = y * 1000.0, None, None, 'stress_strain_work_v1'
        out['measure'], out['volume_basis'] = measure, 'reference volume' if measure == 'engineering' else 'current volume'
    gaps, refused = gap_limits(settings['gaps']), _refused(flags)
    if path == 'force_length' and mode == 'column' or path == 'stress_strain':
        if np.nanmin(np.append(y, np.inf)) < 0:
            out['warnings'].append('Net force or stress is below zero in some rows (compression, slack or a wrong zero)')

    def density(v):
        if path == 'stress_strain':
            return None
        return result(1000 * v / vol, 'kJ/m³', dd, state) if vol else \
            unavailable('kJ/m³', dd, why)

    for c in cycles:
        row = {**{k: c[k] for k in ('number', 'included', 'reason')}, 'row_rules': c['rules']}
        for name, a, b in (('start_to_turn', c['s'], c['h']), ('turn_to_end', c['h'], c['e']), ('loop', c['s'], c['e'])):
            if refused or a is None or b is None:
                got, no = None, refused or f'Incomplete cycle: no {"start" if a is None else "end"} row'
            else:
                got, no = _leg(track, x, y, a, b, gaps)
            if got is None:
                leg = {'work_on_specimen': unavailable(unit, definition, no), 'output_work': unavailable(unit, definition, no)}
                if path == 'force_length':
                    leg['output_density'] = unavailable('kJ/m³', dd, no)
            else:
                total, pos, neg = got
                leg = {'work_on_specimen': result(total, unit, definition, state),
                       'output_work': result(-total, unit, definition, state),
                       # Increments: where the specimen shortened against tension, and where the load stretched it.
                       'delivered_part': result(abs(neg), unit, definition, state), 'absorbed_part': result(pos, unit, definition, state),
                       'length_change' if path == 'force_length' else 'strain_change': float(x[b] - x[a])}
                if path == 'force_length':
                    leg['output_density'] = density(-total)
            row[name] = leg
        d = 'loop_work_v1'
        w = row['loop']['work_on_specimen']
        if not available(w):
            row['hysteresis'] = unavailable(unit, d, w['reason'])
        elif abs(x[c['e']] - x[c['s']]) > tol:
            row['hysteresis'] = unavailable(unit, d, 'Partial loop: the end length or strain does not return to the start; '
                                                     'the net path work is reported instead')
        else:
            row['hysteresis'] = result(w['value'], unit, d, w['state'])
        out['cycles'].append(row)
    return out


def blocked_free_estimate(blocking_stress, free_contraction, settings):
    """½σε or σε from a blocked and a separate free test. Always an estimate, never measured work.

    settings: {'form': 'linear_half'|'rectangle', 'justification': text, 'same_reference_confirmed': true,
               'same_conditions_confirmed': true}
    """
    keys(settings, 'estimate', ('form', 'justification', 'same_reference_confirmed', 'same_conditions_confirmed'))
    form, d = choice(settings['form'], 'estimate.form', ('linear_half', 'rectangle')), 'blocked_free_estimate_v1'
    if not isinstance(settings['justification'], str) or len(settings['justification'].strip()) < 10:
        raise LCEError('estimate: write why this assumption is acceptable for these tests')
    for k in ('same_reference_confirmed', 'same_conditions_confirmed'):
        if settings[k] is not True:
            return unavailable('kJ/m³', d, f'{k} is not confirmed')
    if not (available(blocking_stress) and available(free_contraction)):
        return unavailable('kJ/m³', d, 'Needs a blocking stress and a free contraction')
    if blocking_stress['unit'] != 'MPa' or free_contraction['unit'] != '%':
        raise LCEError('estimate: needs stress in MPa and contraction in %')
    s, e = blocking_stress['value'], free_contraction['value'] / 100
    if s <= 0 or e <= 0:
        return unavailable('kJ/m³', d, 'Needs a tensile blocking stress and a positive contraction')
    return result((0.5 if form == 'linear_half' else 1.0) * 1000 * s * e, 'kJ/m³', d, 'estimate', form=form,
                  justification=settings['justification'].strip(), not_measured_work=True,
                  assumption='The stress falls linearly from the blocking stress to zero at the free contraction' if form == 'linear_half' else
                  'Upper bound only if the stress never exceeds the blocking stress and the contraction never exceeds the free value')
