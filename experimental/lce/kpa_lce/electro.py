"""Electrothermal (Joule) actuation: alignment, power, energy over observed intervals, response, efficiency."""
import numpy as np

from ._library import tool
from .contract import Signal, Track
from .paths import Path, at_level, gap_limits
from .quantities import (LCEError, available, choice, interval, keys, number, result, unavailable, weakest)

DEFINITIONS = {
    'clock_alignment_v2': 'time(main file) = time(other file) + offset, offset declared by the owner. Voltage and current keep their own rows. '
                          'Other channels: linear between neighbouring rows no further apart than max_gap_s, at the main rows; else missing.',
    'electrical_power_v1': 'Instantaneous P = V · I at the recorded times (DC or resolved instantaneous signals only).',
    'electrical_energy_v2': '∫ V · I dt over the declared window, on the recorded times of V and I together. linear: the signal is linear between '
                            'its rows (KPA-NUMERIC-01). previous: it holds its value until its next row (stepped supply, log on change). Each '
                            'signal has the gap limit of its own file. Unobserved intervals add nothing and lower the coverage.',
    'response_time_v1': 'Time from the declared switch-on to the first reach of baseline + f · (plateau − baseline).',
    'electro_retention_v1': '100 · (late window mean − baseline mean) / (early window mean − baseline mean).',
    'mechanical_efficiency_v1': '100 · measured output work / electrical energy over the same rows of the same experiment.',
}
ELECTRICAL = ('voltage', 'current')
DENSE = 2       # a step of one signal that holds more rows of the other than this did not observe the changes the other shows
LIMITATIONS = [
    'Electrical energy is the energy at the voltage sense points. It includes leads and contacts if they are inside them.',
    'Pulses shorter than the sampling interval, or an AC signal declared as DC, cannot be seen in the file. other_rule_j shows '
    'how much the energy depends on what happens between rows.',
    'Clocks are shifted by one constant offset. A clock that runs fast or slow is not corrected.',
    'Correlation of temperature, power and strain does not identify the actuation or sensing mechanism.',
]


def align(base, other, *, offset_s, max_gap_s, basis):
    """Add the channels of `other` to `base`. The offset and how it was found are declared.

    Voltage and current keep their own rows and times (Track.native), because sampling them at the base rows loses pulses.
    Slow channels are interpolated to the base rows, where they are combined with the base columns row by row.
    """
    off, gap = number(offset_s, 'alignment.offset_s'), number(max_gap_s, 'alignment.max_gap_s', positive=True)
    if not isinstance(basis, str) or not basis.strip():
        raise LCEError('alignment.basis: say how the clock offset was found')
    t0, t1 = base.need('time')[0], other.need('time')[0]
    clash = sorted((set(other.data) - {'time'}) & (set(base.data) | set(base.native)))
    if clash:
        raise LCEError(f'Both files provide {", ".join(clash)}; map each quantity once')
    slow = [n for n in other.data if n not in ('time', *ELECTRICAL)]
    ok = ~np.isnan(t1)
    if np.any(np.diff(t1[ok]) < 0) or slow and np.any(np.diff(t1[ok]) == 0):
        raise LCEError(f'{other.dataset_id}: time must increase strictly for alignment')
    idx = np.flatnonzero(ok)
    x = t1[idx] + off
    data, origin, missing, native = dict(base.data), dict(base.origin), dict(base.missing), dict(base.native)
    warnings = []
    clock = t1 + off        # one array for both channels: signals with the same array were recorded together
    for name in ELECTRICAL:
        if name in other.data:
            native[name] = Signal(other.dataset_id, other.row_ids, clock, other.data[name],
                                  weakest(other.origin['time'], other.origin[name]), gap)
    j = np.clip(np.searchsorted(x, t0, side='right') - 1, 0, max(len(x) - 2, 0))
    for name in slow:
        y = other.data[name][idx]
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
        between = np.any(~np.isnan(out) & ~hit)
        data[name], origin[name] = out, weakest('interpolated' if between else 'derived', other.origin['time'], other.origin[name])
        missing[name] = int(np.isnan(out).sum())
        if missing[name]:
            warnings.append(f'{name}: {missing[name]} base row(s) have no aligned value')
    if slow:
        known = t0[~np.isnan(t0)]
        if np.any(np.diff(np.searchsorted(x, known)) > DENSE):
            warnings.append(f'{", ".join(slow)}: recorded faster than the main file; the rows between two main rows are not used. '
                            'Make the faster file the main source if the signal has short events')
    return Track(base.dataset_id, base.row_ids, data, origin, base.excluded, missing,
                 base.warnings + other.warnings + tuple(warnings), base.index, native)


