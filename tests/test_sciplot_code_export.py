"""SCIPLOT-QUICK-01 and the SP31 file helpers of SCIPLOT-PROJECT-01 (wave 16).

``components/plotting/sciplot_glue.py`` is SciPlotStudio ``docs/glue.py`` (the bridge of the quick-plot
web page) with one import line changed; its behaviour is tested here: table reading, the plot with
its results and the reproducible code (``_code``), which is run and must redraw the same numbers.
The export file names and MIME types of the project model are compared with the original ``app.js``.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import matplotlib
import numpy as np
import pytest

pd = pytest.importorskip("pandas")
with matplotlib.rc_context():
    import sciplot_glue as gl  # noqa: E402
import sciplot_project as spj  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "sources/phong-sciplot/original/sciplot/docs"


@pytest.fixture(autouse=True)
def _clean():
    yield
    if gl.STATE["fig"] is not None:
        gl.plt.close(gl.STATE["fig"])
        gl.STATE["fig"] = None
    gl.DATA.clear()
    gl.DATA_FILES.clear()
    gl.sp.set_theme()


GLUE_PATCHES = ["QK-D1", "QK-D4", "QK-D1b", "QK-D1c", "QK-D1d"]


def test_component_is_the_upstream_file_but_the_import():
    """Upstream once the recorded review patches (tools/kpa_patch.py) are taken out."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("kpa_patch_tool", ROOT / "tools/kpa_patch.py")
    kp = importlib.util.module_from_spec(spec); spec.loader.exec_module(kp)
    text = (ROOT / "components/plotting/sciplot_glue.py").read_text(encoding="utf-8")
    assert kp.patch_ids_py(text) == GLUE_PATCHES
    a = kp.unpatch_py(text).splitlines()
    b = (SRC / "glue.py").read_text(encoding="utf-8").splitlines()
    assert len(a) == len(b)
    assert [(x, y) for x, y in zip(a, b) if x != y] == [("import sciplot_plots as sp", "import sciplot as sp")]


def test_toolbox_file_runs_alone(tmp_path):
    shutil.copy(ROOT / "toolbox/kpa_sciplot_quick.py", tmp_path)
    code = ("import json, kpa_sciplot_quick as q; q.load_csv('t', 'x;y\\n1;2,5\\n2;3,5\\n', decimal=',', sep='semicolon');"
            "r = json.loads(q.render('line', json.dumps({'_data': 't', 'x': 'x', 'y': 'y'}))); print(r['code'].splitlines()[0])")
    out = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True, timeout=120,
                         env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "import sciplot as sp"


def test_load_csv_and_info():
    i = json.loads(gl.load_csv("t", "E;S1;S2;note\n0,1;1,5;2;a\n0,2;2,5;;b\n;;;\n", decimal=",", sep="semicolon"))
    assert i["nrows"] == 2 and i["cols"] == ["E", "S1", "S2", "note"] and i["num"] == ["E", "S1", "S2"]
    assert i["preview"] == [[0.1, 1.5, 2.0, "a"], [0.2, 2.5, None, "b"]]
    i = json.loads(gl.load_csv("u", "a b\n1 2\n3 4\n", sep="space"))
    assert i["num"] == ["a", "b"] and i["preview"] == [[1, 2], [3, 4]]
    i = json.loads(gl.load_csv("v", "a,b\n1,x\n2,3\n"))       # auto separator; b is 50 % numbers: kept as text
    assert i["num"] == ["a"]


def _lsv_csv():
    E = [1.20 + 0.01 * i for i in range(60)]
    rows = ["E,j,sample"] + [f"{e:.4f},{k * 10 ** ((e - 1.45) / 0.06):.8g},{n}" for n, k in (("S1", 1.0), ("S2", 2.0)) for e in E]
    return "\n".join(rows) + "\n"


