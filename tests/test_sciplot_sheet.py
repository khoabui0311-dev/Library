"""SCIPLOT-SHEET-01: the Python port of SciPlot Studio's worksheet input (``docs/app.js``).

Two kinds of test:

* parity: the original JavaScript is read from ``sources/`` (between the "workbook helpers" and
  "menus & toolbar" banners), run in Node with ``navigator.language`` set to en-US (LOCALE_DEC ".")
  or vi-VN (","), and compared with the port on thousands of generated inputs;
* behaviour: what a user pastes or opens, with the expected table written out by hand.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "components" / "plotting"))
import sciplot_sheet as sh  # noqa: E402

APP_JS = ROOT / "sources" / "phong-sciplot" / "original" / "sciplot" / "docs" / "app.js"
NODE = shutil.which("node")

HARNESS = r"""
import fs from "node:fs";
const src = fs.readFileSync(process.argv[2], "utf8");
const a = src.indexOf("/* ================================================================== workbook helpers */");
const b = src.indexOf("/* ================================================================== menus & toolbar */");
if (a < 0 || b < 0) throw new Error("banners not found");
const body = src.slice(a, b);
const names = ["colLetter","numFrom","isNumStr","parseCell","detectDec","transposeAoa","looksHorizontal",
  "readPasted","colIsNumeric","plainMath","dispName","filled","splitLine","textToAoa","decodeText",
  "aoaToCols","autoXY","xGroups","seriesFromSelection","labelCol","looksLong","hexMix","palColors",
  "uniqueName","nextColName","LOCALE_DEC"];
const make = lang => new Function("navigator", "I18", "window", '"use strict";' + body + "\nreturn {" + names.join(",") + "};")(
  { language: lang }, s => s, {});
