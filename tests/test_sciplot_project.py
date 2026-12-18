"""SCIPLOT-PROJECT-01: the SciPlot Studio project model ported from ``docs/app.js``.

Parity: the whole original ``app.js`` (up to its init banner) is run in Node with the screen stubbed
out: no DOM, dialogs answer OK with given values, ``confirm`` and ``prompt`` answer as told, and the
Python engine replaced by a small deterministic mock (the same mock on both sides). Command scripts,
written by hand and generated at random from the Python state, are played on the original and on the
port; the project JSON is compared after every step.
"""
from __future__ import annotations

import io
import json
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "components" / "plotting"))
import sciplot_project as spj  # noqa: E402
import sciplot_sheet as sh  # noqa: E402

APP_JS = ROOT / "sources" / "phong-sciplot" / "original" / "sciplot" / "docs" / "app.js"
EXAMPLES = ROOT / "sources" / "phong-sciplot" / "original" / "sciplot" / "examples"
NODE = shutil.which("node")

HARNESS = r"""
import fs from "node:fs";
const src = fs.readFileSync(process.argv[2], "utf8");
const cut = src.indexOf("/* ================================================================== init */");
if (cut < 0) throw new Error("init banner not found");
const body = src.slice(0, cut);
const input = JSON.parse(fs.readFileSync(0, "utf8"));

const stub = new Proxy(function () {}, {
  get: (t, k) => (k === Symbol.toPrimitive ? () => "" : k === Symbol.iterator ? function* () {} : k === "then" ? undefined : stub),
  apply: () => stub, construct: () => stub, set: () => true, has: () => false });
// ---- the mock engine (same as MockEngine in the Python test)
const BOOKS = {};
const jsStr = v => String(v);
function mock(fn, args) {
  if (fn === "set_book") { const b = JSON.parse(args[0]); BOOKS[b.id] = b; return JSON.stringify({ ok: true }); }
  if (fn === "unstack") {
    const [bid, x, y, g] = args; const b = BOOKS[bid];
    const c = n => b.cols.find(c => c.name === n);
    const cx = c(x), cy = c(y), cg = c(g);
    const n = Math.max(cx.data.length, cy.data.length, cg.data.length);
    const order = [], groups = {};
    for (let i = 0; i < n; i++) {
      const k = cg.data[i] === undefined || cg.data[i] === null ? "null" : jsStr(cg.data[i]);
      if (!(k in groups)) { groups[k] = { x: [], y: [] }; order.push(k); }
      groups[k].x.push(cx.data[i] === undefined ? null : cx.data[i]); groups[k].y.push(cy.data[i] === undefined ? null : cy.data[i]);
    }
    const out = [];
    for (const k of order) {
      out.push({ name: "", lname: cx.lname || "", units: cx.units || "", comment: k, desig: "X", data: groups[k].x });
      out.push({ name: "", lname: k, units: cy.units || "", comment: "", desig: "Y", data: groups[k].y });
    }
    return JSON.stringify(out);
  }
  if (fn === "set_column_values") {
    const [bid, target, f] = args; const b = BOOKS[bid];
    const n = Math.max(0, ...b.cols.map(c => c.data.length));
    return JSON.stringify(Array.from({ length: n }, (_, i) => f.length + i));
  }
  throw new Error("mock: " + fn);
}
const win = new Proxy({ __MOCK_PY__: mock, devicePixelRatio: 1 }, { get: (t, k) => (k in t ? t[k] : stub) });
const ask = { confirm: true, prompt: null, dialog: {} };
let now = 1000;
function FakeDate() {} FakeDate.now = () => now++;
const storage = { getItem: () => null, setItem() {}, removeItem() {} };
const DL = {};
const fakeDoc = { querySelector: () => stub, querySelectorAll: () => [], head: stub, body: stub, documentElement: stub,
  createElement: () => ({ style: {}, remove() {}, classList: stub, appendChild() {}, set textContent(v) {} }),
  addEventListener(t, f) { (DL[t] = DL[t] || []).push(f); }, removeEventListener(t, f) { DL[t] = (DL[t] || []).filter(x => x !== f); } };
const fire = (t, e) => { for (const f of [...(DL[t] || [])]) f(e); };
const fetchFn = async u => ({ text: async () => input.samples[u.replace(/^examples\//, "")] });
const M = new Function("window", "document", "navigator", "location", "localStorage", "sessionStorage", "confirm", "prompt", "alert",
  "setTimeout", "clearTimeout", "fetch", "Date", "I18", "LANG", "Blob", "Event",
  body + `
;return { get: e => eval(e), set: (name, fn) => eval(name + " = fn") };`)(
  win, fakeDoc, { language: "en-US" }, { protocol: "file:" }, storage, storage,
  () => ask.confirm, () => ask.prompt, () => {}, f => { f(); return 0; }, () => {}, fetchFn, FakeDate, s => s, "vi", stub, stub);

const S = {};
M.set("sstate", book => S[book.id] || (S[book.id] = { sel: { r: 0, c: 0 }, cols: new Set(), shown: 400 }));
for (const f of ["renderExplorer", "renderTabs", "showActive", "autosave", "renderGraph"]) M.set(f, () => {});
let lastStatus = "";
M.set("status", m => { lastStatus = m; });
M.set("dialog", o => {
  if (o.tabs && /^Plot Details/.test(o.title)) { PD = { o, vals: JSON.parse(JSON.stringify(o.values || {})), tab: 0 }; pdDraw(); return { close() {}, vals: PD.vals }; }
  const v = { ...JSON.parse(JSON.stringify(o.values || {})), ...ask.dialog }; if (o.onOk) o.onOk(v); return { close() {}, vals: v }; });
M.set("ready", true);
M.set("localXY", (id, e) => [e.x, e.y]);
M.set("hitAt", (id, e) => (e.hit === null || e.hit === undefined ? null : M.get("gview")[id].hits[e.hit]));
M.set("setTool", t => M.set("tool", t));
let MENU = null;
M.set("openPopup", (el, items) => { MENU = items; });
// ---- Plot Details session: the real tab objects, a form that gives back typed values
const formValue = (t, raw) => {
  if (raw === null || raw === undefined) return { text: "", textarea: "", sel: "", number: null, bool: false, color: null, pair: null, gradient: null }[t];
  if (t === "text" || t === "textarea" || t === "sel") return String(raw);
  if (t === "bool") return !!raw;
  if (t === "number") return raw === "" ? null : (typeof raw === "number" ? raw : +raw);
  if (t === "color" || t === "gradient") return raw ? String(raw) : null;
  if (t === "pair") { const a = raw.map(x => (x === null || x === "" ? null : +x)); return a.every(x => x === null) ? null : a; }
  throw new Error(t);
};
let RENDER = null;
M.set("fieldHTML", (f, v) => { RENDER.all.push([f.k, f.t, f.show ? 1 : 0]); if (f.show && !f.show(v)) return ""; RENDER.fields[f.k] = { raw: v[f.k], t: f.t }; return ""; });
M.set("readFields", (root, fields, v) => {
  for (const f of fields) {
    if (f.show && !f.show(v)) continue;
    const r = root.fields[f.k]; if (!r) continue;
    v[f.k] = formValue(f.t, f.k in root.edits ? root.edits[f.k] : r.raw);
  }
  return v;
});
const validNum = s => /^-?(\d+(\.\d+)?|\.\d+)([eE][-+]?\d+)?$/.test(s);
function makeRoot(T, vals) {
  const root = { all: [], fields: {}, edits: {}, ref: {}, refEdits: {}, nseries: 0, listeners: {}, btns: {}, pal: { value: "", onchange: null } };
  RENDER = root;
  const html = T.html ? T.html(vals) : T.fields.map(f => M.get("fieldHTML")(f, vals)).join("");
  for (const m of html.matchAll(/data-i="(\d+)"/g)) root.nseries = Math.max(root.nseries, +m[1] + 1);
  for (const m of html.matchAll(/data-rv="(\d+)" value="([^"]*)"/g)) root.ref[m[1]] = { value: validNum(m[2]) ? m[2] : "" };
  for (const m of html.matchAll(/data-rs="(\d+)">(.*?)<\/select>/g)) {
    const opts = [...m[2].matchAll(/<option value="([^"]*)" (selected)?/g)];
    root.ref[m[1]].ls = (opts.find(o => o[2]) || opts[0])[1];
  }
  for (const m of html.matchAll(/data-rc="(\d+)" value="([^"]*)"/g)) root.ref[m[1]].color = m[2];
  const el = k => ({ addEventListener(t, f) { (root.listeners[k] = root.listeners[k] || []).push(f); } });
  const btn = (a, ds) => (root.btns[a] = root.btns[a] || { dataset: ds, onclick: null });
  root.querySelector = sel => {
    let m;
    if ((m = sel.match(/^\[data-k="(.+)"\]$/))) return root.fields[m[1]] ? el(m[1]) : null;
    if (sel === "[data-pdpal]") return /data-pdpal/.test(html) ? root.pal : null;
    if ((m = sel.match(/^\[data-r([vsc])="(\d+)"\]$/))) {
      const r = root.ref[m[2]]; if (!r) return null;
      const e = { ...r, ...(root.refEdits[m[2]] || {}) };
      return { value: m[1] === "v" ? (e.value === undefined || e.value === null ? "" : String(e.value)) : m[1] === "s" ? e.ls : e.color };
    }
    return null;
  };
  root.querySelectorAll = sel => {
    if (sel === "[data-sa]") return /data-sa=/.test(html) ? ["add", "del", "up", "down", "applyall"].map(a => btn(a, { sa: a })) : [];
    if (sel === ".si[data-i]") return Array.from({ length: root.nseries }, (_, i) => btn("si" + i, { i: String(i) }));
    if (sel === "[data-rd]") return Object.keys(root.ref).map(i => btn("rd" + i, { rd: i }));
    if (sel === "[data-ra]") return /data-ra=/.test(html) ? ["h", "v"].map(a => btn("ra" + a, { ra: a })) : [];
    return [];
  };
  return root;
}
let PD = null;
function recordDialogs(f) {
  const rec = [];
  const fake = { axisDialog: (w, g, fo) => rec.push({ dialog: "axis", which: w, ...(fo ? { focus: fo } : {}) }),
    legendDialog: () => rec.push({ dialog: "legend" }), pageDialog: () => rec.push({ dialog: "page" }), titleDialog: () => rec.push({ dialog: "title" }),
    plotDetails: (g, i) => rec.push({ dialog: "plot_details", index: i === undefined ? null : i }),
    sampleLabelDialog: (g, i) => rec.push({ dialog: "sample_label", index: i }),
    textDialog: (g, id, at) => rec.push(at ? { dialog: "text", at: [at.fx, at.fy] } : { dialog: "text", id }),
    fitDialog: () => rec.push({ dialog: "fit" }), exportDialog: () => rec.push({ dialog: "export" }), copyImage: () => rec.push({ dialog: "copy_image" }) };
  const saved = Object.fromEntries(Object.keys(fake).map(k => [k, M.get(k)]));
  for (const k in fake) M.set(k, fake[k]);
  try { f(); } finally { for (const k in saved) M.set(k, saved[k]); }
  if (rec.length > 1) throw new Error("two dialogs");
  return rec[0] || null;
}
function pdDraw() { const T = PD.o.tabs[PD.tab]; PD.root = makeRoot(T, PD.vals); if (T.bind) T.bind(PD.root, PD.vals, pdDraw); }
function pdRead() { const T = PD.o.tabs[PD.tab]; if (T.read) T.read(PD.root, PD.vals); else M.get("readFields")(PD.root, T.fields, PD.vals); }
function pdChange(k) {
  const T = PD.o.tabs[PD.tab];
  for (const f of PD.root.listeners[k] || []) f();
  pdRead();
  if (T.fields && T.fields.some(f => f.show)) pdDraw();
}

const P = () => M.get("P");
const byId = id => M.get("byId")(id);
const out = [];
for (const op of input.ops) {
  const [name, a] = op;
  let err = null, x = null;
  try {
    if (a && a.active !== undefined) P().active = a.active;
    if (a && a.sel_book) { const st = M.get("sstate")(byId(a.sel_book)); st.cols = new Set(a.cols || []); st.sel = { r: a.r || 0, c: a.c || 0 }; }
    ask.dialog = (a && a.dialog) || {};
    ask.confirm = a && a.confirm !== undefined ? a.confirm : true;
    ask.prompt = a && a.prompt !== undefined ? a.prompt : null;
    const call = (fn, ...args) => M.get(fn)(...args);
    switch (name) {
      case "new_book": call("newBookCmd"); break;
      case "import_file": call("importDialog", a.fname, null, a.text); break;
      case "paste_dialog": call("pasteDialog"); break;
      case "paste_new_book": call("pasteNewBook", a.text, a.transpose); break;
      case "paste": call("sheetPaste", a.text, a.transpose); break;
      case "repaste_flipped": call("repasteFlipped"); break;
      case "set_desig": call("setDesig", a.desig); break;
      case "add_column": call("addColumn", a.left); break;
      case "delete_columns": call("deleteColumns"); break;
      case "transpose_book": call("transposeBook"); break;
      case "set_formula": call("formulaDialog"); break;
      case "unstack": call("unstackDialog"); break;
      case "rename": call("renameObj", a.id); break;
      case "delete": call("deleteObj", a.id); break;
      case "duplicate": byId(a.id).cols ? call("duplicateBook", a.id) : call("duplicateGraph", a.id); break;
      case "plot": M.get("sstate")(byId(a.book)).cols = new Set(a.cols || []); call("plotCmd", a.kind, byId(a.book), a.extra || {}, a.name); break;
      case "change_kind": call("changeKindDialog"); break;
      case "rescale": call("rescale"); break;
      case "set_axes": call("axisDialog", "x", byId(a.gid)); break;
      case "set_legend": call("legendDialog", byId(a.gid)); break;
      case "set_title": call("titleDialog", byId(a.gid)); break;
      case "add_text": call("textDialog", byId(a.gid), null, a.at ? { fx: a.at[0], fy: a.at[1] } : undefined); break;
      case "edit_text": call("textDialog", byId(a.gid), a.tid); break;
      case "set_page": call("pageDialog", byId(a.gid)); break;
      case "delete_selected": M.get("gview")[a.gid] = { sel: a.sel, hits: a.hits || [], axes: a.axes || [] }; call("deleteSelected"); break;
      case "nudge": M.get("gview")[a.gid] = { sel: a.sel, hits: a.hits || [], axes: a.axes || [] }; call("nudge", a.dx, a.dy); break;
      case "copy_format": call("copyFormat"); break;
      case "paste_format": call("pasteFormat"); break;
      case "apply_template": call("applyTemplateDialog"); break;
      case "open_sample": await call("openSample", M.get("SAMPLES").findIndex(s => s[0] === a.file)); break;
      case "undo": call("undo"); break;
      case "redo": call("redo"); break;
      case "view": M.get("gview")[a.gid] = { sel: null, zoom: 1, dpi: 110, css: a.css || 1, hits: a.hits, axes: a.axes }; break;
      case "tool": M.set("tool", a.tool); break;
      case "mouse": {
        call("graphMouseDown", a.gid, { button: 0, x: a.x, y: a.y, hit: a.hit });
        for (const [mx, my] of a.moves || []) fire("mousemove", { x: mx, y: my });
        if (a.up) fire("mouseup", { x: a.up[0], y: a.up[1] });
        x = M.get("gview")[a.gid].sel || null; break;
      }
      case "dblclick": x = recordDialogs(() => call("graphDblClick", a.gid, { x: 0, y: 0, hit: a.hit })); break;
      case "context": {
        MENU = null; call("graphContext", a.gid, { x: a.x, y: a.y, hit: a.hit, preventDefault() {} });
        x = MENU.map(i => (i === "-" ? "-" : i[0]));
        if (a.item) { const it = MENU.find(i => i !== "-" && i[0] === a.item); const d = a.real ? (it[1](), null) : recordDialogs(it[1]); x = { menu: x, dialog: d }; }
        break;
      }
      case "fit": call("fitDialog", byId(a.gid)); break;
      case "sample_label": call("sampleLabelDialog", byId(a.gid), a.i); break;
      case "pd_open": call("plotDetails", byId(a.gid), a.focus); x = PD ? { tabs: PD.o.tabs.length, all: PD.root.all } : null; break;
      case "spec": {
        const cls = f => !f.show ? null : f.show({ fit: "linear" }) && !f.show({}) ? (f.show({ ref: "RHE" }) ? "fit" : "fit") : f.show({ ref: "SCE" }) && !f.show({ ref: "RHE" }) ? "ref_not_rhe" : "?";
        const KO = M.get("KIND_OPTS");
        x = { KO: Object.fromEntries(Object.entries(KO).map(([k, fs]) => [k, fs.map(f => (f.show ? [f.k, f.t, cls(f)] : [f.k, f.t]))])),
          MARKERS: M.get("MARKERS").map(m => m[0]), HATCHES: M.get("HATCHES").map(m => m[0]), FIT_TYPES: M.get("FIT_TYPES").map(m => m[0]),
          BOOL_DEFAULTS: M.get("BOOL_DEFAULTS"), FIT_KEYS: M.get("FIT_KEYS") };
        break;
      }
      case "pd_edit": for (const [k, v] of a.edits) { if (!PD.root.fields[k]) continue; PD.root.edits[k] = v; pdChange(k); } break;
      case "pd_select": PD.root.btns["si" + a.i].onclick(); break;
      case "pd_btn": PD.root.btns[a.b].onclick(); break;
      case "pd_palette": PD.root.pal.value = a.pal; PD.root.pal.onchange(); break;
      case "pd_tab": pdRead(); PD.tab = a.tab; pdDraw(); break;
      case "pd_ref_edit": if (PD.root.ref[a.i]) { PD.root.refEdits[a.i] = { ...(PD.root.refEdits[a.i] || {}), ...a.edits }; pdRead(); } break;
      case "pd_ref_add": PD.root.btns["ra" + a.orient].onclick(); break;
      case "pd_ref_del": PD.root.btns["rd" + a.i].onclick(); break;
      case "pd_ok": pdRead(); PD.o.onOk(PD.vals); PD = null; break;
      case "pd_apply": pdRead(); PD.o.onApply(PD.vals); break;
      case "js": x = M.get(a.expr); x = typeof x === "function" ? x(...a.args) : x; break;
      case "edit_cell": {
        const book = byId(a.sel_book), col = book.cols[a.c], m = a.r < 0 ? ["lname", "units", "comment"][-1 - a.r] : null;
        const orig = m ? (col[m] || "") : M.get("cellText")(col.data[a.r]);
        const td = { dataset: m ? { m, c: String(a.c) } : { r: String(a.r), c: String(a.c) }, textContent: a.text, classList: stub, contentEditable: "" };
        M.set("renderSheet", () => {}); M.set("editing", { book, w: null, td, orig }); call("commitEdit"); break;
      }
      case "clear_cell": case "clear_columns": x = call("sheetKey", { key: a.key || "Delete", ctrlKey: false, preventDefault() {} }); break;
      case "sheet_copy": x = call("sheetCopy"); break;
      case "open_win": call("openWin", a.id); break;
      case "close_win": call("closeWin", a.id); break;
      case "new_project": call("confirmNewProject"); break;
      case "cell_text": x = a.vals.map(v => M.get("cellText")(v)); break;
      case "load": { const p = JSON.parse(a.text); if (!p.books || !p.graphs) throw new Error("not a project"); call("loadProject", p); break; }
      default: throw new Error("unknown op " + name);
    }
  } catch (e) { err = String(e && e.message || e); }
  out.push({ P: JSON.parse(JSON.stringify(P())), err, x: x === undefined ? null : JSON.parse(JSON.stringify(x)), undo: M.get("undoStack").length, redo: M.get("redoStack").length });
}
process.stdout.write(JSON.stringify(out));
"""


