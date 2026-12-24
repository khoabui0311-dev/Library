from kpa_lce.contract import build_track
from kpa_lce import cycles as C

UNITS = dict(time='s', temperature='degC', length='mm', displacement='mm', strain='1', force='N', stress='MPa', voltage='V',
             current='A', cycle_marker='1')
GAPS = {'max_gap_s': 10, 'max_step_c': 60}


def track(excluded=None, units=None, origin=None, **cols):
    n = len(next(iter(cols.values())))
    return build_track('t', [f'r{i + 1}' for i in range(n)], {
        k: {'values': list(v), 'unit': (units or {}).get(k, UNITS[k]), 'origin': (origin or {}).get(k, 'measured')} for k, v in cols.items()}, excluded)


def cyc(n, s, h, e, included=True, reason=''):
    return {'number': n, 'start': f'r{s}', 'hot': f'r{h}', 'end': None if e is None else f'r{e}', 'included': included, 'reason': reason}


def sel(*items, **kw):
    return {'method': 'manual', 'confirmed': True, 'confirmed_by': 'test', 'items': list(items), **kw}


def settings(**kw):
    return {'reference': {'kind': 'cold'}, 'positive': 'contraction', 'state_rule': {'kind': 'endpoint'}, 'gaps': GAPS, **kw}


def triangle(heat=(30, 41, 55, 70, 83, 104, 130), cool=(121, 110, 96, 70, 44, 30), end=20.0):
    """Reference case 1, sampled irregularly; the vertex at 110 °C is always a row."""
    T = [float(x) for x in (*heat, *cool)]
    L = [20 - 5 * (t - 30) / 100 for t in heat] + [15.0 if t >= 110 else 15 + (end - 15) * (110 - t) / 80 for t in cool]
    return T, L, len(heat), len(T)


def val(q):
    assert q['state'] != 'unavailable', q['reason']
    return q['value']


def no(q, text):
    assert q['value'] is None and q['state'] == 'unavailable'
    assert text in q['reason'], q['reason']