const M = { ".": make("en-US"), ",": make("vi-VN") };
const cases = JSON.parse(fs.readFileSync(0, "utf8"));
const out = cases.map(([fn, loc, args]) => {
  const m = M[loc];
  try {
    switch (fn) {
      case "locale": return { v: m.LOCALE_DEC };
      case "str": return { v: String(args[0]) };
      case "numFrom": return { v: m.numFrom(...args) };
      case "isNumStr": return { v: m.isNumStr(...args) };
      case "parseCell": return { v: m.parseCell(...args) };
      case "detectDec": return { v: m.detectDec(...args) };
      case "looksHorizontal": return { v: m.looksHorizontal(...args) };
      case "readPasted": return { v: m.readPasted(args[0], { transpose: args[1], dec: args[2] }) };
      case "splitLine": return { v: m.splitLine(...args) };
      case "textToAoa": return { v: m.textToAoa(...args) };
      case "decodeText": return { v: m.decodeText(new Uint8Array(args[0]).buffer) };
      case "aoaToCols": return { v: m.aoaToCols(args[0], { skip: args[1], nhdr: args[2], dec: args[3] }) };
      case "bookFromPaste": {           // pasteNewBook without the UI
        const p = m.readPasted(args[0], { transpose: args[1] });
        return { v: { cols: m.aoaToCols(p.aoa, { dec: p.dec }).cols, dec: p.dec, transposed: p.transposed } };
      }
      case "importText": {              // importDialog's parse() for a text file
        const [text, sep, dec0, skip, nhdr, tr] = args;
        let aoa = m.textToAoa(text, sep, dec0 === "auto" ? "." : dec0); let dec = dec0;
        if (dec === "auto") { dec = m.detectDec(aoa); if (dec === ",") aoa = m.textToAoa(text, sep, ","); }
        if (tr) aoa = m.transposeAoa(aoa.slice(+skip || 0));
        const r = m.aoaToCols(aoa, { skip: tr ? 0 : (+skip || 0), nhdr, dec }); r.dec = dec; return { v: r };
      }
      case "seriesFromSelection": return { v: m.seriesFromSelection(...args) };
      case "xGroups": return { v: m.xGroups(...args) };
      case "looksLong": return { v: m.looksLong(...args) };
      case "labelCol": return { v: m.labelCol(...args) };
      case "palColors": return { v: m.palColors(...args) };
      case "hexMix": return { v: m.hexMix(...args) };
      case "plainMath": return { v: m.plainMath(...args) };
      case "colLetter": return { v: m.colLetter(...args) };
      case "colIsNumeric": return { v: m.colIsNumeric(...args) };
      default: return { e: "unknown " + fn };
    }
  } catch (e) { return { e: String(e.message) }; }
});
process.stdout.write(JSON.stringify(out));
"""


def _py(fn, loc, args):
    L = {"locale_dec": loc}
    try:
        if fn == "locale":
            v = loc
        elif fn == "str":
            v = sh.js_str(args[0])
        elif fn == "numFrom":
            v = sh.num_from(*args, **L)
        elif fn == "isNumStr":
            v = sh.is_num_str(*args)
        elif fn == "parseCell":
            v = sh.parse_cell(*args, **L)
        elif fn == "detectDec":
            v = sh.detect_dec(*args, **L)
        elif fn == "looksHorizontal":
            v = sh.looks_horizontal(*args, **L)
        elif fn == "readPasted":
            v = sh.read_pasted(args[0], args[1], args[2], **L)
        elif fn == "splitLine":
            v = sh.split_line(*args)
        elif fn == "textToAoa":
            v = sh.text_to_aoa(*args)
        elif fn == "decodeText":
            v = sh.decode_text(bytes(args[0]))
        elif fn == "aoaToCols":
            v = sh.aoa_to_cols(args[0], args[1], args[2], args[3], **L)
        elif fn == "bookFromPaste":
            r = sh.book_from_paste(args[0], args[1], **L)
            v = {"cols": r["book"]["cols"], "dec": r["dec"], "transposed": r["transposed"]}
        elif fn == "importText":
            text, sep, dec, skip, nhdr, tr = args
            v = sh.import_text(text, sep, dec, skip, nhdr, tr, **L)
        elif fn == "seriesFromSelection":
            v = sh.series_from_selection(*args)
        elif fn == "xGroups":
            v = sh.x_groups(*args)
        elif fn == "looksLong":
            v = sh.looks_long(*args)
        elif fn == "labelCol":
            v = sh.label_col(*args)
        elif fn == "palColors":
            v = sh.pal_colors(*args)
        elif fn == "hexMix":
            v = sh.hex_mix(*args)
        elif fn == "plainMath":
            v = sh.plain_math(*args)
        elif fn == "colLetter":
            v = sh.col_letter(*args)
        elif fn == "colIsNumeric":
            v = sh.col_is_numeric(*args)
        else:
            raise AssertionError(fn)
        return {"v": json.loads(json.dumps(v))}
    except ValueError as e:
        return {"e": str(e)}


def _same(a, b):
    """Equal after JSON, with error messages compared only by presence."""
    if "e" in a or "e" in b:
        return ("e" in a) == ("e" in b)
    return a == b


def _run_js(cases):
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        h = Path(d) / "harness.mjs"
        h.write_text(HARNESS, encoding="utf-8")
        p = subprocess.run([NODE, str(h), str(APP_JS)], input=json.dumps(cases), capture_output=True,
                           text=True, timeout=300)
    assert p.returncode == 0, p.stderr[-2000:]
    return json.loads(p.stdout)


def run_parity(cases, py=None, max_excused=0.05):
    """py: the port's evaluation (default _py; a deliberately broken one in test_r44_17_*)."""
    if NODE is None:
        pytest.skip("node not installed")
    py = py or _py
    js = _run_js(cases)
    bad, cand = [], []
    for c, j in zip(cases, js):
        out = py(*c)
        if not _same(out, j):
            if _deviation_input(c):
                cand.append((c, j, out))
                continue
            bad.append((c, j, out))
    # fix round 3, R44-17: a match of a deviation pattern is not enough. A cell operation (one value in, one
    # value out) is excused only for the value the deviation predicts; any other operation only when the case
    # with its deviating tokens replaced by a neutral number gives the same result in both implementations, so
    # an unrelated mismatch beside a genuine exception still fails
    multi = [(c, j, out) for c, j, out in cand if c[0] not in _CELL_OPS]
    for c, j, out in cand:
        if c[0] in _CELL_OPS and not _cell_deviation_expected(c, j, out):
            bad.append((c, j, out))
    if multi:
        neutral = [_neutralize(c) for c, _, _ in multi]
        for (c, j, out), nc, nj in zip(multi, neutral, _run_js(neutral)):
            if nc == c or not _same(py(*nc), nj):
                bad.append((c, j, out))
    assert not bad, f"{len(bad)} of {len(cases)} differ; first: {bad[:3]}"
    assert len(cand) <= max_excused * len(cases), len(cand)          # the deviations stay a small, named class
    return js


_SP = "[\u00a0\u202f\u2009' ]"
# SHEET-01: a zero integer part, a mark and exactly three digits, as a whole number token (0,125 · -0.500 · 0 ,125);
# a comma may border it (it can be the delimiter), a letter, digit or dot may not (0.125abc is text)
_DEV_ZERO = re.compile(r"(?<![\w.])[-+\u2212\u2013]?0+" + _SP + r"*[.,]\d{3}(?![\w.])")
# SHEET-05: an exponent that underflows to zero with a non-zero mantissa, as a whole number token
_DEV_EXP = re.compile(r"(?<![\w.])[-+\u2212\u2013]?(\d*[.,]?\d*)[eE]([-+\u2212]?\d+)(?![\w.])")
_CELL_OPS = ("numFrom", "isNumStr", "parseCell")


def _underflows(tok):
    m = _DEV_EXP.fullmatch(tok)
    if not m or not re.search(r"[1-9]", m.group(1)):
        return False
    try:
        return float(m.group(1).replace(",", ".") + "e" + m.group(2).replace("\u2212", "-")) == 0.0
    except ValueError:
        return False


