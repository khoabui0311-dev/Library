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
  get: (t, k) => (k === Symbol.toPrimitive ? () => "" : k === "then" ? undefined : stub),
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
const fetchFn = async u => ({ text: async () => input.samples[u.replace(/^examples\//, "")] });
const M = new Function("window", "document", "navigator", "location", "localStorage", "sessionStorage", "confirm", "prompt", "alert",
  "setTimeout", "clearTimeout", "fetch", "Date", "I18", "LANG", "Blob", "Event",
  body + `
;return { get: e => eval(e), set: (name, fn) => eval(name + " = fn") };`)(
  win, stub, { language: "en-US" }, { protocol: "file:" }, storage, storage,
  () => ask.confirm, () => ask.prompt, () => {}, f => { f(); return 0; }, () => {}, fetchFn, FakeDate, s => s, "vi", stub, stub);

const S = {};
M.set("sstate", book => S[book.id] || (S[book.id] = { sel: { r: 0, c: 0 }, cols: new Set(), shown: 400 }));
for (const f of ["renderExplorer", "renderTabs", "showActive", "autosave", "renderGraph"]) M.set(f, () => {});
let lastStatus = "";
M.set("status", m => { lastStatus = m; });
M.set("dialog", o => { const v = { ...JSON.parse(JSON.stringify(o.values || {})), ...ask.dialog }; if (o.onOk) o.onOk(v); return { close() {}, vals: v }; });
M.set("ready", true);

const P = () => M.get("P");
const byId = id => M.get("byId")(id);
const out = [];
for (const op of input.ops) {
  const [name, a] = op;
  let err = null;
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
      case "load": { const p = JSON.parse(a.text); if (!p.books || !p.graphs) throw new Error("not a project"); call("loadProject", p); break; }
      default: throw new Error("unknown op " + name);
    }
  } catch (e) { err = String(e && e.message || e); }
  out.push({ P: JSON.parse(JSON.stringify(P())), err, undo: M.get("undoStack").length, redo: M.get("redoStack").length });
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
        self.now = 1000
        self.samples = _samples()

    def run(self, op):
        name, a = op
        a = a or {}
        p = self.p
        if "active" in a:
            p.P["active"] = a["active"]
        d = a.get("dialog", {})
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
            op = ["repaste_flipped", {}]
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


def test_module_needs_only_the_standard_library():
    code = ("import sys; sys.path.insert(0, %r); import sciplot_project; "
            "bad=[m for m in ('numpy','pandas','matplotlib','scipy','openpyxl') if m in sys.modules]; print(bad)"
            % str(ROOT / "components" / "plotting"))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert out.stdout.strip() == "[]", out.stderr
