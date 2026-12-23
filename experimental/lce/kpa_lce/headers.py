"""What a column header says about its unit, checked against the unit declared in the config.

The header never supplies or changes a unit. A header that names another unit stops the import, also for units that the toolkit
does not convert (g, °F, psi). A header without a clear unit needs the owner's statement `unit_basis`.
"""
import math
import re
import unicodedata

from .quantities import LCEError, unit_rule

# (scale, offset) to the canonical unit; None = a unit of that quantity without a fixed factor here.
_G = 0.00980665
_LBF = 4.4482216152605
KNOWN = {
    'time': {'s': 1, 'sec': 1, 'secs': 1, 'second': 1, 'seconds': 1, 'ms': 1e-3, 'us': 1e-6, 'min': 60, 'mins': 60, 'minute': 60,
             'minutes': 60, 'h': 3600, 'hr': 3600, 'hrs': 3600, 'hour': 3600, 'hours': 3600, 'd': 86400, 'day': 86400, 'days': 86400, 'm': 60},
    'temperature': {'degC': 1, 'C': 1, 'celsius': 1, 'degcelsius': 1, 'centigrade': 1, 'K': (1, -273.15), 'degK': (1, -273.15),
                    'kelvin': (1, -273.15), 'F': (5 / 9, -160 / 9), 'degF': (5 / 9, -160 / 9), 'fahrenheit': (5 / 9, -160 / 9),
                    'degfahrenheit': (5 / 9, -160 / 9), 'R': (5 / 9, -273.15), 'degR': (5 / 9, -273.15)},
    'length': {'mm': 1, 'millimeter': 1, 'millimetre': 1, 'cm': 10, 'm': 1e3, 'um': 1e-3, 'micron': 1e-3, 'microns': 1e-3, 'nm': 1e-6,
               'in': 25.4, 'inch': 25.4, 'inches': 25.4, '"': 25.4, 'mil': .0254, 'mils': .0254, 'ft': 304.8},
    'strain': {'1': 1, 'mm/mm': 1, 'm/m': 1, 'in/in': 1, '%': .01, 'pct': .01, 'percent': .01, 'um/m': 1e-6, 'ue': 1e-6, 'uε': 1e-6,
               'ustrain': 1e-6, 'microstrain': 1e-6, 'mε': 1e-3},
    'force': {'N': 1, 'newton': 1, 'newtons': 1, 'mN': 1e-3, 'uN': 1e-6, 'cN': 1e-2, 'daN': 10, 'kN': 1e3, 'MN': 1e6, 'g': _G, 'gf': _G,
              'gram': _G, 'grams': _G, 'gramforce': _G, 'mg': _G / 1e3, 'mgf': _G / 1e3, 'kg': _G * 1e3, 'kgf': _G * 1e3, 'kp': _G * 1e3,
              'lb': _LBF, 'lbs': _LBF, 'lbf': _LBF, 'oz': _LBF / 16, 'ozf': _LBF / 16, 'dyn': 1e-5, 'dyne': 1e-5},
    'stress': {'MPa': 1, 'kPa': 1e-3, 'hPa': 1e-4, 'Pa': 1e-6, 'mPa': 1e-9, 'GPa': 1e3, 'N/mm2': 1, 'N/m2': 1e-6, 'N/cm2': 1e-2, 'psi': .006894757293168,
               'ksi': 6.894757293168, 'bar': .1, 'mbar': 1e-4, 'atm': .101325, 'kgf/cm2': .0980665, 'kg/cm2': .0980665, 'kgf/mm2': 9.80665,
               'g/cm2': 9.80665e-5, 'lbf/in2': .006894757293168, 'dyn/cm2': 1e-7},
    'voltage': {'V': 1, 'volt': 1, 'volts': 1, 'mV': 1e-3, 'uV': 1e-6, 'kV': 1e3},
    'current': {'A': 1, 'amp': 1, 'amps': 1, 'ampere': 1, 'mA': 1e-3, 'uA': 1e-6, 'nA': 1e-9, 'kA': 1e3},
}
AMBIGUOUS_TOKENS = {('time', 'm')}      # minutes, months or metres


