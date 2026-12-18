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
    commitEdit/sheetKey/sheetCopy -> edit_cell / clear_cell / clear_columns / copy_text
    openWin/closeWin -> open_win / close_win        autosave/restoreAutosave -> autosave_text / restore_autosave
    confirmNewProject -> new_project_cmd
    undo / redo                       renderGraph / exportDialog / panelDialog -> render / export / export_panel
    download (files to save)          exportDialog / panelDialog / copyImage / saveProject ->
                                      export_file / export_panel_file / copy_image_png / project_file

Graph window (the image is drawn by the app; positions are image pixels of the last ``render``):

    gV/setZoom/zoomFit -> view / set_zoom / zoom_fit      hitAt -> hit_at(view["hits"], px, py)
    pxToData/graphHover -> px_to_data / hover_text        graphMouseDown -> mouse_down (per ``tool``)
    startDrag -> drag_moved / drag_end                    startRubber -> rubber_end
    graphDblClick -> double_click                         graphContext -> context_menu / context_action
    fitDialog -> fit_values / apply_fit                   sampleLabelDialog -> set_sample_label
    plotDetails -> plot_details (a PlotDetails session: edit, select, add, delete, up, down,
                   apply_to_all, set_palette, switch_tab, edit/add/delete_refline, apply, ok)

Dialog commands take the dialog's values as keyword arguments (only the fields that change); the
other fields keep the values the dialog would have shown, so the result is what pressing OK does.
``*_values(gid)`` returns those starting values for an app's own dialog.

Where the web app asks the user (confirm/prompt), the method takes the answer as an argument
(``plot(..., unstack_long=True)``) or a helper says what would be affected first
(``graphs_using_book``, ``graphs_using_columns``).

Dialog sessions take typed values: the browser's form clean-up (lower-case colours, a select value
not in its list) is not modelled. Kept from upstream: after ``PlotDetails.apply()`` the session's
series and reference-line lists are the graph's own, so later edits change the graph at once.

Left to the app: drawing the explorer, tabs and worksheet grid, keyboard navigation, the autosave
timer and where its text is kept, and templates in localStorage (pass ``user_templates``).

``tests/test_sciplot_project.py`` runs the original ``app.js`` in Node with its screen stubbed out,
plays the same command scripts on both, and compares the projects after every step.

Deviations from upstream after review #39 (asserted by test_review39_*): ``repaste_flipped`` works only
right after the paste and is refused (status message) once another step, undo or redo followed it, where
upstream reverted that other step (PROJ-02); ``add_text`` ids stay unique when two calls fall in the same
millisecond (PROJ-03); ``to_json`` writes NaN and infinities as null and a lone surrogate as its \\u
escape, as JSON.stringify does (PROJ-05/06); ``_js_number`` follows JavaScript's unary + (no ``1_000``,
``inf`` or ``nan``; ``Infinity`` and 0x/0o/0b literals are numbers) (PROJ-07).