def rules(interpolation):
    """{'voltage': rule, 'current': rule} from one rule for both, or one per channel."""
    if isinstance(interpolation, dict):
        keys(interpolation, 'electrical.interpolation', ELECTRICAL)
        return {n: choice(interpolation[n], f'electrical.interpolation.{n}', ('linear', 'previous')) for n in ELECTRICAL}
    return dict.fromkeys(ELECTRICAL, choice(interpolation, 'electrical.interpolation', ('linear', 'previous')))


def _signal(track, name, gap, rows):
    """Complete rows of one channel on its own clock, and which steps between them were not observed."""
    if name in track.native:
        s = track.native[name]
        t, y, gap, src, origin, ids = s.time, s.values, s.max_gap_s, s.source, s.origin, s.row_ids
        first, clock = 0, s.time
    else:
        t, y = track.need('time', name)
        clock = t
        first, last = (0, len(t) - 1) if rows is None else rows
        t, y = t[first:last + 1], y[first:last + 1]
        src, origin, ids = track.dataset_id, weakest(track.origin['time'], track.origin[name]), track.row_ids
    i = np.flatnonzero(~(np.isnan(t) | np.isnan(y)))
    t, y = t[i], y[i]
    dt = np.diff(t)
    return {'t': t, 'y': y, 'clock': clock, 'gap': gap, 'source': src, 'origin': origin, 'ids': [ids[first + k] for k in i], 'dt': dt,
            'broken': (np.diff(i) > 1) | (dt > gap), 'reversed': bool(np.any(dt < 0))}


def _pieces(track, t0, t1, gap, rule, rows):
    """V and I on both ends of every piece between neighbouring recorded times of either signal, clipped to [t0, t1]."""
    S = {n: _signal(track, n, gap, rows) for n in ELECTRICAL}
    for n, s in S.items():
        if len(s['t']) < 2:
            return None, f'Fewer than two complete rows of time and {n}'
        if s['reversed']:
            return None, f'Time decreases inside the window ({n})'
    knots = np.unique(np.concatenate([[t0, t1]] + [s['t'][(s['t'] > t0) & (s['t'] < t1)] for s in S.values()]))
    u, v = knots[:-1], knots[1:]
    seen, why, held, ends = np.ones(len(u), bool), np.full(len(u), '', dtype=object), np.zeros(len(u), bool), {}
    same = S['voltage']['clock'] is S['current']['clock']
    for n, other in (('voltage', 'current'), ('current', 'voltage')):
        s, o = S[n], S[other]['t']
        j = np.searchsorted(s['t'], u, side='right') - 1
        inside = (j >= 0) & (j < len(s['t']) - 1)
        j = np.clip(j, 0, len(s['t']) - 2)
        ok = inside & ~s['broken'][j]
        why[~inside & (why == 'voltage not recorded')] = 'voltage and current not recorded'
        why[~inside & (why != 'voltage and current not recorded')] = f'{n} not recorded'
        why[inside & ~ok] = f'{n}: empty cell or step above {s["gap"]:g} s'
        if not same:
            # The other signal shows how fast things change. A step that spans many of its rows did not observe that.
            coarse = ok & (np.searchsorted(o, s['t'][j + 1], side='left') - np.searchsorted(o, s['t'][j], side='right') > DENSE)
            if rule[n] == 'linear':
                why[coarse] = f'{n} recorded too slowly for the {other} signal'
                ok &= ~coarse
            else:
                held |= coarse
        y0, y1, dt = s['y'][j], s['y'][j + 1], np.where(s['dt'][j] > 0, s['dt'][j], 1.0)
        if rule[n] == 'linear':
            f, g = (u - s['t'][j]) / dt, (v - s['t'][j]) / dt
            ends[n] = y0 * (1 - f) + y1 * f, y0 * (1 - g) + y1 * g
        else:
            ends[n] = y0, y0
        seen &= ok
    return {'u': u, 'v': v, 'seen': seen, 'why': why, 'held': held & seen, 'same': same, 'signals': S,
            'V': ends['voltage'], 'I': ends['current']}, None


