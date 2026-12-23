"""Electrothermal (Joule) actuation: alignment, power, energy over observed intervals, response, efficiency."""
import numpy as np

from ._library import tool
from .contract import Track
from .paths import Path, at_level, gap_limits
from .quantities import (LCEError, available, choice, interval, keys, number, result, unavailable, weakest)

DEFINITIONS = {
    'clock_alignment_v1': 'time(base clock) = time(other clock) + offset, offset declared by the owner. Values on base times: '
                          'linear between neighbouring rows of the other file no further apart than max_gap_s; else missing.',
    'electrical_power_v1': 'Instantaneous P = V · I per row (DC or resolved instantaneous signals only).',
    'electrical_energy_v1': '∫ P dt over the observed intervals. linear: V and I linear between rows (KPA-NUMERIC-01). '
                            'previous: V and I hold their value until the next row (stepped supply). Gaps add nothing.',
    'response_time_v1': 'Time from the declared switch-on to the first reach of baseline + f · (plateau − baseline).',
    'electro_retention_v1': '100 · (late window mean − baseline mean) / (early window mean − baseline mean).',
    'mechanical_efficiency_v1': '100 · measured output work / electrical energy over the same rows of the same experiment.',
}
LIMITATIONS = [
    'Electrical energy is the energy at the voltage sense points. It includes leads and contacts if they are inside them.',
    'Correlation of temperature, power and strain does not identify the actuation or sensing mechanism.',
]


def align(base, other, *, offset_s, max_gap_s, basis):
    """Add the channels of `other` to `base` on base times. The offset and how it was found are declared."""
    off, gap = number(offset_s, 'alignment.offset_s'), number(max_gap_s, 'alignment.max_gap_s', positive=True)
    if not isinstance(basis, str) or not basis.strip():
        raise LCEError('alignment.basis: say how the clock offset was found')
    t0, t1 = base.need('time')[0], other.need('time')[0]
    clash = sorted((set(other.data) - {'time'}) & set(base.data))
    if clash:
        raise LCEError(f'Both files provide {", ".join(clash)}; map each quantity once')
    ok = ~np.isnan(t1)
    if np.any(np.diff(t1[ok]) <= 0):
        raise LCEError(f'{other.dataset_id}: time must increase strictly for alignment')
    idx = np.flatnonzero(ok)
    x = t1[idx] + off
    data, origin, missing = dict(base.data), dict(base.origin), dict(base.missing)
    j = np.clip(np.searchsorted(x, t0, side='right') - 1, 0, max(len(x) - 2, 0))
    warnings = []
    for name, v in other.data.items():
        if name == 'time':
            continue
        y = v[idx]
        out = np.full(len(t0), np.nan)
        if len(x) > 1:
            dx = x[j + 1] - x[j]
            f = (t0 - x[j]) / dx
            inside = (f >= 0) & (f <= 1) & (dx <= gap) & (idx[j + 1] - idx[j] == 1)
            out = np.where(inside, y[j] + f * (y[j + 1] - y[j]), np.nan)
        # A base time equal to a recorded time takes the recorded value even beside a gap.
        k = np.searchsorted(x, t0)
        hit = (k < len(x)) & (x[np.minimum(k, len(x) - 1)] == t0)
        out[hit] = y[k[hit]]
        out.setflags(write=False)
        data[name], origin[name] = out, weakest('derived', other.origin[name])
        missing[name] = int(np.isnan(out).sum())
        if missing[name]:
            warnings.append(f'{name}: {missing[name]} base row(s) have no aligned value')
    return Track(base.dataset_id, base.row_ids, data, origin, base.excluded, missing,
                 base.warnings + other.warnings + tuple(warnings), base.index)


def power(track):
    V, I = track.need('voltage', 'current')
    return V * I


