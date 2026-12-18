"""SciPlot Studio project model without the browser: workbooks, graphs, commands, undo/redo,
.sciplot.json projects, file import (text and Excel) and the sample figures.

A Python port of the project-state parts of SciPlot Studio's ``docs/app.js`` (MIT, Lê Hoài Phong).
A desktop app keeps one :class:`Project`, calls its commands from menus and dialogs, and draws with
SCIPLOT-STUDIO-01 (pass the module as ``engine``; the project then keeps the engine's workbooks in
step, as the web app does with ``syncBook``).

The project is plain JSON-ready data, the same format the web app saves::

    {"version": 1, "books": [...], "graphs": [...], "open": [ids], "active": id, "seq": {"book": n, "graph": n}}

Commands (JS function -> method). Each one that changes the project takes one undo step, as upstream:

    newBookCmd -> new_book            plotCmd -> plot                doUnstack -> unstack
    importDialog -> import_file       pasteDialog -> paste_dialog    pasteNewBook -> paste_new_book
    sheetPaste -> paste               repasteFlipped -> repaste_flipped
    renameObj -> rename               deleteObj -> delete            duplicateGraph/Book -> duplicate
    setDesig -> set_desig             addColumn -> add_column        deleteColumns -> delete_columns
    transposeBook -> transpose_book   formulaDialog -> set_formula   showResults -> results_to_book
    changeKindDialog -> change_kind   axisDialog -> set_axes         legendDialog -> set_legend
    titleDialog -> set_title          textDialog -> add_text / edit_text / delete_text
    pageDialog -> set_page            rescale -> rescale             deleteSelected -> delete_selected
    nudge -> nudge                    styleOf/applyStyle -> style_of / apply_style
    copyFormat/pasteFormat -> copy_format / paste_format             applyTemplateDialog -> apply_template
    openSample -> open_sample         saveProject/openProjectFile/loadProject -> to_json / load
    undo / redo                       renderGraph / exportDialog / panelDialog -> render / export / export_panel

Dialog commands take the dialog's values as keyword arguments (only the fields that change); the
other fields keep the values the dialog would have shown, so the result is what pressing OK does.
``*_values(gid)`` returns those starting values for an app's own dialog.

Where the web app asks the user (confirm/prompt), the method takes the answer as an argument
(``plot(..., unstack_long=True)``) or a helper says what would be affected first
(``graphs_using_book``, ``graphs_using_columns``).

Not ported: the window manager (open tabs are kept in ``open``/``active`` only), the worksheet
editor, plot-details and fit dialogs (set the series keys directly), autosave to localStorage
(save ``to_json()`` yourself) and templates in localStorage (pass ``user_templates``).

``tests/test_sciplot_project.py`` runs the original ``app.js`` in Node with its screen stubbed out,
plays the same command scripts on both, and compares the projects after every step.
"""
from __future__ import annotations

import copy
import json
import re
import time
import unicodedata
from decimal import ROUND_HALF_UP, Decimal

import sciplot_sheet as sh

__all__ = ["Project", "KINDS", "TABLE_KINDS", "DEFAULT_OPTS", "DEFAULT_SIZE", "STYLE_KEYS", "FIT_KEYS",
           "BUILTIN_TEMPLATES", "SAMPLES", "new_project", "best_sheet", "read_xlsx_rows", "clean"]

KINDS = [
    {"id": "line", "name": "Line", "group": "2D"}, {"id": "scatter", "name": "Scatter", "group": "2D"},
    {"id": "linesymbol", "name": "Line + Symbol", "group": "2D"}, {"id": "column", "name": "Column / Bar", "group": "2D"},
    {"id": "area", "name": "Area", "group": "2D"},
    {"id": "xps", "name": "XPS (peak fitting, tô peak)", "group": "Vật liệu"},
    {"id": "spectra", "name": "Phổ xếp chồng (XRD, Raman, FTIR, XPS)", "group": "Vật liệu"},
    {"id": "lsv", "name": "LSV (η@j)", "group": "Điện hoá"}, {"id": "tafel", "name": "Tafel", "group": "Điện hoá"},
    {"id": "cv", "name": "CV", "group": "Điện hoá"}, {"id": "cdl", "name": "Cdl", "group": "Điện hoá"},
    {"id": "nyquist", "name": "Nyquist (EIS)", "group": "Điện hoá"},
    {"id": "bet", "name": "BET isotherm", "group": "Vật liệu"}, {"id": "tauc", "name": "Tauc (Eg)", "group": "Vật liệu"},
    {"id": "box", "name": "Box chart", "group": "Thống kê"}, {"id": "histogram", "name": "Histogram", "group": "Thống kê"},
    {"id": "pca", "name": "PCA", "group": "Thống kê"}, {"id": "heatmap", "name": "Heatmap", "group": "Thống kê"},
    {"id": "volcano", "name": "Volcano", "group": "Thống kê"},
]
TABLE_KINDS = sh.TABLE_KINDS
DEFAULT_OPTS = {
    "xps": {"peak_fill": "gradient"}, "spectra": {"kind": "xrd"},
    "lsv": {"reaction": "OER", "ref": "RHE", "current_unit": "mA/cm2"},
    "tafel": {"reaction": "OER", "ref": "RHE", "current_unit": "mA/cm2", "fit_range": [1, 10]},
    "cv": {"ref": "RHE", "current_unit": "mA/cm2"},
    "heatmap": {"scale": "row"}, "nyquist": {"lines": True}, "cdl": {"half": False}, "tauc": {"transition": "direct"},
}
DEFAULT_SIZE = {"spectra": [4.5, 5], "heatmap": [6.5, 5.5], "nyquist": [4.6, 4.4], "xps": [4.6, 3.8]}
STYLE_KEYS = ["theme", "font", "fontsize", "palette", "size", "frame"]
FIT_KEYS = ["fit", "fit_from", "fit_to", "fit_eq", "fit_extend", "fit_color", "fit_ls", "fit_lw", "fit_size", "fit_pos"]
AXIS_FIELDS = [("label", "text"), ("label_size", "number"), ("label_bold", "bool"), ("min", "number"),
               ("max", "number"), ("step", "number"), ("minor", "sel"), ("scale", "sel"), ("reverse", "bool"),
               ("tick_dir", "sel"), ("tick_size", "number"), ("decimals", "number"), ("hide_ticklabels", "bool")]