After review #40: ``px_to_data(..., "y2")`` uses the right axis's own scale (the engine reports
``y2scale``; WIN-01); a number field given text that is not a number stays empty, as an
``<input type=number>`` does, and a reference-line value that is not a number is refused (WIN-02); a
refused context-menu entry changes neither the undo nor the redo stack (WIN-03); ``fmt_num`` writes
Infinity, -Infinity and NaN (WIN-05). Kept from upstream (WIN-04): rubber-band zoom limits are rounded to 5
significant digits (with a large offset such as 86400.28-86400.56 s the stored range is 86400-86401), and
only the left axes are zoomed, the right axis keeps its range.
"""
from __future__ import annotations

import base64
import copy
import json
import math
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


def _strict_json(obj, separators=None) -> str:
    """JSON.stringify's output for a project: a NaN or infinite number as null and a lone UTF-16 surrogate as
    its \\u escape, so the text is strict JSON and encodes as UTF-8 (review #39 PROJ-05/06; fix round 3, R44-15
    shares it between the explicit save and the autosave)."""
    def fin(o):
        if isinstance(o, float) and not math.isfinite(o):
            return None
        if isinstance(o, dict):
            return {k: fin(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [fin(v) for v in o]
        return o
    text = json.dumps(fin(obj), ensure_ascii=False, allow_nan=False, separators=separators)
    return re.sub("[\ud800-\udfff]", lambda m: "\\u%04x" % ord(m.group()), text)


# fix round 3, R44-15: what <input type=number> accepts (HTML "valid floating-point number"): no unary +, no
# Infinity, no hexadecimal, digits after a dot, and a finite value (1e400 leaves the field empty)
_HTML_NUM = re.compile(r"-?(\d+(\.\d+)?|\.\d+)([eE][+-]?\d+)?", re.ASCII)


def _html_number(raw):
    """The value of a number field for what was typed, or None (empty field)."""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return float(raw) if math.isfinite(raw) else None
    s = sh._trim(str(raw))
    if not _HTML_NUM.fullmatch(s):
        return None
    v = float(s)
    return v if math.isfinite(v) else None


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
    # JavaScript's grammar, not Python's float(): no "1_000", "inf" or "nan"; "Infinity" and 0x/0o/0b
    # literals are numbers (review #39 PROJ-07)
    if re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", s, re.ASCII):
        return float(s)
    if re.fullmatch(r"[+-]?Infinity", s):
        return float(s.replace("Infinity", "inf"))
    m = re.fullmatch(r"0([xXoObB])([0-9a-fA-F]+)", s)
    if m:
        try:
            return float(int(m.group(2), {"x": 16, "o": 8, "b": 2}[m.group(1).lower()]))
        except ValueError:
            return float("nan")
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

    def __init__(self, engine=None, *, locale_dec: str = ".", data: dict | None = None, dpr: float = 1.0):
        self.engine = engine
        self.dpr = dpr
        self.views: dict = {}
        self.tool = "pointer"
        self.now = lambda: int(time.time() * 1000)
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
        self._ops = getattr(self, "_ops", 0) + 1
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
        self._ops = getattr(self, "_ops", 0) + 1
        self.redo_stack.append(self.snapshot())
        self._restore(self.undo_stack.pop())
        self.status = "Đã hoàn tác"
        return True

    def redo(self) -> bool:
        if not self.redo_stack:
            return False
        self._ops = getattr(self, "_ops", 0) + 1
        self.undo_stack.append(self.snapshot())
        self._restore(self.redo_stack.pop())
        self.status = "Đã làm lại"
        return True

    def _sync(self, book):
        if self.engine is not None:
            self.engine.set_book(json.dumps(book, ensure_ascii=False))

    # ---- files
    def to_json(self) -> str:
        """The .sciplot.json text (``saveProject``). As JSON.stringify: a NaN or infinite number is written as
        null and a lone UTF-16 surrogate as its \\u escape, so the file is strict JSON that the web app opens
        (review #39 PROJ-05, PROJ-06)."""
        return _strict_json(self.P)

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
        self._load_project(p)

    def _load_project(self, p):
        # loadProject: one undo step, not trimmed to 60 and the redo stack kept, as upstream
        self.undo_stack.append(self.snapshot())
        self._ops = getattr(self, "_ops", 0) + 1
        self.P = {**new_project(), **p}
        for b in self.P["books"]:
            self._sync(b)

    def autosave_text(self):
        """What ``autosave`` keeps (localStorage "sciplot.autosave"): the project JSON, or None when it
        has 4.5 million characters or more (the web app then skips the save). Call it after changes,
        e.g. on a timer, and keep the text where the app likes."""
        # fix round 3, R44-15: the same strict serialisation as to_json (no Infinity, lone surrogates escaped)
        s = _strict_json(self.P, separators=(",", ":"))
        return s if _utf16_len(s) < 4.5e6 else None

    def restore_autosave(self, text) -> bool:
        """``restoreAutosave``: reopen the kept session (one undo step); False when there is none."""
        if not text:
            self.status = "Không có phiên làm việc nào được lưu tạm trên trình duyệt này"
            return False
        self._load_project(json.loads(text))
        self.status = "Đã khôi phục phiên làm việc trước"
        return True

    def new_project_cmd(self, confirm: bool = True) -> bool:
        """``confirmNewProject``: close the project and start an empty one (undoable). ``confirm`` is
        the answer to "Đóng project hiện tại và bắt đầu project mới?"."""
        if confirm:
            self._load_project(new_project())
        return bool(confirm)

    # ---- windows (openWin / closeWin; the explorer and tab widgets are the app's)
    def open_win(self, oid):
        """Open a workbook or graph in a tab and make it active (no undo step)."""
        if oid not in self.P["open"]:
            self.P["open"].append(oid)
        self.P["active"] = oid

    def close_win(self, oid):
        """Close a tab; if it was active, the last open tab becomes active (or none)."""
        P = self.P
        P["open"] = [x for x in P["open"] if x != oid]
        if P["active"] == oid:
            P["active"] = P["open"][-1] if P["open"] else None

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
        self._begin()
        self.last_paste = {"text": text, "book": book_id, "transposed": p["transposed"], "r": row, "c": col,
                           "op": self._ops}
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
        if lp.get("op") != getattr(self, "_ops", 0):  # another step came after the paste (review #39 PROJ-02)
            self.status = "Đã có thao tác khác sau lần dán: không đổi chiều được"
            return None
        self.undo()
        if not self.by_id(lp["book"]):
            return None
        self.P["active"] = lp["book"]
        return self.paste(lp["book"], lp["text"], lp["r"], lp["c"], not lp["transposed"])

    # ---- worksheet editing (commitEdit / sheetKey / clearColumns / sheetCopy)
    def edit_cell(self, book_id, row: int, col: int, text: str) -> bool:
        """Type ``text`` into a cell and press Enter (``startEdit`` + ``commitEdit``). ``row`` counts
        from 0; -1, -2, -3 are the Long Name, Units and Comments rows. Nothing changes (no undo step)
        when the text equals what the cell showed; a data cell gets ``parse_cell(text)`` (number,
        text or None), a header cell the trimmed text. The column must exist."""
        book = self._book(book_id)
        c = book["cols"][col]
        if row < 0:
            key = META_ROWS[-1 - row]
            orig = c.get(key) or ""
        else:
            orig = cell_text(c["data"][row] if row < len(c["data"]) else None)
        if text == orig:
            return False
        self._begin()
        if row < 0:
            c[key] = sh._trim(text)
        else:
            while len(c["data"]) <= row:
                c["data"].append(None)
            c["data"][row] = sh.parse_cell(text, locale_dec=self.locale_dec)
        self._sync(book)
        return True

    def clear_cell(self, book_id, row: int, col: int):
        """Delete/Backspace on one cell (always one undo step, as upstream)."""
        book = self._book(book_id)
        self._begin()
        c = book["cols"][col]
        if row < 0:
            c[META_ROWS[-1 - row]] = ""
        elif row < len(c["data"]):
            c["data"][row] = None
        self._sync(book)

    def clear_columns(self, book_id, cols):
        """Delete/Backspace with whole columns selected: their data is emptied (headers kept)."""
        book = self._book(book_id)
        self._begin()
        for j in cols:
            book["cols"][j]["data"] = []
        self._sync(book)

    def copy_text(self, book_id, cols=None, row: int = 0, col: int = 0) -> str:
        """Ctrl+C in a worksheet (``sheetCopy``): the selected columns as tab-separated text with the
        display names as first line, or the one selected cell's text."""
        book = self._book(book_id)
        if cols:
            idx = sorted(cols)
            n = max(len(book["cols"][j]["data"]) for j in idx)
            lines = ["\t".join(sh.disp_name(book["cols"][j]) for j in idx)]
            for r in range(n):
                lines.append("\t".join(cell_text(book["cols"][j]["data"][r] if r < len(book["cols"][j]["data"]) else None)
                                       for j in idx))
            return "\n".join(lines)
        c = book["cols"][col]
        if row < 0:
            return c.get(META_ROWS[-1 - row]) or ""
        return cell_text(c["data"][row] if row < len(c["data"]) else None)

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
        if not tid:  # unique even for two calls in the same millisecond (review #39 PROJ-03)
            base = tid = f"t{self.now()}"
            k = 1
            while any(x.get("id") == tid for x in g["texts"]):
                tid = f"{base}_{k}"
                k += 1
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

    # ---- graph window: zoom, pointer, drag, rubber band, double click, context menu
    def view(self, gid) -> dict:
        """The view state of a graph window (``gV``): sel, zoom, dpi, css, and after ``render``
        hits, axes and results."""
        return self.views.setdefault(gid, {"sel": None, "zoom": 1, "dpi": 110 * self.dpr, "css": 1 / self.dpr})

    def set_zoom(self, gid, z: float) -> bool:
        """Zoom a graph window (25 %–600 %). Returns True when the graph should be rendered again at
        the new resolution (the image is then scaled by ``view(gid)["css"]`` meanwhile)."""
        V = self.view(gid)
        z = min(ZMAX, max(ZMIN, z))
        V["zoom"] = z
        V["css"] = 110 * z / V["dpi"]
        return abs(render_dpi(z, self.dpr) - V["dpi"]) > 4

    def zoom_fit(self, gid, image_w: int, image_h: int, client_w: float, client_h: float) -> bool:
        """Zoom so the rendered image (natural size in px) fits the window client area (28 px margins)."""
        V = self.view(gid)
        cw, ch = image_w * V["css"], image_h * V["css"]
        return self.set_zoom(gid, V["zoom"] * min((client_w - 56) / cw, (client_h - 56) / ch))

    def px_to_data(self, gid, px: float, py: float, axis_key: str = "y"):
        V = self.views.get(gid)
        return px_to_data(V.get("axes") if V else None, px, py, axis_key)

    def hover_text(self, gid, px: float, py: float) -> str:
        """The coordinates shown in the status bar under the pointer ("" outside the plot)."""
        d = self.px_to_data(gid, px, py)
        return f"X = {fmt_num(d['x'])}   Y = {fmt_num(d['y'])}" if d and d["inside"] else ""

    def add_refline(self, gid, orient: str, value: float) -> dict:
        """A dashed grey reference line at Y (orient "h") or X ("v"), value kept to 5 digits."""
        g = self._graph(gid)
        self._begin()
        g["reflines"] = _js_or_list(g.get("reflines"))
        r = {"id": f"r{self.now()}", "orient": orient, "value": _to_precision(value, 5), "ls": "dash",
             "color": "#777777", "lw": 1}
        g["reflines"].append(r)
        return r

    def mouse_down(self, gid, px: float, py: float, hit=None) -> dict:
        """Left button pressed at image pixel (px, py) with the current ``tool``; ``hit`` is the part
        under the pointer (``hit_at``). Returns what the app should do next:

        * ``{"action": "text_dialog", "at": [fx, fy]}``: open the text dialog for a new text there;
        * ``{"action": "refline", "refline": {...}}``: a reference line was added (tool back to pointer);
        * ``{"action": "rubber"}``: start a zoom rectangle, finish with ``rubber_end``;
        * ``{"action": "drag", "target": hit, "click_sel": ...}``: drag a legend or text, finish with
          ``drag_end``;
        * ``{"action": "select", "sel": ...}``: selection changed (or cleared)."""
        V = self.view(gid)
        tool = self.tool
        if tool in ("text", "hline", "vline"):
            d = self.px_to_data(gid, px, py)
            if not d:
                return {"action": None}
            self.tool = "pointer"
            if tool == "text":
                return {"action": "text_dialog", "at": [max(0, min(0.98, d["fx"])), max(0.02, min(1, d["fy"]))]}
            r = self.add_refline(gid, "h" if tool == "hline" else "v", d["y"] if tool == "hline" else d["x"])
            return {"action": "refline", "refline": r}
        if tool == "zoom":
            return {"action": "rubber"}
        V["sel"] = {"kind": hit["kind"], "id": hit.get("id"), "index": hit.get("index")} if hit else None
        if hit and hit["kind"] in ("legend", "text", "legend_entry"):
            target = next((k for k in V.get("hits", []) if k["kind"] == "legend"), None) \
                if hit["kind"] == "legend_entry" else hit
            if target:
                return {"action": "drag", "target": target,
                        "click_sel": {"kind": "legend_entry", "index": hit.get("index")} if hit["kind"] == "legend_entry" else None}
        return {"action": "select", "sel": V["sel"]}

    def drag_moved(self, gid, x0, y0, x, y) -> bool:
        """Has the pointer moved far enough (3 screen px) to count as a drag?"""
        return math.hypot(x - x0, y - y0) * self.view(gid)["css"] > 3

    def drag_end(self, gid, target: dict, x0: float, y0: float, x: float, y: float, moved: bool | None = None) -> bool:
        """Drop a dragged legend, text, fit equation or sample label: its top-left corner moves by the
        pointer offset and is stored as a fraction of the axes box (4 decimals)."""
        if moved is None:
            moved = self.drag_moved(gid, x0, y0, x, y)
        if not moved:
            return False
        A = self.view(gid)["axes"][0]
        ax0, ay0, ax1, ay1 = A["box"]
        L, T = target["box"][0] + (x - x0), target["box"][1] + (y - y0)
        fx, fy = _to_fixed4((L - ax0) / (ax1 - ax0)), _to_fixed4((ay1 - T) / (ay1 - ay0))
        g = self._graph(gid)
        hid = js_id = str(target.get("id"))
        self._begin()
        if target["kind"] == "legend":
            g["legend"] = g.get("legend") or {}
            g["legend"]["loc"] = [fx, fy]
        elif hid.startswith("fit:"):
            i = _js_index(js_id[4:])
            if i is not None and 0 <= i < len(g["series"]):
                g["series"][i]["fit_pos"] = [fx, fy]
        elif hid.startswith("slab:"):
            i = _js_index(js_id[5:])
            if i is not None and 0 <= i < len(g["series"]):
                g["series"][i]["label_pos"] = [fx, fy]
        else:
            t = next((t for t in g["texts"] if t["id"] == target.get("id")), None)
            if t:
                t["x"], t["y"] = fx, fy
        return True

    def rubber_end(self, gid, x0: float, y0: float, x: float, y: float) -> bool:
        """Zoom to the dragged rectangle: axis limits to 5 digits, tick steps back to automatic.
        Rectangles under 6 px either way are ignored."""
        if abs(x - x0) < 6 or abs(y - y0) < 6:
            return False
        a, b = self.px_to_data(gid, x0, y0), self.px_to_data(gid, x, y)
        g = self._graph(gid)
        self._begin()
        g["xaxis"] = g.get("xaxis") or {}
        g["yaxis"] = g.get("yaxis") or {}
        g["xaxis"]["min"], g["xaxis"]["max"] = _to_precision(min(a["x"], b["x"]), 5), _to_precision(max(a["x"], b["x"]), 5)
        g["yaxis"]["min"], g["yaxis"]["max"] = _to_precision(min(a["y"], b["y"]), 5), _to_precision(max(a["y"], b["y"]), 5)
        g["xaxis"]["step"] = None
        g["yaxis"]["step"] = None
        self.status = "Đã phóng to — Ctrl+R (Rescale) để trở lại"
        return True

    @staticmethod
    def double_click(hit) -> dict:
        """Which dialog a double click opens: {"dialog": "page" | "axis" | "legend" | "plot_details" |
        "title" | "text" | "sample_label", plus "which", "focus", "index" or "id"}."""
        if not hit:
            return {"dialog": "page"}
        k, hid = hit["kind"], str(hit.get("id"))
        table = {"xaxis": {"dialog": "axis", "which": "x"}, "xlabel": {"dialog": "axis", "which": "x", "focus": "label"},
                 "yaxis": {"dialog": "axis", "which": "y"}, "ylabel": {"dialog": "axis", "which": "y", "focus": "label"},
                 "y2axis": {"dialog": "axis", "which": "y2"}, "y2label": {"dialog": "axis", "which": "y2", "focus": "label"},
                 "legend": {"dialog": "legend"}, "legend_entry": {"dialog": "plot_details", "index": hit.get("index")},
                 "title": {"dialog": "title"}, "plot": {"dialog": "plot_details", "index": None}}
        if k == "text":
            if hid.startswith("fit:"):
                return {"dialog": "plot_details", "index": _js_index(hid[4:])}
            if hid.startswith("slab:"):
                return {"dialog": "sample_label", "index": _js_index(hid[5:])}
            return {"dialog": "text", "id": hit.get("id")}
        return table.get(k, {"dialog": "plot_details", "index": None})

    def context_menu(self, gid, hit=None):
        """Right-click menu: a list of (key, label) and "-" separators, in the web app's order.
        Run an entry with ``context_action``."""
        g = self._graph(gid)
        L = g.get("legend")
        items = [("plot_details", "Plot Details…"), ("axis_x", "Trục X…"), ("axis_y", "Trục Y…"), ("legend", "Chú giải…"),
                 ("page", "Trang & khung…"), "-",
                 ("add_text", "Thêm chữ tại đây"), ("add_hline", "Thêm đường ngang tại đây"),
                 ("add_vline", "Thêm đường dọc tại đây"),
                 ("toggle_legend", "Hiện chú giải" if L and L.get("show") is False else "Ẩn chú giải"),
                 ("title", "Tiêu đề…"), "-", ("rescale", "Rescale"), ("copy_image", "Sao chép hình"), ("export", "Xuất hình…")]
        hid = str(hit.get("id")) if hit else ""
        if hit and hit["kind"] == "text" and hid.startswith("slab:"):
            items[:0] = [("sample_label", "Sửa tên mẫu…"), ("hide_label", "Ẩn tên này"), ("reset_label_pos", "Đặt lại vị trí"),
                         ("reset_all_label_pos", "Đặt lại vị trí mọi tên mẫu"), "-"]
        elif hit and hit["kind"] == "text" and hid.startswith("fit:"):
            items[:0] = [("fit_details", "Tuỳ chỉnh fit…"), ("hide_fit_eq", "Ẩn phương trình"), ("clear_fit", "Xoá đường fit"), "-"]
        elif hit and hit["kind"] == "text":
            items[:0] = [("edit_text", "Sửa chữ…"), ("delete_text", "Xoá chữ này"), "-"]
        if g["kind"] in FIT_KINDS:
            items.insert(len(items) - 4, ("fit", "Fit tuyến tính / đa thức…"))
        return items

    def context_action(self, gid, key: str, hit=None, px: float | None = None, py: float | None = None):
        """Run a context-menu entry. Entries that open a dialog return {"dialog": ...} (as
        ``double_click``); the others change the graph and return None."""
        g = self._graph(gid)
        d = self.px_to_data(gid, px, py) if px is not None else None
        hid = str(hit.get("id")) if hit else ""
        dialogs = {"plot_details": {"dialog": "plot_details", "index": None}, "axis_x": {"dialog": "axis", "which": "x"},
                   "axis_y": {"dialog": "axis", "which": "y"}, "legend": {"dialog": "legend"}, "page": {"dialog": "page"},
                   "title": {"dialog": "title"}, "export": {"dialog": "export"}, "fit": {"dialog": "fit"},
                   "copy_image": {"dialog": "copy_image"}}
        if key in dialogs:
            return dialogs[key]
        if key == "add_text":
            return {"dialog": "text", "at": [d["fx"], d["fy"]]} if d else None
        if key in ("add_hline", "add_vline"):
            if d:
                self._begin()
                g["reflines"].append({"id": f"r{self.now()}", "orient": "h" if key == "add_hline" else "v",
                                      "value": _to_precision(d["y"] if key == "add_hline" else d["x"], 5),
                                      "ls": "dash", "color": "#777777", "lw": 1})
            return None
        if key == "toggle_legend":
            self._begin()
            g["legend"] = g.get("legend") or {}
            g["legend"]["show"] = g["legend"].get("show") is False
            return None
        if key == "rescale":
            self.rescale(gid)
            return None
        if key == "sample_label":
            return {"dialog": "sample_label", "index": _js_index(hid[5:])}
        if key == "fit_details":
            return {"dialog": "plot_details", "index": _js_index(hid[4:])}
        if key == "edit_text":
            return {"dialog": "text", "id": hit.get("id")}
        # check the entry and the series it names before the undo step, so a refused call changes nothing
        # (neither the undo nor the redo stack; review #40 WIN-03)
        if key not in ("hide_label", "reset_label_pos", "reset_all_label_pos", "hide_fit_eq", "clear_fit", "delete_text"):
            raise KeyError(key)
        if key in ("hide_label", "reset_label_pos", "hide_fit_eq", "clear_fit"):
            k = _js_index(hid[5:] if key in ("hide_label", "reset_label_pos") else hid[4:])
            if k is None or not 0 <= k < len(g["series"]):  # JS: series[k] undefined -> TypeError
                raise TypeError(f"{key}: no series {hid!r}")
        self._begin()
        if key == "hide_label":
            g["series"][_js_index(hid[5:])]["label_hide"] = True
        elif key == "reset_label_pos":
            g["series"][_js_index(hid[5:])].pop("label_pos", None)
        elif key == "reset_all_label_pos":
            for x in g["series"]:
                x.pop("label_pos", None)
        elif key == "hide_fit_eq":
            g["series"][_js_index(hid[4:])]["fit_eq"] = False
        elif key == "clear_fit":
            clear_fit(g["series"][_js_index(hid[4:])])
        elif key == "delete_text":
            g["texts"] = [t for t in g["texts"] if t["id"] != hit.get("id")]
        return None

    # ---- fit, sample label and plot details dialogs
    def fit_values(self, gid) -> dict:
        """Starting values of the fit dialog: fit settings of the first fitted series, and s_i (which
        series the fit applies to)."""
        g = self._graph(gid)
        first = next((s for s in g["series"] if s.get("fit")), {})
        v = {"fit": first.get("fit") or "linear", "fit_from": first.get("fit_from"), "fit_to": first.get("fit_to"),
             "fit_eq": first.get("fit_eq") is not False, "fit_extend": bool(first.get("fit_extend")),
             "fit_color": first.get("fit_color") or None, "fit_ls": first.get("fit_ls") or "solid",
             "fit_lw": first.get("fit_lw"), "fit_size": first.get("fit_size")}
        anyfit = any(x.get("fit") for x in g["series"])
        for i, s in enumerate(g["series"]):
            v[f"s_{i}"] = len(g["series"]) == 1 or bool(s.get("fit")) or not anyfit
        return v

    def apply_fit(self, gid, *, to_scatter: bool = True, **changes) -> bool:
        """Fit dialog OK (``fitDialog``): fit (``""`` removes it), fit_from, fit_to, fit_eq, fit_extend,
        fit_color, fit_ls, fit_lw, fit_size, s_0, s_1… Graph kinds without fits are first changed to
        scatter (one undo step) when ``to_scatter``, else nothing happens (returns False)."""
        g = self._graph(gid)
        if g["kind"] not in FIT_KINDS:
            if not to_scatter:
                return False
            self._begin()
            g["kind"] = "scatter"
            g["opts"] = {}
        vals = {**self.fit_values(gid), **changes}
        self._begin()
        for i, s in enumerate(g["series"]):
            if not vals.get(f"s_{i}"):
                continue
            if not vals.get("fit"):
                clear_fit(s)
                continue
            for k in FIT_KEYS:
                if k == "fit_pos":
                    continue
                x = vals.get(k)
                if x is None or x == "":
                    s.pop(k, None)
                else:
                    s[k] = x
            if s.get("fit_eq") is True:
                del s["fit_eq"]
            if not s.get("fit_extend"):
                s.pop("fit_extend", None)
        return True

    def sample_label_values(self, gid, i: int) -> dict:
        s0 = self._graph(gid)["series"][i]
        return {"label": s0.get("label") or "", "label_size": s0.get("label_size"), "label_color": s0.get("label_color") or None,
                "label_bold": bool(s0.get("label_bold")), "show": not s0.get("label_hide")}

    def set_sample_label(self, gid, i: int, **changes):
        """Sample-label dialog OK: label, label_size, label_color, label_bold, show."""
        g = self._graph(gid)
        if not (0 <= i < len(g["series"])):
            return
        s0 = g["series"][i]
        vv = {**self.sample_label_values(gid, i), **changes}
        self._begin()
        for k in ("label", "label_size", "label_color"):
            if vv[k] is None or vv[k] == "":
                s0.pop(k, None)
            else:
                s0[k] = vv[k]
        if vv["label_bold"]:
            s0["label_bold"] = True
        else:
            s0.pop("label_bold", None)
        if vv["show"]:
            s0.pop("label_hide", None)
        else:
            s0["label_hide"] = True

    def reset_sample_label(self, gid, i: int):
        """The sample-label dialog's "reset position" button."""
        g = self._graph(gid)
        self._begin()
        g["series"][i].pop("label_pos", None)

    def plot_details(self, gid, focus: int | None = None) -> "PlotDetails":
        """Open a Plot Details session (``plotDetails``): edit series, options and reference lines on
        a working copy, then ``ok()`` or ``apply()``."""
        return PlotDetails(self, gid, focus)

    # ---- drawing (engine)
    def render(self, gid, dpi: int | None = None) -> dict:
        """Render a graph with the engine: {png, w, h, hits, axes, results, nleg}. Without ``dpi`` the
        resolution follows the graph's zoom (``render_dpi``). The hits and axes are kept in
        ``view(gid)`` for the interaction methods."""
        V = self.view(gid)
        dpi = render_dpi(V["zoom"], self.dpr) if dpi is None else dpi
        out = json.loads(self.engine.render_graph(json.dumps(self._graph(gid), ensure_ascii=False), dpi))
        V.update(hits=out["hits"], axes=out["axes"], results=out["results"], dpi=dpi, css=110 * V["zoom"] / dpi)
        return out

    def copy_image(self, gid) -> str:
        """base64 PNG at 300 dpi, what "Copy image" puts on the clipboard."""
        return self.engine.export_graph(json.dumps(self._graph(gid), ensure_ascii=False), "png", 300, False)

    def export(self, gid, fmt: str = "png", dpi: int = 600, transparent: bool = False) -> str:
        """base64 of the exported file (``exportDialog``)."""
        return self.engine.export_graph(json.dumps(self._graph(gid), ensure_ascii=False), fmt, int(dpi), transparent)

    def export_panel(self, gids, ncol: int = 2, tags: str = "(a)", fmt: str = "pdf", dpi: int = 600) -> str:
        gs = [g for g in self.P["graphs"] if g["id"] in set(gids)]
        if not gs:
            raise ValueError("no graph selected")
        return self.engine.export_panel(json.dumps({"graphs": gs, "ncol": int(_or(_js_number(ncol), 2)), "tags": tags},
                                                   ensure_ascii=False), fmt, int(dpi), False)

    # ---- files to save (exportDialog / panelDialog / copyImage / saveProject)
    def export_values(self, gid) -> dict:
        """The export dialog's starting values: png, 600 dpi, opaque, file name = graph name."""
        return {"fmt": "png", "dpi": 600, "tr": False, "name": self._graph(gid)["name"]}

    def export_file(self, gid, fmt: str = "png", dpi: int = 600, transparent: bool = False,
                    name: str | None = None) -> dict:
        """What the export dialog downloads: {"name", "mime", "data": bytes}. The file name is
        ``name or graph name`` plus the format's extension (``.tif`` for tiff)."""
        g = self._graph(gid)
        b64 = self.export(gid, fmt, dpi, transparent)
        return {"name": export_filename(name or g["name"], fmt), "mime": MIME[fmt], "data": base64.b64decode(b64)}

    def panel_values(self) -> dict:
        """The figure (panel) dialog's starting values: every graph ticked, min(2, graphs) columns,
        tags (a), pdf, 600 dpi, file name Figure."""
        if not self.P["graphs"]:
            raise ValueError("Chưa có graph nào")
        v = {"ncol": min(2, len(self.P["graphs"])), "tags": "(a)", "fmt": "pdf", "dpi": 600, "name": "Figure"}
        for g in self.P["graphs"]:
            v["g_" + str(g["id"])] = True
        return v

    def export_panel_file(self, gids, ncol: int = 2, tags: str = "(a)", fmt: str = "pdf", dpi: int = 600,
                          name: str = "Figure") -> dict:
        """What the figure dialog downloads: {"name", "mime", "data": bytes}. The file name is
        ``name`` as typed (empty stays empty, as upstream) plus the extension."""
        b64 = self.export_panel(gids, ncol, tags, fmt, dpi)
        return {"name": export_filename(name, fmt), "mime": MIME[fmt], "data": base64.b64decode(b64)}

    def copy_image_png(self, gid) -> bytes:
        """The PNG bytes (300 dpi) "Copy image" puts on the clipboard as image/png."""
        return base64.b64decode(self.copy_image(gid))

    def project_file(self) -> dict:
        """What "Save project" downloads: {"name", "mime": application/json, "data": bytes}."""
        return {"name": self.project_filename(), "mime": "application/json", "data": self.to_json().encode("utf-8")}


META_ROWS = ("lname", "units", "comment")     # rows -1, -2, -3 of a worksheet


def _utf16_len(s: str) -> int:
    return len(s.encode("utf-16-le")) // 2


def cell_text(v) -> str:
    """A cell as the worksheet shows it (``cellText``): numbers with 10 significant digits, or
    exponential with 5 decimals from 1e6 up and below 1e-4; empty for None."""
    if v is None:
        return ""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if abs(v) >= 1e6 or (abs(v) < 1e-4 and v != 0):
            return _to_exponential(v, 5)
        return sh.js_str(_to_precision(v, 10))
    return sh.js_str(v)


MIME = {"png": "image/png", "pdf": "application/pdf", "svg": "image/svg+xml", "tiff": "image/tiff"}


def export_filename(name: str, fmt: str) -> str:
    """``name.ext`` as the export dialogs write it: tiff is saved as ``.tif``."""
    return f"{name}.{'tif' if fmt == 'tiff' else fmt}"


def _js_truthy(v) -> bool:
    if v is None or v is False or v == "" or (isinstance(v, (int, float)) and not isinstance(v, bool) and (v == 0 or v != v)):
        return False
    return True


def _js_or_list(v):
    """``v || []``: an empty list is kept (it is truthy in JS), so lists stay shared as upstream."""
    return v if _js_truthy(v) else []


def _js_int_if_whole(x):
    """Numbers from ``+v`` stored as int when whole, so saved JSON reads as the web app writes it."""
    if isinstance(x, float) and x == x and x.is_integer() and abs(x) < 2 ** 53:
        return int(x)
    return x


# ------------------------------------------------------------------ graph window helpers
ZMIN, ZMAX = 0.25, 6
ZSTEPS = [25, 50, 75, 100, 125, 150, 200, 300, 400, 600]
FIT_KINDS = ("line", "scatter", "linesymbol", "area", "xps")
REFLINE_KINDS = ("lsv", "tafel", "cv", "spectra", "bet", "tauc", "cdl", "nyquist")
MARKERS = ["default", "none", "circle", "square", "triangle", "down", "diamond", "star", "pentagon", "hexagon", "plus", "cross"]
HATCHES = ["", "///", "\\\\\\", "xxx", "|||", "---", "...", "ooo"]
FIT_TYPES = ["", "linear", "linear0", "poly2", "poly3"]
BOOL_DEFAULTS = {"hide_y": True, "normalize": True, "calc": True, "lines": True, "equal": True, "scale": True,
                 "ellipse": True, "points": True, "cluster_rows": True, "cluster_cols": True}
_ECHEM = [("ref", "sel"), ("pH", "number", "ref_not_rhe"), ("E_ref", "number"), ("current_unit", "sel"), ("area", "number"), ("R", "number")]
# KIND_OPTS of app.js: (key, field type[, show rule]) per graph kind, in dialog order
KIND_OPTS = {
    "xps": [("peak_fill", "sel"), ("fill_alpha", "number"), ("hatch", "sel"), ("hide_y", "bool")],
    "column": [("mode", "sel"), ("total_labels", "bool"), ("gradient", "gradient"), ("value_labels", "bool"),
               ("value_fmt", "text"), ("rotate_x", "number"), ("width", "number"), ("edgecolor", "color")],
    "spectra": [("kind", "sel"), ("normalize", "bool"), ("offset", "number"), ("smooth", "number"), ("labels", "sel"),
                ("label_size", "number"), ("first_on_top", "bool"), ("phases", "text"), ("hkl", "text")],
    "lsv": _ECHEM + [("reaction", "sel"), ("j_mark", "number")],
    "tafel": _ECHEM + [("reaction", "sel"), ("fit_range", "pair"), ("slope_labels", "sel")],
    "cv": list(_ECHEM), "cdl": [("half", "bool")],
    "nyquist": [("lines", "bool"), ("equal", "bool"), ("unit", "text")],
    "bet": [("calc", "bool")],
    "tauc": [("transition", "sel"), ("fit_range", "text"), ("energy_input", "bool")],
    "box": [("kind", "sel"), ("points", "bool"), ("filled", "bool"), ("show_mean", "bool")],
    "histogram": [("bins", "number"), ("binwidth", "number"), ("density", "bool"), ("kde", "bool"), ("multiple", "sel")],
    "pca": [("scale", "bool"), ("ellipse", "bool"), ("level", "number"), ("loadings", "bool")],
    "heatmap": [("scale", "sel"), ("cluster_rows", "bool"), ("cluster_cols", "bool"), ("cmap", "sel"),
                ("cutree_rows", "number"), ("cutree_cols", "number"), ("show_values", "bool")],
    "volcano": [("fc_thr", "number"), ("p_thr", "number"), ("top", "number")],
}
_FIT_FIELDS = [("fit", "sel"), ("fit_from", "number", "fit"), ("fit_to", "number", "fit"), ("fit_eq", "bool", "fit"),
               ("fit_extend", "bool", "fit"), ("fit_color", "color", "fit"), ("fit_ls", "sel", "fit"),
               ("fit_lw", "number", "fit"), ("fit_size", "number", "fit")]
_SERIES_STYLE_KEYS = ["marker", "ms", "mew", "mec", "fill", "ls", "lw", "alpha", "capsize"]


def render_dpi(zoom: float, dpr: float = 1.0) -> int:
    """Resolution to render a graph at for a zoom level (72–450 dpi)."""
    return _js_round(min(450, max(72, 110 * dpr * zoom)))


def _js_round(x: float) -> int:
    return math.floor(x + 0.5)


def wheel_zoom(zoom: float, delta_y: float, ctrl: bool, meta: bool = False) -> float:
    """New zoom after a Ctrl/⌘ + wheel (or pinch) event; clamp it with ``Project.set_zoom``."""
    k = 0.012 if (ctrl and not meta and abs(delta_y) < 20) else 0.0022
    return zoom * math.exp(-delta_y * k)


def zoom_choices(zoom: float):
    """Entries of the zoom box: (value, label, selected); the current zoom is added when not a step."""
    pct = _js_round(zoom * 100)
    out = [] if pct in ZSTEPS else [(pct, f"{pct}%", True)]
    out += [(v, f"{v}%", v == pct) for v in ZSTEPS]
    return out + [("fit", "Vừa khung", False)]


def px_to_data(axes, px: float, py: float, axis_key: str = "y"):
    """Image pixel -> {fx, fy (fractions of the first axes box), x, y (data), inside}; None without axes."""
    A = axes[0] if axes else None
    if not A:
        return None
    x0, y0, x1, y1 = A["box"]
    fx, fy = (px - x0) / (x1 - x0), (y1 - py) / (y1 - y0)

    def conv(f, lim, scale):
        if scale == "log":
            return 10 ** (math.log10(lim[0]) + f * (math.log10(lim[1]) - math.log10(lim[0])))
        return lim[0] + f * (lim[1] - lim[0])
    right = axis_key == "y2" and A.get("y2lim")
    ylim = A["y2lim"] if right else A["ylim"]
    yscale = A.get("y2scale", A.get("yscale")) if right else A.get("yscale")  # review #40 WIN-01
    return {"fx": fx, "fy": fy, "x": conv(fx, A["xlim"], A.get("xscale")), "y": conv(fy, ylim, yscale),
            "inside": 0 <= fx <= 1 and 0 <= fy <= 1}


def _to_precision(x, p: int) -> float:
    """``+x.toPrecision(p)``: p significant digits, halves away from zero, on the exact binary value."""
    x = float(x)
    if x == 0 or not math.isfinite(x):
        return x
    d = Decimal(x)
    r = d.quantize(Decimal(1).scaleb(d.adjusted() - p + 1), rounding=ROUND_HALF_UP)
    return float(r)


def _to_exponential(x: float, digits: int) -> str:
    """``x.toExponential(digits)``"""
    d = Decimal(float(x))
    e = d.adjusted()
    r = d.quantize(Decimal(1).scaleb(e - digits), rounding=ROUND_HALF_UP)
    if r.adjusted() != e:
        e = r.adjusted()
        r = d.quantize(Decimal(1).scaleb(e - digits), rounding=ROUND_HALF_UP)
    m = r.scaleb(-e)
    return f"{m:.{digits}f}e{'+' if e >= 0 else '-'}{abs(e)}"


def fmt_num(v: float) -> str:
    """Number as the status bar shows it: 5 significant digits, exponent outside 1e-3…1e4."""
    if not math.isfinite(v):  # as JavaScript: Infinity, -Infinity, NaN (review #40 WIN-05)
        return "NaN" if v != v else ("Infinity" if v > 0 else "-Infinity")
    if abs(v) >= 1e4 or (abs(v) < 1e-3 and v != 0):
        return _to_exponential(v, 3)
    return sh.js_str(_to_precision(v, 5))


def hit_at(hits, px: float, py: float):
    """The clickable part under an image pixel: the highest priority box containing it (the last
    one listed on ties), as the stacked overlay boxes of the web app resolve it."""
    found = None
    for h in sorted(hits, key=lambda h: h["prio"]):
        x0, y0, x1, y1 = h["box"]
        if x0 <= px < x1 and y0 <= py < y1:
            found = h
    return found


def same_hit(a, b) -> bool:
    return bool(a and b and a["kind"] == b["kind"] and
                ((a.get("id") or a.get("index") or "") == (b.get("id") or b.get("index") or "")))


def hit_title(h) -> str:
    return {"plot": "Vùng vẽ — bấm đúp: Plot Details", "xaxis": "Trục X — bấm đúp để chỉnh",
            "yaxis": "Trục Y — bấm đúp để chỉnh", "y2axis": "Trục Y phải — bấm đúp",
            "xlabel": "Nhãn trục X — bấm đúp để sửa", "ylabel": "Nhãn trục Y — bấm đúp để sửa", "y2label": "Nhãn trục Y phải",
            "title": "Tiêu đề", "legend": "Chú giải — kéo để di chuyển, bấm đúp để chỉnh",
            "legend_entry": "Series — bấm đúp để đổi màu, ký hiệu, nét",
            "text": "Chữ — kéo để di chuyển, bấm đúp để sửa"}.get(h["kind"], h["kind"])


def clear_fit(s: dict) -> None:
    for k in FIT_KEYS:
        s.pop(k, None)


def _js_index(s: str):
    """``+s`` used as an array index: an int, or None when it is not one."""
    try:
        f = float(s) if sh._trim(s) else 0.0
    except ValueError:
        return None
    return int(f) if f == f and f.is_integer() else None


def series_fields(kind: str):
    """The fields of the Plot Details series tab for a graph kind: (key, type[, show rule])."""
    generic = kind in ("line", "scatter", "linesymbol", "area", "column", "xps")
    lineish = generic and kind != "column"
    F = [("label", "text"), ("y", "sel")]
    if kind == "column":
        F.append(("plot_as", "sel"))
    if kind not in TABLE_KINDS:
        F.append(("x", "sel"))
    if generic:
        F.append(("yerr", "sel"))
    if kind == "xps":
        F.append(("role", "sel"))
    F.append(("color", "color"))
    if generic:
        F += [("marker", "sel"), ("ms", "number"), ("mew", "number"), ("mec", "color"), ("fill", "sel"), ("ls", "sel")]
    F.append(("lw", "number"))
    if generic:
        F += [("alpha", "number"), ("capsize", "number"), ("y2", "bool")]
    if lineish:
        F += [("fill_mode", "sel"), ("fill_to", "sel"), ("fill_color", "color"), ("fill_alpha", "number"), ("hatch", "sel")]
        F += _FIT_FIELDS
    F.append(("visible", "bool"))
    return F


def _shown(field, v) -> bool:
    rule = field[2] if len(field) > 2 else None
    if rule is None:
        return True
    if rule == "fit":
        return _js_truthy(v.get("fit"))
    if rule == "ref_not_rhe":
        return _js_truthy(v.get("ref")) and v.get("ref") != "RHE"
    raise AssertionError(rule)


def _form_value(t: str, raw):
    """What a dialog field gives back for the value it shows (or the user typed). Values are taken
    as typed: the browser's own form clean-up (lower-case colours, options not in the list) is the
    app's business."""
    if raw is None:
        return {"text": "", "textarea": "", "sel": "", "number": None, "bool": False, "color": None,
                "pair": None, "gradient": None}[t]
    if t in ("text", "textarea", "sel"):
        return sh.js_str(raw)
    if t == "bool":
        return _js_truthy(raw)
    if t == "number":
        if raw == "":
            return None
        # text that is not a number ("1,5", "Infinity", "1e400") leaves the field empty, as <input type=number>
        # does (review #40 WIN-02; fix round 3, R44-15)
        return _html_number(raw)
    if t in ("color", "gradient"):
        return sh.js_str(raw) if _js_truthy(raw) else None
    if t == "pair":
        a = [None if (x is None or x == "") else _html_number(x) for x in raw]
        return None if all(x is None for x in a) else a
    raise AssertionError(t)


def _read_fields(fields, rendered: set, shown: dict, edits: dict, v: dict) -> dict:
    for f in fields:
        k, t = f[0], f[1]
        if not _shown(f, v) or k not in rendered:
            continue
        v[k] = _form_value(t, edits[k] if k in edits else shown.get(k))
    return v


class PlotDetails:
    """A Plot Details dialog session on a working copy of one graph (``plotDetails`` of app.js).

    Tabs: "series" (one series at a time: ``select``, ``edit``, ``add``, ``delete``, ``up``, ``down``,
    ``apply_to_all``, ``set_palette``), "options" (the kind's options) and "reflines" (``edit_refline``,
    ``add_refline``, ``delete_refline``); ``switch_tab``; ``apply`` (keep open) or ``ok``.
    Each ``edit`` key is one field change, read at once as the web dialog does."""

    def __init__(self, project: Project, gid, focus=None):
        self.p = project
        self.g = project._graph(gid)
        self.book = project.by_id(self.g["book"])
        self.work = _clone(self.g)
        self.cur = min(focus if focus is not None else 0, max(0, len(self.work["series"]) - 1))
        self.work["palette"] = self.work.get("palette") or "paper"
        self.kind = self.g["kind"]
        self.SF = series_fields(self.kind)
        self.KO = KIND_OPTS.get(self.kind, [])
        generic = self.kind in ("line", "scatter", "linesymbol", "area", "column", "xps")
        self.tabs = ["series"] + (["options"] if self.KO else []) + \
            (["reflines"] if generic or self.kind in REFLINE_KINDS else [])
        ovals = {**{f[0]: BOOL_DEFAULTS.get(f[0], False) for f in self.KO if f[1] == "bool"}, **self.work.get("opts", {})}
        self.vals = _clone(ovals)
        self.tab = 0
        self.closed = False
        self._draw()

    # what the open tab shows
    def _draw(self):
        self.edits = {}
        name = self.tabs[self.tab]
        if name == "series":
            s = self.work["series"][self.cur] if self.work["series"] else {}
            self.shown = {"visible": True, "marker": "default", "fit_eq": True, **s}
            self.rendered = {f[0] for f in self.SF if _shown(f, self.shown)} if self.work["series"] else set()
        elif name == "options":
            self.shown = dict(self.vals)
            self.rendered = {f[0] for f in self.KO if _shown(f, self.shown)}
        else:
            self.shown = {i: {"value": r.get("value"), "ls": r.get("ls") if r.get("ls") is not None else "",
                              "color": r.get("color") or "#777777"} for i, r in enumerate(self.work.get("reflines") or [])}
            self.rendered = set(self.shown)

    def _read(self):
        name = self.tabs[self.tab]
        if name == "series":
            self._read_series()
        elif name == "options":
            _read_fields(self.KO, self.rendered, self.shown, self.edits, self.vals)
        else:
            for i, r in enumerate(self.work.get("reflines") or []):
                if i in self.rendered:
                    f = {**self.shown[i], **self.edits.get(i, {})}
                    r["value"] = _js_int_if_whole(_js_number(f["value"]))
                    r["ls"] = sh.js_str(f["ls"])
                    r["color"] = sh.js_str(f["color"])

    def _read_series(self):
        if not self.work["series"]:
            return
        s = self.work["series"][self.cur]
        v = _read_fields(self.SF, self.rendered, self.shown, self.edits, dict(s))
        s.update(v)
        for k in list(s):
            if s[k] is None or s[k] == "":
                del s[k]
        if not _js_truthy(s.get("y2")):
            s.pop("y2", None)
        if s.get("visible") is not False:
            s.pop("visible", None)
        if s.get("marker") == "default":
            del s["marker"]
        if not _js_truthy(s.get("fit")):
            clear_fit(s)
        elif s.get("fit_eq") is True:
            del s["fit_eq"]
        if s.get("fit_extend") is False:
            del s["fit_extend"]

    def _need(self, name):
        if self.tabs[self.tab] != name:
            raise ValueError(f"the {name} tab is not open")

    # actions
    def edit(self, **changes):
        """Change fields of the open tab (series fields of the shown series, or options)."""
        name = self.tabs[self.tab]
        if name == "reflines":
            raise ValueError("use edit_refline on the reflines tab")
        fields = self.SF if name == "series" else self.KO
        keys = {f[0] for f in fields}
        for k, raw in changes.items():
            if k not in keys:
                raise KeyError(k)
            if k not in self.rendered:
                continue                       # not on screen: nothing to change
            self.edits[k] = raw
            if name == "series" and k == "fit":
                self._read_series()
                self._draw()
            self._read()
            if name == "options" and any(len(f) > 2 for f in self.KO):
                self._draw()

    def edit_refline(self, i: int, **changes):
        self._need("reflines")
        if "value" in changes and not math.isfinite(_js_number(changes["value"])):
            # review #40 WIN-02: a reference line at NaN is never drawn and broke the saved JSON; fix round 3,
            # R44-15: nor at infinity (1e400, Infinity)
            raise ValueError(f"reference line value is not a number or not finite: {changes['value']!r} (write 0.5, not 0,5)")
        if i in self.rendered:
            self.edits.setdefault(i, {}).update(changes)
            self._read()

    def select(self, i: int):
        self._need("series")
        self._read_series()
        self.cur = i
        self._draw()

    def add(self) -> bool:
        """Add a series for the first unplotted Y column (else numeric non-X column)."""
        self._need("series")
        self._read_series()
        used = {s.get("y") for s in self.work["series"]}
        cols = self.book["cols"]
        yc = next((c for c in cols if c["desig"] == "Y" and c["name"] not in used), None) or \
            next((c for c in cols if sh.col_is_numeric(c) and c["desig"] != "X" and c["name"] not in used), None)
        if not yc:
            self.p.status = "Mọi cột số trong workbook đã được vẽ."
            return False
        x = None
        yi = cols.index(yc)
        for k in range(yi - 1, -1, -1):
            if cols[k]["desig"] == "X":
                x = cols[k]["name"]
                break
        cur = self.work["series"][self.cur] if 0 <= self.cur < len(self.work["series"]) else {}
        self.work["series"].append({"x": x or cur.get("x"), "y": yc["name"]})
        self.cur = len(self.work["series"]) - 1
        self._draw()
        return True

    def delete(self):
        self._need("series")
        self._read_series()
        if self.work["series"]:
            del self.work["series"][self.cur]
            self.cur = max(0, self.cur - 1)
        self._draw()

    def up(self):
        self._need("series")
        self._read_series()
        S, c = self.work["series"], self.cur
        if c > 0:
            S[c - 1], S[c] = S[c], S[c - 1]
            self.cur -= 1
        self._draw()

    def down(self):
        self._need("series")
        self._read_series()
        S, c = self.work["series"], self.cur
        if c < len(S) - 1:
            S[c + 1], S[c] = S[c], S[c + 1]
            self.cur += 1
        self._draw()

    def apply_to_all(self):
        """Copy the shown series' marker and line style to every series."""
        self._need("series")
        self._read_series()
        s = self.work["series"][self.cur]
        for o in self.work["series"]:
            for k in _SERIES_STYLE_KEYS:
                if k in s:
                    o[k] = s[k]
                else:
                    o.pop(k, None)
        self._draw()

    def set_palette(self, pid: str):
        """Palette of the whole graph; series colours go back to the palette's."""
        self._need("series")
        self._read_series()
        self.work["palette"] = pid
        for x in self.work["series"]:
            x.pop("color", None)
        self._draw()

    def add_refline(self, orient: str):
        self._need("reflines")
        self._read()
        self.work["reflines"] = _js_or_list(self.work.get("reflines"))
        self.work["reflines"].append({"id": f"r{self.p.now()}", "orient": orient, "value": 0, "ls": "dash",
                                      "color": "#777777", "lw": 1})
        self._draw()

    def delete_refline(self, i: int):
        self._need("reflines")
        self._read()
        del self.work["reflines"][i]
        self._draw()

    def switch_tab(self, name_or_index):
        i = self.tabs.index(name_or_index) if isinstance(name_or_index, str) else name_or_index
        self._read()
        self.tab = i
        self._draw()

    def _commit(self):
        p, g = self.p, self.g
        p._begin()
        g["series"] = self.work["series"]          # the working list itself, as upstream (see limits)
        g["reflines"] = _js_or_list(self.work.get("reflines"))   # the same list when there is one
        g["palette"] = self.work["palette"]
        o = {k: v for k, v in self.vals.items() if v is not None and v != ""}
        if (self.work.get("opts") or {}).get("label_col"):
            o["label_col"] = self.work["opts"]["label_col"]
        g["opts"] = o

    def apply(self):
        """The "Áp dụng" button: commit and keep the dialog open."""
        self._read()
        self._commit()

    def ok(self):
        self._read()
        self._commit()
        self.closed = True