def _dev_tokens(text):
    """the tokens of the documented deviations in one string"""
    toks = [m.group(0) for m in _DEV_ZERO.finditer(text)]
    toks += [m.group(0) for m in _DEV_EXP.finditer(text) if _underflows(m.group(0))]
    return toks


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def _deviation_input(case):
    """Inputs of the documented deviations from upstream (module docstring, review #38): a zero integer part
    before a mark and three digits (SHEET-01), an underflowing exponent (SHEET-05). They are asserted
    separately in test_review38_*. Numbers may hold group spaces (0,63 1): looked at with those removed too."""
    for t in _strings(case[2]):
        if _dev_tokens(t) or _dev_tokens(re.sub(_SP, "", t)):
            return True
    return False


def _cell_deviation_expected(case, js, py):
    """a one-cell operation: the port's value is the one its deviation predicts"""
    fn, _, args = case
    cell = re.sub(_SP, "", args[0]) if isinstance(args[0], str) else args[0]
    if not isinstance(cell, str):
        return False
    pv, jv = py.get("v"), js.get("v")
    if _underflows(cell.strip()):               # stays text / not a number; upstream reads 0
        return {"numFrom": pv is None, "isNumStr": pv is False, "parseCell": pv == args[0]}[fn] and jv in (0, True, 0.0)
    if _DEV_ZERO.fullmatch(cell.strip()):       # never a thousands group: upstream's |v| is 1000 x the port's, or
        if fn == "isNumStr":                     # the port has no number where the mark must be a group (dec '.')
            return False                         # the deviation does not change whether it is a number
        if not isinstance(jv, (int, float)) or isinstance(jv, bool):
            return False
        if pv is None:
            return fn == "numFrom" and args[1] == "." and "," in cell and float(jv).is_integer()
        return isinstance(pv, (int, float)) and abs(abs(jv) - 1000 * abs(pv)) <= 1e-9 * abs(jv)
    return False


def _neutralize(case):
    """the case with each deviating token replaced by 7 (also inside group-spaced numbers)"""
    def sub(t):
        for tok in sorted(set(_dev_tokens(t)), key=len, reverse=True):
            t = t.replace(tok, "7")
        if _dev_tokens(re.sub(_SP, "", t)):
            t = re.sub(_SP, "", t)
            for tok in sorted(set(_dev_tokens(t)), key=len, reverse=True):
                t = t.replace(tok, "7")
        return t

    def walk(x):
        return sub(x) if isinstance(x, str) else [walk(v) for v in x] if isinstance(x, list) else x
    return [case[0], case[1], walk(case[2])]


# ------------------------------------------------------------------ generated inputs
NUM_ALPHABET = list("0123456789") * 3 + list(".,.,") + [" ", "\u00a0", "\u202f", "\u2009", "'", "-", "+",
                                                           "\u2212", "\u2013", "e", "E", "a", "x", "\t", "\u0661", "\uff15"]


def _rand_num(rng):
    k = rng.random()
    if k < 0.45:
        return "".join(rng.choice(NUM_ALPHABET) for _ in range(rng.randint(1, 10)))
    v = rng.uniform(-1e5, 1e5) * 10 ** rng.randint(-6, 3)
    s = rng.choice([f"{v:.3f}", f"{v:,.2f}", f"{v:.4g}", f"{v:.2e}", str(int(v)), f"{int(v):,}"])
    if rng.random() < 0.4:   # European form: swap marks
        s = s.replace(",", "\0").replace(".", ",").replace("\0", rng.choice([".", " ", "\u00a0", "'"]))
    if rng.random() < 0.1:
        s = s.replace("-", "\u2212")
    return s


def _rand_cell(rng):
    k = rng.random()
    if k < 0.6:
        return _rand_num(rng)
    if k < 0.7:
        return ""
    if k < 0.8:
        return rng.choice(["Time", "I", "SD", "sem", "± err", "x", "x1", "X_2", "Temperature", "s", "mA",
                           "group A", "B", "1,234", "1.234", "n/a", "s.d.", "+/- x", "stdev"])
    if k < 0.9:
        return rng.choice([None, 0, 1.5, -2, 1e21, 1e-7, 123456789.0, 3])
    return rng.choice(["A", "B", "C"])


def _rand_aoa(rng):
    w = rng.randint(1, 7)
    return [[_rand_cell(rng) for _ in range(rng.randint(0, w))] for _ in range(rng.randint(0, 9))]


def _rand_text(rng):
    sep = rng.choice(["\t", ";", ",", " ", "  ", "\t"])
    rows = []
    hdr = rng.random() < 0.6
    ncol = rng.randint(1, 6)
    if hdr:
        rows.append([rng.choice(["Time", "x", "y", "SD", "Temperature", "I", "E vs RHE"]) for _ in range(ncol)])
        if rng.random() < 0.4:
            rows.append([rng.choice(["s", "mA", "V", ""]) for _ in range(ncol)])
    for _ in range(rng.randint(0, 10)):
        r = [_rand_num(rng) if rng.random() < 0.85 else rng.choice(["", "n/a", '"1,5"', 'a "q" b']) for _ in range(ncol)]
        rows.append(r)
    eol = rng.choice(["\n", "\r\n"])
    t = eol.join(sep.join(r) for r in rows)
    if rng.random() < 0.1:
        t = "\ufeff" + t
    if rng.random() < 0.15:
        t = "Title line" + eol + eol + t
    return t