BUILTIN_TEMPLATES = {
    "Bài báo 1 cột (3.3 × 2.6 in, sans 8)": {"size": [3.3, 2.6], "fontsize": 8, "font": "sans", "theme": "boxed", "frame": {"width": 1}},
    "Bài báo 2 cột (7 × 4 in, sans 10)": {"size": [7, 4], "fontsize": 10, "font": "sans", "theme": "boxed"},
    "Slide PowerPoint (6 × 4.5 in, chữ 16)": {"size": [6, 4.5], "fontsize": 16, "font": "sans", "theme": "boxed", "frame": {"width": 1.6}},
    "Kiểu Times, tick vào trong": {"font": "serif", "theme": "boxed-in"},
    "Khổ 1 cột 89 mm (sans 7 pt, NPG-style)": {"size": [3.5, 2.8], "fontsize": 7, "font": "sans", "theme": "boxed", "frame": {"width": 0.8}, "palette": "npg"},
    "Khổ 2 cột 183 mm (sans 7 pt)": {"size": [7.2, 4.2], "fontsize": 7, "font": "sans", "theme": "boxed", "frame": {"width": 0.8}, "palette": "npg"},
    "Khổ 1 cột 3.25 in (sans 8 pt, pastel bài báo)": {"size": [3.25, 2.7], "fontsize": 8, "font": "sans", "theme": "boxed", "frame": {"width": 1}, "palette": "paper"},
    "Khổ 2 cột 7 in (sans 9 pt)": {"size": [7, 4.2], "fontsize": 9, "font": "sans", "theme": "boxed", "frame": {"width": 1}, "palette": "paper"},
}
# (file, label, kind, extra, unstack by long names). The CSV files are SciPlot's examples; four of them
# (eis, cv_scanrate, lsv_oer, and cdl, which has no entry here) are vendored in sources/phong-sciplot.
SAMPLES = [
    ["photocatalysis_demo.csv", "Phân huỷ quang xúc tác (C/C₀)", "linesymbol", {"palette": "paper", "xaxis": {"label": "Time (min)", "min": -40, "max": 130, "step": 30}, "yaxis": {"label": "C/C$_0$", "min": 0, "max": 1.25}, "legend": {"loc": [0.6, 0.8]}}],
    ["her_rate_demo.csv", "Tốc độ sinh H₂ (cột gradient)", "column", {"opts": {"gradient": "#82D0FF,#BC75FF", "value_labels": True, "value_fmt": "{:.3g}", "rotate_x": 30}, "yaxis": {"label": "H$_2$ evolution (mmol h$^{-1}$ g$^{-1}$)", "min": 0, "max": 16}, "legend": {"show": False}}],
    ["column_line_demo.csv", "Cột + đường (2 trục Y)", "column", {"opts": {"mode": "group"}, "combo": True, "xaxis": {"label": ""}, "yaxis": {"min": 0, "max": 75}, "y2axis": {"min": 40, "max": 110}, "legend": {"loc": [0.04, 0.97]}}],
    ["grouped_column_demo.csv", "Cột nhóm (nhiều cột tại mỗi x)", "column", {"opts": {"mode": "group"}, "xaxis": {"label": ""}, "yaxis": {"label": "Conversion (%)", "min": 0, "max": 120}, "palette": "seq_blue", "legend": {"loc": [0.03, 0.98], "ncol": 3}}],
    ["stacked_column_demo.csv", "Cột xếp chồng (Faradaic efficiency)", "column", {"opts": {"mode": "stack", "total_labels": True, "value_labels": True, "value_fmt": "{:.0f}"}, "xaxis": {"label": "Potential (V vs RHE)"}, "yaxis": {"label": "Faradaic efficiency (%)", "min": 0, "max": 112}, "legend": {"loc": [1.02, 1.0]}}],
    ["xrd_demo.csv", "XRD xếp chồng", "spectra", {}],
    ["multi_xy_demo.csv", "Nhiều cặp X–Y (X1Y1, X2Y2, X3Y3)", "linesymbol", {"xaxis": {"label": "Temperature (°C)"}, "yaxis": {"label": "Weight (%)"}, "legend": {"loc": [0.62, 0.95]}}],
    ["lsv_oer_demo.csv", "LSV OER", "lsv", {"opts": {"reaction": "OER", "ref": "Hg/HgO", "pH": 14, "current_unit": "mA", "area": 0.196, "R": 2.5}}],
    ["cv_scanrate_demo.csv", "CV nhiều tốc độ quét", "cv", {"opts": {"ref": "RHE", "current_unit": "mA/cm2"}}],
    ["eis_demo.csv", "EIS Nyquist", "nyquist", {}],
    ["bet_demo.csv", "BET isotherm", "bet", {}, ["P_P0", "V_cm3g", "sample"]],
    ["xps_o1s_demo.csv", "XPS O 1s (tô peak)", "xps", {"texts": [{"id": "t1", "text": "O 1s", "x": 0.80, "y": 0.62, "fontsize": 13, "bold": True}]}],
    ["uvvis_demo.csv", "UV-Vis → Tauc", "tauc", {"opts": {"transition": "direct", "xlim": "1.8,4.2"}}],
    ["iris.csv", "Iris (PCA)", "pca", {}],
    ["rnaseq_top20_demo.csv", "RNA-seq heatmap", "heatmap", {}],
]
_SAMPLE_NHDR2 = ("multi_xy_demo.csv", "stacked_column_demo.csv", "column_line_demo.csv")
_UNDO_MAX = 60
_JS_LINE_END = "\n\r\u2028\u2029"


def new_project() -> dict:
    return {"version": 1, "books": [], "graphs": [], "open": [], "active": None, "seq": {"book": 0, "graph": 0}}


def clean(o: dict) -> dict:
    """Drop keys whose value is None or "" (in place), as the web app's ``clean``."""
    for k in list(o):
        if o[k] is None or o[k] == "":
            del o[k]
    return o