class MockEngine:
    """Python twin of the harness mock: deterministic unstack and formulas."""

    def __init__(self):
        self.BOOKS = {}

    def set_book(self, js):
        b = json.loads(js)
        self.BOOKS[b["id"]] = b
        return json.dumps({"ok": True})

    def unstack(self, bid, x, y, g):
        b = self.BOOKS[bid]
        c = {cc["name"]: cc for cc in b["cols"]}
        cx, cy, cg = c[x], c[y], c[g]
        n = max(len(cx["data"]), len(cy["data"]), len(cg["data"]))
        order, groups = [], {}

        def at(col, i):
            return col["data"][i] if i < len(col["data"]) else None
        for i in range(n):
            v = at(cg, i)
            k = "null" if v is None else sh.js_str(v)
            if k not in groups:
                groups[k] = {"x": [], "y": []}
                order.append(k)
            groups[k]["x"].append(at(cx, i))
            groups[k]["y"].append(at(cy, i))
        out = []
        for k in order:
            out.append({"name": "", "lname": cx.get("lname") or "", "units": cx.get("units") or "", "comment": k,
                        "desig": "X", "data": groups[k]["x"]})
            out.append({"name": "", "lname": k, "units": cy.get("units") or "", "comment": "", "desig": "Y",
                        "data": groups[k]["y"]})
        return json.dumps(out)

    def set_column_values(self, bid, target, f):
        b = self.BOOKS[bid]
        n = max([0] + [len(cc["data"]) for cc in b["cols"]])
        return json.dumps([len(f) + i for i in range(n)])