def test_render_results_and_code_reproduce(tmp_path):
    text = _lsv_csv()
    gl.load_csv("lsv", text)
    gl.set_file_name("lsv", "lsv.csv")
    opts = {"_data": "lsv", "E": "E", "j": "j", "sample": "sample", "ref": "RHE"}
    r = json.loads(gl.render("lsv", json.dumps(opts), "classic", "serif", 12, preview_dpi=60))
    assert base64.b64decode(r["png"])[:4] == b"\x89PNG"
    assert [x["Mẫu"] for x in r["results"]] == ["S1", "S2"]
    code = r["code"]
    assert code.splitlines() == [
        "import sciplot as sp", "sp.set_theme('classic', 'serif', 12)", "df = sp.load_table('lsv.csv')",
        "fig, ax = sp.lsv(df, E='E', j='j', sample='sample', ref='RHE')", "sp.save(fig, 'lsv.png', dpi=600)",
        "print(sp.results(ax))"]
    csv = gl.results_csv()
    assert csv.splitlines()[0].startswith(",") and "S1" in csv and "S2" in csv
    # the code runs against the toolbox file (renamed import) and prints the same numbers
    (tmp_path / "lsv.csv").write_text(text, encoding="utf-8")
    (tmp_path / "make.py").write_text("import matplotlib\nmatplotlib.use('Agg')\n"
                                      + code.replace("import sciplot as sp", "import sciplot_plots as sp") + "\n", encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(ROOT / "components" / "plotting"), MPLBACKEND="Agg")
    out = subprocess.run([sys.executable, "make.py"], cwd=tmp_path, capture_output=True, text=True, timeout=120, env=env)
    assert out.returncode == 0, out.stderr
    assert (tmp_path / "lsv.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    res = gl.sp.results(gl.STATE["ax"])
    for name in ("S1", "S2"):
        line = next(l for l in out.stdout.splitlines() if l.startswith(name))
        assert [round(float(v), 6) for v in line.split()[1:]] == [round(float(v), 6) for v in res.loc[name]]


def test_wide_table_melt_and_code():
    gl.load_csv("main", "t,a,b\n1,2,3\n2,3,5\n3,4,4\n")
    opts = {"x": "t", "_melt": {"x": "t", "ys": ["a", "b"]}, "error": "se"}
    r = json.loads(gl.render("line", json.dumps(opts), preview_dpi=50))
    leg = sorted(t.get_text() for t in gl.STATE["ax"].get_legend().get_texts())
    assert leg == ["a", "b"] and gl.STATE["ax"].get_ylabel() == "y"
    assert r["code"].splitlines()[2:4] == [
        "df = sp.load_table('main')",
        "df = df.melt(id_vars=['t'], value_vars=['a', 'b'], var_name='series', value_name='value')"]
    assert "fig, ax = sp.line(df, x='t', y='value', color='series', error='se')" in r["code"]
    assert "results" not in r["code"]
    # upstream: the code adds x from _melt, the drawing does not (the page always sends x)
    with pytest.raises(TypeError):
        gl.render("line", json.dumps({"_melt": {"x": "t", "ys": ["a"]}}))
    assert "x='t'" in gl._code("line", {"_melt": {"x": "t", "ys": ["a"]}}, "boxed", "sans", 11, "main")


def test_code_for_tables_and_quoting():
    c = gl._code("heatmap", {"annotation_col": "ann.csv", "refs": "cards.csv", "scale": "row", "title": "it's"},
                 "boxed", "sans", 9, "C:\\d\\e x.xlsx")
    assert c.splitlines() == [
        "import sciplot as sp", "sp.set_theme('boxed', 'sans', 9)", "df = sp.load_table('C:\\\\d\\\\e x.xlsx')",
        "annotation_col_df = sp.load_table('ann.csv').pipe(lambda a: a.set_index(a.columns[0]))",
        "refs_df = sp.load_table('cards.csv')",
        "fig, ax = sp.heatmap(df, annotation_col=annotation_col_df, refs=refs_df, scale='row', title=\"it's\")",
        "sp.save(fig, 'heatmap.png', dpi=600)"]
    assert "annotation_col=3" in gl._code("pca", {"annotation_col": 3}, "boxed", "sans", 11, "x")


def test_options_from_the_page():
    gl.load_csv("ann", "id,grp\na,x\nb,y\n")
    o = gl._prep({"annotation_col": "ann", "annotation_row": "zz", "phases": ' {"A": [1]}', "annotation_colors": "[1]",
                  "figsize": [4, 3], "pcs": [1, 3]})
    assert list(o["annotation_col"].index) == ["a", "b"] and o["annotation_row"] == "zz"
    assert o["phases"] == {"A": [1]} and o["annotation_colors"] == "[1]"
    assert o["figsize"] == (4, 3) and o["pcs"] == (1, 3)


def test_export_formats():
    assert gl.export("png") == ""                       # nothing drawn yet
    gl.load_csv("main", "x,y\n1,2\n2,3\n")
    gl.render("scatter", json.dumps({"x": "x", "y": "y"}), preview_dpi=40)
    heads = {"png": b"\x89PNG", "pdf": b"%PDF", "svg": b"<?xm", "tiff": b"II*\x00"}
    for fmt, h in heads.items():
        assert base64.b64decode(gl.export(fmt, dpi=50, transparent=True))[:4] == h, fmt
    assert gl.results_csv() == ""                       # a scatter has no results


# ---- SP31: export files of the project model
class _Eng:
    def __init__(self):
        self.calls = []

    def set_book(self, js):
        return json.dumps({"ok": True})

    def export_graph(self, gj, fmt, dpi, tr):
        self.calls.append(("graph", json.loads(gj)["id"], fmt, dpi, tr))
        return base64.b64encode(f"G{fmt}{dpi}{tr}".encode()).decode()

    def export_panel(self, pj, fmt, dpi, tr):
        p = json.loads(pj)
        self.calls.append(("panel", [g["id"] for g in p["graphs"]], p["ncol"], p["tags"], fmt, dpi, tr))
        return base64.b64encode(f"P{fmt}{dpi}".encode()).decode()


TABLE = "x\ty\tz\n1\t1.5\t3\n2\t2.5\t4\n"


def test_export_files():
    e = _Eng()
    p = spj.Project(e)
    with pytest.raises(ValueError):
        p.panel_values()
    p.paste_new_book(TABLE)
    g = p.plot("linesymbol", "b1")
    gid = g["id"]
    assert p.export_values(gid) == {"fmt": "png", "dpi": 600, "tr": False, "name": g["name"]}
    f = p.export_file(gid)
    assert f == {"name": g["name"] + ".png", "mime": "image/png", "data": b"Gpng600False"}
    f = p.export_file(gid, "tiff", 1200, True, name="fig 1")
    assert f["name"] == "fig 1.tif" and f["mime"] == "image/tiff" and f["data"] == b"Gtiff1200True"
    assert p.export_file(gid, "svg", name="")["name"] == g["name"] + ".svg"     # empty name -> graph name
    assert p.copy_image_png(gid) == b"Gpng300False"
    assert e.calls[-1] == ("graph", gid, "png", 300, False)
    assert p.panel_values() == {"ncol": 1, "tags": "(a)", "fmt": "pdf", "dpi": 600, "name": "Figure", "g_" + str(gid): True}
    g2 = p.plot("scatter", "b1", [2])
    g3 = p.plot("scatter", "b1", [2])
    assert p.panel_values()["ncol"] == 2
    f = p.export_panel_file([g3["id"], gid], ncol=3, tags="A", fmt="svg", dpi=300)
    assert f == {"name": "Figure.svg", "mime": "image/svg+xml", "data": b"Psvg300"}
    assert e.calls[-1] == ("panel", [gid, g3["id"]], 3, "A", "svg", 300, False)   # project order, as upstream
    assert p.export_panel_file([g2["id"]], ncol="", fmt="tiff", name="")["name"] == ".tif"
    assert e.calls[-1][2] == 2                                                       # +"" || 2
    with pytest.raises(ValueError):
        p.export_panel_file([])
    pf = p.project_file()
    assert pf["name"] == p.project_filename() and pf["mime"] == "application/json"
    assert json.loads(pf["data"].decode("utf-8")) == p.P


def test_export_names_and_mime_match_original():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not found")
    js = (SRC / "app.js").read_text(encoding="utf-8")
    mime = next(l for l in js.splitlines() if l.startswith("const MIME = "))
    assert js.count('`${v.name || g.name}.${v.fmt === "tiff" ? "tif" : v.fmt}`') == 1
    assert js.count('`${v.name}.${v.fmt === "tiff" ? "tif" : v.fmt}`') == 1
    names = ["Graph1", "fig 1", "", "Đồ thị"]
    script = mime + "\nconst out=[];for(const fmt of Object.keys(MIME))for(const n of %s){const v={fmt,name:n},g={name:'G'};" \
        "out.push([fmt,MIME[fmt],`${v.name || g.name}.${v.fmt === \"tiff\" ? \"tif\" : v.fmt}`," \
        "`${v.name}.${v.fmt === \"tiff\" ? \"tif\" : v.fmt}`]);}console.log(JSON.stringify(out));" % json.dumps(names)
    out = json.loads(subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=60, check=True).stdout)
    mine = [[f, spj.MIME[f], spj.export_filename(n or "G", f), spj.export_filename(n, f)] for f in spj.MIME for n in names]
    assert out == mine