def normal(token):
    """One spelling per unit: Unicode degree, micro, superscript and full-width forms, spaces and dots."""
    t = re.sub(r'[°º˚]', 'deg', token.replace('℃', 'degC').replace('℉', 'degF'))
    t = unicodedata.normalize('NFKC', t).replace('μ', 'u').replace('^', '').replace('·', '').replace('*', '')
    t = re.sub(r'[\s.]+', '', t)
    return re.sub(r'(?i)^degrees?(?=.)', 'deg', t) if re.match(r'(?i)degrees?.', t) else t


def _factors(quantity, token):
    """(set of (scale, offset) the token can mean, is it ambiguous) or (empty set, False)."""
    pair = lambda v: tuple(map(float, v)) if isinstance(v, tuple) else (float(v), 0.0)
    table, t = KNOWN[quantity], normal(token)
    if t in table:
        return {pair(table[t])}, (quantity, t) in AMBIGUOUS_TOKENS
    found = {pair(v) for k, v in table.items() if k.casefold() == t.casefold()}
    return found, len(found) > 1 or (quantity, t.casefold()) in AMBIGUOUS_TOKENS


def _tokens(header):
    """(text in brackets, last word outside brackets). Brackets are meant as units; a last word may be part of the name."""
    text = unicodedata.normalize('NFC', header)
    inside = [x.strip() for x in re.findall(r'[\[({（［]\s*([^\[\](){}（）［］]+?)\s*[\])}）］]', text)]
    bare = re.sub(r'[\[({（［][^\[\](){}（）［］]*[\])}）］]', ' ', text).strip()
    words = [w for w in re.split(r'[\s_,;:|]+', bare) if w]
    last = []
    if words:
        last.append(words[-1])
        if len(words) > 1:
            last.append(words[-2] + words[-1])      # "deg C"
        if '/' in words[-1]:
            last.append(words[-1].split('/', 1)[1])  # "T/°C"
    return inside, last


def check(header, quantity, unit, where, basis=None):
    """'header' when the header confirms the declared unit, 'owner' when only the owner states it. Contradictions are refused."""
    want = unit_rule(quantity, unit)
    if basis is not None and (not isinstance(basis, str) or not basis.strip()):
        raise LCEError(f'{where}: unit_basis must say how the unit is known')
    if quantity == 'marker':
        return 'owner'
    same = lambda f: any(math.isclose(a, want[0], rel_tol=1e-9) and math.isclose(b, want[1], abs_tol=1e-6) for a, b in f)

    def contradiction(token):
        return LCEError(f'{where}: the header {header!r} says {token!r} but the config says {unit!r}. Convert the values, or correct the '
                        'config or the header in a copy; this is never converted silently')

    inside, last = _tokens(header)
    agreed, doubtful = [], []
    for token in inside:
        words = [token] + [w for w in re.split(r'[\s,;]+', token) if w and len(re.split(r'[\s,;]+', token)) > 1]
        for w in words:
            f, vague = _factors(quantity, w)
            if f:
                if not same(f):
                    raise contradiction(w)
                (doubtful if vague else agreed).append(w)
                break
        else:
            # A unit of another quantity in brackets, such as Force (V), is not this quantity.
            if any(_factors(q, token)[0] for q in KNOWN if q != quantity):
                raise contradiction(token)
            doubtful.append(token)
    if not agreed:
        for token in last:
            f, vague = _factors(quantity, token)
            if f and token != '1':       # "Strain 1" is a name, "Strain (1)" is a unit
                if not same(f):
                    raise contradiction(token)
                (doubtful if vague else agreed).append(token)
                break
    if agreed:
        return 'header'
    if basis is None:
        what = f'{doubtful[0]!r} in the header is not a clear {quantity} unit' if doubtful else 'the header names no unit'
        raise LCEError(f'{where} ({header!r}): {what}. Add "unit_basis" to this column and say how you know that it is {unit!r}')
    return 'owner'
