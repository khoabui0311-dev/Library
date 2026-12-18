"""SciPlot Studio worksheet input: pasted text, text files, decimal-comma numbers, header rows,
column designations (X / Y / yEr / L) and series from a column selection.

A Python port of the data-input functions of SciPlot Studio's ``docs/app.js`` (MIT, Lê Hoài Phong).
Upstream these run in the browser; here they are plain functions with no dependencies, so a desktop
app can read what a user pastes or opens and hand the workbook to SCIPLOT-STUDIO-01 (``set_book``).

Ported functions (JS name -> Python name)::

    colLetter -> col_letter        numFrom -> num_from          parseCell -> parse_cell
    isNumStr -> is_num_str         detectDec -> detect_dec      transposeAoa -> transpose_aoa
    looksHorizontal -> looks_horizontal                         readPasted -> read_pasted
    splitLine -> split_line        textToAoa -> text_to_aoa     decodeText -> decode_text
    aoaToCols -> aoa_to_cols       autoXY -> auto_xy            colIsNumeric -> col_is_numeric
    xGroups -> x_groups            seriesFromSelection -> series_from_selection
    labelCol -> label_col          looksLong -> looks_long      plainMath -> plain_math
    dispName -> disp_name          filled -> filled             hexMix -> hex_mix
    palColors -> pal_colors        nextColName -> next_col_name uniqueName -> unique_name

and the pure parts of four UI handlers: ``importDialog`` (``import_text``), ``pasteNewBook``
(``book_from_paste``), ``sheetPaste`` (``paste_into_book``) and ``setXYPairs`` (``xy_pairs``).

Differences from the browser, all deliberate:

* ``LOCALE_DEC`` comes from ``navigator.language`` upstream. Here every function that needs it takes
  ``locale_dec="."`` (pass ``","`` for a Vietnamese/European Windows locale).
* JavaScript has one number type; numbers come back as ``float``. ``bool`` is not a number.
* ``Date`` cells become ``"YYYY-MM-DD HH:MM:SS"`` strings, as upstream (``datetime`` here).
* Excel files (SheetJS upstream) are not read here; give ``aoa_to_cols`` the rows of a sheet.

Behaviour kept from upstream that a caller should know (tests pin each one):

* A text cell in a numeric column is kept as text; ``col_is_numeric`` still calls the column numeric
  when at least 80 % of its filled cells are numbers. Nothing is dropped silently except fully empty
  lines (``text_to_aoa``) and fully empty columns without a long name (``aoa_to_cols``).
* ``1,234`` alone is ambiguous: it reads as 1234 with ``locale_dec="."`` and 1.234 with ``","``.

Deviations from upstream, fixed after review #38 (the parity tests exclude exactly these inputs and
assert the new behaviour separately):

* A number whose integer part is only zeros (``0,125``, ``-0,500``, ``00,125``; ``0.125`` the other way
  round) is never read with a thousands separator, because grouping never starts with a ``0`` group:
  ``0,125`` is 0.125 in ``num_from(dec="auto")`` and votes for a decimal comma in ``detect_dec``, and
  ``num_from("0.001", ",")`` is 0.001. Upstream (with an English locale) multiplied such columns by 1000
  (SHEET-01). With an explicit ``dec="."``, ``0,125`` is text, not 125.
* ``text_to_aoa`` keeps a line break inside a quoted CSV field (RFC 4180) when the quote opens the field
  and closes on a later line; upstream split the record (SHEET-02). A quote that never closes keeps the
  upstream line-by-line reading.
* ``decode_text`` reads UTF-16 without a byte-order mark as UTF-16 when the length is even, a third of the bytes
  are NUL and they fall mainly on one side, and the strict decoding has no control characters but tab, CR and LF
  (SHEET-03, fix round 3 R44-13); other byte strings take the upstream path (UTF-8, then Windows-1258).
* ``text_to_aoa`` with ``sep="auto"`` looks for the delimiter outside double-quoted fields (fix round 3, R44-13).
* ``parse_cell`` gives None for an integer beyond the double range, as JavaScript's Infinity -> null
  (SHEET-04), and ``num_from`` keeps a number that underflows to 0 (``1e-400``) as text (SHEET-05).
* ``num_from("1,2e-3")`` with ``dec="auto"`` is None (the one-cell guess has no exponent after a
  comma); ``detect_dec`` does count such cells, so pasted blocks of them read correctly.
* ``s.d.`` is not recognised as an error-column name (the upstream word-boundary test fails after
  the final dot); ``SD``, ``std``, ``stdev``, ``SE``, ``SEM``, ``err``, ``error``, ``±x``, ``+/-x`` are, but
  ``± x`` and ``+/- x`` (a space after the sign) are not, for the same reason.

The test ``tests/test_sciplot_sheet.py`` runs the original JavaScript (read from ``sources/``) in
Node on thousands of generated inputs and compares the results with this port.
"""
from __future__ import annotations