def energy(track, a, b, *, gaps, interpolation):
    """Electrical energy from row a to row b (positions), with observed coverage."""
    d = 'electrical_energy_v1'
    choice(interpolation, 'electrical.interpolation', ('linear', 'previous'))
    if 'max_gap_s' not in gaps:
        raise LCEError('electrical energy needs gaps.max_gap_s')
    t, V, I = track.need('time', 'voltage', 'current')
    p = Path(track, a, b, (t, V, I), {'max_gap_s': gaps['max_gap_s']})
    if len(p.idx) < 2:
        return unavailable('J', d, 'Fewer than two complete rows of time, voltage and current')
    tt = t[p.idx]
    if np.any(np.diff(tt) < 0):
        return unavailable('J', d, 'Time decreases inside the window')
    # Split at gaps and at repeated times (a repeated time is a zero-width step and adds nothing).
    cut = np.flatnonzero(p.broken | (np.diff(tt) == 0)) + 1
    total, seen, integrate = 0.0, 0.0, tool('kpa_numeric').integrate_power
    for run in np.split(np.arange(len(p.idx)), cut):
        if len(run) < 2:
            continue
        i = p.idx[run]
        total += integrate(t[i], I[i], V[i]) if interpolation == 'linear' else \
            float(np.sum(np.diff(t[i]) * V[i][:-1] * I[i][:-1]))
        seen += float(t[i[-1]] - t[i[0]])
    if seen <= 0:
        return unavailable('J', d, 'No observed interval between gaps')
    span = t[b] - t[a] if not np.isnan(t[[a, b]]).any() else None
    done = p.complete()
    return result(total, 'J', d, track.state('voltage', 'current'), interpolation=interpolation, observed_s=seen,
                  coverage_pct=None if not span else 100 * seen / float(span), complete=done, gaps=p.n_gaps, gap_examples=p.gap_list(5),
                  rows=[track.row_ids[a], track.row_ids[b]],
                  note=None if done else 'Lower coverage: energy in the gaps is not included and not estimated')


def _window(track, win, name):
    lo, hi = interval(win, name)
    t = track.need('time')[0]
    i = np.flatnonzero((t >= lo) & (t <= hi))
    if not len(i):
        raise LCEError(f'{name}: no rows in {lo:g}–{hi:g} s')
    return i