def _clone(o):
    return copy.deepcopy(o)


def _to_fixed4(x) -> float:
    """``+x.toFixed(4)``: round half up on the exact binary value."""
    return float(Decimal(float(x)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


def _js_number(v):
    """Unary ``+v`` for the values dialogs hold (numbers and numeric strings); None for NaN."""
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)):
        return float(v)
    if v is None:
        return 0.0
    s = sh._trim(str(v))
    if s == "":
        return 0.0
    try:
        return float(s)
    except ValueError:
        return float("nan")


def _or(v, default):
    """``v || default`` for numbers coming from ``+x``."""
    return v if (v == v and v != 0) else default


def _js_slice16(s: str, n: int) -> str:
    """``s.slice(0, n)`` counted in UTF-16 code units, as JavaScript does."""
    b = s.encode("utf-16-le", "surrogatepass")[: 2 * n]
    return b.decode("utf-16-le", "surrogatepass")


def _letters_digits_spaces(s: str) -> str:
    """``s.replace(/[^\\p{L}\\p{N} ]/gu, "")``"""
    return "".join(ch for ch in s if ch == " " or unicodedata.category(ch)[0] in "LN")


def _js_name_re(pattern: str):
    # JS "." does not match line terminators; Python's matches all but "\n".
    return re.compile(pattern.replace(".", "[^" + _JS_LINE_END + "]"), re.I | re.ASCII)


_VOLCANO_FC = _js_name_re(r"logfc|log2|fold")
_VOLCANO_P = _js_name_re(r"fdr|padj|adj|p.?val")
_EXT = re.compile(r"\.\w+\Z", re.ASCII)


# ------------------------------------------------------------------ Excel
def _used_rows(ws):
    """Values of the used range. Read the bounds first: openpyxl creates cells (and so widens the
    range back to A1) when iter_rows is called without them."""
    r0, c0, r1, c1 = ws.min_row, ws.min_column, ws.max_row, ws.max_column
    return [list(row) for row in ws.iter_rows(min_row=r0, max_row=r1, min_col=c0, max_col=c1, values_only=True)]


def best_sheet(wb) -> str:
    """Name of the sheet with most numeric cells (the first one on ties), as ``bestSheet``."""
    best, score = wb.sheetnames[0], -1
    for name in wb.sheetnames:
        k = 0
        for row in _used_rows(wb[name]):
            for v in row:
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    k += 1
        if k > score:
            best, score = name, k
    return best


def read_xlsx_rows(data, sheet: str | None = None):
    """Rows of one sheet of an .xlsx/.xlsm file (path or bytes), laid out like SheetJS
    ``sheet_to_json(ws, {header: 1, raw: true, defval: ""})``: from the first row and column of the
    used range, empty cells as "", cached formula results, dates as ``datetime``.

    Returns ``(sheet_name, rows, sheet_names)``. Needs openpyxl."""
    import io

    import openpyxl
    src = io.BytesIO(data) if isinstance(data, (bytes, bytearray)) else data
    wb = openpyxl.load_workbook(src, read_only=False, data_only=True)
    name = sheet if sheet else best_sheet(wb)
    ws = wb[name]
    rows = [["" if v is None else v for v in row] for row in _used_rows(ws)]
    if not any(v != "" for row in rows for v in row):
        rows = []                                                              # an empty sheet has no range
    return name, rows, list(wb.sheetnames)