def _samples():
    return {p.name: p.read_text(encoding="utf-8") for p in EXAMPLES.glob("*.csv")}


class Runner:
    """Plays one op on the Python project; the same op dict goes to the harness."""

    def __init__(self):
        self.p = spj.Project(MockEngine())
        self.p.now = self._tick
        self.now = 1000
        self.samples = _samples()
        self.pd = None
        self.x = None

    def _tick(self):
        self.now += 1
        return self.now - 1

    def _text_dialog(self, gid, at, d):
        v = {"text": "", "fontsize": None, "color": None, "bold": False, "italic": False, **d}
        if sh._trim(v.get("text", "")):
            self.p.add_text(gid, v["text"], at=at, fontsize=v["fontsize"], color=v["color"], bold=v["bold"],
                            italic=v["italic"], tid=f"t{self._tick()}")

    def _hit(self, gid, i):
        return None if i is None else self.p.views[gid]["hits"][i]

    def _interact(self, name, a, d):
        p = self.p
        if name == "view":
            p.views[a["gid"]] = {"sel": None, "zoom": 1, "dpi": 110, "css": a.get("css", 1), "hits": a["hits"], "axes": a["axes"]}
        elif name == "tool":
            p.tool = a["tool"]
        elif name == "mouse":
            gid = a["gid"]
            act = p.mouse_down(gid, a["x"], a["y"], self._hit(gid, a.get("hit")))
            if act["action"] == "text_dialog":
                self._text_dialog(gid, act["at"], d)
            elif act["action"] == "drag":
                moved = any(p.drag_moved(gid, a["x"], a["y"], mx, my) for mx, my in a.get("moves", []))
                if a.get("up"):
                    p.drag_end(gid, act["target"], a["x"], a["y"], *a["up"], moved=moved)
            elif act["action"] == "rubber" and a.get("up"):
                p.rubber_end(gid, a["x"], a["y"], *a["up"])
            sel = p.views[gid]["sel"]
            self.x = {k: v for k, v in sel.items() if v is not None} if sel else None
        elif name == "dblclick":
            self.x = p.double_click(self._hit(a["gid"], a.get("hit")))
        elif name == "context":
            gid = a["gid"]
            hit = self._hit(gid, a.get("hit"))
            items = p.context_menu(gid, hit)
            menu = [i if i == "-" else i[1] for i in items]
            self.x = menu
            if a.get("item"):
                key = next(i[0] for i in items if i != "-" and i[1] == a["item"])
                res = p.context_action(gid, key, hit, a["x"], a["y"])
                self.x = {"menu": menu, "dialog": None if a.get("real") else res}
                if a.get("real") and res:
                    k = res["dialog"]
                    if k == "fit":
                        p.apply_fit(gid, to_scatter=a.get("confirm", True), **d)
                    elif k == "sample_label":
                        p.set_sample_label(gid, res["index"], **d)
                    elif k == "plot_details":
                        self.pd = p.plot_details(gid, res["index"])
                    elif k == "text" and "at" in res:
                        self._text_dialog(gid, res["at"], d)
                    else:
                        raise AssertionError(res)
        elif name == "fit":
            p.apply_fit(a["gid"], to_scatter=a.get("confirm", True), **d)
        elif name == "sample_label":
            p.set_sample_label(a["gid"], a["i"], **d)
        elif name == "pd_open":
            self.pd = p.plot_details(a["gid"], a.get("focus"))
            pd = self.pd
            self.x = {"tabs": len(pd.tabs), "all": [[f[0], f[1], 1 if len(f) > 2 else 0] for f in pd.SF] if pd.work["series"] else []}
        elif name == "pd_edit":
            for k, v in a["edits"]:
                self.pd.edit(**{k: v})
        elif name == "pd_select":
            self.pd.select(a["i"])
        elif name == "pd_btn":
            {"add": self.pd.add, "del": self.pd.delete, "up": self.pd.up, "down": self.pd.down,
             "applyall": self.pd.apply_to_all}[a["b"]]()
        elif name == "pd_palette":
            self.pd.set_palette(a["pal"])
        elif name == "pd_tab":
            self.pd.switch_tab(a["tab"])
        elif name == "pd_ref_edit":
            self.pd.edit_refline(a["i"], **a["edits"])
        elif name == "pd_ref_add":
            self.pd.add_refline(a["orient"])
        elif name == "pd_ref_del":
            self.pd.delete_refline(a["i"])
        elif name == "pd_ok":
            self.pd.ok()
            self.pd = None
        elif name == "pd_apply":
            self.pd.apply()
        elif name == "js":
            self.x = {"fmtNum": spj.fmt_num, "renderDpi": spj.render_dpi}[a["expr"]](*a["args"])
        elif name == "spec":
            self.x = {"KO": {k: [list(f) for f in fs] for k, fs in spj.KIND_OPTS.items()}, "MARKERS": spj.MARKERS,
                      "HATCHES": spj.HATCHES, "FIT_TYPES": spj.FIT_TYPES, "BOOL_DEFAULTS": spj.BOOL_DEFAULTS,
                      "FIT_KEYS": list(spj.FIT_KEYS)}
        else:
            return False
        return True

    def run(self, op):
        name, a = op
        a = a or {}
        p = self.p
        if "active" in a:
            p.P["active"] = a["active"]
        d = a.get("dialog", {})
        self.x = None
        if self._interact(name, a, d):
            return
        if name == "new_book":
            p.new_book()
        elif name == "import_file":
            opts = {"skip": d.get("skip", 0), "nhdr": d.get("nhdr", "auto"), "sep": d.get("sep", "auto"),
                    "dec": d.get("dec", "auto"), "transpose": d.get("tr", "no") == "yes", "plot": d.get("plot", "linesymbol")}
            p.import_file(a["fname"], a["text"], **opts)
        elif name == "paste_dialog":
            tr = d.get("tr", "auto")
            p.paste_dialog(d.get("text", ""), d.get("dec", "auto"), "auto" if tr == "auto" else tr == "yes")
        elif name == "paste_new_book":
            p.paste_new_book(a["text"], a.get("transpose", "auto"))
        elif name == "paste":
            p.paste(a["sel_book"], a["text"], a.get("r", 0), a.get("c", 0), a.get("transpose", "auto"))
        elif name == "repaste_flipped":
            p.repaste_flipped()
        elif name == "set_desig":
            p.set_desig(a["sel_book"], a["cols"], a["desig"])
        elif name == "add_column":
            p.add_column(a["sel_book"], a["cols"] if a.get("left") else None)
        elif name == "delete_columns":
            p.delete_columns(a["sel_book"], a["cols"])
        elif name == "transpose_book":
            p.transpose_book(a["active"])
        elif name == "set_formula":
            c = p.by_id(a["sel_book"])["cols"][a["cols"][0]]
            p.set_formula(a["sel_book"], a["cols"][0], d.get("f", ""), d.get("lname", c.get("lname")),
                          d.get("units", c.get("units")))
        elif name == "unstack":
            p.unstack(a["active"], d["x"], d["y"], d["g"])
        elif name == "rename":
            p.rename(a["id"], a["prompt"])
        elif name == "delete":
            p.delete(a["id"])
        elif name == "duplicate":
            p.duplicate(a["id"])
        elif name == "plot":
            p.plot(a["kind"], a["book"], a.get("cols", []), a.get("extra"), a.get("name"),
                   unstack_long=a.get("confirm", True))
        elif name == "change_kind":
            p.change_kind(a["active"], d["kind"])
        elif name == "rescale":
            p.rescale(a["active"])
        elif name == "set_axes":
            p.set_axes(a["gid"], **d)
        elif name == "set_legend":
            p.set_legend(a["gid"], **d)
        elif name == "set_title":
            p.set_title(a["gid"], d["title"])
        elif name == "add_text":
            v = {"fontsize": None, "color": None, "bold": False, "italic": False, **d}
            if sh._trim(v.get("text", "")):
                tid = f"t{self.now}"
                self.now += 1
                p.add_text(a["gid"], v["text"], at=a.get("at"), fontsize=v["fontsize"], color=v["color"],
                           bold=v["bold"], italic=v["italic"], tid=tid)
        elif name == "edit_text":
            p.edit_text(a["gid"], a["tid"], **d)
        elif name == "set_page":
            p.set_page(a["gid"], **d)
        elif name == "delete_selected":
            p.delete_selected(a["gid"], a["sel"])
        elif name == "nudge":
            p.nudge(a["gid"], a["sel"], a["dx"], a["dy"], a.get("hits", []), a.get("axes", []))
        elif name == "copy_format":
            p.copy_format(a["active"])
        elif name == "paste_format":
            p.paste_format(a["active"])
        elif name == "apply_template":
            p.apply_template(a["active"], d["t"])
        elif name == "open_sample":
            p.open_sample(a["file"], self.samples[a["file"]])
        elif name == "undo":
            p.undo()
        elif name == "redo":
            p.redo()
        elif name == "load":
            p.load(a["text"])
        elif name == "edit_cell":
            p.edit_cell(a["sel_book"], a["r"], a["c"], a["text"])
        elif name == "clear_cell":
            p.clear_cell(a["sel_book"], a.get("r", 0), a.get("c", 0))
            self.x = True
        elif name == "clear_columns":
            p.clear_columns(a["sel_book"], a["cols"])
            self.x = True
        elif name == "sheet_copy":
            self.x = p.copy_text(a["sel_book"], a.get("cols"), a.get("r", 0), a.get("c", 0))
        elif name == "open_win":
            p.open_win(a["id"])
        elif name == "close_win":
            p.close_win(a["id"])
        elif name == "new_project":
            p.new_project_cmd(a.get("confirm", True))
        elif name == "cell_text":
            self.x = [spj.cell_text(v) for v in a["vals"]]
        else:
            raise AssertionError(name)


def run_both(ops):
    if NODE is None:
        pytest.skip("node not installed")
    with tempfile.TemporaryDirectory() as d:
        h = Path(d) / "harness.mjs"
        h.write_text(HARNESS, encoding="utf-8")
        proc = subprocess.run([NODE, str(h), str(APP_JS)], capture_output=True, text=True, timeout=300,
                              input=json.dumps({"ops": ops, "samples": _samples()}))
    assert proc.returncode == 0, proc.stderr[-3000:]
    js = json.loads(proc.stdout)
    r = Runner()
    for i, (op, j) in enumerate(zip(ops, js)):
        err = None
        try:
            r.run(op)
        except Exception as e:  # noqa: BLE001 - compared with the JS error
            err = repr(e)
        py = json.loads(r.p.to_json())
        assert (err is None) == (j["err"] is None), f"step {i} {op[0]}: python {err!r}, js {j['err']!r}"
        assert py == j["P"], f"step {i} {op[0]} differs:\npy {json.dumps(py)[:1500]}\njs {json.dumps(j['P'])[:1500]}"
        assert (len(r.p.undo_stack), len(r.p.redo_stack)) == (j["undo"], j["redo"]), f"step {i} {op[0]} undo depth"
        if err is None:
            assert r.x == j["x"], f"step {i} {op[0]} result: python {r.x!r}, js {j['x']!r}"
    return r, js


