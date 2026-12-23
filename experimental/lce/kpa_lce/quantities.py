"""Units, result records and qualification states. Canonical units: s, °C, mm, N, MPa, V, A."""
import math

import numpy as np


class LCEError(ValueError):
    """The call cannot be answered as asked: bad, ambiguous or undeclared input."""


# (scale, offset): canonical = value * scale + offset. Case matters (mPa is not MPa).
UNITS = {
    'time': {'s': (1.0, 0.0), 'ms': (1e-3, 0.0), 'min': (60.0, 0.0), 'h': (3600.0, 0.0)},
    'temperature': {'degC': (1.0, 0.0), '°C': (1.0, 0.0), 'C': (1.0, 0.0), 'K': (1.0, -273.15)},
    'length': {'mm': (1.0, 0.0), 'cm': (10.0, 0.0), 'm': (1e3, 0.0), 'um': (1e-3, 0.0), 'µm': (1e-3, 0.0),
               'μm': (1e-3, 0.0)},
    'strain': {'1': (1.0, 0.0), 'mm/mm': (1.0, 0.0), '%': (0.01, 0.0)},
    'force': {'N': (1.0, 0.0), 'mN': (1e-3, 0.0), 'kN': (1e3, 0.0)},
    'stress': {'MPa': (1.0, 0.0), 'kPa': (1e-3, 0.0), 'Pa': (1e-6, 0.0), 'N/mm2': (1.0, 0.0), 'N/mm²': (1.0, 0.0)},
    'voltage': {'V': (1.0, 0.0), 'mV': (1e-3, 0.0), 'kV': (1e3, 0.0)},
    'current': {'A': (1.0, 0.0), 'mA': (1e-3, 0.0), 'uA': (1e-6, 0.0), 'µA': (1e-6, 0.0), 'μA': (1e-6, 0.0)},
    'marker': {'1': (1.0, 0.0)},
}
CANONICAL = {'time': 's', 'temperature': '°C', 'length': 'mm', 'strain': '1', 'force': 'N', 'stress': 'MPa',
             'voltage': 'V', 'current': 'A', 'marker': '1'}
AMBIGUOUS = {
    ('force', 'g'): 'grams are a mass; enter the force in N (gram-force × 0.00980665)',
    ('force', 'kg'): 'kilograms are a mass; enter the force in N (kilogram-force × 9.80665)',
    ('force', 'gf'): 'convert gram-force to N first (× 0.00980665)',
    ('stress', 'mPa'): 'mPa is millipascal; write MPa for megapascal',
    ('stress', 'mpa'): 'write MPa or Pa explicitly', ('stress', 'psi'): 'convert psi to MPa first',
    ('temperature', 'F'): 'convert °F to °C first', ('temperature', '°F'): 'convert °F to °C first',
    ('time', 'm'): 'm could be minute or month; write min',
}

STATES = {
    'measured': 'One recorded cell, unit-converted only.',
    'derived': 'Computed from measured rows by the named definition.',
    'interpolated': 'Linear between two adjacent measured rows that pass the declared gap limits.',
    'declared': 'Entered by the owner; not checked against a measurement.',
    'estimate': 'Rests on an assumption that the data do not test. Never used as measured work or efficiency input.',
    'extrapolated': 'Depends on input the owner marked as extrapolated. The toolkit itself never extrapolates.',
    'unavailable': 'No value; the reason is given.',
}
_RANK = ['measured', 'derived', 'interpolated', 'declared', 'estimate', 'extrapolated']


def weakest(*states):
    """The least direct of several evidence states."""
    return max(states, key=_RANK.index)


def is_number(v):
    return isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, (bool, np.bool_)) \
        and math.isfinite(v)


def number(value, name, *, positive=False, nonnegative=False):
    if not is_number(value):
        raise LCEError(f'{name} must be a finite number')
    v = float(value)
    if positive and v <= 0:
        raise LCEError(f'{name} must be greater than 0')
    if nonnegative and v < 0:
        raise LCEError(f'{name} must not be negative')
    return v


def interval(value, name):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise LCEError(f'{name} must be [low, high]')
    lo, hi = number(value[0], f'{name} low'), number(value[1], f'{name} high')
    if not lo < hi:
        raise LCEError(f'{name}: low must be less than high')
    return lo, hi


def keys(obj, name, required=(), optional=()):
    """Refuse missing and unknown settings, so that a typing error is never ignored."""
    if not isinstance(obj, dict):
        raise LCEError(f'{name} must be an object')
    missing = [k for k in required if k not in obj]
    unknown = sorted(set(obj) - set(required) - set(optional))
    if missing:
        raise LCEError(f'{name}: missing {", ".join(missing)}')
    if unknown:
        raise LCEError(f'{name}: unknown setting {", ".join(map(str, unknown))}')
    return obj


def choice(value, name, allowed):
    if not isinstance(value, str) or value not in allowed:
        raise LCEError(f'{name} must be one of: {", ".join(allowed)}')
    return value


def unit_rule(quantity, unit):
    if quantity not in UNITS:
        raise LCEError(f'Unknown quantity {quantity!r}')
    if not isinstance(unit, str) or not unit.strip():
        raise LCEError(f'{quantity}: a unit is required')
    if unit in UNITS[quantity]:
        return UNITS[quantity][unit]
    hint = AMBIGUOUS.get((quantity, unit))
    raise LCEError(f'{quantity}: unit {unit!r} refused' + (f': {hint}' if hint else
                   f'; use one of {", ".join(UNITS[quantity])}'))


def result(value, unit, definition, state='derived', **extra):
    """One reported quantity. A non-finite number can never become a result."""
    if state not in STATES or state == 'unavailable':
        raise LCEError(f'Invalid evidence state {state!r}')
    if not is_number(value):
        raise LCEError(f'{definition}: calculation gave a non-finite value')
    return {'value': float(value), 'unit': unit, 'state': state, 'definition': definition, **extra}


def unavailable(unit, definition, reason, **extra):
    return {'value': None, 'unit': unit, 'state': 'unavailable', 'definition': definition, 'reason': reason, **extra}


def available(q):
    return bool(q) and q.get('state') != 'unavailable' and q.get('value') is not None


def walk(obj, path=''):
    """Yield (path, quantity) for every reported quantity inside a nested result."""
    if isinstance(obj, dict):
        if 'state' in obj and 'definition' in obj and 'value' in obj:
            yield path, obj
        else:
            for k, v in obj.items():
                yield from walk(v, f'{path}.{k}' if path else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk(v, f'{path}[{i}]')


def qualification(results, warnings):
    """complete | complete_with_warnings | partial | unavailable, from the quantities actually returned."""
    found = [available(q) for _, q in walk(results)]
    if not any(found):
        status = 'unavailable'
    elif not all(found):
        status = 'partial'
    else:
        status = 'complete_with_warnings' if warnings else 'complete'
    return {'status': status, 'available': sum(found), 'unavailable': len(found) - sum(found),
            'review': 'experimental; no independent scientific review'}