# ------------------------------------------------------------------ project
class Project:
    """One SciPlot project. ``engine`` is optional: SCIPLOT-STUDIO-01 (or anything with the same
    ``set_book``, ``unstack``, ``set_column_values``, ``render_graph``, ``export_graph`` and
    ``export_panel`` functions). Without it, everything works except unstack, formulas and drawing.

    ``locale_dec`` is the decimal mark of the user's system (see SCIPLOT-SHEET-01)."""

    def __init__(self, engine=None, *, locale_dec: str = ".", data: dict | None = None):
        self.engine = engine
        self.locale_dec = locale_dec
        self.P = new_project() if data is None else {**new_project(), **_clone(data)}
        self.undo_stack: list[str] = []
        self.redo_stack: list[str] = []
        self.last_paste = None
        self.copied_format = None
        self.status = ""
        for b in self.P["books"]:
            self._sync(b)

    # ---- lookup
    def by_id(self, oid):
        return next((b for b in self.P["books"] if b["id"] == oid), None) or \
            next((g for g in self.P["graphs"] if g["id"] == oid), None)

    def _book(self, bid):
        b = next((b for b in self.P["books"] if b["id"] == bid), None)
        if b is None:
            raise KeyError(f"no workbook {bid!r}")
        return b

    def _graph(self, gid):
        g = next((g for g in self.P["graphs"] if g["id"] == gid), None)
        if g is None:
            raise KeyError(f"no graph {gid!r}")
        return g

    def active_obj(self):
        return self.by_id(self.P["active"])

    def active_book(self):
        o = self.active_obj()
        return o if o and "cols" in o else None

    def active_graph(self):
        o = self.active_obj()
        return o if o and "kind" in o else None

    # ---- undo
    def snapshot(self) -> str:
        P = self.P
        return json.dumps({"books": P["books"], "graphs": P["graphs"], "open": P["open"], "active": P["active"],
                           "seq": P["seq"]}, ensure_ascii=False)

    def _begin(self):
        self.undo_stack.append(self.snapshot())
        if len(self.undo_stack) > _UNDO_MAX:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def _restore(self, snap: str):
        self.P.update(json.loads(snap))
        for b in self.P["books"]:
            self._sync(b)

    def undo(self) -> bool:
        if not self.undo_stack:
            self.status = "Không còn gì để hoàn tác"
            return False
        self.redo_stack.append(self.snapshot())
        self._restore(self.undo_stack.pop())
        self.status = "Đã hoàn tác"
        return True

    def redo(self) -> bool:
        if not self.redo_stack:
            return False
        self.undo_stack.append(self.snapshot())
        self._restore(self.redo_stack.pop())
        self.status = "Đã làm lại"
        return True

    def _sync(self, book):
        if self.engine is not None:
            self.engine.set_book(json.dumps(book, ensure_ascii=False))

    # ---- files
    def to_json(self) -> str:
        """The .sciplot.json text (``saveProject``)."""
        return json.dumps(self.P, ensure_ascii=False)

    def project_filename(self) -> str:
        P = self.P
        name = (P["graphs"] and P["graphs"][0].get("name")) or (P["books"] and P["books"][0].get("name")) or "project"
        return f"{name}.sciplot.json"

    def load(self, text_or_dict):
        """Open a project (``openProjectFile`` + ``loadProject``); one undo step. ValueError if the
        file is not a SciPlot project."""
        p = json.loads(text_or_dict) if isinstance(text_or_dict, (str, bytes)) else _clone(text_or_dict)
        if not isinstance(p, dict) or not _js_truthy(p.get("books")) or not _js_truthy(p.get("graphs")):
            raise ValueError("không phải file project SciPlot")
        self.undo_stack.append(self.snapshot())
        self.P = {**new_project(), **p}
        for b in self.P["books"]:
            self._sync(b)

    # ---- books
    def _new_book(self, name=None, cols=None) -> dict:
        P = self.P
        P["seq"]["book"] += 1
        book = {"id": f"b{P['seq']['book']}", "name": sh.unique_name(name or f"Book{P['seq']['book']}", P["books"]),
                "cols": cols or []}
        if not book["cols"]:
            for k in range(2):
                book["cols"].append({"name": sh.col_letter(k), "lname": "", "units": "", "comment": "",
                                     "desig": "Y" if k else "X", "data": []})
        for i, c in enumerate(book["cols"]):
            c["name"] = c.get("name") or sh.col_letter(i)
            c["data"] = c.get("data") or []
        P["books"].append(book)
        return book

    def _open(self, oid):
        self.P["open"].append(oid)
        self.P["active"] = oid

    def new_book(self, name=None, cols=None) -> dict:
        """A new workbook (two empty columns X, Y unless cols are given), opened and active."""
        self._begin()
        b = self._new_book(name, cols)
        self._open(b["id"])
        self._sync(b)
        return b

    def _parse_import(self, text=None, rows=None, sep="auto", dec="auto", skip=0, nhdr="auto", transpose=False):
        wb = rows is not None
        L = {"locale_dec": self.locale_dec}
        aoa = rows if wb else sh.text_to_aoa(text, sep, "." if dec == "auto" else dec)
        if dec == "auto":
            dec = sh.detect_dec(aoa, **L)
            if dec == "," and not wb:
                aoa = sh.text_to_aoa(text, sep, ",")
        sk = int(_or(_js_number(skip), 0))
        if transpose:
            aoa = sh.transpose_aoa(aoa[sk:])
        return sh.aoa_to_cols(aoa, 0 if transpose else sk, nhdr, dec, **L)

    def preview_import(self, fname: str, data, **opts) -> dict:
        """What the import dialog previews: ``{cols, nhdr}`` without changing the project."""
        text, rows, _ = self._read_file(fname, data, opts.pop("sheet", None))
        return self._parse_import(text, rows, **opts)

    def _read_file(self, fname, data, sheet):
        ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
        if ext in ("xlsx", "xlsm"):
            name, rows, names = read_xlsx_rows(data, sheet)
            return None, rows, names
        if ext in ("xls", "ods", "xlsb"):
            raise ValueError(f".{ext} is not read here; save the file as .xlsx or .csv")
        if isinstance(data, str):
            return data, None, None
        return sh.decode_text(data), None, None

    def import_file(self, fname: str, data, *, sheet=None, skip=0, nhdr="auto", sep="auto", dec="auto",
                    transpose=False, plot=None):
        """Import a data file (``importDialog`` OK). ``data``: bytes, or text for text files.
        A new workbook named after the file is opened; ``plot`` (a kind) also makes a graph.
        Returns the workbook (and the graph as ``book["_graph"]`` is not added: use ``plot``'s return)."""
        text, rows, _ = self._read_file(fname, data, sheet)
        cols = self._parse_import(text, rows, sep, dec, skip, nhdr, transpose)["cols"]
        self._begin()
        book = self._new_book(_EXT.sub("", fname), cols)
        self._open(book["id"])
        self._sync(book)
        self.status = f"Đã nhập {fname}: {sh.nrows(book)} dòng × {len(book['cols'])} cột"
        if plot:
            self.plot(plot, book["id"])
        return book

    def paste_dialog(self, text: str, dec="auto", transpose="auto"):
        """``pasteDialog`` OK: a new workbook "Pasted" from text. None for blank text."""
        if not sh._trim(text):
            return None
        p = sh.read_pasted(text, transpose, dec, locale_dec=self.locale_dec)
        cols = sh.aoa_to_cols(p["aoa"], dec=p["dec"], locale_dec=self.locale_dec)["cols"]
        self._begin()
        book = self._new_book("Pasted", cols)
        self._open(book["id"])
        self._sync(book)
        if p["transposed"]:
            self.status = "Đã hoán vị hàng ngang → cột"
        return book

    def paste_new_book(self, text: str, transpose="auto"):
        """``pasteNewBook`` (Ctrl+V with no workbook open)."""
        p = sh.read_pasted(text, transpose, locale_dec=self.locale_dec)
        cols = sh.aoa_to_cols(p["aoa"], dec=p["dec"], locale_dec=self.locale_dec)["cols"]
        self._begin()
        book = self._new_book("Pasted", cols)
        self._open(book["id"])
        self._sync(book)
        self.last_paste = None
        return book

    def paste(self, book_id, text: str, row: int = 0, col: int = 0, transpose="auto"):
        """``sheetPaste``: paste into a workbook at a cell. Returns SCIPLOT-SHEET-01's summary."""
        book = self._book(book_id)
        p = sh.read_pasted(text, transpose, locale_dec=self.locale_dec)
        if not p["aoa"]:
            return {"rows": 0, "cols": 0, "dec": p["dec"], "transposed": p["transposed"]}
        self.last_paste = {"text": text, "book": book_id, "transposed": p["transposed"], "r": row, "c": col}
        self._begin()
        r = sh.paste_into_book(book, text, row, col, p["transposed"], locale_dec=self.locale_dec)
        r["transposed"] = p["transposed"]
        self._sync(book)
        return r

    def repaste_flipped(self):
        """Undo the last paste and paste it again with rows and columns swapped."""
        lp = self.last_paste
        if not lp:
            self.status = "Chưa dán gì để đổi chiều"
            return None
        self.undo()
        if not self.by_id(lp["book"]):
            return None
        self.P["active"] = lp["book"]
        return self.paste(lp["book"], lp["text"], lp["r"], lp["c"], not lp["transposed"])

    def set_desig(self, book_id, cols, desig: str):
        book = self._book(book_id)
        self._begin()
        for j in cols:
            book["cols"][j]["desig"] = desig
        self._sync(book)

    def add_column(self, book_id, left_of=None):
        """A new Y column at the end, or left of the given column indices (``addColumn``)."""
        book = self._book(book_id)
        at = min(left_of) if left_of else len(book["cols"])
        self._begin()
        book["cols"].insert(at, {"name": sh.next_col_name(book), "lname": "", "units": "", "comment": "",
                                 "desig": "Y", "data": []})
        self._sync(book)
        return book["cols"][at]

    def graphs_using_columns(self, book_id, cols):
        names = [self._book(book_id)["cols"][j]["name"] for j in cols]
        return [g["name"] for g in self.P["graphs"] if g["book"] == book_id
                and any(s.get("x") in names or s.get("y") in names for s in g["series"])]

    def delete_columns(self, book_id, cols):
        """Delete columns; series plotting them as Y are removed, as X lose their x."""
        book = self._book(book_id)
        names = [book["cols"][j]["name"] for j in cols]
        used = [g for g in self.P["graphs"] if g["book"] == book_id
                and any(s.get("x") in names or s.get("y") in names for s in g["series"])]
        self._begin()
        book["cols"] = [c for j, c in enumerate(book["cols"]) if j not in cols]
        for g in used:
            g["series"] = [({**s, "x": None} if s.get("x") in names else s)
                           for s in g["series"] if s.get("y") not in names]
        self._sync(book)

    def transpose_book(self, book_id):
        """Rows <-> columns; long names become the first column (``transposeBook``)."""
        book = self._book(book_id)
        n = sh.nrows(book)
        aoa = [[sh.disp_name(c) for c in book["cols"]]] + \
            [[(c["data"][r] if r < len(c["data"]) and c["data"][r] is not None else "") for c in book["cols"]]
             for r in range(n)]
        cols = sh.aoa_to_cols(sh.transpose_aoa(aoa), nhdr="auto", locale_dec=self.locale_dec)["cols"]
        self._begin()
        book["cols"] = cols
        self._sync(book)

    def set_formula(self, book_id, col: int, formula: str, lname=None, units=None):
        """``Set Column Values``: compute a column with the engine's formula language."""
        book = self._book(book_id)
        c = book["cols"][col]
        if self.engine is None:
            raise RuntimeError("formulas need the engine (SCIPLOT-STUDIO-01)")
        arr = json.loads(self.engine.set_column_values(book_id, c["name"], formula))
        self._begin()
        c["data"] = arr
        c["formula"] = formula
        c["lname"] = c.get("lname", "") if lname is None else lname
        c["units"] = c.get("units", "") if units is None else units
        if c["desig"] in ("L", "N"):
            c["desig"] = "Y"
        self._sync(book)
        return arr

    def unstack(self, book_id, x, y, gcol, *, open_book=True):
        """Split a long table by its group column into X/Y pairs, as a new workbook (engine needed)."""
        if self.engine is None:
            raise RuntimeError("unstack needs the engine (SCIPLOT-STUDIO-01)")
        book = self._book(book_id)
        cols = json.loads(self.engine.unstack(book_id, x, y, gcol))
        for i, c in enumerate(cols):
            c["name"] = sh.col_letter(i)
        self._begin()
        nb = self._new_book(book["name"] + "_unstack", cols)
        self._sync(nb)
        if open_book:
            self._open(nb["id"])
        self.status = f"Đã tách {book['name']} theo cột nhóm → {nb['name']} ({len(cols) / 2:g} mẫu)"
        return nb

    def results_to_book(self, results, graph_id=None):
        """The results table of a render (η10, Tafel slope…) as a new workbook (``showResults``)."""
        g = self.by_id(graph_id) if graph_id else None
        cols = list(results[0].keys())
        cols2 = [{"name": sh.col_letter(i), "lname": c, "units": "", "comment": g["name"] if g else "",
                  "desig": "L" if i == 0 else "Y", "data": [r.get(c) for r in results]} for i, c in enumerate(cols)]
        self._begin()
        b = self._new_book((g["name"] if g else "Results") + "_kq", cols2)
        self._open(b["id"])
        self._sync(b)
        return b

    # ---- objects
    def rename(self, oid, name: str):
        o = self.by_id(oid)
        if name and sh._trim(name):
            self._begin()
            o["name"] = sh._trim(name)

    def graphs_using_book(self, book_id):
        return [g["name"] for g in self.P["graphs"] if g["book"] == book_id]

    def delete(self, oid):
        """Delete a workbook (with the graphs drawn from it) or a graph."""
        o = self.by_id(oid)
        P = self.P
        self._begin()
        if "cols" in o:
            P["books"] = [b for b in P["books"] if b["id"] != oid]
            P["graphs"] = [g for g in P["graphs"] if g["book"] != oid]
        else:
            P["graphs"] = [g for g in P["graphs"] if g["id"] != oid]
        P["open"] = [x for x in P["open"] if self.by_id(x)]
        if not self.by_id(P["active"]):
            P["active"] = P["open"][0] if P["open"] else None

    def duplicate(self, oid):
        o = self.by_id(oid)
        P = self.P
        self._begin()
        c = _clone(o)
        if "cols" in o:
            P["seq"]["book"] += 1
            c["id"] = f"b{P['seq']['book']}"
            c["name"] = sh.unique_name(o["name"] + "_copy", P["books"])
            P["books"].append(c)
            self._sync(c)
        else:
            P["seq"]["graph"] += 1
            c["id"] = f"g{P['seq']['graph']}"
            c["name"] = sh.unique_name(o["name"] + "_copy", P["graphs"])
            P["graphs"].append(c)
        self._open(c["id"])
        return c

    # ---- graphs
    def _new_graph(self, kind, book, series, extra=None) -> dict:
        P = self.P
        P["seq"]["graph"] += 1
        g = {"id": f"g{P['seq']['graph']}", "name": sh.unique_name(f"Graph{P['seq']['graph']}", P["graphs"]),
             "kind": kind, "book": book["id"], "series": series,
             "opts": _clone(DEFAULT_OPTS.get(kind, {})), "size": _clone(DEFAULT_SIZE.get(kind, [5, 4])),
             "theme": "boxed", "font": "sans", "fontsize": 11, "palette": "paper",
             "xaxis": {}, "yaxis": {}, "y2axis": {}, "legend": {}, "title": "", "texts": [], "reflines": [],
             "frame": {}, **(extra or {})}
        P["graphs"].append(g)
        return g

    def plot(self, kind: str, book_id=None, selected=(), extra=None, name=None, *, unstack_long=False):
        """Make a graph of a workbook (``plotCmd``). ``selected``: column indices (none = every Y).
        A long table (one group column) is first unstacked when ``unstack_long`` (the web app asks).
        Returns the graph, or None (with ``status`` saying why) when there is nothing to plot."""
        extra = extra or {}
        book = self._book(book_id) if book_id else (self.active_book() or (
            self.active_graph() and self.by_id(self.active_graph()["book"])))
        if not book:
            self.status = "Hãy mở hoặc nhập một workbook trước"
            return None
        if unstack_long and sh.looks_long(book) and kind not in TABLE_KINDS and kind not in ("volcano", "column"):
            X = next(c for c in book["cols"] if c["desig"] == "X")
            Y = next(c for c in book["cols"] if c["desig"] == "Y")
            L = next(c for c in book["cols"] if c["desig"] == "L")
            book = self.unstack(book["id"], X["name"], Y["name"], L["name"], open_book=False)
            selected = ()
        series = sh.series_from_selection(book, sorted(selected), kind)
        if kind == "volcano":
            Y = [c for c in book["cols"] if sh.col_is_numeric(c)]
            fc = next((c for c in Y if _VOLCANO_FC.search(sh.disp_name(c))), Y[0] if Y else None)
            p = next((c for c in Y if _VOLCANO_P.search(sh.disp_name(c))), Y[1] if len(Y) > 1 else None)
            series = [{"x": fc["name"], "y": p["name"]}] if fc and p else []
        if not series:
            self.status = "Chưa có cột Y nào: hãy chọn cột (bấm tiêu đề cột) hoặc đặt kiểu cột Y"
            return None
        lc = sh.label_col(book)
        opts = {**DEFAULT_OPTS.get(kind, {}), **(extra.get("opts") or {})}
        if kind == "column" and re.match(r"stack", opts.get("mode") or "") and \
                not (extra.get("legend") and extra["legend"].get("loc")):
            extra = {**extra, "legend": {**(extra.get("legend") or {}), "loc": [1.02, 1.0]}}
        if lc and kind in ("pca", "heatmap", "volcano"):
            opts["label_col"] = lc
        self._begin()
        ex = _clone(extra)
        combo = ex.pop("combo", None)
        if combo and kind == "column":
            if len(series) < 2:
                self.status = "Chọn ít nhất 2 cột Y: các cột đầu vẽ dạng cột, cột cuối vẽ dạng đường (trục phải)"
            else:
                series[-1] = {"color": "#3C5488", **series[-1], "plot_as": "linesymbol", "y2": True}
        g = self._new_graph(kind, book, series, {**ex, "opts": opts})
        if name:
            g["name"] = sh.unique_name(_js_slice16(_letters_digits_spaces(name), 24) or g["name"], self.P["graphs"])
        self._open(g["id"])
        return g

    def change_kind(self, gid, kind: str):
        g = self._graph(gid)
        self._begin()
        g["kind"] = kind
        g["opts"] = {**DEFAULT_OPTS.get(kind, {}), **({"label_col": g["opts"]["label_col"]}
                                                       if g.get("opts", {}).get("label_col") else {})}

    def rescale(self, gid):
        g = self._graph(gid)
        self._begin()
        for k in ("xaxis", "yaxis", "y2axis"):
            if g.get(k):
                g[k].pop("min", None)
                g[k].pop("max", None)
        self.status = "Đã rescale các trục"

    def axis_values(self, gid) -> dict:
        g = self._graph(gid)
        vals = {}
        for w, k in (("x", "xaxis"), ("y", "yaxis"), ("y2", "y2axis")):
            for a, b in (g.get(k) or {}).items():
                vals[f"{w}_{a}"] = b
        return vals

    def set_axes(self, gid, **changes):
        """Axis dialog OK. Keys ``x_label``, ``y_min``, ``y2_scale``… (fields: label, label_size,
        label_bold, min, max, step, minor, scale, reverse, tick_dir, tick_size, decimals,
        hide_ticklabels). Only listed fields are kept; empty and False values are dropped."""
        g = self._graph(gid)
        v = {**self.axis_values(gid), **changes}
        self._begin()
        for w, k in (("x", "xaxis"), ("y", "yaxis"), ("y2", "y2axis")):
            A = {}
            for a, t in AXIS_FIELDS:
                val = v.get(f"{w}_{a}")
                if val is not None and val != "" and val is not False:
                    A[a] = _js_int_if_whole(_js_number(val)) if (t == "sel" and a == "minor") else val
            if A.get("scale") == "linear":
                del A["scale"]
            g[k] = A

    def legend_values(self, gid) -> dict:
        L = self._graph(gid).get("legend") or {}
        return {"show": L.get("show") is not False, "fontsize": L.get("fontsize"), "frame": bool(L.get("frame")),
                "ncol": L.get("ncol") or 1, "title": L.get("title", "") if L.get("title") is not None else "",
                "pos": "custom" if isinstance(L.get("loc"), list) else (L.get("loc") or "")}

    def set_legend(self, gid, **changes):
        """Legend dialog OK: show, fontsize, frame, ncol, title, pos ("" best, "custom" = dragged
        position, or a Matplotlib location such as "upper left")."""
        g = self._graph(gid)
        v = {**self.legend_values(gid), **changes}
        self._begin()
        N = {"show": v["show"], "fontsize": v["fontsize"], "frame": v["frame"],
             "ncol": _js_int_if_whole(_or(_js_number(v["ncol"]), 1)), "title": v["title"]}
        N["loc"] = (g.get("legend") or {}).get("loc") if v["pos"] == "custom" else (v["pos"] or None)
        g["legend"] = clean(N)
        if not v["show"]:
            g["legend"]["show"] = False

    def set_title(self, gid, title: str):
        g = self._graph(gid)
        self._begin()
        g["title"] = title

    def add_text(self, gid, text: str, *, at=None, fontsize=None, color=None, bold=False, italic=False, tid=None):
        """Add a text box at axes fraction ``at=(fx, fy)`` (default 0.05, 0.95). Returns its id."""
        g = self._graph(gid)
        if not sh._trim(text):
            return None
        tid = tid or f"t{int(time.time() * 1000)}"
        self._begin()
        t = clean({"id": tid, "x": _to_fixed4(at[0] if at else 0.05), "y": _to_fixed4(at[1] if at else 0.95),
                   "text": text, "fontsize": fontsize, "color": color, "bold": bold or None, "italic": italic or None})
        g["texts"].append(t)
        return tid

    def edit_text(self, gid, tid, **changes):
        g = self._graph(gid)
        t = next(x for x in g["texts"] if x["id"] == tid)
        v = {"text": t.get("text", ""), "fontsize": t.get("fontsize"), "color": t.get("color"),
             "bold": bool(t.get("bold")), "italic": bool(t.get("italic")), **changes}
        if not sh._trim(v["text"]):
            return
        self._begin()
        t["text"] = v["text"]
        for k in ("bold", "italic"):
            if v[k]:
                t[k] = v[k]
            else:
                t.pop(k, None)
        for k in ("fontsize", "color"):
            if v[k] is None or v[k] == "":
                t.pop(k, None)
            else:
                t[k] = v[k]

    def delete_text(self, gid, tid):
        g = self._graph(gid)
        self._begin()
        g["texts"] = [x for x in g["texts"] if x["id"] != tid]

    def page_values(self, gid) -> dict:
        g = self._graph(gid)
        th = g.get("theme")
        if th not in ("boxed", "boxed-in", "classic", "bw", "minimal"):
            th = "boxed-in" if str(th or "").endswith("-in") else "boxed"
        fr = g.get("frame") or {}
        return {"w": g["size"][0], "h": g["size"][1], "theme": th, "font": g.get("font"), "fontsize": g.get("fontsize"),
                "palette": g.get("palette") or "okabe", "fw": fr.get("width"), "box": fr.get("box") is not False,
                "title": g.get("title") or ""}

    def set_page(self, gid, **changes):
        """Page dialog OK: w, h (inch), theme, font, fontsize, palette, fw (frame width), box, title."""
        g = self._graph(gid)
        v = {**self.page_values(gid), **changes}
        self._begin()
        g["size"] = [_js_int_if_whole(_or(_js_number(v["w"]), 5)), _js_int_if_whole(_or(_js_number(v["h"]), 4))]
        g["theme"] = v["theme"]
        g["font"] = v["font"]
        g["fontsize"] = _js_int_if_whole(_or(_js_number(v["fontsize"]), 11))
        g["palette"] = v["palette"]
        g["frame"] = clean({"width": v["fw"], "box": None if v["box"] else False})
        if not v["box"]:
            g["frame"]["box"] = False
        g["title"] = v["title"]

    def delete_selected(self, gid, sel: dict) -> bool:
        """Delete what is selected on the graph: a text, a sample label ("slab:i"), a fit equation
        ("fit:i"), the legend (hidden) or the title. ``sel`` is a hit {kind, id}."""
        g = self._graph(gid)
        kind, sid = sel.get("kind"), str(sel.get("id"))
        if kind == "text" and sid.startswith("slab:"):
            self._begin()
            g["series"][int(sid[5:])]["label_hide"] = True
        elif kind == "text" and sid.startswith("fit:"):
            self._begin()
            g["series"][int(sid[4:])]["fit_eq"] = False
        elif kind == "text":
            self._begin()
            g["texts"] = [t for t in g["texts"] if t["id"] != sel.get("id")]
        elif kind == "legend":
            self._begin()
            g["legend"] = g.get("legend") or {}
            g["legend"]["show"] = False
        elif kind == "title":
            self._begin()
            g["title"] = ""
        else:
            return False
        return True

    def nudge(self, gid, sel: dict, dx: float, dy: float, hits, axes) -> bool:
        """Move the selected text, sample label, fit equation or legend by (dx, dy) in axes fraction.
        ``hits`` and ``axes`` are those of the last render."""
        g = self._graph(gid)
        sid = str(sel.get("id") or "")
        A = axes[0] if axes else None
        if sel.get("kind") == "text" and (sid.startswith("fit:") or sid.startswith("slab:")):
            is_fit = sid.startswith("fit:")
            key = "fit_pos" if is_fit else "label_pos"
            idx = int(sid[4 if is_fit else 5:])
            si = g["series"][idx] if 0 <= idx < len(g["series"]) else None
            h = next((h for h in hits if h["kind"] == "text" and h.get("id") == sel.get("id")), None)
            if not si or not h:
                return False
            self._begin()
            cur = si.get(key) or [(h["box"][0] - A["box"][0]) / (A["box"][2] - A["box"][0]),
                                  (A["box"][3] - h["box"][1]) / (A["box"][3] - A["box"][1])]
            si[key] = [_to_fixed4(cur[0] + dx), _to_fixed4(cur[1] + dy)]
            return True
        if sel.get("kind") == "text":
            self._begin()
            t = next((t for t in g["texts"] if t["id"] == sel.get("id")), None)
            if t:
                t["x"] = _to_fixed4(t["x"] + dx)
                t["y"] = _to_fixed4(t["y"] + dy)
            return True
        if sel.get("kind") == "legend":
            h = next((h for h in hits if h["kind"] == "legend"), None)
            self._begin()
            L = g.get("legend")
            loc = L["loc"] if L and isinstance(L.get("loc"), list) else \
                [(h["box"][0] - A["box"][0]) / (A["box"][2] - A["box"][0]),
                 (A["box"][3] - h["box"][1]) / (A["box"][3] - A["box"][1])]
            g["legend"] = g.get("legend") or {}
            g["legend"]["loc"] = [_to_fixed4(loc[0] + dx), _to_fixed4(loc[1] + dy)]
            return True
        return False

    # ---- styles
    @staticmethod
    def style_of(g: dict) -> dict:
        """The format of a graph (size, theme, fonts, palette, frame, axis styles without limits or
        labels, legend, per-series styles), as Copy Format and templates store it."""
        st = {k: _clone(g[k]) for k in STYLE_KEYS}

        def ax(a):
            o = _clone(a or {})
            for k in ("min", "max", "label"):
                o.pop(k, None)
            return o
        st["xaxis"], st["yaxis"], st["y2axis"] = ax(g.get("xaxis")), ax(g.get("yaxis")), ax(g.get("y2axis"))
        st["legend"] = _clone(g.get("legend") or {})
        st["series"] = [{k: s[k] for k in ("color", "marker", "ms", "mew", "mec", "fill", "ls", "lw", "alpha", "capsize")
                         if k in s} for s in g["series"]]
        return st

    @staticmethod
    def _apply_style(g, st):
        for k in STYLE_KEYS:
            if k in st:
                g[k] = _clone(st[k])
        for k in ("xaxis", "yaxis", "y2axis"):
            g[k] = {**(g.get(k) or {}), **_clone(st.get(k) or {})}
        g["legend"] = {**(g.get("legend") or {}), **_clone(st.get("legend") or {})}
        if st.get("palette") and not st.get("series"):
            for s in g["series"]:
                s.pop("color", None)
        for i, s in enumerate(g["series"]):
            ss = st["series"][i % len(st["series"])] if st.get("series") else {}
            s.update(_clone(ss))

    def apply_style(self, gid, style: dict):
        g = self._graph(gid)
        self._begin()
        self._apply_style(g, style)

    def copy_format(self, gid):
        self.copied_format = self.style_of(self._graph(gid))
        return self.copied_format

    def paste_format(self, gid) -> bool:
        if not self.copied_format:
            self.status = "Chưa sao chép định dạng nào"
            return False
        self.apply_style(gid, self.copied_format)
        return True

    def templates(self, user_templates=None) -> dict:
        return {**BUILTIN_TEMPLATES, **(user_templates or {})}

    def apply_template(self, gid, name: str, user_templates=None):
        """Apply a built-in journal/slide template or one saved with ``style_of``."""
        t = self.templates(user_templates)[name]
        self.apply_style(gid, {**t, "series": t.get("series") or []})

    # ---- samples
    def open_sample(self, file: str, text: str):
        """Open one of SciPlot's sample figures from its CSV text (``openSample``). Returns the graph."""
        entry = next(s for s in SAMPLES if s[0] == file)
        _, label, kind, extra = entry[:4]
        unstack_by = entry[4] if len(entry) > 4 else None
        cols = sh.aoa_to_cols(sh.text_to_aoa(text, "auto", "."), nhdr=2 if file in _SAMPLE_NHDR2 else 1,
                              locale_dec=self.locale_dec)["cols"]
        self._begin()
        book = self._new_book(re.sub(r"\.csv\Z", "", file), cols)
        self._sync(book)
        if file == "her_rate_demo.csv":
            book["cols"][2]["desig"] = "yEr"
            self._sync(book)
        if file == "rnaseq_top20_demo.csv":
            book["cols"][0]["desig"] = "L"
            self._sync(book)
        target = book

        def by_l(n):
            return next((c["name"] for c in book["cols"] if c["lname"] == n), None)
        if unstack_by:
            target = self.unstack(book["id"], by_l(unstack_by[0]), by_l(unstack_by[1]), by_l(unstack_by[2]),
                                  open_book=False)
        elif sh.looks_long(book) and kind not in TABLE_KINDS:
            f = lambda d: next(c["name"] for c in book["cols"] if c["desig"] == d)  # noqa: E731
            target = self.unstack(book["id"], f("X"), f("Y"), f("L"), open_book=False)
        g = self.plot(kind, target["id"], (), extra, label)
        if target["id"] not in self.P["open"]:
            gi = self.P["open"].index(self.P["active"]) if self.P["active"] in self.P["open"] else -1
            self.P["open"].insert(len(self.P["open"]) if gi < 0 else gi, target["id"])
        return g

    # ---- drawing (engine)
    def render(self, gid, dpi: int = 110) -> dict:
        """Render a graph with the engine: {png, w, h, hits, axes, results, nleg}."""
        return json.loads(self.engine.render_graph(json.dumps(self._graph(gid), ensure_ascii=False), dpi))

    def export(self, gid, fmt: str = "png", dpi: int = 600, transparent: bool = False) -> str:
        """base64 of the exported file (``exportDialog``)."""
        return self.engine.export_graph(json.dumps(self._graph(gid), ensure_ascii=False), fmt, int(dpi), transparent)

    def export_panel(self, gids, ncol: int = 2, tags: str = "(a)", fmt: str = "pdf", dpi: int = 600) -> str:
        gs = [g for g in self.P["graphs"] if g["id"] in set(gids)]
        if not gs:
            raise ValueError("no graph selected")
        return self.engine.export_panel(json.dumps({"graphs": gs, "ncol": int(_or(_js_number(ncol), 2)), "tags": tags},
                                                   ensure_ascii=False), fmt, int(dpi), False)


def _js_truthy(v) -> bool:
    if v is None or v is False or v == "" or (isinstance(v, (int, float)) and not isinstance(v, bool) and (v == 0 or v != v)):
        return False
    return True


def _js_int_if_whole(x):
    """Numbers from ``+v`` stored as int when whole, so saved JSON reads as the web app writes it."""
    if isinstance(x, float) and x == x and x.is_integer() and abs(x) < 2 ** 53:
        return int(x)
    return x