TABLE = "Time\tI\tSD\tJ\ns\tmA\t\tmA\n0\t1,5\t0,1\t2\n1\t2,5\t0,2\t3\n2\t3,5\t0,1\t5\n3\t4\t0,3\t7\n"
LONG = "group\tt\tv\n" + "\n".join(f"{g}\t{t}\t{t * k}" for k, g in enumerate("abc", 1) for t in range(1, 6))


def test_scripted_session_matches_original():
    ops = [
        ["paste_new_book", {"text": TABLE}],
        ["plot", {"kind": "linesymbol", "book": "b1", "name": "Dòng điện (mA) / thời gian ★"}],
        ["plot", {"kind": "scatter", "book": "b1", "cols": [3], "extra": {"opts": {"x": 1}}}],
        ["set_axes", {"gid": "g1", "dialog": {"x_label": "t (s)", "y_min": 0, "y_max": 10, "y_minor": "4",
                                              "x_scale": "linear", "y_reverse": False, "y_scale": "log"}}],
        ["set_legend", {"gid": "g1", "dialog": {"frame": True, "ncol": "2", "pos": "upper left"}}],
        ["set_legend", {"gid": "g1", "dialog": {"show": False}}],
        ["set_title", {"gid": "g1", "dialog": {"title": "Calibration"}}],
        ["add_text", {"gid": "g1", "at": [0.123456, 0.5], "dialog": {"text": "(a)", "bold": True}}],
        ["add_text", {"gid": "g1", "dialog": {"text": "   "}}],
        ["add_text", {"gid": "g1", "at": [0.03125, 0.96875], "dialog": {"text": "tie"}}],   # exact ties of toFixed(4)
        ["edit_text", {"gid": "g1", "tid": "t1000", "dialog": {"text": "(b)", "bold": False, "color": "#FF0000"}}],
        ["set_page", {"gid": "g1", "dialog": {"w": 3.3, "h": "", "box": False, "fw": 0.8, "palette": "npg"}}],
        ["nudge", {"gid": "g1", "active": "g1", "sel": {"kind": "text", "id": "t1000"}, "dx": 0.01, "dy": -0.00005}],
        ["nudge", {"gid": "g1", "active": "g1", "sel": {"kind": "legend"}, "dx": 0.02, "dy": 0.0,
                   "hits": [{"kind": "legend", "box": [300, 40, 380, 90]}], "axes": [{"box": [50, 20, 400, 300]}]}],
        ["copy_format", {"active": "g1"}],
        ["paste_format", {"active": "g2"}],
        ["apply_template", {"active": "g2", "dialog": {"t": "Khổ 1 cột 89 mm (sans 7 pt, NPG-style)"}}],
        ["change_kind", {"active": "g2", "dialog": {"kind": "column"}}],
        ["rescale", {"active": "g1"}],
        ["delete_selected", {"gid": "g1", "active": "g1", "sel": {"kind": "title"}}],
        ["delete_selected", {"gid": "g1", "active": "g1", "sel": {"kind": "text", "id": "t1000"}}],
        ["duplicate", {"id": "g1"}],
        ["duplicate", {"id": "b1"}],
        ["rename", {"id": "b2", "prompt": "  copy of data  "}],
        ["set_desig", {"active": "b2", "sel_book": "b2", "cols": [2], "desig": "Y"}],
        ["add_column", {"active": "b2", "sel_book": "b2", "cols": [1], "left": True}],
        ["delete_columns", {"active": "b1", "sel_book": "b1", "cols": [3]}],
        ["set_formula", {"active": "b2", "sel_book": "b2", "cols": [1], "dialog": {"f": "col(B)*2", "lname": "2I"}}],
        ["paste", {"active": "b2", "sel_book": "b2", "text": "9\t8\n7\t6", "r": 6, "c": 3}],
        ["repaste_flipped", {}],
        ["transpose_book", {"active": "b2"}],
        ["undo", {}], ["undo", {}], ["redo", {}],
        ["delete", {"id": "b1"}],
        ["undo", {}],
        ["paste_new_book", {"text": LONG}],
        ["plot", {"kind": "line", "book": "b3", "confirm": True}],
        ["plot", {"kind": "line", "book": "b3", "confirm": False}],
        ["plot", {"kind": "box", "book": "b3"}],
        ["unstack", {"active": "b3", "dialog": {"x": "B", "y": "C", "g": "A"}}],
        ["plot", {"kind": "column", "book": "b1", "extra": {"opts": {"mode": "stack"}}}],
        ["plot", {"kind": "column", "book": "b1", "extra": {"combo": True, "opts": {"mode": "group"}}}],
        ["plot", {"kind": "volcano", "book": "b1"}],
        ["plot", {"kind": "heatmap", "book": "b3"}],
        ["paste_dialog", {"dialog": {"text": "a 1 2 3 4 5\nb 6 7 8 9 10", "tr": "auto"}}],
        ["paste_dialog", {"dialog": {"text": "  "}}],
        ["new_book", {}],
        ["plot", {"kind": "line", "book": "b7"}],
        ["plot", {"kind": "line", "book": "b7", "name": "\U0001d400" * 13}],     # 26 UTF-16 units, cut at 24
    ]
    r, js = run_both(ops)
    P = r.p.P
    assert P["graphs"][0]["name"] == "Dòng điện mA  thời gian "[:24]
    assert any(g["kind"] == "volcano" for g in P["graphs"])


AXES = [{"box": [50, 20, 400, 300], "xlim": [0, 3.5], "ylim": [0.5, 8], "xscale": "linear", "yscale": "linear"}]
LOGAXES = [{"box": [60, 30, 420, 330], "xlim": [0.1, 1000], "ylim": [1e-3, 10], "y2lim": [5, 6],
            "xscale": "log", "yscale": "log"}]
HITS = [{"kind": "plot", "box": [50, 20, 400, 300], "prio": 1},
        {"kind": "legend", "box": [300, 40, 380, 90], "prio": 5},
        {"kind": "legend_entry", "index": 1, "box": [305, 60, 375, 75], "prio": 6},
        {"kind": "text", "id": "t1000", "box": [100, 50, 140, 64], "prio": 7},
        {"kind": "text", "id": "fit:0", "box": [120, 200, 220, 230], "prio": 7},
        {"kind": "text", "id": "slab:1", "box": [330, 150, 380, 165], "prio": 7},
        {"kind": "xaxis", "box": [50, 300, 400, 330], "prio": 2},
        {"kind": "ylabel", "box": [5, 20, 25, 300], "prio": 2},
        {"kind": "title", "box": [150, 0, 300, 18], "prio": 3}]