def _integral(p, rule):
    k = np.flatnonzero(p['seen'])
    (V0, V1), (I0, I1), u, v = p['V'], p['I'], p['u'], p['v']
    if set(rule.values()) == {'linear'}:
        # Runs without a gap or a jump go through the accepted Library integral.
        cut = np.flatnonzero((np.diff(k) > 1) | (V1[k[:-1]] != V0[k[1:]]) | (I1[k[:-1]] != I0[k[1:]])) + 1
        total, integrate = 0.0, tool('kpa_numeric').integrate_power
        for r in np.split(k, cut):
            total += integrate(np.append(u[r], v[r[-1]]), np.append(I0[r], I1[r[-1]]), np.append(V0[r], V1[r[-1]]))
        return float(total)
    s = (v - u) / 6 * (2 * V0 * I0 + V0 * I1 + V1 * I0 + 2 * V1 * I1)      # exact for held and linear signals
    return float(s[k].sum())


def energy(track, t0, t1, *, gaps, interpolation, rows=None):
    """Electrical energy between two times of the base clock, with the observed coverage of that whole interval.

    rows: (first, last) positions of the base file that may be used, for a cycle in a file whose time restarts.
    """
    d, rule = 'electrical_energy_v2', rules(interpolation)
    if 'max_gap_s' not in gaps:
        raise LCEError('electrical energy needs gaps.max_gap_s')
    if np.isnan(t0) or np.isnan(t1) or not t1 > t0:
        return unavailable('J', d, 'The window has no start or end time')
    p, no = _pieces(track, t0, t1, gaps['max_gap_s'], rule, rows)
    if no:
        return unavailable('J', d, no)
    if not p['seen'].any():
        return unavailable('J', d, 'No observed interval: ' + '; '.join(dict.fromkeys(p['why'])))
    width, S = p['v'] - p['u'], p['signals']
    done = bool(p['seen'].all())
    obs = float(t1 - t0) if done else float(width[p['seen']].sum())
    # Neighbouring unobserved pieces with one reason are one gap.
    k = np.flatnonzero(~p['seen'])
    lost = np.split(k, np.flatnonzero((np.diff(k) > 1) | (p['why'][k[1:]] != p['why'][k[:-1]])) + 1) if len(k) else []
    ends = [np.where(p['seen'], a * b, np.nan) for a, b in zip(p['V'], p['I'])]
    # The same rows under the other rule: a large difference means that the rows do not resolve the edges.
    other = {n: 'previous' if r == 'linear' else 'linear' for n, r in rule.items()}
    q = _pieces(track, t0, t1, gaps['max_gap_s'], other, rows)[0]
    q['seen'] = q['seen'] & p['seen']
    comparable = bool((q['seen'] == p['seen']).all())
    state = weakest('derived' if p['same'] else 'interpolated', 'declared' if p['held'].any() else 'derived',
                    S['voltage']['origin'], S['current']['origin'])
    return result(_integral(p, rule), 'J', d, state, interpolation=interpolation, window_s=[float(t0), float(t1)], observed_s=obs,
                  coverage_pct=100 * obs / float(t1 - t0), complete=done, gaps=len(lost),
                  gap_examples=[f'{p["u"][g[0]]:g}–{p["v"][g[-1]]:g} s: {p["why"][g[0]]}' for g in lost[:5]],
                  clocks='one file' if p['same'] else 'two files',
                  signals={n: {'source': S[n]['source'], 'rule': rule[n], 'max_gap_s': S[n]['gap'],
                               'rows_in_window': int(((S[n]['t'] >= t0) & (S[n]['t'] <= t1)).sum())} for n in ELECTRICAL},
                  held_by_declaration_s=float(width[p['held']].sum()),
                  other_rule_j=_integral(q, other) if comparable else None,
                  power_range_w=[float(np.nanmin(ends)), float(np.nanmax(ends))],
                  note=None if done else 'Lower coverage: energy in the gaps is not included and not estimated')


