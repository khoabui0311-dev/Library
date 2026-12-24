"""Gap-aware helpers on rows in acquisition order. Nothing here sorts, smooths, bridges or extrapolates."""
import numpy as np

from .quantities import LCEError, choice, keys, number, unavailable

CROSSING_RULES = ('unique', 'first', 'last')


def gap_limits(spec):
    """{'max_gap_s': largest time step, 'max_step_c': largest temperature step}; at least one, declared by the owner."""
    keys(spec, 'gaps', (), ('max_gap_s', 'max_step_c'))
    out = {k: number(v, f'gaps.{k}', positive=True) for k, v in spec.items() if v is not None}
    if not out:
        raise LCEError('gaps: declare max_gap_s and/or max_step_c')
    return out


class Path:
    """Complete rows of [a, b] and, for each step to the next complete row, why it may not be used (or None)."""

    def __init__(self, track, a, b, arrays, gaps):
        ok = np.ones(b - a + 1, dtype=bool)
        for v in arrays:
            ok &= ~np.isnan(v[a:b + 1])
        self.idx = np.flatnonzero(ok) + a
        self.first, self.last = a, b
        self.dropped = int((~ok).sum())
        i, j = self.idx[:-1], self.idx[1:]
        self.missing = (j - i) > 1
        self.broken = self.missing.copy()
        self.timing = np.zeros(len(i), dtype=bool)
        if 'max_gap_s' in gaps:
            t = track.need('time')[0]
            dt = t[j] - t[i]
            self.timing = ~(dt <= gaps['max_gap_s']) | (dt < 0)   # an unknown time step is a gap
            self.broken |= self.timing
        self.jump = np.zeros(len(i), dtype=bool)
        if 'max_step_c' in gaps:
            T = track.need('temperature')[0]
            self.jump = ~(np.abs(T[j] - T[i]) <= gaps['max_step_c'])
            self.broken |= self.jump
        self.ids = track.row_ids

    def reason(self, k):
        i, j = self.ids[self.idx[k]], self.ids[self.idx[k + 1]]
        why = ('missing or masked rows' if self.missing[k] else 'time gap or time reversal' if self.timing[k]
               else 'temperature step too large')
        return f'{why} between {i} and {j}'

    def gap_list(self, limit=20):
        return [self.reason(int(k)) for k in np.flatnonzero(self.broken)[:limit]]

    @property
    def n_gaps(self):
        return int(self.broken.sum())

    def edge_gap(self):
        """True when the first or last row of the interval has no complete data."""
        return len(self.idx) == 0 or self.idx[0] != self.first or self.idx[-1] != self.last

    def complete(self):
        return len(self.idx) > 1 and not self.n_gaps and not self.edge_gap()

    def segments(self):
        """Segment number of each complete row; a new number starts after every gap."""
        return np.concatenate(([0], np.cumsum(self.broken))).astype(int) if len(self.idx) else np.array([], int)


def crossings(path, x, level):
    """(usable [(k, fraction)], blocked [k]): where x reaches level. A run of rows at the level counts once."""
    v = x[path.idx] - level
    zero = v == 0
    start = zero & np.concatenate(([True], ~zero[:-1])) if len(v) else zero
    hits = [(int(k), 0.0) for k in np.flatnonzero(start)]
    # Signs, not products: a product of tiny numbers can underflow to 0.
    s = (np.sign(v[:-1]) * np.sign(v[1:])) < 0
    blocked = [int(k) for k in np.flatnonzero(s & path.broken)]
    for k in np.flatnonzero(s & ~path.broken):
        hits.append((int(k), float(v[k] / (v[k] - v[k + 1]))))
    return sorted(hits), blocked


def at_level(path, x, y, level, unit, definition, rule='unique'):
    """y where x = level: a plain dict {'value', 'state', rows} or an unavailable record."""
    choice(rule, 'crossing rule', CROSSING_RULES)
    hits, blocked = crossings(path, x, level)
    if rule == 'first' and hits:        # only a crossing hidden before the first one matters
        blocked = [k for k in blocked if k < hits[0][0]]
    elif rule == 'last' and hits:
        blocked = [k for k in blocked if k > hits[-1][0]]
    if blocked and (rule != 'unique' or not hits):
        return unavailable(unit, definition, f'{level:g} is crossed inside a gap ({path.reason(blocked[0])})')
    if not hits:
        return unavailable(unit, definition, f'{level:g} is not reached by the measured rows (no extrapolation)')
    if len(hits) + len(blocked) > 1 and rule == 'unique':
        return unavailable(unit, definition, f'{level:g} is reached {len(hits) + len(blocked)} times: ambiguous; '
                                             'narrow the rows or choose the first/last rule')
    k, f = hits[0] if rule != 'last' else hits[-1]
    i = path.idx[k]
    if f == 0.0:
        return {'value': float(y[i]), 'state': 'derived', 'rows': [path.ids[i]], 'n_crossings': len(hits)}
    j = path.idx[k + 1]
    return {'value': float(y[i] + f * (y[j] - y[i])), 'state': 'interpolated', 'rows': [path.ids[i], path.ids[j]],
            'n_crossings': len(hits)}


def path_integral(x, y, idx):
    """Σ (x[i+1] − x[i]) (y[i] + y[i+1]) / 2 in row order, returned as (total, positive part, negative part)."""
    dx = np.diff(x[idx])
    s = dx * (y[idx][:-1] + y[idx][1:]) / 2
    return float(s.sum()), float(s[s > 0].sum()), float(s[s < 0].sum())