def _interaction_ops():
    ops = [
        ["paste_new_book", {"text": TABLE}],
        ["plot", {"kind": "linesymbol", "book": "b1", "cols": [1, 3]}],
        ["add_text", {"gid": "g1", "at": [0.2, 0.8], "dialog": {"text": "(a)"}}],
        ["view", {"gid": "g1", "hits": HITS, "axes": AXES, "css": 1.5}],
        ["mouse", {"gid": "g1", "active": "g1", "x": 200, "y": 100, "hit": 0}],
        ["mouse", {"gid": "g1", "active": "g1", "x": 10, "y": 10, "hit": None}],
        ["mouse", {"gid": "g1", "active": "g1", "x": 310, "y": 50, "hit": 1, "moves": [[320, 60], [337.3, 81.7]], "up": [337.3, 81.7]}],
        ["mouse", {"gid": "g1", "active": "g1", "x": 310, "y": 65, "hit": 2, "moves": [[311, 66]], "up": [380, 66]}],   # under 3 px: no drag
        ["mouse", {"gid": "g1", "active": "g1", "x": 310, "y": 65, "hit": 2, "moves": [[250, 66]], "up": [250.5, 66.25]}],
        ["mouse", {"gid": "g1", "active": "g1", "x": 101, "y": 51, "hit": 3, "moves": [[60, 40]], "up": [61.03125, 40]}],
        ["mouse", {"gid": "g1", "active": "g1", "x": 130, "y": 210, "hit": 4, "moves": [[180, 240]], "up": [180, 240]}],
        ["mouse", {"gid": "g1", "active": "g1", "x": 340, "y": 155, "hit": 5, "moves": [[300, 120]], "up": [300, 120]}],
        ["tool", {"tool": "hline"}],
        ["mouse", {"gid": "g1", "active": "g1", "x": 123.4567, "y": 177.77, "hit": 0}],
        ["tool", {"tool": "vline"}],
        ["mouse", {"gid": "g1", "active": "g1", "x": 123.4567, "y": 177.77, "hit": 0}],
        ["tool", {"tool": "text"}],
        ["mouse", {"gid": "g1", "active": "g1", "x": 420, "y": 10, "dialog": {"text": "corner", "italic": True}}],
        ["tool", {"tool": "zoom"}],
        ["mouse", {"gid": "g1", "active": "g1", "x": 100, "y": 100, "moves": [[200, 200]], "up": [104, 200]}],   # too narrow
        ["tool", {"tool": "zoom"}],
        ["mouse", {"gid": "g1", "active": "g1", "x": 100, "y": 100, "moves": [[200, 200]], "up": [105.5, 200]}],   # 5.5 px: still too narrow
        ["tool", {"tool": "pointer"}],
        ["mouse", {"gid": "g1", "active": "g1", "x": 310, "y": 50, "hit": 1, "moves": [[312.5, 50]], "up": [312.5, 50]}],  # 2.5 px x css 1.5: a drag
        ["tool", {"tool": "zoom"}],
        ["mouse", {"gid": "g1", "active": "g1", "x": 100, "y": 100, "moves": [[200, 200]], "up": [333.33, 211.1]}],
        ["undo", {}],
    ]
    for h in [None, 0, 1, 2, 3, 4, 5, 6, 7, 8]:
        ops.append(["dblclick", {"gid": "g1", "active": "g1", "hit": h}])
    menu = ["Plot Details…", "Trục X…", "Trục Y…", "Chú giải…", "Trang & khung…", "Thêm chữ tại đây", "Tiêu đề…",
            "Rescale", "Sao chép hình", "Xuất hình…", "Fit tuyến tính / đa thức…", "Sửa chữ…", "Sửa tên mẫu…", "Tuỳ chỉnh fit…"]
    for h in [None, 3, 4, 5]:
        for item in menu:
            ops.append(["context", {"gid": "g1", "active": "g1", "x": 222.2, "y": 111.1, "hit": h, "item": item}])
    ops += [
        ["context", {"gid": "g1", "active": "g1", "x": 222.2, "y": 111.1, "hit": None, "item": "Thêm đường ngang tại đây"}],
        ["context", {"gid": "g1", "active": "g1", "x": 222.2, "y": 111.1, "hit": None, "item": "Thêm đường dọc tại đây"}],
        ["context", {"gid": "g1", "active": "g1", "x": 222.2, "y": 111.1, "hit": None, "item": "Ẩn chú giải"}],
        ["context", {"gid": "g1", "active": "g1", "x": 222.2, "y": 111.1, "hit": None, "item": "Hiện chú giải"}],
        ["context", {"gid": "g1", "active": "g1", "x": 222.2, "y": 111.1, "hit": None, "item": "Rescale"}],
        ["context", {"gid": "g1", "active": "g1", "x": 222.2, "y": 111.1, "hit": 5, "item": "Ẩn tên này"}],
        ["context", {"gid": "g1", "active": "g1", "x": 222.2, "y": 111.1, "hit": 5, "item": "Đặt lại vị trí"}],
        ["context", {"gid": "g1", "active": "g1", "x": 222.2, "y": 111.1, "hit": 5, "item": "Đặt lại vị trí mọi tên mẫu"}],
        ["context", {"gid": "g1", "active": "g1", "x": 222.2, "y": 111.1, "hit": None, "item": "Thêm chữ tại đây", "real": True,
                     "dialog": {"text": "here", "fontsize": 9}}],
        ["fit", {"gid": "g1", "dialog": {"fit": "poly2", "fit_from": 0.5, "fit_color": "#123456", "fit_eq": True}}],
        ["fit", {"gid": "g1", "dialog": {"fit": "linear", "s_0": True, "s_1": True, "fit_extend": True, "fit_lw": ""}}],
        ["context", {"gid": "g1", "active": "g1", "x": 222.2, "y": 111.1, "hit": 4, "item": "Ẩn phương trình"}],
        ["context", {"gid": "g1", "active": "g1", "x": 222.2, "y": 111.1, "hit": 4, "item": "Xoá đường fit"}],
        ["context", {"gid": "g1", "active": "g1", "x": 222.2, "y": 111.1, "hit": None, "item": "Fit tuyến tính / đa thức…", "real": True,
                     "dialog": {"fit": "linear0", "fit_ls": "dot"}}],
        ["fit", {"gid": "g1", "dialog": {"fit": "", "s_0": True, "s_1": False}}],
        ["sample_label", {"gid": "g1", "i": 1, "dialog": {"label": "Mẫu 1", "label_size": 7.5, "label_bold": True, "show": False}}],
        ["sample_label", {"gid": "g1", "i": 1, "dialog": {"label": "", "label_color": "#AA0000", "show": True}}],
        ["sample_label", {"gid": "g1", "i": 9, "dialog": {"label": "x"}}],
        ["context", {"gid": "g1", "active": "g1", "x": 222.2, "y": 111.1, "hit": 5, "item": "Sửa tên mẫu…", "real": True,
                     "dialog": {"label_bold": False}}],
        ["context", {"gid": "g1", "active": "g1", "x": 1, "y": 1, "hit": 3, "item": "Xoá chữ này"}],
        ["view", {"gid": "g1", "hits": HITS, "axes": LOGAXES}],
        ["tool", {"tool": "hline"}],
        ["mouse", {"gid": "g1", "active": "g1", "x": 200.5, "y": 77.7}],
        ["tool", {"tool": "zoom"}],
        ["mouse", {"gid": "g1", "active": "g1", "x": 61, "y": 31, "moves": [], "up": [419, 329]}],
        ["plot", {"kind": "column", "book": "b1"}],
        ["view", {"gid": "g2", "hits": HITS, "axes": AXES}],
        ["context", {"gid": "g2", "active": "g2", "x": 5, "y": 5, "hit": None, "item": "Thêm đường ngang tại đây"}],
        ["fit", {"gid": "g2", "confirm": False, "dialog": {"fit": "linear"}}],
        ["fit", {"gid": "g2", "confirm": True, "dialog": {"fit": "linear"}}],
        ["view", {"gid": "g9", "hits": [], "axes": []}],
    ]
    return ops


def _plot_details_ops():
    return [
        ["paste_new_book", {"text": TABLE}],
        ["plot", {"kind": "linesymbol", "book": "b1", "cols": [1]}],
        ["pd_open", {"gid": "g1"}],
        ["pd_edit", {"edits": [["label", "Dòng I"], ["marker", "square"], ["ms", "7.5"], ["color", "#FF8800"], ["y2", True]]}],
        ["pd_edit", {"edits": [["fit_from", 1]]}],          # not shown until a fit is chosen
        ["pd_edit", {"edits": [["fit", "poly3"]]}],
        ["pd_edit", {"edits": [["fit_from", "0.25"], ["fit_eq", False], ["fit_extend", True], ["fit_lw", ""]]}],
        ["pd_btn", {"b": "add"}],
        ["pd_edit", {"edits": [["lw", 2], ["ls", "dash"], ["visible", False], ["alpha", "0.5"]]}],
        ["pd_btn", {"b": "add"}],
        ["pd_btn", {"b": "add"}],
        ["pd_btn", {"b": "applyall"}],
        ["pd_btn", {"b": "up"}],
        ["pd_select", {"i": 0}],
        ["pd_edit", {"edits": [["fit_extend", False]]}],
        ["pd_apply", {}],
        ["pd_btn", {"b": "up"}],
        ["pd_btn", {"b": "down"}],
        ["pd_edit", {"edits": [["fit", ""]]}],
        ["pd_palette", {"pal": "npg"}],
        ["pd_tab", {"tab": 1}],
        ["pd_ref_add", {"orient": "h"}],
        ["pd_ref_add", {"orient": "v"}],
        ["pd_ref_edit", {"i": 0, "edits": {"value": "2.5", "ls": "dot", "color": "#00FF00"}}],
        ["pd_ref_edit", {"i": 1, "edits": {"value": ""}}],
        ["pd_apply", {}],
        ["pd_tab", {"tab": 0}],
        ["pd_edit", {"edits": [["label", "after apply"]]}],    # edits the committed list too (upstream)
        ["pd_ref_del", {"i": 0}] if False else ["pd_tab", {"tab": 1}],
        ["pd_ref_del", {"i": 0}],
        ["pd_ok", {}],
        ["undo", {}],
        ["redo", {}],
        ["pd_open", {"gid": "g1", "focus": 9}],
        ["pd_btn", {"b": "del"}],
        ["pd_btn", {"b": "del"}],
        ["pd_btn", {"b": "del"}],
        ["pd_btn", {"b": "add"}],
        ["pd_ok", {}],
        ["plot", {"kind": "lsv", "book": "b1", "cols": [1]}],
        ["pd_open", {"gid": "g2"}],
        ["pd_tab", {"tab": 1}],
        ["pd_edit", {"edits": [["ref", "SCE"], ["pH", "13"], ["E_ref", 0.241]]}],
        ["pd_edit", {"edits": [["ref", "RHE"]]}],
        ["pd_edit", {"edits": [["pH", 7], ["j_mark", ""]]}],
        ["pd_tab", {"tab": 2}],
        ["pd_ref_add", {"orient": "v"}],
        ["pd_ok", {}],
        ["plot", {"kind": "column", "book": "b1", "cols": [1, 3]}],
        ["pd_open", {"gid": "g3", "focus": 1}],
        ["pd_edit", {"edits": [["plot_as", "linesymbol"], ["y2", True], ["fill", "hollow"]]}],
        ["pd_tab", {"tab": 1}],
        ["pd_edit", {"edits": [["mode", "stack"], ["total_labels", True], ["width", "0.6"], ["edgecolor", ""]]}],
        ["pd_ok", {}],
        ["plot", {"kind": "box", "book": "b1", "cols": [1, 3]}],
        ["pd_open", {"gid": "g4"}],
        ["pd_tab", {"tab": 1}],
        ["pd_edit", {"edits": [["points", False], ["kind", "violin"]]}],
        ["pd_ok", {}],
        ["plot", {"kind": "tafel", "book": "b1", "cols": [1]}],
        ["pd_open", {"gid": "g5"}],
        ["pd_tab", {"tab": 1}],
        ["pd_edit", {"edits": [["fit_range", ["0.1", ""]], ["slope_labels", "none"]]}],
        ["pd_edit", {"edits": [["fit_range", ["", ""]]]}],
        ["pd_ok", {}],
        ["spec", {}],
    ]


def test_graph_interaction_matches_original():
    r, js = run_both(_interaction_ops())
    g = r.p.by_id("g1")
    assert g["legend"]["loc"] and any(x["orient"] == "v" for x in g["reflines"])


def test_plot_details_matches_original():
    r, js = run_both(_plot_details_ops())
    assert r.p.by_id("g3")["opts"]["mode"] == "stack"


def test_number_format_and_render_dpi_match_original():
    rnd = random.Random(14)
    vals = [0, -0.0, 1, -1, 9999.95, 9999.949999, 1e4, -1e4, 0.001, 0.000999999, -0.001, 1.23455, 1.00005, 2.5e-7,
            123456789, 0.1 + 0.2, 5e-324, 1e21, 12345.5, 0.00123455]
    vals += [rnd.choice([1, -1]) * 10 ** rnd.uniform(-6, 7) for _ in range(300)]
    vals += [round(rnd.uniform(-100, 100), rnd.randint(0, 6)) for _ in range(200)]
    ops = [["js", {"expr": "fmtNum", "args": [v]}] for v in vals]
    ops += [["js", {"expr": "renderDpi", "args": [z]}] for z in [0.1, 0.25, 0.5, 0.6545454, 1, 1.0045454545, 2, 4.090909, 4.1, 6]]
    run_both(ops)


def test_files_samples_and_projects_match_original():
    csv = "E (V);j (mA/cm2)\n1,20;0,5\n1,30;1,5\n1,40;4,5\n1,50;12\n"
    ops = [
        ["import_file", {"fname": "lsv run 1.csv", "text": csv, "dialog": {"plot": "lsv"}}],
        ["import_file", {"fname": "x.txt", "text": "a b\n1 2\n3 4\n", "dialog": {"plot": "", "skip": 1, "nhdr": "0"}}],
        ["import_file", {"fname": "wide.dat", "text": "s 1 2 3\nv 4 5 6\n", "dialog": {"plot": "", "tr": "yes"}}],
        ["import_file", {"fname": "empty.csv", "text": "\n\n", "dialog": {"plot": ""}}],
    ]
    for f in sorted(_samples()):
        if any(s[0] == f for s in spj.SAMPLES):
            ops.append(["open_sample", {"file": f}])
    ops += [["undo", {}], ["redo", {}]]
    r, _ = run_both(ops)
    saved = r.p.to_json()
    ops2 = ops + [["load", {"text": saved}], ["undo", {}], ["load", {"text": json.dumps({"books": [], "graphs": []})}],
                  ["load", {"text": json.dumps({"books": [{"id": "b9", "name": "x", "cols": []}]})}]]
    run_both(ops2)