import datetime as _dt
import math
import re

__all__ = [
    "DESIGS", "TABLE_KINDS", "PALETTE_DEFS", "col_letter", "next_col_name", "unique_name",
    "num_from", "is_num_str", "parse_cell", "detect_dec", "transpose_aoa", "looks_horizontal",
    "read_pasted", "col_is_numeric", "plain_math", "disp_name", "filled", "split_line",
    "text_to_aoa", "decode_text", "aoa_to_cols", "auto_xy", "x_groups", "xy_pairs",
    "series_from_selection", "label_col", "looks_long", "hex_mix", "pal_colors", "import_text",
    "book_from_paste", "paste_into_book", "nrows", "js_str",
]

DESIGS = {"X": "X", "Y": "Y", "yEr": "yEr", "L": "L", "N": "N"}
TABLE_KINDS = frozenset({"box", "histogram", "pca", "heatmap"})

# JavaScript's String.prototype.trim and /\s/ use this set (not Python's str.isspace).
_JS_WS = "\t\n\x0b\x0c\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008" \
         "\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
_WS_RUN = re.compile("[" + re.escape(_JS_WS) + "]+")
_A = re.ASCII  # JS \d and \b are ASCII-only


def _trim(s: str) -> str:
    return s.strip(_JS_WS)


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _js_number_str(x: float) -> str:
    """Number.prototype.toString for a finite double."""
    if x == 0:
        return "0"
    if x != x:
        return "NaN"
    if math.isinf(x):
        return "Infinity" if x > 0 else "-Infinity"
    r = repr(float(x))
    sign = "-" if r.startswith("-") else ""
    r = r.lstrip("-")
    mant, _, exp = r.partition("e")
    e = int(exp) if exp else 0
    ip, _, fp = mant.partition(".")
    digits = (ip + fp).lstrip("0")
    lead = len(ip + fp) - len((ip + fp).lstrip("0"))
    n = len(ip) + e - lead             # decimal point position relative to digits
    digits = digits.rstrip("0") or "0"
    k = len(digits)
    if k <= n <= 21:
        s = digits + "0" * (n - k)
    elif 0 < n <= 21:
        s = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        s = "0." + "0" * (-n) + digits
    else:
        ee = n - 1
        es = ("+" if ee >= 0 else "-") + str(abs(ee))
        s = digits[0] + ("." + digits[1:] if k > 1 else "") + "e" + es
    return sign + s