def analyze(track, settings, *, length=None, length_state=None):
    """settings: {'signal_type': 'dc_instantaneous', 'interpolation', 'window_s', 'gaps',
                 optional 'response': {'signal', 'switch_on_s', 'baseline_window_s', 'plateau_window_s', 'fractions'},
                 optional 'retention': {'signal', 'baseline_window_s', 'early_window_s', 'late_window_s'}}
    """
    keys(settings, 'electrical', ('signal_type', 'interpolation', 'window_s', 'gaps'), ('response', 'retention', 'efficiency'))
    if settings['signal_type'] != 'dc_instantaneous':
        raise LCEError("electrical.signal_type must be 'dc_instantaneous'. RMS values of an AC supply do not give the real "
                       'power without the phase; export instantaneous V and I or a measured power')
    gaps = gap_limits(settings['gaps'])
    w = _window(track, settings['window_s'], 'electrical.window_s')
    a, b = int(w[0]), int(w[-1])
    P, t = power(track), track.need('time')[0]
    out = {'warnings': [], 'window_rows': [track.row_ids[a], track.row_ids[b]]}
    out['energy'] = energy(track, a, b, gaps=gaps, interpolation=settings['interpolation'])
    win = P[a:b + 1][~np.isnan(P[a:b + 1])]
    st = track.state('voltage', 'current')
    out['peak_power'] = result(win.max(), 'W', 'electrical_power_v1', st) if len(win) else \
        unavailable('W', 'electrical_power_v1', 'No complete voltage and current rows')
    if len(win) and win.min() < 0:
        out['warnings'].append('Power is negative in some rows: check the current direction. The sign is kept')
    out['mean_power'] = result(out['energy']['value'] / out['energy']['observed_s'], 'W', 'electrical_power_v1', st) \
        if available(out['energy']) else unavailable('W', 'electrical_power_v1', out['energy']['reason'])
    if available(out['energy']) and not out['energy']['complete']:
        out['warnings'].append('The energy covers the observed intervals only')
    if 'temperature' in track.data:
        T = track.data['temperature'][a:b + 1]
        if not np.isnan(T).all():
            k = a + int(np.nanargmax(T))
            out['peak_temperature'] = result(track.data['temperature'][k], '°C', 'measured_extremum_v1', track.origin['temperature'],
                                             row=track.row_ids[k])

    def signal(name, where):
        choice(name, f'{where}.signal', ('length', 'force', 'temperature'))
        if name == 'length':
            if length is None:
                raise LCEError(f'{where}: a length source is required')
            return length, 'mm', length_state
        return track.need(name)[0], 'N' if name == 'force' else '°C', track.origin[name]

    def mean(y, win, name):
        v = y[_window(track, win, name)]
        v = v[~np.isnan(v)]
        if not len(v):
            raise LCEError(f'{name}: the signal is empty')
        return float(v.mean())

    r = settings.get('response')
    if r is not None:
        keys(r, 'electrical.response', ('signal', 'switch_on_s', 'baseline_window_s', 'plateau_window_s', 'fractions'))
        y, unit, ys = signal(r['signal'], 'electrical.response')
        on = number(r['switch_on_s'], 'electrical.response.switch_on_s')
        y0, y1 = (mean(y, r[k], f'electrical.response.{k}') for k in ('baseline_window_s', 'plateau_window_s'))
        out['response'] = {'signal': r['signal'], 'unit': unit, 'baseline': y0, 'plateau': y1, 'times': []}
        start = np.flatnonzero(t >= on)
        for f in r['fractions']:
            f, d = number(f, 'response fraction'), 'response_time_v1'
            if not 0 < f < 1:
                raise LCEError('response fractions must be between 0 and 1')
            if y0 == y1 or not len(start):
                q = unavailable('s', d, 'The signal does not change' if len(start) else 'No rows after switch-on')
            else:
                # Without a row before the step the crossing cannot be bracketed, so include the last row up to switch-on.
                first = max(int(start[0]) - (t[start[0]] > on), 0)
                q = at_level(Path(track, first, b, (t, y), gaps), y, t, y0 + f * (y1 - y0), 's', d, 'first')
                if available(q):
                    q = result(q['value'] - on, 's', d, weakest(q['state'], ys), rows=q['rows']) if q['value'] >= on else \
                        unavailable('s', d, 'The level was already reached before switch-on')
            out['response']['times'].append({'fraction': f, 'time': q})
    r = settings.get('retention')
    if r is not None:
        keys(r, 'electrical.retention', ('signal', 'baseline_window_s', 'early_window_s', 'late_window_s'))
        y, unit, ys = signal(r['signal'], 'electrical.retention')
        y0, ye, yl = (mean(y, r[k], f'electrical.retention.{k}') for k in ('baseline_window_s', 'early_window_s', 'late_window_s'))
        d = 'electro_retention_v1'
        out['retention'] = unavailable('%', d, 'No change in the early window') if ye == y0 else \
            result(100 * (yl - y0) / (ye - y0), '%', d, weakest('derived', ys), signal=r['signal'])
    return out


def efficiency(track, cycle, work_row, work_path, settings, electrical):
    """Mechanical efficiency for one confirmed cycle. settings: {'leg': 'start_to_turn'|'loop'}.

    Work and energy come from the same rows of the same track. Any weaker evidence gives an unavailable result.
    """
    d = 'mechanical_efficiency_v1'
    keys(settings, 'electrical.efficiency', ('leg',))
    leg = choice(settings['leg'], 'electrical.efficiency.leg', ('start_to_turn', 'loop'))
    if work_path != 'force_length':
        return unavailable('%', d, 'Needs work in mJ from force and length; a work density has no matching energy')
    w = work_row[leg]['output_work']
    if not available(w):
        return unavailable('%', d, 'Output work is not available: ' + w['reason'])
    if w['state'] not in ('derived',):
        return unavailable('%', d, f'Output work is {w["state"]}, not from a measured force and length')
    b = cycle['h'] if leg == 'start_to_turn' else cycle['e']
    e = energy(track, cycle['s'], b, gaps=gap_limits(electrical['gaps']), interpolation=electrical['interpolation'])
    if not available(e):
        return unavailable('%', d, 'Electrical energy is not available: ' + e['reason'])
    if not e['complete']:
        return unavailable('%', d, 'Electrical energy has gaps in this window')
    if e['state'] != 'derived':
        return unavailable('%', d, f'Electrical energy is {e["state"]}')
    if e['value'] <= 0 or w['value'] <= 0:
        return unavailable('%', d, 'Needs positive output work and positive electrical energy')
    return result(100 * w['value'] / 1000 / e['value'], '%', d, leg=leg, output_work_mj=w['value'], energy_j=e['value'],
                  rows=e['rows'])