def _cases(seed=12, n=600):
    rng = random.Random(seed)
    cs = []
    for loc in (".", ","):
        cs.append(["locale", loc, []])
        for _ in range(n):
            s = _rand_num(rng)
            for dec in (".", ",", "auto"):
                cs.append(["numFrom", loc, [s, dec]])
            cs.append(["parseCell", loc, [s, "auto"]])
            cs.append(["isNumStr", loc, [s]])
        for _ in range(n // 2):
            aoa = _rand_aoa(rng)
            cs.append(["detectDec", loc, [aoa]])
            cs.append(["looksHorizontal", loc, [aoa, rng.choice([".", ","])]])
            cs.append(["aoaToCols", loc, [aoa, rng.choice([0, 0, 1]), rng.choice(["auto", "auto", 0, 1, 2, 3]),
                                          rng.choice(["auto", ".", ","])]])
            t = _rand_text(rng)
            cs.append(["readPasted", loc, [t, rng.choice(["auto", True, False]), rng.choice(["auto", ".", ","])]])
            cs.append(["textToAoa", loc, [t, rng.choice(["auto", "tab", "comma", "semicolon", "space"]),
                                          rng.choice([".", ","])]])
            cs.append(["bookFromPaste", loc, [t, rng.choice(["auto", True, False])]])
            cs.append(["importText", loc, [t, rng.choice(["auto", "tab", "comma"]), rng.choice(["auto", ".", ","]),
                                           rng.choice([0, 1]), rng.choice(["auto", 0, 1, 2]), rng.random() < 0.2]])
    # wide rows: horizontal data
    for loc in (".", ","):
        for _ in range(150):
            R = rng.randint(1, 4)
            C = rng.randint(3, 12)
            rows = [([rng.choice(["Sample", "A", "B", "1.5"])] if rng.random() < 0.7 else [])
                    + [_rand_num(rng) for _ in range(C)] for _ in range(R)]
            t = "\n".join(rng.choice(["\t", " ", ";"]).join(r) for r in rows)
            cs.append(["readPasted", loc, [t, "auto", "auto"]])
            cs.append(["bookFromPaste", loc, [t, "auto"]])
    for _ in range(300):
        line = "".join(rng.choice(['"', ",", "a", "b", " ", "\t", ";", "1", "\u00a0", "\u3000"])
                       for _ in range(rng.randint(0, 14)))
        cs.append(["splitLine", ".", [line, rng.choice([",", ";", "\t", "ws"])]])
    for x in [0, -0.0, 1.5, 2.0, 1e21, 1e-7, 123e-9, 1e-6, -3.25e25, 1e20, 0.1 + 0.2, 5e-324, 1.7976931348623157e308,
              123456789012345680000.0, True, False, None, "x"]:
        cs.append(["str", ".", [x]])
    return cs


def test_parity_with_original_javascript():
    cs = _cases()
    js = run_parity(cs)
    assert js[0] == {"v": "."} and any(c == ["locale", ",", []] and j == {"v": ","} for c, j in zip(cs, js))
    assert len(cs) > 5000


def test_parity_second_seed():
    run_parity(_cases(seed=99, n=300))


def test_parity_decode_text_every_byte_and_boms():
    rng = random.Random(3)
    cs = [["decodeText", ".", [[b]]] for b in range(256)]
    cs.append(["decodeText", ".", [list(range(256))]])
    for s in ["Thời gian;Dòng điện\n1,5;2", "x\ty\n1\t2", "", "\ufeffa,b"]:
        for enc in ["utf-8", "utf-8-sig", "utf-16", "utf-16-be", "cp1258"]:
            try:
                raw = s.encode(enc)
            except UnicodeEncodeError:
                continue
            if enc == "utf-16-be":
                raw = b"\xfe\xff" + raw
            cs.append(["decodeText", ".", [list(raw)]])
    for _ in range(200):
        cs.append(["decodeText", ".", [[rng.randrange(256) for _ in range(rng.randint(0, 12))]]])
    cs.append(["decodeText", ".", [[0xFF, 0xFE, 0x41]]])          # odd UTF-16 length
    cs.append(["decodeText", ".", [[0xFF, 0xFE, 0x00, 0xD8, 0x41, 0x00]]])  # lone surrogate
    cs.append(["decodeText", ".", [list("abc\ufffd".encode())]])  # valid UTF-8 with U+FFFD
    run_parity(cs)


def _book(spec):
    return {"id": "b1", "name": "B", "cols": [
        {"name": sh.col_letter(i), "lname": ln, "units": "", "comment": "", "desig": d,
         "data": data} for i, (d, ln, data) in enumerate(spec)]}


def test_parity_selection_palettes_and_names():
    rng = random.Random(5)
    cs = []
    for _ in range(300):
        spec = []
        for _ in range(rng.randint(0, 7)):
            d = rng.choice(["X", "Y", "Y", "yEr", "L", "N"])
            data = rng.choice([[1.0, 2.0, 3.0], ["a", "b", "a"], [None, 1.0], ["a", "a", "a", "b", "b", "b", "a"], []])
            spec.append((d, rng.choice(["", "T"]), data))
        b = _book(spec)
        n = len(b["cols"])
        sel = rng.sample(range(n + 1), rng.randint(0, min(3, n + 1))) if rng.random() < 0.5 else []
        kind = rng.choice(["line", "scatter", "box", "heatmap", "pca", "column"])
        cs += [["seriesFromSelection", ".", [b, sel, kind]], ["xGroups", ".", [b]], ["looksLong", ".", [b]],
               ["labelCol", ".", [b]]]
        for c in b["cols"]:
            cs.append(["colIsNumeric", ".", [c]])
    for p in [d["id"] for d in sh.PALETTE_DEFS] + ["nope"]:
        for n in [None, 0, 1, 2, 3, 7, 12]:
            cs.append(["palColors", ".", [p, n]])
    for _ in range(50):
        cs.append(["hexMix", ".", ["#%06X" % rng.randrange(1 << 24), "#%06x" % rng.randrange(1 << 24), rng.random()]])
    cs.append(["hexMix", ".", ["#000000", "#010101", 0.5]])        # rounding of .5
    for t in ["$\\alpha_1$ (mA cm$^{-2}$)", "plain", "$x$ and $y_{2}$", "$$", "a$b", 3]:
        cs.append(["plainMath", ".", [t]])
    for i in [0, 1, 25, 26, 27, 51, 52, 701, 702, 18277]:
        cs.append(["colLetter", ".", [i]])
    run_parity(cs)


def test_source_is_the_pinned_upstream_file():
    meta = json.loads((ROOT / "sources" / "phong-sciplot" / "SOURCE.json").read_text(encoding="utf-8"))
    files = {f["local_path"]: f for f in meta["files"]} if "files" in meta else {}
    entry = files.get("sources/phong-sciplot/original/sciplot/docs/app.js")
    assert entry is not None
    raw = APP_JS.read_bytes()
    blob = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
    assert blob == entry["git_blob_sha"]


# ------------------------------------------------------------------ behaviour
def test_numbers_in_many_regional_forms():
    f = sh.num_from
    assert f("1.5") == 1.5 and f("1,5") == 1.5 and f("-1,5") == -1.5
    assert f("\u22121,5") == -1.5 and f("\u20132.5") == -2.5
    assert f("1,234.5") == 1234.5 and f("1.234,5") == 1234.5
    assert f("1 234,5") == 1234.5 and f("1\u00a0234,5") == 1234.5 and f("1'234.5") == 1234.5
    assert f("1.2e-3") == 1.2e-3 and f("1,2e-3", ",") == 1.2e-3
    # upstream quirk: a single cell guess does not know exponents after a decimal comma, but the
    # block guess does, so pasted columns of such numbers still read
    assert f("1,2e-3") is None and sh.read_pasted("1,2e-3\t2,5e-3")["dec"] == ","
    assert f("12.") == 12.0 and f(".5") == 0.5 and f(",5") == 0.5
    # the ambiguous case follows the locale
    assert f("1,234") == 1234.0 and f("1,234", locale_dec=",") == 1.234
    # text and overflow are not numbers
    for s in ["", "abc", "1.2.3", "1,2,3", "1e999", "--1", "1-2", "0x10", "inf", "nan", "١٢"]:
        assert f(s) is None, s
    # an explicit mark overrides the guess
    assert f("1.234", ",") == 1234.0 and f("1,234", ".") == 1234.0 and f("1,5", ".") is None


def test_parse_cell_types():
    assert sh.parse_cell(None) is None and sh.parse_cell("  ") is None
    assert sh.parse_cell(3) == 3.0 and isinstance(sh.parse_cell(3), float)
    assert sh.parse_cell(float("nan")) is None and sh.parse_cell(float("inf")) is None
    assert sh.parse_cell(" 2,5 ") == 2.5 and sh.parse_cell(" n/a ") == "n/a"
    assert sh.parse_cell(True) == "true"
    assert sh.parse_cell(dt.datetime(2026, 3, 4, 5, 6, 7)) == "2026-03-04 05:06:07"


def test_detect_dec_votes():
    assert sh.detect_dec([["1,5", "2,25"], ["x", 3.5]]) == ","
    assert sh.detect_dec([["1.5", "2,25", "3.25"]]) == "."
    assert sh.detect_dec([["1.234,5"], ["1.5"], ["2.5"]]) == ","          # grouped counts 3
    assert sh.detect_dec([["1,234"]]) == "." and sh.detect_dec([["1,234"]], locale_dec=",") == ","
    assert sh.detect_dec([["1,234", "1.234"]], locale_dec=",") == "."
    assert sh.detect_dec([]) == "."


def test_paste_from_vietnamese_excel():
    text = "Thời gian (s)\tDòng điện (mA)\tSD\r\n0\t1,25\t0,1\r\n1\t2,5\t0,2\r\n2\t3,75\t0,1\r\n"
    r = sh.book_from_paste(text)
    assert r["dec"] == "," and not r["transposed"]
    cols = r["book"]["cols"]
    assert [c["desig"] for c in cols] == ["X", "Y", "yEr"]
    assert [c["lname"] for c in cols] == ["Thời gian (s)", "Dòng điện (mA)", "SD"]
    assert cols[1]["data"] == [1.25, 2.5, 3.75] and cols[2]["data"] == [0.1, 0.2, 0.1]
    assert sh.series_from_selection(r["book"], [], "line") == [{"x": "A", "y": "B", "yerr": "C"}]


def test_space_separated_decimal_comma():
    r = sh.read_pasted("1,5 2,5\n3,5 4,5")
    assert r["dec"] == "," and r["aoa"] == [["1,5", "2,5"], ["3,5", "4,5"]]


def test_header_rows_long_name_units_comment_and_title_line():
    text = "My experiment\n\nE\tj\tj\nV\tmA/cm2\tmA/cm2\nvs RHE\tsample 1\tsample 2\n1.2\t0.1\t0.3\n1.3\t0.4\t0.9\n"
    r = sh.import_text(text)
    assert r["nhdr"] == 3
    cols = r["cols"]
    assert [(c["lname"], c["units"], c["comment"]) for c in cols] == [
        ("E", "V", "vs RHE"), ("j", "mA/cm2", "sample 1"), ("j", "mA/cm2", "sample 2")]
    assert cols[0]["data"] == [1.2, 1.3]
    # the title line went away: one filled cell above a wider row
    assert cols[2]["data"] == [0.3, 0.9]


def test_quoted_csv_and_semicolons():
    rows = sh.text_to_aoa('name,value\n"a, b",1\n"say ""hi""",2\n')
    assert rows == [["name", "value"], ["a, b", "1"], ['say "hi"', "2"]]
    assert sh.text_to_aoa("x;y\n1,5;2,5", dec=",") == [["x", "y"], ["1,5", "2,5"]]
    # comma is not taken as a separator when the decimal mark is a comma
    assert sh.text_to_aoa("1,5 2,5", dec=",") == [["1,5", "2,5"]]
    # BOM, CRLF and blank lines
    assert sh.text_to_aoa("\ufeffa\tb\r\n\r\n1\t2\r\n") == [["a", "b"], ["1", "2"]]


def test_horizontal_data_is_transposed():
    text = "Sample\t1\t2\t3\t4\t5\nSignal\t0,1\t0,2\t0,3\t0,4\t0,5"
    r = sh.book_from_paste(text)
    assert r["transposed"] and r["dec"] == ","
    cols = r["book"]["cols"]
    assert [c["lname"] for c in cols] == ["Sample", "Signal"]
    assert cols[1]["data"] == [0.1, 0.2, 0.3, 0.4, 0.5]
    assert not sh.book_from_paste(text, transpose=False)["transposed"]
    # one long row of numbers too
    assert sh.read_pasted("1 2 3 4 5 6 7 8")["transposed"]
    assert not sh.read_pasted("1 2 3\n4 5 6\n7 8 9")["transposed"]


def test_x1y1_x2y2_and_x_names():
    text = "Temperature\tA\tTemperature\tB\nC\tu\tC\tu\n1\t2\t1.5\t3\n2\t3\t2.5\t4\n3\t4\t3.5\t5\n"
    b = {"id": "b", "name": "b", "cols": sh.import_text(text)["cols"]}
    assert [c["desig"] for c in b["cols"]] == ["X", "Y", "X", "Y"]
    assert sh.x_groups(b) == ["1", "1", "2", "2"]
    assert sh.series_from_selection(b, [], "line") == [{"x": "A", "y": "B", "yerr": None},
                                                         {"x": "C", "y": "D", "yerr": None}]
    b2 = {"id": "b", "name": "b", "cols": sh.import_text("x1 y1 x2 y2\n1 2 3 4\n2 3 4 5\n3 4 5 6")["cols"]}
    assert [c["desig"] for c in b2["cols"]] == ["X", "Y", "X", "Y"]
    # different units: not a second X
    b3 = sh.import_text("T\tA\tT\tB\nC\tu\tK\tu\n1\t2\t1\t3\n2\t3\t2\t4")["cols"]
    assert [c["desig"] for c in b3] == ["X", "Y", "Y", "Y"]


@pytest.mark.parametrize("name,expect", [("SD", "yEr"), ("std dev", "yEr"), ("stdev", "yEr"), ("SEM", "yEr"),
                                         ("error", "yEr"), ("±SD", "yEr"), ("+/-x", "yEr"), ("+/- x", "Y"),
                                         ("s.d.", "Y"), ("± SD", "Y"), ("Sample", "Y"), ("sd1", "Y")])
def test_error_column_names(name, expect):
    cols = sh.import_text(f"x\ty\t{name}\n1\t2\t0.1\n2\t3\t0.2")["cols"]
    assert cols[2]["desig"] == expect


def test_text_columns_labels_and_long_tables():
    text = "group\ttime\tvalue\n" + "\n".join(f"{g}\t{t}\t{t * 2}" for g in "ab" for t in range(1, 5))
    b = {"id": "b", "name": "b", "cols": sh.import_text(text)["cols"]}
    assert [c["desig"] for c in b["cols"]] == ["L", "X", "Y"]
    assert sh.label_col(b) == "A" and sh.looks_long(b)
    # a text first column without repeats is X (bar labels)
    b2 = sh.import_text("name\tv\nalpha\t1\nbeta\t2\ngamma\t3")["cols"]
    assert [c["desig"] for c in b2] == ["X", "Y"]


def test_mixed_cells_are_kept_and_empty_columns_dropped():
    text = "x\ty\t\tz\n1\t2\t\tn/a\n2\tn/a\t\t5\n3\t4\t\t6\n4\t5\t\t7\n5\t6\t\t8\n"
    cols = sh.import_text(text, sep="tab")["cols"]
    assert [c["lname"] for c in cols] == ["x", "y", "z"]          # the empty third column went away
    assert cols[1]["data"] == [2.0, "n/a", 4.0, 5.0, 6.0]           # the text cell is kept, not dropped
    assert sh.col_is_numeric(cols[1]) and cols[1]["desig"] == "Y"   # 4 of 5 numbers is >= 80 %
    assert cols[2]["data"][0] == "n/a"


def test_no_data_raises():
    with pytest.raises(ValueError):
        sh.aoa_to_cols([["", None], []])
    with pytest.raises(ValueError):
        sh.aoa_to_cols([["1", "2"]], skip=1)


def test_paste_into_existing_book():
    b = {"id": "b", "name": "b", "cols": [
        {"name": "A", "lname": "", "units": "", "comment": "", "desig": "X", "data": []}]}
    r = sh.paste_into_book(b, "E\tj\tk\n1,5\t2,5\t3\n2\t3\t4")
    assert r == {"rows": 3, "cols": 3, "dec": ",", "transposed": False}
    assert [c["name"] for c in b["cols"]] == ["A", "B", "C"]
    assert [c["lname"] for c in b["cols"]] == ["E", "j", "k"]
    assert b["cols"][0]["data"] == [1.5, 2.0] and b["cols"][2]["data"] == [3.0, 4.0]
    # pasting lower down writes cells, padding with None
    sh.paste_into_book(b, "9\t8", row=4, col=1)
    assert b["cols"][1]["data"] == [2.5, 3.0, None, None, 9.0]
    assert b["cols"][2]["data"][4] == 8.0


def test_decode_text_vietnamese_files():
    s = "Thời gian;Dòng điện\n1,5;2"
    for raw in [s.encode("utf-8"), b"\xef\xbb\xbf" + s.encode("utf-8"), s.encode("utf-16"),
                b"\xfe\xff" + s.encode("utf-16-be")]:
        assert sh.decode_text(raw) == s
    s1258 = "Do\u0300ng \u0111i\u00ea\u0323n"   # Windows-1258 stores tones as combining marks
    assert sh.decode_text(s1258.encode("cp1258")) == s1258


def test_round_trip_into_studio_engine():
    pytest.importorskip("pandas")
    import matplotlib
    with matplotlib.rc_context():
        import sciplot_studio as st
    r = sh.book_from_paste("t\tI\n0\t1,5\n1\t2,5\n2\t3,5")
    out = json.loads(st.set_book(json.dumps(r["book"])))
    assert out["ok"] and out["numeric"] == ["A", "B"]
    assert list(st.BOOKS["b1"]["df"]["B"]) == [1.5, 2.5, 3.5]


def test_xy_pairs_patterns():
    b = _book([("Y", "", [1.0])] * 6)
    sh.xy_pairs(b, "X,Y")
    assert [c["desig"] for c in b["cols"]] == ["X", "Y"] * 3
    sh.xy_pairs(b, "X,Y,yEr")
    assert [c["desig"] for c in b["cols"]] == ["X", "Y", "yEr"] * 2
    sh.xy_pairs(b, "X,Y*")
    assert [c["desig"] for c in b["cols"]] == ["X"] + ["Y"] * 5
    sh.xy_pairs(b, "X,Y", selected=[2, 3])
    assert [c["desig"] for c in b["cols"]][2:4] == ["X", "Y"]


def test_module_needs_only_the_standard_library():
    code = ("import sys; sys.path.insert(0, %r); import sciplot_sheet; "
            "bad=[m for m in ('numpy','pandas','matplotlib','scipy') if m in sys.modules]; print(bad)"
            % str(ROOT / "components" / "plotting"))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert out.stdout.strip() == "[]", out.stderr


# ------------------------------------------------------------------ review #38 deviations (fix round 2)

@pytest.mark.parametrize("locale", [".", ","])
def test_review38_leading_zero_comma_is_a_decimal_comma(locale):
    """SHEET-01: 0,125 is never 125, whatever the locale."""
    b = sh.book_from_paste("E/V\tI/mA\n0,125\t0,350\n0,250\t0,700\n0,375\t1,050\n", locale_dec=locale)["book"]
    assert [c["data"] for c in b["cols"]] == [[0.125, 0.25, 0.375], [0.35, 0.7, 1.05]]
    r = sh.import_text("t;v\n0,125;-0,500\n0,250;-1,000\n", locale_dec=locale)
    assert [c["data"] for c in r["cols"]] == [[0.125, 0.25], [-0.5, -1.0]]
    assert [sh.num_from(x, locale_dec=locale) for x in ("0,001", "-0,500", "0,125", "00,125", "\u22120,250")] == \
        [0.001, -0.5, 0.125, 0.125, -0.25]
    assert sh.detect_dec([["0,125"], ["0,250"]], locale_dec=locale) == ","
    assert sh.detect_dec([["0.125"], ["0.250"]], locale_dec=locale) == "."
    assert sh.num_from("0.001", ",") == 0.001 and sh.num_from("0,125", ".") is None
    assert sh.num_from("1,234", locale_dec=locale) == (1234 if locale == "." else 1.234)   # still ambiguous
    assert sh.num_from("1.234,5") == 1234.5 and sh.num_from("1,234.5") == 1234.5


def test_review38_quoted_line_breaks():
    """SHEET-02: a quoted field may hold a line break; an unclosed quote keeps the upstream reading."""
    aoa = sh.text_to_aoa('x,y,note\n1,2,"line one\nline two"\n3,4,ok\n')
    assert aoa == [["x", "y", "note"], ["1", "2", "line one\nline two"], ["3", "4", "ok"]]
    aoa = sh.text_to_aoa('x;note\r\n1;"a\r\n\r\nb ""c"""\r\n2;d\r\n')
    assert aoa == [["x", "note"], ["1", 'a\n\nb "c"'], ["2", "d"]]
    assert sh.text_to_aoa('x,y\n1,"open\n2,3\n') == [["x", "y"], ["1", "open"], ["2", "3"]]
    assert sh.text_to_aoa('x,y\n5" pipe,2\n3,4\n') == [["x", "y"], ["5 pipe,2"], ["3", "4"]]   # mid-field quote: upstream


def test_review38_utf16_without_bom_and_number_edges():
    """SHEET-03/04/05."""
    for enc in ("utf-16-le", "utf-16-be"):
        assert sh.decode_text("x,y\n1,2\nÂµ,3\n".encode(enc)) == "x,y\n1,2\nÂµ,3\n"
    assert sh.decode_text(b"ab\x00") == "ab\x00"                     # short input: unchanged
    assert sh.parse_cell(10 ** 400) is None and sh.parse_cell(-(10 ** 400)) is None and sh.parse_cell(10 ** 20) == 1e20
    assert sh.num_from("1e-400") is None and sh.parse_cell("1e-400") == "1e-400" and sh.num_from("0e-400") == 0
    assert sh.num_from("1e-300") == 1e-300


def test_r44_17_exemption_is_per_cell_and_counterfactual():
    """Fix round 3, R44-17: 1e-100 does not underflow and 0.125abc is not a number token; a deliberately
    unrelated mismatch beside a genuine exception fails."""
    assert not _deviation_input(["parseCell", ".", ["1e-100"]])
    assert not _deviation_input(["parseCell", ".", ["0.125abc"]])
    assert _deviation_input(["parseCell", ".", ["1e-400"]]) and _deviation_input(["numFrom", ".", ["0,125", "auto"]])
    if NODE is None:
        pytest.skip("node not installed")
    genuine = [["numFrom", ".", ["0,125", "auto"]], ["parseCell", ".", ["1e-400", "auto"]],
               ["aoaToCols", ".", [[["x", "y"], ["0,125", "1"], ["0,250", "2"]], 0, "auto", "auto"]]]
    run_parity(genuine, max_excused=1)                     # genuine exceptions pass

    def broken(fn, loc, args):                             # a bug unrelated to the deviation, in the same case
        out = _py(fn, loc, args)
        if fn == "aoaToCols" and "v" in out:
            out["v"]["cols"][-1]["data"][-1] = 99.0
        if fn == "numFrom" and "v" in out:
            out["v"] = 0.5
        return out
    for case in genuine[::2]:
        with pytest.raises(AssertionError, match="differ"):
            run_parity([case], py=broken, max_excused=1)


def test_r44_13_quoted_delimiter_and_utf16_without_bom():
    """Fix round 3, R44-13: a ';' inside a quoted field no longer picks the delimiter; BOM-less UTF-16 with
    characters whose high byte is not 0 (Δ, ε) is read, and a byte string that does not decode cleanly is not."""
    assert sh.text_to_aoa('a,b\n1,"a;\nb"') == [["a", "b"], ["1", "a;\nb"]]
    assert sh.text_to_aoa('"1,5"\n"2,5"') == [["1,5"], ["2,5"]]          # one quoted column: upstream choice kept
    for enc in ("utf-16-le", "utf-16-be"):
        assert sh.decode_text("t,Δε\n1,2\n".encode(enc)) == "t,Δε\n1,2\n"
    assert sh.decode_text(b"a\x00\x01\x00b\x00") == "a\x00\x01\x00b\x00"     # a control character: not UTF-16
    assert sh.decode_text(b"ab\x00\x00\x00") == "ab\x00\x00\x00"          # odd length: unchanged