def _random_ops(seed, n=70):
    rng = random.Random(seed)
    r = Runner()
    ops = []
    texts = [TABLE, LONG, "x\ty\n1\t2\n2\t4\n3\t9", "Sample 1 2 3 4 5\nA 0,1 0,2 0,3 0,4 0,5",
             "logFC\tpadj\tgene\n1\t0.01\ta\n-2\t0.2\tb\n3\t0.001\tc", "T\tA\tT\tB\n1\t2\t1\t3\n2\t3\t2\t4"]
    kinds = [k["id"] for k in spj.KINDS]
    for _ in range(n):
        P = r.p.P
        books, graphs = P["books"], P["graphs"]
        choice = rng.random()
        if not books or choice < 0.08:
            op = ["paste_new_book", {"text": rng.choice(texts), "transpose": rng.choice(["auto", True, False])}]
        elif choice < 0.3:
            b = rng.choice(books)
            ncol = len(b["cols"])
            cols = sorted(rng.sample(range(ncol), rng.randint(0, min(2, ncol)))) if ncol else []
            op = ["plot", {"kind": rng.choice(kinds), "book": b["id"], "cols": cols,
                           "confirm": rng.random() < 0.5,
                           "extra": rng.choice([None, {"opts": {"mode": "stack100"}}, {"combo": True}, {"legend": {"loc": [0, 1]}}]),
                           "name": rng.choice([None, "My graph", "ẞ@#1 22", ""])}]
        elif choice < 0.4 and graphs:
            g = rng.choice(graphs)
            op = rng.choice([
                ["set_axes", {"gid": g["id"], "dialog": {rng.choice(["x", "y", "y2"]) + "_" + rng.choice(["min", "max", "label", "step"]): rng.choice([0, 1.5, "", "lbl", None])}}],
                ["set_legend", {"gid": g["id"], "dialog": {"pos": rng.choice(["", "custom", "lower right"]), "ncol": rng.choice([0, 1, 3, "2"])}}],
                ["set_page", {"gid": g["id"], "dialog": {"w": rng.choice([0, 4, "6.5"]), "theme": rng.choice(["boxed", "classic"]), "box": rng.random() < 0.5}}],
                ["change_kind", {"active": g["id"], "dialog": {"kind": rng.choice(kinds)}}],
                ["rescale", {"active": g["id"]}],
                ["apply_template", {"active": g["id"], "dialog": {"t": rng.choice(list(spj.BUILTIN_TEMPLATES))}}],
                ["add_text", {"gid": g["id"], "at": [rng.random(), rng.random()], "dialog": {"text": "note", "fontsize": rng.choice([None, 9])}}],
                ["delete_selected", {"gid": g["id"], "active": g["id"], "sel": {"kind": rng.choice(["legend", "title", "plot"])}}],
            ])
        elif choice < 0.55:
            b = rng.choice(books)
            ncol = len(b["cols"])
            if not ncol:
                op = ["undo", {}]
            else:
                cols = sorted(rng.sample(range(ncol), rng.randint(1, min(2, ncol))))
                base = {"active": b["id"], "sel_book": b["id"], "cols": cols}
                op = rng.choice([
                    ["set_desig", {**base, "desig": rng.choice(["X", "Y", "yEr", "L", "N"])}],
                    ["add_column", {**base, "left": rng.random() < 0.5}],
                    ["delete_columns", base],
                    ["transpose_book", {"active": b["id"]}],
                    ["set_formula", {**base, "dialog": {"f": "col(A)+1"}}],
                    ["paste", {**base, "text": rng.choice(["1\t2", "a\tb\n1,5\t2", "5"]), "r": rng.randint(0, 6), "c": rng.randint(0, ncol)}],
                ])
        elif choice < 0.7:
            o = rng.choice(books + graphs)
            op = rng.choice([["duplicate", {"id": o["id"]}], ["rename", {"id": o["id"], "prompt": rng.choice(["", "  ", "New"])}],
                             ["delete", {"id": o["id"]}]])
        elif choice < 0.8:
            # review #39 PROJ-02 (documented deviation): re-pasting flipped is refused once another step
            # followed the paste, where upstream reverted that step; generate it only right after a paste
            lp = r.p.last_paste
            op = ["repaste_flipped", {}] if lp and lp.get("op") == r.p._ops else [rng.choice(["undo", "redo"]), {}]
        else:
            op = [rng.choice(["undo", "redo"]), {}]
        ops.append(op)
        try:
            r.run(op)
        except Exception:  # noqa: BLE001 - errors are compared in run_both
            pass
    return ops


def test_undo_depth_limit_matches_original():
    ops = [["new_book", {}] for _ in range(65)] + [["undo", {}] for _ in range(62)] + [["redo", {}] for _ in range(3)]
    run_both(ops)


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5, 6])
def test_random_sessions_match_original(seed):
    run_both(_random_ops(seed))


def test_sheet_editing_windows_and_new_project_match_original():
    B = {"sel_book": "b1", "active": "b1"}
    ops = [
        ["paste_new_book", {"text": TABLE}],
        ["edit_cell", {**B, "r": 0, "c": 1, "text": "1.5"}],              # same text as shown: no change
        ["edit_cell", {**B, "r": 0, "c": 1, "text": "7,25"}],
        ["edit_cell", {**B, "r": 9, "c": 0, "text": " 12 "}],             # beyond the data: padded
        ["edit_cell", {**B, "r": 2, "c": 2, "text": "n/a"}],
        ["edit_cell", {**B, "r": 1, "c": 3, "text": "1.234,5"}],
        ["edit_cell", {**B, "r": 3, "c": 3, "text": ""}],
        ["edit_cell", {**B, "r": -1, "c": 1, "text": "  Current  "}],
        ["edit_cell", {**B, "r": -2, "c": 1, "text": "mA"}],              # unchanged units
        ["edit_cell", {**B, "r": -3, "c": 0, "text": "run 1"}],
        ["edit_cell", {**B, "r": 4, "c": 1, "text": "1e7"}],
        ["sheet_copy", {**B, "r": 4, "c": 1}],
        ["sheet_copy", {**B, "r": -1, "c": 1}],
        ["sheet_copy", {**B, "r": 50, "c": 1}],
        ["sheet_copy", {**B, "cols": [3, 0, 1]}],
        ["clear_cell", {**B, "r": 1, "c": 0}],
        ["clear_cell", {**B, "r": 40, "c": 0}],                         # past the data: still an undo step
        ["clear_cell", {**B, "r": 9, "c": 0}],                          # the last row
        ["clear_cell", {**B, "r": -2, "c": 1}],
        ["clear_columns", {**B, "cols": [2, 3]}],
        ["undo", {}],
        ["sheet_copy", {**B, "cols": [2]}],
        ["plot", {"kind": "line", "book": "b1"}],
        ["new_book", {}],
        ["close_win", {"id": "b2"}],
        ["close_win", {"id": "b1"}],
        ["open_win", {"id": "b2"}],
        ["open_win", {"id": "b1"}],
        ["open_win", {"id": "b2"}],
        ["close_win", {"id": "g1"}],
        ["close_win", {"id": "zz"}],
        ["new_project", {"confirm": False}],
        ["new_project", {"confirm": True}],
        ["undo", {}],
        ["redo", {}],
        ["undo", {}],
        ["cell_text", {"vals": [None, 0, 1, -1.5, 0.1 + 0.2, 1 / 3, 123456.789012345, 999999.99999, 1e6, 1234567.5,
                                1e-4, 9.99999e-5, -3.14159265358979e-7, 2 ** 53, 1e21, "x", "", 12.5e-5, 0.000123456789]}],
    ]
    run_both(ops)


# ------------------------------------------------------------------ behaviour
def test_new_project_and_book_defaults():
    p = spj.Project()
    b = p.new_book()
    assert b["id"] == "b1" and b["name"] == "Book1"
    assert [(c["name"], c["desig"]) for c in b["cols"]] == [("A", "X"), ("B", "Y")]
    assert p.P["open"] == ["b1"] and p.P["active"] == "b1"
    assert p.plot("line", "b1")["series"] == [{"x": "A", "y": "B", "yerr": None}]
    assert p.project_filename() == "Graph1.sciplot.json"


def test_plot_needs_a_y_column():
    p = spj.Project()
    p.new_book(cols=[{"name": "A", "lname": "t", "units": "", "comment": "", "desig": "X", "data": [1.0]}])
    assert p.plot("line", "b1") is None and "cột Y" in p.status
    assert p.P["graphs"] == [] and len(p.undo_stack) == 1   # no undo step for a refused plot


def test_undo_limit_and_redo_cleared():
    p = spj.Project()
    for _ in range(70):
        p.new_book()
    assert len(p.undo_stack) == 60
    p.undo()
    assert p.redo_stack and len(p.P["books"]) == 69
    p.new_book()
    assert p.redo_stack == []


def test_delete_book_removes_its_graphs():
    p = spj.Project()
    p.paste_new_book(TABLE)
    p.plot("line", "b1")
    assert p.graphs_using_book("b1") == ["Graph1"]
    assert p.graphs_using_columns("b1", [1]) == ["Graph1"]
    p.delete_columns("b1", [1])
    assert all(s["y"] != "B" for s in p.P["graphs"][0]["series"])
    p.delete("b1")
    assert p.P["books"] == [] and p.P["graphs"] == [] and p.P["active"] is None


def test_load_rejects_non_projects_and_round_trips():
    p = spj.Project()
    p.paste_new_book(TABLE)
    g = p.plot("linesymbol", "b1")
    p.set_axes(g["id"], y_minor="2", x_label="t")
    text = p.to_json()
    q = spj.Project()
    q.load(text)
    assert q.P == json.loads(text)
    assert q.P["graphs"][0]["yaxis"]["minor"] == 2 and isinstance(q.P["graphs"][0]["yaxis"]["minor"], int)
    for bad in ["{}", '{"books": []}', "[]", '{"books": 0, "graphs": []}']:
        with pytest.raises(ValueError):
            q.load(bad)


def test_engine_kept_in_step_and_unstack_long_tables():
    eng = MockEngine()
    p = spj.Project(eng)
    p.paste_new_book(LONG)
    assert "b1" in eng.BOOKS
    g = p.plot("line", "b1", unstack_long=True)
    nb = p.by_id(g["book"])
    assert nb["name"] == "Pasted_unstack" and len(g["series"]) == 3
    assert nb["id"] in eng.BOOKS and nb["id"] not in p.P["open"]
    with pytest.raises(RuntimeError):
        spj.Project().unstack("b1", "B", "C", "A")