def js_str(v) -> str:
    """``String(v)`` as JavaScript writes it (numbers, booleans, None)."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if _is_num(v):
        return _js_number_str(float(v))
    return str(v)


# ------------------------------------------------------------------ workbook helpers
def col_letter(i: int) -> str:
    s = ""
    i += 1
    while i > 0:
        m = (i - 1) % 26
        s = chr(65 + m) + s
        i = (i - 1) // 26
    return s


def next_col_name(book: dict) -> str:
    names = {c["name"] for c in book["cols"]}
    i = 0
    while col_letter(i) in names:
        i += 1
    return col_letter(i)


def unique_name(base: str, items) -> str:
    names = {o["name"] for o in items}
    n, k = base, 2
    while n in names:
        n = f"{base}{k}"
        k += 1
    return n


def nrows(book: dict) -> int:
    return max([0] + [len(c["data"]) for c in book["cols"]])


# ------------------------------------------------------------------ numbers
_SPACES = re.compile("[\u00a0\u202f\u2009' ]")
_LEAD_MINUS = re.compile("^[\u2212\u2013]")
_R_EU_GROUPED = re.compile(r"^[-+]?\d{1,3}(\.\d{3})+,\d*\Z", _A)
_R_COMMA_DEC = re.compile(r"^[-+]?\d*,\d+\Z", _A)
_R_AMBIG_C = re.compile(r"^[-+]?\d{1,3},\d{3}\Z", _A)
_R_US_GROUPED = re.compile(r"^[-+]?\d{1,3}(,\d{3})+(\.\d*)?\Z", _A)
_R_EU_GROUPED_E = re.compile(r"^[-+]?\d{1,3}(\.\d{3})+(,\d*)?([eE][-+]?\d+)?\Z", _A)
_R_US_GROUPED_E = re.compile(r"^[-+]?\d{1,3}(,\d{3})+(\.\d*)?([eE][-+]?\d+)?\Z", _A)
_R_FINAL = re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?\Z", _A)
_R_ZERO_COMMA = re.compile(r"^[-+]?0+,\d+([eE][-+]?\d+)?\Z", _A)  # review #38 SHEET-01: never grouping
_R_ZERO_DOT = re.compile(r"^[-+]?0+\.\d+([eE][-+]?\d+)?\Z", _A)


def _norm_num(s: str) -> str:
    return _LEAD_MINUS.sub("-", _SPACES.sub("", _trim(s)), count=1)


def num_from(s, dec: str = "auto", *, locale_dec: str = ".") -> float | None:
    """Read one number written as 1.5 · 1,5 · 1,234.5 · 1.234,5 · 1 234,5 · −1,5 (Unicode minus).

    ``dec`` is ``"."``, ``","`` or ``"auto"`` (guess for this one cell). Returns None for text."""
    t = _norm_num(js_str(s))
    if not t:
        return None
    if dec == "auto":
        if _R_ZERO_COMMA.match(t):
            dec = ","
        elif _R_EU_GROUPED.match(t) or (_R_COMMA_DEC.match(t) and not _R_AMBIG_C.match(t)):
            dec = ","
        elif _R_US_GROUPED.match(t) and ("." in t or locale_dec == "."):
            dec = "."
        else:
            dec = locale_dec if _R_AMBIG_C.match(t) else "."
    if dec == ",":
        if _R_EU_GROUPED_E.match(t) and not _R_ZERO_DOT.match(t):
            t = t.replace(".", "")
        t = t.replace(",", ".", 1)
    elif _R_US_GROUPED_E.match(t) and not _R_ZERO_COMMA.match(t):
        t = t.replace(",", "")
    if not _R_FINAL.match(t):
        return None
    n = float(t)
    if n == 0 and re.search(r"[1-9]", t.split("e")[0].split("E")[0]):
        return None  # underflow (1e-400): kept as text, not silently 0 (SHEET-05)
    return n if math.isfinite(n) else None


def is_num_str(v) -> bool:
    return _is_num(v) or (isinstance(v, str) and (num_from(v, ".") is not None or num_from(v, ",") is not None))


def parse_cell(v, dec: str = "auto", *, locale_dec: str = "."):
    """Cell value -> float, text, or None (empty)."""
    if v is None:
        return None
    if _is_num(v):
        try:
            f = float(v)
        except OverflowError:  # an int beyond the double range: JavaScript Infinity -> null (SHEET-04)
            return None
        return f if math.isfinite(f) else None
    if isinstance(v, _dt.datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, _dt.date):
        return v.strftime("%Y-%m-%d 00:00:00")
    s = _trim(js_str(v))
    if s == "":
        return None
    n = num_from(s, dec, locale_dec=locale_dec)
    return s if n is None else n


_D_EU = re.compile(r"^[-+]?\d{1,3}(\.\d{3})+,\d+\Z", _A)
_D_US = re.compile(r"^[-+]?\d{1,3}(,\d{3})+\.\d+\Z", _A)
_D_AMB_C = re.compile(r"^[-+]?\d{1,3},\d{3}\Z", _A)
_D_AMB_D = re.compile(r"^[-+]?\d{1,3}\.\d{3}\Z", _A)
_D_COMMA = re.compile(r"^[-+]?\d*,\d+([eE][-+]?\d+)?\Z", _A)
_D_DOT = re.compile(r"^[-+]?\d*\.\d+([eE][-+]?\d+)?\Z", _A)


def detect_dec(aoa, *, locale_dec: str = ".") -> str:
    """Guess the decimal mark of a whole block of cells (only text cells vote)."""
    comma = dot = amb_c = amb_d = 0
    for r in aoa:
        for v in r:
            if not isinstance(v, str):
                continue
            t = _norm_num(v)
            if _R_ZERO_COMMA.match(t):  # 0,125: a decimal comma (SHEET-01)
                comma += 1
            elif _R_ZERO_DOT.match(t):
                dot += 1
            elif _D_EU.match(t):
                comma += 3
            elif _D_US.match(t):
                dot += 3
            elif _D_AMB_C.match(t):
                amb_c += 1
            elif _D_AMB_D.match(t):
                amb_d += 1
            elif _D_COMMA.match(t):
                comma += 1
            elif _D_DOT.match(t):
                dot += 1
    if comma > dot:
        return ","
    if dot > comma:
        return "."
    if amb_c and not amb_d:
        return locale_dec
    return "."


def transpose_aoa(aoa):
    w = max([0] + [len(r) for r in aoa])
    return [[(r[j] if j < len(r) else "") for r in aoa] for j in range(w)]


def _blank(v) -> bool:
    return v == "" or v is None


def filled(r) -> int:
    return sum(1 for c in r if not _blank(c))


def looks_horizontal(aoa, dec: str, *, locale_dec: str = ".") -> bool:
    """Data laid out in rows? (few rows, many columns, a name in the first cell, numbers after it)"""
    rows = [r for r in aoa if filled(r) > 0]
    R, C = len(rows), max([0] + [len(r) for r in rows])
    if R < 1 or C < 4 or R > 12 or C < 2 * R:
        return False

    def num(v):
        return _is_num(v) or (isinstance(v, str) and _trim(v) != ""
                              and num_from(v, dec, locale_dec=locale_dec) is not None)

    first = [r[0] if r else None for r in rows]
    first = [v for v in first if not _blank(v)]
    rest = [v for r in rows for v in r[1:] if not _blank(v)]
    rest_num = bool(rest) and sum(1 for v in rest if num(v)) >= 0.8 * len(rest)
    if len(first) == R and all(not num(v) for v in first) and rest_num:
        return True
    return R <= 3 and C >= 8 and all(num(v) for r in rows for v in r if v != "")


_PASTE_COMMA = re.compile(r"\d[ ]+[-+\u2212]?\d", _A)


def read_pasted(text: str, transpose="auto", dec: str = "auto", *, locale_dec: str = "."):
    """Read pasted text: split columns, guess the decimal mark, transpose rows if needed.

    Returns ``{"aoa": rows of strings, "dec": "." or ",", "transposed": bool}``."""
    if dec == "auto" and not re.search(r"[\t;]", text) and re.search(r"\d,\d", text, _A) \
            and _PASTE_COMMA.search(text):
        dec = ","
    aoa = text_to_aoa(text, "auto", "." if dec == "auto" else dec)
    if dec == "auto":
        dec = detect_dec(aoa, locale_dec=locale_dec)
        if dec == ",":
            aoa = text_to_aoa(text, "auto", ",")
    tr = looks_horizontal(aoa, dec, locale_dec=locale_dec) if transpose == "auto" else bool(transpose)
    return {"aoa": transpose_aoa(aoa) if tr else aoa, "dec": dec, "transposed": tr}


def col_is_numeric(c: dict) -> bool:
    f = [v for v in c["data"] if not _blank(v)]
    return len(f) > 0 and sum(1 for v in f if _is_num(v)) >= 0.8 * len(f)


def plain_math(t) -> str:
    """``$\\alpha_1$`` -> ``alpha1``: mathtext to plain text."""
    return re.sub(r"\$([^$]*)\$",
                  lambda m: re.sub(r"[_^{}]", "", re.sub(r"\\([a-zA-Z]+)", r"\1", m.group(1))),
                  js_str(t))


def disp_name(c: dict) -> str:
    return _trim(c.get("lname") or "") or c["name"]


# ------------------------------------------------------------------ text -> table
def split_line(line: str, delim: str):
    """Split one line on ``delim`` ("\\t", ",", ";", or "ws" for runs of whitespace); quotes as CSV."""
    if delim == "ws":
        return _WS_RUN.split(_trim(line))
    out, cur, q, i = [], [], False, 0
    while i < len(line):
        c = line[i]
        if q:
            if c == '"':
                if i + 1 < len(line) and line[i + 1] == '"':
                    cur.append('"')
                    i += 1
                else:
                    q = False
            else:
                cur.append(c)
        elif c == '"':
            q = True
        elif c == delim:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    out.append("".join(cur))
    return [_trim(x) for x in out]


def _outside_quotes(text: str) -> str:
    """The characters of ``text`` outside double-quoted fields: a quote opens a field only at its start (after a
    delimiter candidate, a line start or spaces), as in ``split_line``; ``""`` inside a field is a quote."""
    out, q, start, i = [], False, True, 0
    while i < len(text):
        c = text[i]
        if q:
            if c == '"':
                if i + 1 < len(text) and text[i + 1] == '"':
                    i += 1
                else:
                    q = False
        elif c == '"' and start:
            q = True
        else:
            out.append(c)
            if c in "\t;,\n":
                start = True
            elif c != " ":
                start = False
        i += 1
    return "".join(out)


def text_to_aoa(text: str, sep: str = "auto", dec: str = "."):
    """Text -> rows of strings. ``sep``: auto, tab, comma, semicolon, space.

    Auto picks tab, else ``;``, else ``,`` (unless the decimal mark is a comma), else whitespace,
    looking at the first 30 non-empty lines outside double quotes (fix round 3, R44-13: upstream also counts a
    ``;`` inside a quoted field, so ``a,b`` over ``1,"a;<LF>b"`` was split at the semicolon); when no candidate is
    outside quotes, the upstream choice on the whole text is kept. Empty lines are dropped. Lines end at LF or CRLF."""
    if text.startswith("\ufeff"):
        text = text[1:]
    raw = re.split(r"\r?\n", text)
    lines = [ln for ln in raw if _trim(ln) != ""]
    raw_sample = "\n".join(lines[:30])
    delim = {"tab": "\t", "comma": ",", "semicolon": ";", "space": "ws"}.get(sep)
    if not delim:
        pick = lambda smp: "\t" if "\t" in smp else ";" if ";" in smp else \
            "," if (dec != "," and "," in smp) else "ws"
        delim = pick(_outside_quotes(raw_sample))
        if delim == "ws":  # nothing outside quotes (one quoted column such as "1,5"): the upstream choice
            delim = pick(raw_sample)
    if delim != "ws":
        lines = [ln for ln in _join_quoted(raw, delim) if _trim(ln) != ""]
    return [split_line(ln, delim) for ln in lines]


def _open_quote(line: str, delim: str, q: bool) -> bool:
    """True when ``line`` ends inside a quoted field that opened at the start of the field (or was already
    open when the line began), following the quote rules of ``split_line``."""
    fresh, field_start = q, True
    i = 0
    while i < len(line):
        c = line[i]
        if q:
            if c == '"':
                if i + 1 < len(line) and line[i + 1] == '"':
                    i += 1
                else:
                    q = False
        elif c == '"':
            q, fresh = True, field_start
        elif c == delim:
            field_start = True
            i += 1
            continue
        if c not in " \t":
            field_start = False
        i += 1
    return q and fresh


def _join_quoted(raw, delim):
    """Lines -> records: a quoted field may hold line breaks (RFC 4180; review #38 SHEET-02)."""
    out, i = [], 0
    while i < len(raw):
        if _open_quote(raw[i], delim, False):
            j = i + 1
            while j < len(raw) and _open_quote(raw[j], delim, True):
                j += 1
            if j < len(raw):
                out.append("\n".join(raw[i:j + 1]))
                i = j + 1
                continue
        out.append(raw[i])
        i += 1
    return out


_C1_UNDEFINED = frozenset((0x81, 0x8A, 0x8D, 0x8E, 0x8F, 0x90, 0x9A, 0x9D, 0x9E))


def _cp1258_whatwg(b: bytes) -> str:
    # WHATWG windows-1258 maps the bytes cp1258 leaves undefined to the C1 controls of the same value.
    return "".join(chr(x) if x in _C1_UNDEFINED else bytes([x]).decode("cp1258") for x in b)


def decode_text(buf: bytes) -> str:
    """File bytes -> text: UTF-16 by BOM, else UTF-8, else Windows-1258 (Vietnamese) if UTF-8 fails.

    As in the browser, text that is valid UTF-8 but already contains U+FFFD also falls back."""
    b = bytes(buf)
    if b[:2] == b"\xff\xfe":
        return b[2:].decode("utf-16-le", errors="replace")
    if b[:2] == b"\xfe\xff":
        return b[2:].decode("utf-16-be", errors="replace")
    if len(b) >= 4 and len(b) % 2 == 0 and b.count(0) >= len(b) // 3:  # UTF-16 without a byte-order mark (SHEET-03)
        # fix round 3, R44-13: NULs mostly on one side (not all: Δ is 94 03 in UTF-16LE), and the candidate must
        # decode strictly to text without NUL or other control characters than tab, CR and LF
        odd, even = b[1::2].count(0), b[0::2].count(0)
        enc = "utf-16-le" if odd > 2 * even else "utf-16-be" if even > 2 * odd else None
        if enc:
            try:
                t16 = b.decode(enc)
            except UnicodeDecodeError:
                t16 = None
            if t16 is not None and not any((ord(ch) < 32 and ch not in "\t\r\n") or 0x7F <= ord(ch) < 0xA0
                                           or 0xD800 <= ord(ch) < 0xE000 for ch in t16):
                return t16
    t = b.decode("utf-8", errors="replace")
    if t.startswith("\ufeff"):
        t = t[1:]
    return _cp1258_whatwg(b) if "\ufffd" in t else t


def _num_or_numstr(v, dec, locale_dec):
    return _is_num(v) or (isinstance(v, str) and num_from(v, dec, locale_dec=locale_dec) is not None)


def aoa_to_cols(aoa, skip: int = 0, nhdr="auto", dec: str = "auto", *, locale_dec: str = "."):
    """Rows -> worksheet columns. Header rows are Long Name / Units / Comments.

    ``nhdr="auto"`` first drops title lines (one filled cell above a wider row), then counts up to
    three leading rows whose cells are mostly text. The first column becomes X (a text first column
    too, as bar labels, unless its values repeat, then L); other text columns become L, numeric
    columns Y; ``auto_xy`` then finds yEr and repeated X columns.

    Returns ``{"cols": [...], "nhdr": int}``. Raises ValueError when nothing is left."""
    rows = [r for r in aoa[skip:] if r and filled(r) > 0]
    if not rows:
        raise ValueError("No data left after skipping the first lines.")
    width = max(len(r) for r in rows)
    if nhdr == "auto":
        while len(rows) > 2 and width > 1 and filled(rows[0]) <= 1 and filled(rows[1]) > 1:
            rows = rows[1:]
        nhdr = 0
        while nhdr < 3 and nhdr < len(rows) - 1:
            r = rows[nhdr]
            n = filled(r)
            k = sum(1 for v in r if _num_or_numstr(v, dec, locale_dec))
            if n and k / n < 0.5:
                nhdr += 1
            else:
                break
    else:
        nhdr = int(nhdr)
    hdr, body = rows[:nhdr], rows[nhdr:]

    def get(r, i):
        if r < len(hdr) and i < len(hdr[r]) and hdr[r][i] is not None:
            return _trim(js_str(hdr[r][i]))
        return ""

    cols = []
    for i in range(width):
        comment = " ".join(x for x in (get(2 + k, i) for k in range(len(hdr) - 2)) if x) if nhdr >= 3 else ""
        cols.append({"name": col_letter(i), "lname": get(0, i), "units": get(1, i), "comment": comment,
                     "desig": "Y",
                     "data": [parse_cell(r[i] if i < len(r) else None, dec or "auto", locale_dec=locale_dec)
                              for r in body]})
    keep = [c for c in cols if c["lname"] or any(v is not None for v in c["data"])]
    seen_x = False
    for i, c in enumerate(keep):
        c["name"] = col_letter(i)
        num = col_is_numeric(c)
        if i == 0 and not num:
            vals = [v for v in c["data"] if v is not None]
            repeated = len(set(vals)) < len(vals) / 3
            if not repeated and any(col_is_numeric(o) for o in keep[1:]):
                c["desig"] = "X"
                seen_x = True
            else:
                c["desig"] = "L"
        elif not num:
            c["desig"] = "L"
        elif not seen_x:
            c["desig"] = "X"
            seen_x = True
    auto_xy(keep)
    return {"cols": keep, "nhdr": nhdr}


_ERR_NAME = re.compile(r"^[" + re.escape(_JS_WS) + r"]*(sd|s\.d\.|std|stdev|se|sem|s\.e\.|err|error|±|\+/-)\b",
                       re.I | _A)
_X_NAME = re.compile(r"^x[" + re.escape(_JS_WS) + r"]*[_-]?[" + re.escape(_JS_WS) + r"]*\d*\Z", _A)


def auto_xy(cols) -> None:
    """In place: a numeric Y column named SD/SE/err… right after a Y becomes yEr; for X1 Y1 X2 Y2…
    data, numeric columns with the first X's long name and units (or named x, x1, x_2…) become X
    when a non-X numeric column follows them."""
    for i, c in enumerate(cols):
        if i and c["desig"] == "Y" and col_is_numeric(c) and cols[i - 1]["desig"] in ("Y", "yEr") \
                and _ERR_NAME.search(js_str(c.get("lname") or "") + " "):
            c["desig"] = "yEr"
    fx = next((c for c in cols if c["desig"] == "X" and col_is_numeric(c)), None)
    if fx is None:
        return

    def norm(s):
        return _trim(js_str(s or "")).lower()

    key, unit = norm(fx.get("lname")), norm(fx.get("units"))

    def is_x_name(s):
        return bool(_X_NAME.match(norm(s)))

    cand = [c for c in cols if c is not fx and col_is_numeric(c) and c["desig"] == "Y" and
            ((key and norm(c.get("lname")) == key and norm(c.get("units")) == unit)
             or (is_x_name(fx.get("lname")) and is_x_name(c.get("lname"))))]
    cand_ids = {id(c) for c in cand}
    for c in cand:
        i = next(k for k, o in enumerate(cols) if o is c)
        if i + 1 < len(cols) and col_is_numeric(cols[i + 1]) and id(cols[i + 1]) not in cand_ids:
            c["desig"] = "X"


def x_groups(book: dict):
    """Group number (as text) shown on column headers when a workbook has several X columns."""
    cols = book["cols"]
    if sum(1 for c in cols if c["desig"] == "X") < 2:
        return ["" for _ in cols]
    g, out = 0, []
    for c in cols:
        if c["desig"] == "X":
            g += 1
        out.append(str(g) if g and c["desig"] in ("X", "Y", "yEr") else "")
    return out


def xy_pairs(book: dict, pattern: str, selected=()) -> None:
    """In place: set designations by a repeating pattern such as "X,Y", "X,Y,yEr" or "X,Y*"
    (one shared X, then all Y). Without a selection of two or more columns, the numeric columns."""
    idx = list(selected)
    if len(idx) < 2:
        idx = [i for i, c in enumerate(book["cols"]) if col_is_numeric(c)]
    pat = pattern.split(",")
    for k, j in enumerate(idx):
        book["cols"][j]["desig"] = ("Y" if k else "X") if pattern == "X,Y*" else pat[k % len(pat)]


def series_from_selection(book: dict, sel, kind: str):
    """Series from selected column indices: X = nearest X column to the left (else the first X),
    yerr = the column just right when it is yEr. Table kinds (box, histogram, pca, heatmap) take
    numeric X columns too and have no x. Without a selection, every Y column."""
    cols = book["cols"]
    table = kind in TABLE_KINDS
    idx = list(sel) if len(sel) else [i for i, c in enumerate(cols)
                                      if c["desig"] == "Y" or (table and c["desig"] == "X" and col_is_numeric(c))]
    if not len(sel) and not idx:
        idx = [i for i, c in enumerate(cols) if col_is_numeric(c)][1:]
    out = []
    for i in idx:
        c = cols[i] if 0 <= i < len(cols) else None
        if not c or (c["desig"] == "X" and not table) or c["desig"] in ("L", "N", "yEr"):
            continue
        x = None
        for k in range(i - 1, -1, -1):
            if cols[k]["desig"] == "X":
                x = cols[k]["name"]
                break
        if not x:
            fx = next((cc for cc in cols if cc["desig"] == "X"), None)
            x = fx["name"] if fx else None
        nx = cols[i + 1] if i + 1 < len(cols) else None
        out.append({"x": None if table else x, "y": c["name"],
                    "yerr": nx["name"] if nx and nx["desig"] == "yEr" else None})
    return out


def label_col(book: dict):
    c = next((c for c in book["cols"] if c["desig"] == "L"), None)
    return c["name"] if c else None


def looks_long(book: dict) -> bool:
    """Long (tidy) table? One label column with repeated groups, one X, at least one Y."""
    cols = book["cols"]
    L = [c for c in cols if c["desig"] == "L"]
    Y = [c for c in cols if c["desig"] == "Y"]
    X = [c for c in cols if c["desig"] == "X"]
    if len(L) != 1 or len(X) != 1 or len(Y) < 1:
        return False
    vals = {v for v in L[0]["data"] if v is not None}
    return 1 < len(vals) < len(L[0]["data"]) / 3


# ------------------------------------------------------------------ palettes (app.js PALETTE_DEFS)
PALETTE_DEFS = [
    {"id": "paper", "colors": ["#FF7FC6", "#FC9898", "#F8BF92", "#F4D897", "#82D0FF", "#8E9CFF", "#BC75FF", "#7FD3A8"]},
    {"id": "npg", "colors": ["#E64B35", "#4DBBD5", "#00A087", "#3C5488", "#F39B7F", "#8491B4", "#91D1C2", "#DC0000"]},
    {"id": "npg_soft", "colors": ["#F0937F", "#94D6E6", "#66C6B7", "#8A98B8", "#F8C3B2", "#B5BDD2", "#BDE3DA", "#EA6666"]},
    {"id": "okabe", "colors": ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#F0E442", "#000000"]},
    {"id": "tol_light", "colors": ["#77AADD", "#EE8866", "#EEDD88", "#FFAABB", "#99DDFF", "#44BB99", "#BBCC33", "#AAAA00"]},
    {"id": "tol_muted", "colors": ["#CC6677", "#332288", "#DDCC77", "#117733", "#88CCEE", "#882255", "#44AA99", "#999933"]},
    {"id": "aaas", "colors": ["#3B4992", "#EE0000", "#008B45", "#631879", "#008280", "#BB0021", "#5F559B", "#A20056"]},
    {"id": "seq_warm", "seq": True, "colors": ["#FFD8A8", "#FDB48C", "#F9917E", "#EE6F7B", "#D6527F", "#A83C82"]},
    {"id": "seq_blue", "seq": True, "colors": ["#C6DBEF", "#9ECAE1", "#6BAED6", "#4292C6", "#2171B5", "#08519C"]},
    {"id": "seq_green", "seq": True, "colors": ["#C7E9C0", "#A1D99B", "#74C476", "#41AB5D", "#238B45", "#005A32"]},
    {"id": "seq_purple", "seq": True, "colors": ["#DADAEB", "#BCBDDC", "#9E9AC8", "#807DBA", "#6A51A3", "#4A1486"]},
    {"id": "viridis", "seq": True, "colors": ["#440154", "#443983", "#31688E", "#21918C", "#35B779", "#90D743", "#FDE725"]},
    {"id": "bold", "colors": ["#000000", "#E41A1C", "#377EB8", "#4DAF4A", "#984EA3", "#FF7F00", "#A65628", "#F781BF"]},
    {"id": "gray", "colors": ["#222222", "#777777", "#AAAAAA", "#555555", "#CCCCCC", "#333333"]},
]
_PAL = {p["id"]: p for p in PALETTE_DEFS}


def _js_round(x: float) -> int:
    return math.floor(x + 0.5)


def hex_mix(a: str, b: str, t: float) -> str:
    pa = [int(h, 16) for h in re.findall(r"\w\w", a, _A)]
    pb = [int(h, 16) for h in re.findall(r"\w\w", b, _A)]
    return "#" + "".join(format(_js_round(v + (pb[i] - v) * t), "02x") for i, v in enumerate(pa)).upper()


def pal_colors(pid: str, n: int | None = None):
    """n colours of a palette; sequential palettes are interpolated, others repeat."""
    p = _PAL.get(pid, _PAL["paper"])
    c = p["colors"]
    n = max(1, n or len(c))
    if not p.get("seq"):
        return [c[i % len(c)] for i in range(n)]
    if n == 1:
        return [c[len(c) // 2]]
    out = []
    for i in range(n):
        f = i / (n - 1) * (len(c) - 1)
        k = min(len(c) - 2, math.floor(f))
        out.append(hex_mix(c[k], c[k + 1], f - k))
    return out


# ------------------------------------------------------------------ the UI handlers, without the UI
def import_text(text: str, sep: str = "auto", dec: str = "auto", skip: int = 0, nhdr="auto",
                transpose: bool = False, *, locale_dec: str = "."):
    """What the Import dialog does with a text file (``importDialog`` -> ``parse``).

    Returns ``{"cols": [...], "nhdr": int, "dec": str}``."""
    aoa = text_to_aoa(text, sep, "." if dec == "auto" else dec)
    if dec == "auto":
        dec = detect_dec(aoa, locale_dec=locale_dec)
        if dec == ",":
            aoa = text_to_aoa(text, sep, ",")
    if transpose:
        aoa = transpose_aoa(aoa[int(skip or 0):])
    res = aoa_to_cols(aoa, 0 if transpose else int(skip or 0), nhdr, dec, locale_dec=locale_dec)
    res["dec"] = dec
    return res


def book_from_paste(text: str, transpose="auto", *, name: str = "Pasted", book_id: str = "b1",
                    locale_dec: str = "."):
    """A new workbook from pasted text (``pasteNewBook``), ready for SCIPLOT-STUDIO-01 ``set_book``.

    Returns ``{"book": {id, name, cols}, "dec": str, "transposed": bool}``."""
    p = read_pasted(text, transpose, locale_dec=locale_dec)
    cols = aoa_to_cols(p["aoa"], dec=p["dec"], locale_dec=locale_dec)["cols"]
    return {"book": {"id": book_id, "name": name, "cols": cols}, "dec": p["dec"], "transposed": p["transposed"]}


def paste_into_book(book: dict, text: str, row: int = 0, col: int = 0, transpose="auto", *,
                    locale_dec: str = "."):
    """In place: paste text into a workbook at (row, col) (``sheetPaste``). Missing columns are
    added as Y. Pasting at row 0 into empty columns, a first row of names goes to Long Name.

    Returns ``{"rows": int, "cols": int, "dec": str, "transposed": bool}``."""
    p = read_pasted(text, transpose, locale_dec=locale_dec)
    aoa, dec = p["aoa"], p["dec"]
    if not aoa:
        return {"rows": 0, "cols": 0, "dec": dec, "transposed": p["transposed"]}
    r0, c0 = row, col
    cols = book["cols"]
    hdr_row = len(aoa) > 1 and all(v == "" or not is_num_str(v) for v in aoa[0]) and \
        any(any(is_num_str(v) for v in r) for r in aoa[1:])
    empty_target = all(c0 + j >= len(cols) or not any(not _blank(v) for v in cols[c0 + j]["data"])
                       for j in range(len(aoa[0])))
    if r0 == 0 and hdr_row and empty_target:
        r0 = -1
    for i, line in enumerate(aoa):
        for j, v in enumerate(line):
            c = c0 + j
            while len(cols) <= c:
                cols.append({"name": next_col_name(book), "lname": "", "units": "", "comment": "",
                             "desig": "Y", "data": []})
            target, r = cols[c], r0 + i
            if r < 0:
                target[("lname", "units", "comment")[-1 - r]] = js_str(v)
            else:
                while len(target["data"]) <= r:
                    target["data"].append(None)
                target["data"][r] = parse_cell(v, dec, locale_dec=locale_dec)
    return {"rows": len(aoa), "cols": max(len(r) for r in aoa), "dec": dec, "transposed": p["transposed"]}