# ---------------------------------------------------------------- review #42 (fix round 2)

def test_review42_number_rule_works_on_this_pandas_and_reports_markers():
    """D1: >= 90 % numbers -> a number column on pandas 2 and 3; the text cells read as missing are listed."""
    text = "x,y\n" + "".join(f"{i},{i * 1.5}\n" for i in range(10)) + "10,<LOD\n"
    r = json.loads(gl.load_csv("t", text))
    assert r["num"] == ["x", "y"] and r["coerced"] == {"y": [[10, "<LOD"]]}
    assert gl.DATA["t"]["y"].tolist()[:2] == [0.0, 1.5] and np.isnan(gl.DATA["t"]["y"].iloc[10])
    r = json.loads(gl.load_csv("v", "a,b\n" + "".join(f"{i}, {i}.5 \n" for i in range(28)) + "29,n.d.\n"))
    assert r["num"] == ["a", "b"] and r["coerced"]["b"] == [[28, "n.d."]]
    r = json.loads(gl.load_csv("w", "a,b\n1,x\n2,y\n3,4\n"))                    # 1 of 3: stays text
    assert r["num"] == ["a"] and r["coerced"] == {}
    r = json.loads(gl.load_csv("t", "x,y\n1,2\n"))                               # reload: no stale record
    assert r["coerced"] == {}


def test_review42_bom_is_dropped():
    """D4: text that still starts with a UTF-8 BOM gives the plain header."""
    r = json.loads(gl.load_csv("b", "\ufeffE;j\n1,5;2,25\n2,5;3,75\n", decimal=","))
    assert r["cols"] == ["E", "j"] and r["preview"] == [[1.5, 2.25], [2.5, 3.75]]


def test_review42_at_at_values_are_written_as_code_pinned():
    """D2 (upstream quirk, documented): an option value starting with @@ is written into the generated
    script unquoted. Do not run scripts made from options you did not write."""
    code = gl._code("bar", {"title": "@@hello"}, "boxed", "sans", 11, "data")
    assert "title=hello" in code and "title='@@hello'" not in code