def power_series(track, *, gaps, interpolation):
    """(times, power, row IDs, state) at the recorded times; for two files at the times of both, where both were observed."""
    rule = rules(interpolation)
    V, I = (_signal(track, n, gaps['max_gap_s'], None) for n in ELECTRICAL)
    st = weakest('derived', V['origin'], I['origin'])
    if V['clock'] is I['clock']:
        tag = f'{V["source"]}:' if 'voltage' in track.native else ''
        at = dict(zip(I['ids'], I['y']))
        k = [i for i, r in enumerate(V['ids']) if r in at]
        return V['t'][k], np.array([V['y'][i] * at[V['ids'][i]] for i in k]), [tag + V['ids'][i] for i in k], st
    lo, hi = max(V['t'].min(), I['t'].min()), min(V['t'].max(), I['t'].max())
    p = _pieces(track, lo, hi, gaps['max_gap_s'], rule, None)[0] if hi > lo and not (V['reversed'] or I['reversed']) else None
    if p is None:
        return np.array([]), np.array([]), [], st
    k = p['seen']
    return p['u'][k], (p['V'][0] * p['I'][0])[k], [f't = {x:.9g} s' for x in p['u'][k]], weakest('interpolated', st)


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
    t = track.need('time')[0]
    # One more row on each side, so that a window edge between two rows is still observed.
    near = (a - (a > 0 and t[a - 1] <= t[a]), b + (b + 1 < len(t) and t[min(b + 1, len(t) - 1)] >= t[b]))
    out = {'warnings': [], 'window_rows': [track.row_ids[a], track.row_ids[b]]}
    out['energy'] = e = energy(track, *interval(settings['window_s'], 'electrical.window_s'), gaps=gaps,
                               interpolation=settings['interpolation'], rows=(int(near[0]), int(near[1])))
    for name in ('peak_power', 'mean_power'):
        out[name] = unavailable('W', 'electrical_power_v1', e['reason']) if not available(e) else \
            result(e['power_range_w'][1] if name == 'peak_power' else e['value'] / e['observed_s'], 'W', 'electrical_power_v1', e['state'])
    if available(e):
        if e['power_range_w'][0] < 0:
            out['warnings'].append('Power is negative in some rows: check the current direction. The sign is kept')
        if not e['complete']:
            out['warnings'].append(f'The energy covers {e["coverage_pct"]:.4g} % of the window: {"; ".join(e["gap_examples"])}')
        if e['clocks'] == 'two files':
            out['warnings'].append('Voltage and current come from different files: an error in the clock offset changes the energy')
        if e['held_by_declaration_s']:
            out['warnings'].append(f'For {e["held_by_declaration_s"]:.4g} s one signal is held between slow rows by your declaration, not by measurement')
        o = e['other_rule_j']
        if o is not None and abs(o - e['value']) > 0.05 * max(abs(o), abs(e['value'])):
            out['warnings'].append(f'The energy depends on the rule between rows: {e["value"]:.4g} J as chosen, {o:.4g} J with the other rule. '
                                   'The rows do not resolve the changes well')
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
    if w['state'] not in ('derived', 'interpolated'):
        return unavailable('%', d, f'Output work is {w["state"]}, not from a measured force and length')
    b = cycle['h'] if leg == 'start_to_turn' else cycle['e']
    t = track.need('time')[0]
    e = energy(track, t[cycle['s']], t[b], gaps=gap_limits(electrical['gaps']), interpolation=electrical['interpolation'], rows=(cycle['s'], b))
    if not available(e):
        return unavailable('%', d, 'Electrical energy is not available: ' + e['reason'])
    if not e['complete']:
        return unavailable('%', d, f'Electrical energy has gaps in this window ({e["gap_examples"][0]})')
    if e['state'] not in ('derived', 'interpolated'):
        return unavailable('%', d, f'Electrical energy is {e["state"]}')
    if e['value'] <= 0 or w['value'] <= 0:
        return unavailable('%', d, 'Needs positive output work and positive electrical energy')
    return result(100 * w['value'] / 1000 / e['value'], '%', d, weakest(w['state'], e['state']), leg=leg, output_work_mj=w['value'],
                  energy_j=e['value'], energy_other_rule_j=e['other_rule_j'], window_s=e['window_s'],
                  rows=[track.row_ids[cycle['s']], track.row_ids[b]])
