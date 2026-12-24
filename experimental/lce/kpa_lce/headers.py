"""What a column header says about its unit, checked against the unit declared in the config.

The header never supplies or changes a unit. A header that names another unit stops the import, also for units that the toolkit
does not convert (g, °F, psi). A header without a clear unit needs the owner's statement `unit_basis`. So does a header with anything
beside the unit that could be a scale factor: the rest of the header must be a known harmless form, not merely free of known factors.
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


# Words that may stand beside a unit inside its bracket. Any other word asks for a statement.
PLAIN = frozenset("""in unit units deg degree degrees ° at and or from abs absolute rel relative raw corr corrected uncorrected filtered
    unfiltered smoothed measured meas calculated calc nominal actual true eng engineering avg average mean median max maximum min minimum peak
    final initial start end total net gross tared zeroed offset compensated calibrated declared instrument internal external ambient room oven
    furnace chamber bath heater stage plate surface air sample specimen film set setpoint controller program top bottom left right upper lower
    middle center centre front back inner outer hot cold heating cooling loading unloading static dynamic tensile compressive tension
    compression load force stress strain length width thickness displacement extension elongation contraction gauge grip clamp crosshead lvdt
    laser camera video dic dma tma tc rtd thermocouple sensor probe channel axial lateral transverse longitudinal time elapsed test run cycle
    segment temp temperature voltage current supply source dc rms applied""".split())
# A number after one of these words is a name: "Channel 2", "Sample 1000".
_LABEL = (r'(?:channel|chan|ch|sample|specimen|spec|no|nr|number|tc|thermocouple|sensor|probe|pt|zone|run|cycle|test|trial|position|pos|point|'
          r'experiment|exp|replicate|rep|film|piece|batch|lot|id|step|segment|part|loop|device)')
_COUNT = re.compile(r'(?<![^\W\d_])(?:thousand|hundred|million|billion|trillion|dozen|myriad|lakh|tausend|tsd|hundert|mio|mrd|mille|millier|cent|miles|'
                    r'nghìn|ngàn|triệu|trăm|zehntel|ten(?=th|s|[\s_]*\ue000))(?:th)?s?(?![^\W\d_])', re.I)
PREFIX = {'pico': 1e-12, 'nano': 1e-9, 'micro': 1e-6, 'milli': 1e-3, 'centi': 1e-2, 'deci': .1, 'deca': 10, 'deka': 10, 'hecto': 100, 'kilo': 1e3,
          'mega': 1e6, 'giga': 1e9, 'tera': 1e12}
_MANY = {r'ten(?:ths?|s|[\s-]?fold)?(?![^\W\d_])': 10, 'hundred': 100, 'thousand': 1e3, 'million': 1e6}
# Words that make a number a factor, however small it is and on whichever side it stands: "factor 10", "10 times". Without a number they are a name.
_SCALING = (r'(?<![^\W\d_])(?:(?:re|up|down)?scal(?:e|es|ed|er|ing)|factors?|faktor|facteur|coefficients?|gains?|times|multipl(?!ex)[^\W\d_]*|'
            r'divi[ds][^\W\d_]*|amplifi(?:ed|cation)|attenuat(?:ed|ion)|magnifi(?:ed|cation)|skalier[^\W\d_]*|échelle|fois|hệ số|nhân|chia)(?![^\W\d_])')
_SMALL = r'(?:one|two|three|four|five|six|seven|eight|nine|ten|twelve|twenty|fifty|half)(?![^\W\d_])'
_FACTOR_WORDS = re.compile(
    rf'{_SCALING}[\W_]*(?:(?:by|of|an?|the|with|to|is|was|minus)(?![^\W\d_])[\W_]*)*(?:\d|{_SMALL})|'
    rf'(?<![^\W_])(?:\d+|{_SMALL})[\s_-]*(?:fold|times|fois)(?![^\W\d_])|(?<![^\W\d_])tenfold(?![^\W\d_])|'
    rf'(?<![^\W\d_])(?:per|by|over)[\s_]+\d+[\s_]*(?:$|[()\[\]{{}}\ue000])', re.I)
_NUMBER_THEN_WORD = re.compile(rf'(?<![^\W_])(?<!-)\d+[\W_]*{_SCALING}', re.I)
# Powers written in words: "10 exp -3". "Exp 2" is an experiment.
_POWER = (r'(?<![^\W\d_])(?:exp(?:onent)?|ee|pow(?:er)?|hoch|puissance|mũ|(?:raised[\s_]+)?to[\s_]+(?:the[\s_]+)?(?:power[\s_]+)?(?:of[\s_]+)?)(?![^\W\d_])'
          r'(?:[\s_]+(?:of|to))?')
_POWER_WORDS = re.compile(
    rf'(?<![\d.,])10(?:(?<![^\W\d_]10)|(?={_POWER}))[\W_]*{_POWER}[\W_]*(?:(?:minus|plus)[\W_]*)?\d|'
    rf'{_POWER}[\s_.:(\[{{^]*(?:[+-]|(?:minus|plus)(?![^\W\d_]))[\s_]*\d|(?<![^\W\d_])(?:exp\s*\(|ee)\s*\d', re.I)
_NUMBER = re.compile(r'\d+(?:[.,]\d+)*|(?<![^\W_])[.,]\d+')
_HERE = '\ue000'                        # stands for the unit
_BESIDE_NUMBER = '_-,;:.#()[]{}|&@°\'"~' + _HERE        # signs that leave a number a plain number


def _ascii(text):
    """One spelling per sign: superscripts as ^, any dash as -, any multiplication sign as *, any fraction or division sign as /, ASCII digits."""
    out, raised = [], False
    for c in unicodedata.normalize('NFC', text):
        if unicodedata.category(c) == 'Cf':     # zero-width and soft hyphen
            continue
        up = unicodedata.decomposition(c).startswith('<super>') and c not in 'ªº'
        for d in '°' if c in '°º˚' else unicodedata.normalize('NFKC', c):
            value = unicodedata.numeric(d, None)
            if up and not raised and (value is not None or d in '+-−'):
                out.append('^')
            if unicodedata.category(d) == 'Pd' or d in '−⁻₋':
                d = '-'
            elif d in '×✕✖⨯⨉⨰∗·⋅∙•⸱・':
                d = '*'
            elif d in '÷⁄∕':
                d = '/'
            elif d == '⏨':
                d = '^'
            elif value is not None and not d.isascii():
                d = str(int(value)) if unicodedata.category(d) == 'Nd' else f' {value:.12g} '
            out.append(d)
        raised = up
    return ''.join(out)


def _split(header):
    """([(text in brackets, start, end)], [(last word outside brackets, start, end)]).

    Brackets are meant as units; a last word may be part of the name.
    """
    text = unicodedata.normalize('NFC', header)
    found = list(re.finditer(r'[\[({（［]\s*([^\[\](){}（）［］]+?)\s*[\])}）］]', text))
    inside = [(m[1].strip(), *m.span()) for m in found]
    bare = text
    for m in re.finditer(r'[\[({（［][^\[\](){}（）［］]*[\])}）］]', text):
        bare = bare[:m.start()] + ' ' * len(m[0]) + bare[m.end():]
    words, last = list(re.finditer(r'[^\s_,;:|]+', bare)), []
    if words:
        w = words[-1]
        last.append((w[0], *w.span()))
        if len(words) > 1:
            last.append((words[-2][0] + w[0], words[-2].start(), w.end()))      # "deg C"
        if '/' in w[0]:
            t = w[0].split('/', 1)[1]                                           # "T/°C"
            last.append((t, w.end() - len(t), w.end()))
    return text, inside, last


def _beside(token, start, end):
    """What stands beside the unit token[start:end] inside its bracket and is not known to be harmless, or None."""
    unit = _ascii(token[start:end])
    if normal(unit) == '1' and unit.strip() != '1':         # ".1" and "*1" are factors, not the unit 1
        return unit
    rest = _ascii(f'{token[:start]} {_HERE} {token[end:]}')
    text = re.sub(rf'(?i)(?<![^\W_])(?!exp(?![^\W\d_])){_LABEL}[\s.:#_-]*(?:(?!10)\d{{1,2}}|(?<=[^\W\d_])10)(?!\w|[.,]\d|\s*[\^*/%])', ' ', rest)
    if normal(unit) == '%':
        text = re.sub(rf'(?i)(?<={_HERE})\s+of\s+(?:l_?0|(?:the\s+)?(?:original|initial|gauge)\s+length)\s*$', ' ', text)
    text = re.sub(rf'^\s*[^\W\dkmµμ_](?=\s+in\s+{_HERE})', '', text)       # "T in °C"
    parts = [x.strip('.:=').casefold() for x in re.split(r'[\s,;_-]+', text) if x.strip('.:=') not in ('', _HERE)]
    signs = re.search(rf'-\s*(?:{_HERE}|\d)|{_HERE}\s*-', text)
    return re.sub(r'\s+', ' ', rest.replace(_HERE, '')).strip(' ,;') if signs or any(x not in PLAIN for x in parts) else None


def _around(name, unit, quantity, bracket):
    """What in the header outside the unit could be a scale factor, or None. name holds _HERE in place of the unit.

    A number may be part of a name (Channel 2, L0, TC1, 2024-11-05). It is not one next to a sign other than a dash, as a decimal or a power of
    ten from 100 (unless it ends a sample name), next to an unbracketed unit, or before another unit of the same quantity.
    """
    p = re.sub(r'(?<=[^\W\d_])\^[23](?!\d)', '', _ascii(name))         # mm², r²
    shown = re.sub(r'\s+', ' ', p.replace(_HERE, '')).strip()
    table = KNOWN[quantity]
    before = re.search(rf'([^\W\d_]+)[\s_]*{_HERE}', p)
    if before:              # "k N" is not N
        joined, alone = _factors(quantity, before[1] + unit)[0] if normal(before[1] + unit) in table else set(), _factors(quantity, unit)[0]
        if joined and joined != alone:
            return shown
    if _COUNT.search(p) or re.search(rf'(?i)[(\[{{]\s*[xkmµμ*]\s*[)\]}}]|(?<![^\W\d_])(?:(?:kilo|milli|centi|hecto)(?![^\W\d_])|'
                                      rf'(?:{"|".join(PREFIX)})[\s_,;:/-]*(?:$|[()\[\]{{}}{_HERE}]))', p):
        return shown
    if normal(unit) != '%' and re.search(rf'[%‰]\s*(?:$|of\b|[(\[{{]|{_HERE})|\bpp[mb]\b', p):
        return shown
    # "Sample 10 exp 2" and "Channel 2 gain" name a sample and a channel.
    named = re.sub(rf'(?i)(?<![^\W\d_])(?!exp(?![^\W\d_])){_LABEL}[\s.:#_-]*\d+(?=[\s_])', ' ', p)
    if _POWER_WORDS.search(named) or _FACTOR_WORDS.search(p) or _NUMBER_THEN_WORD.search(named):
        return shown
    for m in _NUMBER.finditer(p):
        n, left, right = m[0], p[:m.start()], p[m.end():]
        glued = bool(re.search(r'[^\W\d_]$', left))
        label = re.search(rf'(?i)(?<![^\W\d_]){_LABEL}[\s.:#_-]*(?:\d+[-_])*$', left)
        at = re.search(r'(?i)(?:(?<![^\W_])at|@)\s*$', left)
        l, r = re.sub(r'[\s-]+$', '', left)[-1:], right.lstrip()[:1]
        before_unit, after_unit = re.match(rf'[\s_,;:/-]*{_HERE}', right), re.search(rf'{_HERE}[\s_,;:-]*$', left)
        # Signs. A letter before the number makes it part of a symbol: L/L0, but not N10^-3.
        if l and not (l.isalnum() or l in _BESIDE_NUMBER) or r and not (
                r.isalnum() or r in _BESIDE_NUMBER + '%' or glued and re.match(r'\s*[/*+=]\s*[^\W\d]', right) or r == '/' and before_unit):
            return shown
        if re.match(r'\s*[xXхХχ](?![^\W\d_])', right) or re.search(r'(?<![^\W\d_])[xXхХχ][\s.]*$', left) and not (len(n) == 1 and re.fullmatch(r'\s*[xX]', left)):
            return shown                    # "x1000"; x1 at the start is a position
        if re.match(r'(?i)\s*e\s*[+-]?\d', right) and not glued or not label and re.search(r'(?<![^\W\d_])[eE]\s*[+-]?$|(?<=[a-z])E[+-]?$', left) \
                and not (re.fullmatch(r'(?i)\s*e', left) and not before_unit):
            return shown
        if not label and re.search(rf'(?:^|[\s_(\[{{{_HERE}])-$|(?<![\d-])10\s?-$', left) \
                and (before_unit or not re.search(r'[^\W\d_]10-$', left)):         # "-3", "10-3"
            return shown
        if re.search(rf'{_HERE}\s*\W?$', left) and n[0] in '.,' and re.fullmatch(r'\.[1-9]\d?', n) and not right.strip():
            continue                    # "Force (N).1": a repeated column name in some exports
        digits = n.lstrip('.,')
        whole = n.isdigit()
        if not whole and not (label or at or re.fullmatch(r'\d{1,2}\.\d{1,2}\.\d{2,4}', n)):
            return shown
        after = re.match(r'[\s_]*(°|[^\W\d_]+)', right)
        w = after[1] if after else ''
        if not at and (w in table or w in ('k', 'M', 'm', 'µ', 'μ')):       # "Load cell 500 N": a range or a factor
            return shown
        condition = at or w == '°' or w not in ('', 'm', 'K', 'g', 'A', 'R', 'F', 'd', 'C') and any(w in t for t in KNOWN.values())
        joined = not (before_unit or after_unit) and re.search(r'[^\W\d_]-?$', left)       # a sample name: S100, LCE-100
        if whole and re.fullmatch(r'10{2,}|0{3,}', digits) and not (label or condition or joined) or left[-1:] == '.' and digits[0] == '0':
            return shown
        if before_unit or after_unit:
            name_like = label or glued or bracket and re.search(r'[_-]$', left)
            small = len(digits) < 3 and digits != '10'
            sensor = re.search(r'(?i)(?<![^\W\d_])pt\s*$', left)        # Pt100
            if not (small and (name_like or len(digits) == 1 or bracket) or name_like and (bracket or len(digits) < 3) or sensor):
                return shown
        if re.search(r'[(\[{]\s*$', left) and re.match(r'\s*[)\]}]', right) and len(digits) > 1:
            return shown
    return None


def _values(text):
    """Every factor that a text could mean. Used only to see whether the owner's unit can be the scaled one, never on data."""
    t, out = re.sub(r"(?<=\d)'(?=\d)|[(){}]", '', _ascii(text).casefold()), set()
    num = lambda x: {float(v) for v in (x.replace(',', '.'), x.replace(',', '')) if re.fullmatch(r'\d*\.?\d+', v)}
    t = re.sub(rf'(?:10[\W_]*)?{_POWER}[\W_]*?(minus|(?=[+-]?\s?\d))[\W_]*?(?=[+-]?\s?\d)', lambda m: '10^' + '-' * bool(m[1]), t)
    power = lambda x: 10.0 ** int(x) if len(x) < 9 and abs(int(x)) < 100 else 1.0
    for pattern, values in (        # each number is read once, by the first pattern that fits
            (r'10\s*(?:\^|\*\*)\s*([+-]?)\s?(\d+)|(?<![\d.,])10\s?([+-]\d+)', lambda m: {power(m[3] or m[1] + m[2])}),
            (r'(\d[\d.,]*)?\s*(?<![^\W\d_])e\s*([+-]?\d+)', lambda m: {power(m[2])} | {v * power(m[2]) for v in num(m[1] or '1')}),
            (r'(\d[\d.,]*)\s*/\s*(\d[\d.,]*)', lambda m: {x / y for x in num(m[1]) for y in num(m[2]) if y}),
            (r'\d[\d., ]*\d|[.,]?\d+', lambda m: num(m[0].replace(' ', '')))):
        for m in re.finditer(pattern, t):
            out |= values(m)
        t = re.sub(pattern, ' ; ', t)
    out |= {v for k, v in {**PREFIX, **_MANY}.items() if re.search(rf'(?<![^\W\d_]){k}', t)}
    return {v for v in out if v > 0} | ({.01} if '%' in t else set())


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

    def judge(token, f, vague, beside):
        """Sort a unit that was found. A factor beside it is never applied; the owner may state the plain unit or the scaled one."""
        nonlocal scaled
        near = lambda a, b: math.isclose(a, b, rel_tol=1e-6)
        if not same(f) and not (beside and any(o == want[1] == 0 and (near(a * v, want[0]) or near(a / v, want[0]))
                                               for a, o in f for v in _values(beside))):
            raise contradiction(token)
        if beside:
            scaled = scaled or (beside, token)
        (doubtful if vague or beside else agreed).append(token)

    text, inside, last = _split(header)
    agreed, doubtful, scaled = [], [], None
    for token, start, end in inside:
        for a, b in [(0, len(token))] + [m.span() for m in re.finditer(r'[^\s,;]+', token)]:
            f, vague = _factors(quantity, token[a:b])
            if f:
                judge(token[a:b], f, vague, _beside(token, a, b) or
                      _around(f'{text[:start]} {_HERE} {text[end:]}', token[a:b], quantity, True))
                break
        else:
            # A unit of another quantity in brackets, such as Force (V), is not this quantity.
            if any(_factors(q, token)[0] for q in KNOWN if q != quantity):
                raise contradiction(token)
            doubtful.append(token)
    if not agreed and not scaled:
        for token, start, end in last:
            f, vague = _factors(quantity, token)
            if f and len(last) > 1 and _factors(quantity, last[1][0])[0] == f:
                start = last[1][1]          # "deg C": deg belongs to the unit
            if f and token != '1':       # "Strain 1" is a name, "Strain (1)" is a unit
                judge(token, f, vague, _around(text[:start] + _HERE + text[end:], token, quantity, False))
                break
    if agreed and not scaled:
        return 'header'
    if basis is None:
        if scaled:
            raise LCEError(f'{where} ({header!r}): {scaled[0]!r} beside the unit {scaled[1]!r} is or may be a scale factor, so the unit of the numbers is '
                           'not clear. The factor is never applied. Set "unit" to what the numbers in the file are in, and add "unit_basis" to say '
                           'how you know. If no accepted unit fits, convert the values in a copy')
        what = f'{doubtful[0]!r} in the header is not a clear {quantity} unit' if doubtful else 'the header names no unit'
        raise LCEError(f'{where} ({header!r}): {what}. Add "unit_basis" to this column and say how you know that it is {unit!r}')
    return 'owner'