def test_results_to_book_and_text_delete():
    p = spj.Project()
    p.paste_new_book(TABLE)
    g = p.plot("line", "b1")
    b = p.results_to_book([{"sample": "I", "eta10 (mV)": 300.0}, {"sample": "J", "eta10 (mV)": None}], g["id"])
    assert b["name"] == "Graph1_kq" and [c["desig"] for c in b["cols"]] == ["L", "Y"]
    assert b["cols"][1]["data"] == [300.0, None] and b["cols"][0]["comment"] == "Graph1"
    tid = p.add_text(g["id"], "hello", tid="t1")
    p.delete_text(g["id"], tid)
    assert p.by_id(g["id"])["texts"] == []


def test_xlsx_import(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    import datetime as dt
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "notes"
    ws["A1"] = "just text"
    ws2 = wb.create_sheet("data")
    ws2["B3"], ws2["C3"], ws2["D3"] = "Time", "Signal", "When"
    ws2["B4"], ws2["C4"], ws2["D4"] = 0, 1.5, dt.datetime(2026, 1, 2, 3, 4, 5)
    ws2["B5"], ws2["C5"] = 1, 2.5
    ws2["B6"], ws2["C6"] = 2, "=C5+1"
    bio = io.BytesIO()
    wb.save(bio)
    name, rows, names = spj.read_xlsx_rows(bio.getvalue())
    assert name == "data" and names == ["notes", "data"]
    assert rows[0] == ["Time", "Signal", "When"] and rows[1][:2] == [0, 1.5] and rows[3][2] == ""
    p = spj.Project()
    b = p.import_file("run.xlsx", bio.getvalue(), plot="linesymbol")
    assert b["name"] == "run"
    assert [c["lname"] for c in b["cols"]] == ["Time", "Signal", "When"]
    assert b["cols"][2]["data"][0] == "2026-01-02 03:04:05"
    # a formula without a cached value (file never opened in Excel) reads as empty, not as its text
    assert b["cols"][1]["data"] == [1.5, 2.5, None]
    assert p.P["graphs"][0]["kind"] == "linesymbol"
    with pytest.raises(ValueError):
        p.import_file("old.xls", b"")


def test_render_through_studio_engine():
    pytest.importorskip("pandas")
    import matplotlib
    with matplotlib.rc_context():
        import sciplot_studio as st
    p = spj.Project(st, locale_dec=",")
    p.paste_new_book(TABLE)
    g = p.plot("linesymbol", "b1")
    r = p.render(g["id"], dpi=60)
    assert r["png"] and any(h["kind"] == "plot" for h in r["hits"])
    assert p.export(g["id"], "svg", 72)
    g2 = p.plot("scatter", "b1", [3])
    assert p.export_panel([g["id"], g2["id"]], fmt="png", dpi=50)
    p.set_formula("b1", 3, "col(B)*1000", lname="I", units="µA")
    assert p.by_id("b1")["cols"][3]["data"][:2] == [1500.0, 2500.0]


def test_interaction_on_a_real_render():
    pytest.importorskip("pandas")
    import matplotlib
    with matplotlib.rc_context():
        import sciplot_studio as st
    p = spj.Project(st, locale_dec=",")
    p.paste_new_book(TABLE)
    g = p.plot("linesymbol", "b1")
    gid = g["id"]
    p.render(gid)
    V = p.view(gid)
    assert V["dpi"] == 110 and V["css"] == 1 and V["axes"]
    x0, y0, x1, y1 = V["axes"][0]["box"]
    mid = ((x0 + x1) / 2, (y0 + y1) / 2)
    d = p.px_to_data(gid, *mid)
    assert d["inside"] and abs(d["fx"] - 0.5) < 1e-9
    assert p.hover_text(gid, *mid).startswith("X = ") and p.hover_text(gid, x0 - 5, y0 - 5) == ""
    leg = next(h for h in V["hits"] if h["kind"] == "legend")
    assert spj.hit_at(V["hits"], leg["box"][0] + 1, leg["box"][1] + 1)["kind"] in ("legend", "legend_entry")
    assert spj.hit_at(V["hits"], *mid)["kind"] in ("plot", "legend", "legend_entry", "text")
    act = p.mouse_down(gid, leg["box"][0] + 1, leg["box"][1] + 1, leg)
    assert act["action"] == "drag"
    assert p.drag_end(gid, act["target"], leg["box"][0] + 1, leg["box"][1] + 1, x0 + 11, y1 - 9)
    fx, fy = p.by_id(gid)["legend"]["loc"]                    # the legend's top-left now sits at (x0+10, y1-10)
    assert (fx, fy) == (round(10 / (x1 - x0), 4), round(10 / (y1 - y0), 4))
    p.tool = "zoom"
    assert p.mouse_down(gid, *mid)["action"] == "rubber"
    assert p.rubber_end(gid, x0, y0, mid[0], mid[1]) and p.by_id(gid)["xaxis"]["step"] is None
    assert p.set_zoom(gid, 2) is True and p.view(gid)["css"] == 2
    p.render(gid)
    assert p.view(gid)["dpi"] == 220 and p.view(gid)["css"] == 1
    assert p.set_zoom(gid, 2.03) is False                     # 223 dpi: close enough, no new render
    assert p.set_zoom(gid, 100) is True and p.view(gid)["zoom"] == spj.ZMAX
    assert p.copy_image(gid)


def test_view_helpers():
    ax = [{"box": [0, 0, 100, 100], "xlim": [1, 1000], "ylim": [0, 10], "y2lim": [100, 200], "xscale": "log", "yscale": "linear"}]
    d = spj.px_to_data(ax, 50, 25)
    assert abs(d["x"] - 10 ** 1.5) < 1e-9 and d["y"] == 7.5 and d["inside"]
    assert spj.px_to_data(ax, 50, 25, "y2")["y"] == 175
    assert spj.px_to_data(ax, 150, 25)["inside"] is False and spj.px_to_data([], 1, 1) is None
    assert [spj.fmt_num(v) for v in (0, 12345, 0.0001234, 1.234567, -2.5e-5)] == ["0", "1.235e+4", "1.234e-4", "1.2346", "-2.500e-5"]
    hits = [{"kind": "plot", "box": [0, 0, 10, 10], "prio": 1}, {"kind": "text", "id": "a", "box": [0, 0, 5, 5], "prio": 7},
            {"kind": "text", "id": "b", "box": [0, 0, 5, 5], "prio": 7}]
    assert spj.hit_at(hits, 2, 2)["id"] == "b" and spj.hit_at(hits, 5, 5)["kind"] == "plot" and spj.hit_at(hits, 10, 1) is None
    assert spj.same_hit({"kind": "text", "id": "a"}, {"kind": "text", "id": "a", "box": []}) and not spj.same_hit(None, hits[0])
    assert spj.render_dpi(0.1) == 72 and spj.render_dpi(10) == 450 and spj.render_dpi(1, dpr=2) == 220
    assert spj.wheel_zoom(1, -100, ctrl=False) > 1 > spj.wheel_zoom(1, 10, ctrl=True)
    assert spj.zoom_choices(1)[3] == (100, "100%", True) and spj.zoom_choices(1.234)[0] == (123, "123%", True)
    assert spj.Project.double_click(None) == {"dialog": "page"}
    assert spj.Project.double_click({"kind": "text", "id": "slab:2"}) == {"dialog": "sample_label", "index": 2}
    assert spj.Project.double_click({"kind": "ylabel"}) == {"dialog": "axis", "which": "y", "focus": "label"}
    p = spj.Project()
    p.paste_new_book(TABLE)
    g = p.plot("column", "b1")
    keys = [i[0] for i in p.context_menu(g["id"]) if i != "-"]
    assert "fit" not in keys and keys[-3:] == ["rescale", "copy_image", "export"]
    with pytest.raises(KeyError):
        p.context_action(g["id"], "nope")
    assert len(p.undo_stack) == 2                              # the failed action left no undo step
    assert p.apply_fit(g["id"], to_scatter=False, fit="linear") is False and p.by_id(g["id"])["kind"] == "column"
    pd = p.plot_details(g["id"])
    assert pd.tabs == ["series", "options", "reflines"]
    with pytest.raises(ValueError):
        pd.add_refline("h")
    with pytest.raises(KeyError):
        pd.edit(fit="linear")                                  # column graphs have no fit fields
    pd.switch_tab("reflines")
    pd.add_refline("h")
    pd.edit_refline(0, value="1.5e1")
    pd.ok()
    assert p.by_id(g["id"])["reflines"][0]["value"] == 15 and pd.closed
    p.set_sample_label(g["id"], 0, label="S1")
    p.context_action(g["id"], "reset_all_label_pos")
    p.reset_sample_label(g["id"], 0)
    assert p.by_id(g["id"])["series"][0]["label"] == "S1"


def test_module_needs_only_the_standard_library():
    code = ("import sys; sys.path.insert(0, %r); import sciplot_project; "
            "bad=[m for m in ('numpy','pandas','matplotlib','scipy','openpyxl') if m in sys.modules]; print(bad)"
            % str(ROOT / "components" / "plotting"))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert out.stdout.strip() == "[]", out.stderr


def test_autosave_and_restore():
    p = spj.Project()
    p.paste_new_book(TABLE)
    p.edit_cell("b1", 0, 1, "9")
    text = p.autosave_text()
    assert json.loads(text) == json.loads(p.to_json()) and ", " not in text[:40]
    q = spj.Project()
    assert q.restore_autosave(None) is False and q.status.startswith("Không có phiên")
    assert q.restore_autosave(text) is True and q.P["books"][0]["cols"][1]["data"][0] == 9
    assert len(q.undo_stack) == 1
    q.undo()
    assert q.P["books"] == []
    big = spj.Project()
    big.new_book(cols=[{"name": "A", "lname": "\U0001d465" * 2_250_000, "units": "", "comment": "", "desig": "X", "data": []}])
    assert big.autosave_text() is None                    # 4.5 million UTF-16 units (2.25 million astral characters): not kept
    big.P["books"][0]["cols"][0]["lname"] = "ư" * 2_250_000
    assert big.autosave_text() is not None


# ------------------------------------------------------------------ review #39 (fix round 2)

@pytest.mark.parametrize("locale", [".", ","])
def test_review39_comma_decimal_paste_and_import(locale):
    """PROJ-01 (via SHEET-01): 0,125 columns are not multiplied by 1000, whatever the locale."""
    p = spj.Project(locale_dec=locale)
    b = p.paste_new_book("E/V\tI/mA\n0,125\t0,350\n0,250\t0,700\n")
    assert [c["data"] for c in b["cols"]] == [[0.125, 0.25], [0.35, 0.7]]
    b = p.import_file("cv.csv", "t;v\n0,125;-0,500\n0,250;-1,000\n".encode())
    assert [c["data"] for c in b["cols"]] == [[0.125, 0.25], [-0.5, -1.0]]


def test_review39_repaste_flipped_only_right_after_the_paste():
    """PROJ-02: a later command is not undone; the data and the later step stay."""
    p = spj.Project()
    b = p.new_book()
    p.paste(b["id"], "1\t2\t3\n")
    p.add_column(b["id"])
    before = json.dumps(p.P["books"])
    assert p.repaste_flipped() is None and json.dumps(p.P["books"]) == before and "sau lần dán" in p.status
    p.undo()                                       # an undo after the paste also blocks it
    assert p.repaste_flipped() is None
    q = spj.Project()
    b = q.new_book()
    first = q.paste(b["id"], "1\t2\t3\n")
    flipped = q.repaste_flipped()                  # right after the paste: allowed, as upstream
    assert flipped is not None and flipped["transposed"] != first["transposed"]


def test_review39_text_ids_unique_in_the_same_millisecond():
    """PROJ-03."""
    p = spj.Project()
    p.now = lambda: 1797578201348
    b = p.paste_new_book("x\ty\n1\t2\n2\t4\n")
    g = p.plot("linesymbol", b["id"])
    gid = g["id"] if isinstance(g, dict) else g
    t1, t2 = p.add_text(gid, "a"), p.add_text(gid, "b")
    assert t1 != t2 and t1.startswith("t") and t2.startswith("t")
    p.delete_text(gid, t1)
    assert [t["text"] for t in p._graph(gid)["texts"]] == ["b"]


def test_review39_formula_warnings_do_not_break(recwarn):
    """PROJ-04: division by zero, log(0), sqrt(<0) under the default warning filters give None."""
    import warnings
    eng = pytest.importorskip("sciplot_studio")
    warnings.resetwarnings()
    p = spj.Project(eng)
    b = p.paste_new_book("x\ty\n1\t2\n-1\t4\n0\t0\n")
    v = lambda f: json.loads(eng.set_column_values(b["id"], "Z", f))
    assert v("col(B)/col(A)") == [2.0, -4.0, None]
    assert v("log(col(B))")[2] is None and v("sqrt(col(A))") == [1.0, None, 0.0]


def test_review39_saved_json_is_strict():
    """PROJ-05 (NaN/inf -> null) and PROJ-06 (lone surrogate escaped), as JSON.stringify writes them."""
    p = spj.Project()
    b = p.paste_new_book("x\ty\n1\t2\n2\t4\n")
    p.P["books"][0]["note"] = [float("nan"), float("inf"), 1.5]
    p.P["books"][0]["name"] = "a" + "\U0001D400"[:1] + "\ud835"
    t = p.to_json()
    def no_const(c):
        raise ValueError(c)
    d = json.loads(t, parse_constant=no_const)
    assert d["books"][0]["note"] == [None, None, 1.5] and "\\ud835" in t
    t.encode("utf-8")
    assert d["books"][0]["name"] == "a\U0001D400"[:1] + "\U0001D400"[:1] + "\ud835"


@pytest.mark.parametrize("s,v", [("12", 12.0), (" 1.5e3 ", 1500.0), (".5", 0.5), ("5.", 5.0), ("0x10", 16.0),
                                 ("0b11", 3.0), ("Infinity", float("inf")), ("-Infinity", float("-inf")), ("", 0.0)])
def test_review39_js_number_grammar(s, v):
    """PROJ-07: JavaScript unary + spellings."""
    assert spj._js_number(s) == v


@pytest.mark.parametrize("s", ["1_000", "inf", "nan", "infinity", "-0x10", "1,5", "12px"])
def test_review39_js_number_refuses_python_only_spellings(s):
    assert spj._js_number(s) != spj._js_number(s)                   # NaN


# ------------------------------------------------------------------ review #40 (fix round 2)

def test_review40_right_axis_log_scale_through_a_real_render():
    """WIN-01: px_to_data(..., "y2") uses the right axis's own scale; the engine reports y2scale."""
    pytest.importorskip("pandas")
    import math as m
    import matplotlib
    with matplotlib.rc_context():
        import sciplot_studio as st
    p = spj.Project(st)
    b = p.paste_new_book("x\ty\tz\n1\t1\t0.01\n2\t2\t1\n3\t3\t10\n4\t4\t1000\n")
    g = p.plot("scatter", b["id"])
    gid = g["id"]
    G = p.by_id(gid)
    G["series"] = [{"x": "A", "y": "B"}, {"x": "A", "y": "C", "y2": True}]
    G["y2axis"] = {"scale": "log"}
    p.render(gid)
    A = p.view(gid)["axes"][0]
    assert A["y2scale"] == "log" and A["yscale"] == "linear"
    # the right axis drawn by Matplotlib (an independent transform) -> image pixel -> px_to_data
    ax2 = [a for a in st.LAST["fig"].axes if a is not st.LAST["ax"]][0]
    x0, y0, x1, y1 = A["box"]
    for z in (0.01, 1, 10, 1000):
        f = ax2.transAxes.inverted().transform(ax2.transData.transform((2.0, z)))[1]   # axes fraction of z
        py = y1 - f * (y1 - y0)
        got = p.px_to_data(gid, (x0 + x1) / 2, py, "y2")["y"]
        assert abs(m.log10(got) - m.log10(z)) < 1e-9, (z, got)
    lin = [{"box": [0, 0, 100, 100], "xlim": [0, 1], "ylim": [0, 10], "y2lim": [100, 200], "yscale": "linear",
            "y2scale": "linear"}]
    assert spj.px_to_data(lin, 50, 25, "y2")["y"] == 175


def test_review40_number_fields_do_not_store_nan():
    """WIN-02: '1,5' typed in a number field leaves it empty (as <input type=number>); the JSON stays strict."""
    p = spj.Project()
    b = p.paste_new_book("x\ty\n1\t2\n2\t4\n")
    g = p.plot("linesymbol", b["id"])
    d = p.plot_details(g["id"])
    d.edit(lw="1,5")
    d.switch_tab("reflines")
    d.add_refline("h")
    with pytest.raises(ValueError, match="not a number"):
        d.edit_refline(0, value="0,5")
    d.edit_refline(0, value="0.5")
    d.ok()
    def no_const(c):
        raise ValueError(c)
    P = json.loads(p.to_json(), parse_constant=no_const)
    G = next(x for x in P["graphs"] if x["id"] == g["id"])
    assert "lw" not in G["series"][0] or G["series"][0]["lw"] is not None
    def nan_in(o):
        if isinstance(o, float):
            return o != o
        if isinstance(o, dict):
            return any(nan_in(v) for v in o.values())
        return isinstance(o, list) and any(nan_in(v) for v in o)
    assert not nan_in(p.P)                                         # nothing NaN in the project itself
    assert G["reflines"][0]["value"] == 0.5
    assert spj._form_value("number", "1,5") is None and spj._form_value("number", "2.5") == 2.5


def test_review40_refused_context_action_changes_nothing():
    """WIN-03: unknown entries and bad series ids leave undo and redo as they were."""
    p = spj.Project()
    b = p.paste_new_book("x\ty\n1\t2\n2\t4\n")
    gid = p.plot("linesymbol", b["id"])["id"]
    p.add_text(gid, "a")
    p.undo()
    depth = (len(p.undo_stack), len(p.redo_stack))
    with pytest.raises(KeyError):
        p.context_action(gid, "no_such_entry")
    for hid in ("slab:x", "slab:7", "slab:-1", "fit:9"):
        with pytest.raises(TypeError):
            p.context_action(gid, "hide_label" if hid.startswith("slab") else "clear_fit", hit={"kind": "text", "id": hid})
    assert (len(p.undo_stack), len(p.redo_stack)) == depth
    p.context_action(gid, "hide_label", hit={"kind": "text", "id": "slab:0"})
    assert p.by_id(gid)["series"][0]["label_hide"] is True and len(p.redo_stack) == 0


def test_review40_fmt_num_non_finite():
    """WIN-05."""
    assert (spj.fmt_num(float("inf")), spj.fmt_num(float("-inf")), spj.fmt_num(float("nan"))) == ("Infinity", "-Infinity", "NaN")


# ---------------------------------------------------------------- fix round 3 (Codex review of #44)

@pytest.mark.parametrize("bad", ["Infinity", "-Infinity", "1e400", "+1", " 1", "0x10"])
def test_number_fields_keep_html_syntax_and_finite_values(bad):
    """R44-15: <input type=number> accepts neither Infinity, an overflowing 1e400, '+1', spaces nor hex."""
    p = spj.Project()
    b = p.paste_new_book("x\ty\n1\t2\n2\t4\n")
    g = p.plot("linesymbol", b["id"])
    d = p.plot_details(g["id"])
    d.edit(lw=bad)
    d.ok()
    G = next(x for x in p.P["graphs"] if x["id"] == g["id"])
    assert G["series"][0].get("lw") is None
    assert spj._html_number("2.5") == 2.5 and spj._html_number("-1e3") == -1000 and spj._html_number(float("inf")) is None


def test_refline_at_infinity_refused_and_both_save_paths_are_strict_json():
    """R44-15: 1e400 is refused as a reference value; to_json() and autosave_text() write the same strict JSON,
    with NaN/inf as null and a lone surrogate escaped, instead of Infinity or a UnicodeEncodeError."""
    p = spj.Project()
    b = p.paste_new_book("x\ty\n1\t2\n2\t4\n")
    g = p.plot("linesymbol", b["id"])
    d = p.plot_details(g["id"])
    d.switch_tab("reflines")
    d.add_refline("h")
    for bad in ("1e400", "Infinity"):
        with pytest.raises(ValueError, match="not finite"):
            d.edit_refline(0, value=bad)
    d.edit_refline(0, value="")                                   # +'' is 0 in the app
    d.ok()
    p.P["books"][0]["name"] = "a\ud800b"
    p.P["graphs"][0]["extra"] = float("inf")
    def no_const(c):
        raise ValueError(c)
    for text in (p.to_json(), p.autosave_text()):
        P = json.loads(text, parse_constant=no_const)
        assert P["graphs"][0]["extra"] is None and P["books"][0]["name"] == "a\ud800b"
        text.encode("utf-8")                                      # no lone surrogate left in the text
    assert json.loads(p.autosave_text()) == json.loads(p.to_json())
    q = spj.Project()
    assert q.restore_autosave(p.autosave_text()) and q.P["books"][0]["name"] == "a\ud800b"
