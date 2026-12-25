"""SCIPLOT-STUDIO-01 (components/plotting/sciplot_studio.py = SciPlotStudio docs/studio.py, one import line changed).

The engine is driven through its JSON API, as an app would. Numbers are read back from the rendered figure
(st.LAST["ax"]) or from the results table and compared with references computed here; hit boxes are compared with
the Matplotlib extents. Needs pandas.
"""
import base64
import importlib.util
import io
import json
from pathlib import Path

import matplotlib
import numpy as np
import pytest

pd = pytest.importorskip("pandas")
with matplotlib.rc_context():          # the module selects Agg and the SciPlot theme on import
    import sciplot_studio as st  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
J = json.dumps


@pytest.fixture(autouse=True)
def _iso():
    with matplotlib.rc_context():
        yield
    plt.close("all")


def book(bid="b", **cols):
    out = []
    for name, (lname, units, data, *extra) in cols.items():
        out.append({"name": name, "lname": lname, "units": units, "comment": extra[0] if extra else "",
                    "desig": "Y", "data": list(data)})
    st.set_book(J({"id": bid, "name": bid, "cols": out}))
    return bid


def render(G, dpi=100):
    r = json.loads(st.render_graph(J(G), dpi=dpi))
    img = Image.open(io.BytesIO(base64.b64decode(r["png"])))
    # documented limit: w and h are rounded from the bounding box, the PNG is truncated: they can differ by 1 px
    assert abs(img.size[0] - r["w"]) <= 1 and abs(img.size[1] - r["h"]) <= 1
    for h in r["hits"]:
        if h["kind"] in ("xlabel", "ylabel", "y2label"):
            continue                                   # shifted by the margin: see test_axis_label_boxes_are_shifted
        x0, y0, x1, y1 = h["box"]
        assert -2 <= x0 < x1 <= r["w"] + 2 and -2 <= y0 < y1 <= r["h"] + 2, h
    return r


STUDIO_PATCHES = ["ST-M1", "ST-M1b", "ST-M1c", "ST-H1", "ST-H1b", "ST-L2", "ST-H2", "ST-H2b", "ST-H2c", "ST-W1"]


def _kpa_patch():
    import importlib.util
    spec = importlib.util.spec_from_file_location("kpa_patch_tool", ROOT / "tools/kpa_patch.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def test_component_is_upstream_studio_with_one_import_changed():
    """Upstream byte for byte once the recorded review patches (tools/kpa_patch.py) are taken out."""
    kp = _kpa_patch()
    text = (ROOT / "components/plotting/sciplot_studio.py").read_text()
    assert kp.patch_ids_py(text) == STUDIO_PATCHES
    a = kp.unpatch_py(text).splitlines()
    b = (ROOT / "sources/phong-sciplot/original/sciplot/docs/studio.py").read_text().splitlines()
    diff = [(x, y) for x, y in zip(a, b) if x != y]
    assert len(a) == len(b) and diff == [("import sciplot_plots as sp", "import sciplot as sp")]


def test_toolbox_file_embeds_the_plotting_module_unchanged():
    spec = importlib.util.spec_from_file_location("bundle_studio", ROOT / "toolbox/kpa_sciplot_studio.py")
    mod = importlib.util.module_from_spec(spec)
    with matplotlib.rc_context():
        spec.loader.exec_module(mod)
    assert mod._KPA_SRC_sciplot_plots == (ROOT / "components/plotting/sciplot_plots.py").read_text()
    assert mod.sp.box.__module__ == "_kpa_sciplot_plots" and mod._palette is not mod.sp._palette  # names kept apart


def test_workbook_typing():
    bid = book(A=("t", "s", [0, 1, 2, 3, 4]), B=("v", "V", ["1,5", "2", "x", "4", "5"]),
               C=("n", "", ["a", "1", "b", "2", None]))
    df = st.BOOKS[bid]["df"]
    assert df["B"].tolist()[:2] == [1.5, 2.0] and np.isnan(df["B"][2])   # 4 of 5 parse: numeric, decimal comma read
    assert df["C"].dtype == object                                       # 2 of 4 parse: text


def test_formulas_and_forbidden_keywords():
    bid = book(A=("x", "", [1, 2, 3, 4]), B=("y", "mA", [2, -4, 8, -16]))
    f = lambda e: np.array(json.loads(st.set_column_values(bid, "C", e)), float)
    assert np.allclose(f("col(B)*1000"), [2000, -4000, 8000, -16000])
    assert np.allclose(f("log10(abs(col(B)))"), np.log10([2, 4, 8, 16]))
    assert np.allclose(f("col(B)/col(A)"), [2, -2, 8 / 3, -4])
    assert np.allclose(f("i"), [1, 2, 3, 4]) and np.allclose(f("col(y)+mean(col(A))"), [4.5, -1.5, 10.5, -13.5])
    for bad in ("().__class__", "__import__('os')", "open('x')", "lambda: 1", "eval('1')"):
        with pytest.raises(ValueError):
            f(bad)
    with pytest.raises(Exception):
        f("print(1)")                                                    # no builtins


def test_unstack():
    bid = book(X=("E", "V", [0, 1, 0, 1]), Y=("j", "mA", [1, 2, 3, 4]), G=("run", "", ["a", "a", "b", "b"]))
    cols = json.loads(st.unstack(bid, "X", "Y", "G"))
    assert [c["desig"] for c in cols] == ["X", "Y", "X", "Y"]
    assert [c["data"] for c in cols] == [[0, 1], [1, 2], [0, 1], [3, 4]] and cols[1]["lname"] == "a"


def _xy_book():
    x = np.linspace(0, 10, 21)
    rng = np.random.default_rng(1)
    return book(A=("Time", "s", x), B=("Signal", "mV", 3 * x + 1 + rng.normal(0, 0.5, 21)),
                C=("Other", "mV", 0.2 * x ** 2 - x + 2 + rng.normal(0, 0.2, 21)),
                D=("Temp", "°C", 20 + x), E=("err", "", np.full(21, 0.3)))


@pytest.mark.parametrize("fit", ["linear", "linear0", "poly2"])
def test_scatter_fits_match_least_squares(fit):
    bid = _xy_book()
    G = {"kind": "scatter", "book": bid, "series": [{"x": "A", "y": "B", "fit": fit}, {"x": "A", "y": "C", "fit": "poly2"}]}
    r = render(G)
    rows = {row[next(iter(row))]: row for row in r["results"]}
    x = np.array(st.BOOKS[bid]["df"]["A"]); y = np.array(st.BOOKS[bid]["df"]["B"])
    row = rows["Signal"]
    if fit == "linear0":
        a = (x @ y) / (x @ x)
        se = np.sqrt(((y - a * x) ** 2).sum() / (len(x) - 1) / (x @ x))
        assert row["a"] == pytest.approx(a) and row["SE(a)"] == pytest.approx(se) and "b" not in row
    else:
        deg = 1 if fit == "linear" else 2
        c, cov = np.polyfit(x, y, deg, cov="unscaled")
        res = y - np.polyval(c, x)
        s2 = (res ** 2).sum() / (len(x) - deg - 1)
        names = ["a", "b"] if fit == "linear" else ["a2", "a1", "a0"]
        for k, nm in enumerate(names):
            assert row[nm] == pytest.approx(c[k]) and row[f"SE({nm})"] == pytest.approx(np.sqrt(s2 * cov[k, k]))
        r2 = 1 - (res ** 2).sum() / ((y - y.mean()) ** 2).sum()
        assert row["R²"] == pytest.approx(r2) and row["n"] == 21
    kinds = {h["kind"] for h in r["hits"]}
    assert {"plot", "xaxis", "yaxis", "xlabel", "ylabel", "legend", "legend_entry", "text"} <= kinds
    assert st.LAST["ax"].get_xlabel() == "Time (s)" and st.LAST["ax"].get_ylabel() == "Signal (mV)"


def test_hit_boxes_match_matplotlib_extents():
    bid = _xy_book()
    r = render({"kind": "linesymbol", "book": bid, "title": "T",
                "series": [{"x": "A", "y": "B"}, {"x": "A", "y": "C"}]}, dpi=120)
    fig, ax = st.LAST["fig"], st.LAST["ax"]
    rend = fig.canvas.get_renderer()
    ext = ax.get_window_extent(rend)
    plot = next(h for h in r["hits"] if h["kind"] == "plot")["box"]
    assert plot[2] - plot[0] == pytest.approx(ext.width, abs=0.2) and plot[3] - plot[1] == pytest.approx(ext.height, abs=0.2)
    assert r["axes"][0]["box"] == plot
    entries = [h for h in r["hits"] if h["kind"] == "legend_entry"]
    assert [e["text"] for e in entries] == ["Signal", "Other"] and r["nleg"] == 2
    title = next(h for h in r["hits"] if h["kind"] == "title")["box"]
    assert title[3] <= plot[1] + 1                                          # the title sits above the plot


@pytest.mark.parametrize("kind", ["scatter", "line", "box"])
def test_axis_label_boxes_are_shifted_by_the_margin(kind):
    # Upstream defect, documented: render_graph measures the axis labels after savefig(bbox_inches=tb), whose layout
    # leaves the label positions computed in the cropped frame. The xlabel/ylabel boxes are therefore off by the
    # margin of the crop box (tb.x0, tb.y0); every other box is exact. Fix upstream: fig.canvas.draw() after savefig.
    bid = _xy_book()
    ser = [{"y": "B"}, {"y": "D"}] if kind == "box" else [{"x": "A", "y": "B"}, {"x": "A", "y": "D"}]
    r = render({"kind": kind, "book": bid, "title": "T", "series": ser})
    fig, ax = st.LAST["fig"], st.LAST["ax"]
    fig.canvas.draw()
    rd = fig.canvas.get_renderer()
    tb = fig.get_tightbbox(rd).padded(0.06)
    dpi = fig.dpi
    for k, art in (("plot", ax), ("title", ax.title), ("xlabel", ax.xaxis.label), ("ylabel", ax.yaxis.label)):
        hit = [h["box"] for h in r["hits"] if h["kind"] == k]
        if not hit:
            continue
        e = art.get_window_extent(rd)
        if k == "xlabel":
            e = e.translated(0, -tb.y0 * dpi)          # each label is off across its axis only
        elif k == "ylabel":
            e = e.translated(-tb.x0 * dpi, 0)
        assert hit[0] == pytest.approx(st._bbox_img(e, tb, dpi), abs=0.2), k
    ylab = next(h["box"] for h in r["hits"] if h["kind"] == "ylabel")
    assert ylab[0] < 0                                 # the ylabel box starts left of the image


def test_second_axis_log_scale_reference_lines_and_texts():
    bid = _xy_book()
    G = {"kind": "line", "book": bid, "series": [{"x": "A", "y": "B"}, {"x": "A", "y": "D", "y2": True}],
         "xaxis": {"min": 0.5, "max": 10, "scale": "log"}, "yaxis": {"min": 0, "max": 40},
         "reflines": [{"orient": "h", "value": 12}], "texts": [{"id": "t1", "x": 0.1, "y": 0.9, "text": "note"}]}
    r = render(G)
    a = r["axes"][0]
    assert a["xscale"] == "log" and a["xlim"] == pytest.approx([0.5, 10]) and a["ylim"] == pytest.approx([0, 40])
    assert "y2lim" in a and a["y2lim"][1] >= 30 and {"y2axis", "y2label"} <= {h["kind"] for h in r["hits"]}
    ax = st.LAST["ax"]
    assert any(len(l.get_ydata()) == 2 and np.allclose(l.get_ydata(), [12, 12]) for l in ax.lines)
    assert any(h["kind"] == "text" and h["id"] == "t1" for h in r["hits"])


@pytest.mark.parametrize("mode", ["group", "stack", "stack100"])
def test_columns(mode):
    bid = book(K=("cat", "", ["a", "b", "c"]), P=("P", "g", [1, 2, 3]), Q=("Q", "g", [3, 2, 1]))
    r = render({"kind": "column", "book": bid, "opts": {"mode": mode},
                "series": [{"x": "K", "y": "P"}, {"x": "K", "y": "Q"}]})
    ax = st.LAST["ax"]
    bars = [p for p in ax.patches if p.get_width() > 0]
    h = np.array([b.get_height() for b in bars]).reshape(2, 3)
    if mode == "stack100":
        assert np.allclose(h.sum(0), 100) and np.allclose(h[0], [25, 50, 75])
    else:
        assert np.allclose(h, [[1, 2, 3], [3, 2, 1]])
    if mode == "stack":
        assert np.allclose([b.get_y() for b in bars[3:]], [1, 2, 3])
    assert [t.get_text() for t in ax.get_xticklabels()] == ["a", "b", "c"]
    entries = [(e["text"], e["index"]) for e in r["hits"] if e["kind"] == "legend_entry"]
    if mode == "group":
        assert entries == [("P", 0), ("Q", 1)]
    else:                                              # legend read top-down like the stack, index = series
        assert entries == [("Q", 1), ("P", 0)]


def test_xps_roles_and_reversed_axis():
    be = np.linspace(280, 295, 151)
    peak = 100 * np.exp(-((be - 285) / 0.8) ** 2)
    bg = 10 + 0.5 * (be - 280)
    bid = book(E=("BE", "eV", be), R=("Raw", "", peak + bg), B=("Background", "", bg), P=("C-C", "", peak + bg),
               V=("Envelope", "", peak + bg))
    r = render({"kind": "xps", "book": bid, "series": [{"x": "E", "y": c} for c in "RBPV"]})
    assert r["axes"][0]["xlim"][0] > r["axes"][0]["xlim"][1]
    assert [st._xps_role({"name": c, "lname": n}) for c, n in (("R", "Raw"), ("B", "Background"), ("P", "C-C"), ("V", "Envelope"))] == ["raw", "bg", "peak", "env"]


def _series_book():
    E = np.linspace(1.3, 1.65, 351)
    lj = np.linspace(-1, 2, 351)
    return book(E=("E", "V", E), J=("j", "mA cm-2", 10 * np.exp((E - 1.53) / 0.04)),
                T=("E2", "V", 1.23 + 0.25 + 0.065 * lj), U=("j2", "", 10 ** lj))


def test_echem_kinds_give_the_same_numbers_as_the_plot_library():
    bid = _series_book()
    r = render({"kind": "lsv", "book": bid, "series": [{"x": "E", "y": "J", "label": "cat"}]})
    assert r["results"][0]["eta_mV"] == pytest.approx(300, abs=0.05)
    r = render({"kind": "tafel", "book": bid, "series": [{"x": "T", "y": "U", "label": "cat"}]})
    assert r["results"][0]["slope_mV_dec"] == pytest.approx(65)


KINDS = {
    "line": [{"x": "A", "y": "B"}], "scatter": [{"x": "A", "y": "B"}], "linesymbol": [{"x": "A", "y": "B", "yerr": "E"}],
    "area": [{"x": "A", "y": "C"}], "spectra": [{"x": "A", "y": "B"}, {"x": "A", "y": "C"}],
    "cv": [{"x": "A", "y": "B"}], "nyquist": [{"x": "B", "y": "C"}], "cdl": [{"x": "A", "y": "B"}],
    "box": [{"y": "B"}, {"y": "C"}], "histogram": [{"y": "B"}], "pca": [{"y": "B"}, {"y": "C"}, {"y": "D"}],
    "heatmap": [{"y": "B"}, {"y": "C"}, {"y": "D"}], "volcano": [{"x": "C", "y": "E"}],
}


@pytest.mark.parametrize("kind", list(KINDS))
def test_every_kind_renders(kind):
    bid = _xy_book()
    r = render({"kind": kind, "book": bid, "series": KINDS[kind]})
    assert r["w"] > 100 and r["h"] > 100
    if kind != "heatmap":
        assert any(h["kind"] == "plot" for h in r["hits"])


def test_tauc_and_bet_kinds():
    wl = np.linspace(300, 700, 401)
    hv = 1239.84 / wl
    A = np.where(hv > 2.4, np.clip(hv - 2.4, 0, None) ** 0.5 / hv, 0)
    p = np.linspace(0.02, 0.95, 60)
    v = 100 * 80 * p / ((1 - p) * (1 - p + 80 * p))
    bid = book(W=("wl", "nm", wl), A=("A", "", A), P=("p", "", np.r_[p, [np.nan] * 341]), V=("v", "", np.r_[v, [np.nan] * 341]))
    r = render({"kind": "tauc", "book": bid, "series": [{"x": "W", "y": "A", "label": "s"}], "opts": {"fit_range": [2.6, 3.4]}})
    assert r["results"][0]["Eg_eV"] == pytest.approx(2.4, abs=1e-9)
    r = render({"kind": "bet", "book": bid, "series": [{"x": "P", "y": "V", "label": "s"}]})
    assert r["results"][0]["S_BET_m2_g"] == pytest.approx(100 * 6.022e23 * 0.162e-18 / 22414)


def test_empty_graph_and_unknown_kind():
    bid = _xy_book()
    r = render({"kind": "line", "book": bid, "series": []})
    assert r["results"] == [] and any("No data" in t.get_text() or "Chưa có" in t.get_text() for t in st.LAST["ax"].texts)
    with pytest.raises(ValueError):
        st.render_graph(J({"kind": "pie", "book": bid, "series": [{"x": "A", "y": "B"}]}))


@pytest.mark.parametrize("fmt,magic", [("png", b"\x89PNG"), ("pdf", b"%PDF"), ("svg", b"<?xml"), ("tiff", b"II*\x00")])
def test_export_graph_and_panel(fmt, magic):
    bid = _xy_book()
    G = {"kind": "scatter", "book": bid, "series": [{"x": "A", "y": "B"}]}
    assert base64.b64decode(st.export_graph(J(G), fmt, dpi=150)).startswith(magic)
    out = base64.b64decode(st.export_panel(J({"graphs": [G, {**G, "kind": "line"}, G], "ncol": 2}), fmt, dpi=100))
    assert out.startswith(magic)
    if fmt == "png":
        w, h = Image.open(io.BytesIO(out)).size
        assert w > h                                                        # 2 x 2 grid of 5 x 4 in graphs


def test_language_switch():
    assert st.set_lang("en") == "en" and st._t("Mẫu") == "Sample"
    assert st.set_lang("vi") == "vi" and st._t("Mẫu") == "Mẫu"


# ---------------------------------------------------------------- review #37 (fix round 2)

def test_formula_sandbox_bypasses_refused(tmp_path):
    """H1: the NFKC look-alike route to the module globals, and every non-whitelisted node, is refused
    before anything runs (no side effect)."""
    bid = book(A=("x", "", [1, 2, 3]))
    marker = tmp_path / "marker.txt"
    D = '"_"+"_"'
    for U in ("\uff3f", "\ufe33", "\ufe4d"):
        f = f'col._{U}globals_{U}[{D}+"builtins"+{D}]["op"+"en"]({str(marker)!r},"w").close() or col(A)'
        with pytest.raises(ValueError):
            st.set_column_values(bid, "Z", f)
    assert not marker.exists()
    for bad in ("col.__class__", "col(A).real", "[1][0]", "'a'", "(1).real", "col(A)[0]", "[x for x in i]",
                "where(col(A) > 1, col(A), nan) if 1 else 0", "abs(x=1)", "col(1)", "col(A, A)", "abs(*i)",
                "sin", "col", "{1: 2}", "max(i).__class__", "pi.real", "yield 1", "a := 1"):
        with pytest.raises(ValueError):
            st.set_column_values(bid, "Z", bad)
    f = lambda e: np.array(json.loads(st.set_column_values(bid, "C", e)), float)
    assert np.allclose(f("where((col(A) > 1) & (col(A) < 3), 1, 0)"), [0, 1, 0])
    assert np.allclose(f("-col(A)**2 + 2*pi - e"), -np.array([1, 4, 9]) + 2 * np.pi - np.e)
    assert np.allclose(f("1 < col(A) <= 3"), [0, 1, 1]) and np.allclose(f("col(A) // 2 + col(A) % 2"), [1, 1, 2])
    with pytest.raises(ValueError):
        st.set_column_values(bid, "Z", "10.0**400")                        # overflow refused, not a crash


def _exact_ols(x, y, deg, origin=False):
    """Independent oracle: normal equations in exact rational arithmetic (fractions)."""
    from fractions import Fraction as Fr
    X = [[Fr(float(v)) ** p for p in ([1] if origin else range(deg, -1, -1))] for v in x]
    Y = [Fr(float(v)) for v in y]
    k, n = len(X[0]), len(X)
    A = [[sum(X[r][i] * X[r][j] for r in range(n)) for j in range(k)] for i in range(k)]
    inv = [[Fr(int(i == j)) for j in range(k)] for i in range(k)]
    M = [row[:] for row in A]
    for c in range(k):                                                   # Gauss-Jordan, exact
        p = next(r for r in range(c, k) if M[r][c] != 0)
        M[c], M[p], inv[c], inv[p] = M[p], M[c], inv[p], inv[c]
        f = M[c][c]; M[c] = [v / f for v in M[c]]; inv[c] = [v / f for v in inv[c]]
        for r in range(k):
            if r != c and M[r][c] != 0:
                g = M[r][c]; M[r] = [a - g * b for a, b in zip(M[r], M[c])]; inv[r] = [a - g * b for a, b in zip(inv[r], inv[c])]
    b = [sum(X[r][i] * Y[r] for r in range(n)) for i in range(k)]
    c = [sum(inv[i][j] * b[j] for j in range(k)) for i in range(k)]
    res = [Y[r] - sum(X[r][i] * c[i] for i in range(k)) for r in range(n)]
    ssr = sum(v * v for v in res); ym = sum(Y) / n; sst = sum((v - ym) ** 2 for v in Y)
    s2 = ssr / (n - k)
    se = [float(s2 * inv[i][i]) ** 0.5 for i in range(k)]
    return [float(v) for v in c], se, float(1 - ssr / sst)


@pytest.mark.parametrize("fit,deg", [("linear", 1), ("poly2", 2), ("poly3", 3)])
@pytest.mark.parametrize("t0", [0.0, 1e6, 1e8, 1.7e9])
def test_fit_with_large_x_offset_matches_exact_oracle(fit, deg, t0):
    """H2: centred/scaled fit; reviewer's case y = 1e-7 (t - t0)^2 + 1 + noise over one hour."""
    rng = np.random.default_rng(20261218)
    t = t0 + np.arange(0, 3600, 60.0)
    y = 2e-3 * (t - t0) + 1e-7 * (t - t0) ** 2 + 1e-11 * (t - t0) ** 3 + 1 + rng.normal(0, 1e-3, len(t))
    bid = book(T=("t", "s", t), Y=("y", "", y))
    row = render({"kind": "scatter", "book": bid, "series": [{"x": "T", "y": "Y", "fit": fit}]})["results"][0]
    c, se, r2 = _exact_ols(t, y, deg)
    names = ["a", "b"] if deg == 1 else [f"a{p}" for p in range(deg, -1, -1)]
    for nm, cv, sv in zip(names, c, se):
        assert row[nm] == pytest.approx(cv, rel=1e-8, abs=1e-300), (nm, row[nm], cv)
        assert row[f"SE({nm})"] == pytest.approx(sv, rel=1e-6), (nm, row[f"SE({nm})"], sv)
    assert row["R²"] == pytest.approx(r2, abs=1e-9)
    fl = [l for l in st.LAST["ax"].lines if l.get_label() == "_fit"][0]          # the drawn curve, too
    xs, ys = fl.get_xdata(), fl.get_ydata()
    zfit = np.polyfit(t - t0, y, deg)                                              # same LS line on shifted x
    assert np.allclose(ys, np.polyval(zfit, xs - t0), rtol=1e-9, atol=1e-9)


def test_rank_deficient_and_zero_x_fits_are_reported():
    """H2 (rank-deficient) and L1 (linear0 with x = 0): no curve, a reason in the results."""
    bid = book(X=("x", "", [1, 1, 2, 2, 1, 2]), Y=("y", "", [1, 2, 3, 4, 5, 6]), Z=("z", "", [0, 0, 0, 0, 0, 0]))
    r = render({"kind": "scatter", "book": bid, "series": [{"x": "X", "y": "Y", "fit": "poly3"}]})
    assert "rank-deficient" in r["results"][0]["fit_error"]
    r = render({"kind": "scatter", "book": bid, "series": [{"x": "Z", "y": "Y", "fit": "linear0"}]})
    assert "x values are 0" in r["results"][0]["fit_error"]
    r = render({"kind": "scatter", "book": bid, "series": [{"x": "Z", "y": "Y", "fit": "linear"}]})
    assert "single value" in r["results"][0]["fit_error"]


def test_set_book_reports_coercions():
    """M1: cells turned into NaN, decimal commas, d,ddd ambiguity and mixed separators are reported."""
    raw = ["1,234", "<LOD", "3.5", "4", "5", "6", "7", "8", "9", "10"]
    out = json.loads(st.set_book(J({"id": "m1", "name": "m1", "cols": [{"name": "V", "data": raw}, {"name": "W", "data": [1, 2]}]})))
    r = out["coerced"]["V"]
    assert "V" in out["numeric"] and "W" not in out["coerced"]
    assert r["not_numeric"] == {"count": 1, "rows": [1], "values": ["<LOD"]}
    assert r["ambiguous_thousands"]["rows"] == [0] and r["decimal_comma"]["rows"] == [0] and r["mixed_decimal_separators"]


def test_unstack_keeps_blank_group_rows():
    """L2: rows with an empty group cell form an explicit "(blank)" group."""
    bid = book(X=("x", "", [0, 1, 2, 3, 4]), Y=("y", "", [1, 2, 3, 4, 5]), G=("g", "", ["a", "a", None, "b", ""]))
    cols = json.loads(st.unstack(bid, "X", "Y", "G"))
    assert [c["lname"] for c in cols if c["desig"] == "Y"] == ["a", "b", "(blank)"]
    assert sum(len(c["data"]) for c in cols if c["desig"] == "Y") == 5 and cols[-1]["data"] == [3, 5]


def test_r44_7_clustered_covariance():
    x = np.array([0, 0, 1e-12, 2e-12, 1, 1])
    y = np.array([i*i + i**3/5 + (-1)**i/10 for i in range(6)])
    fig, ax = plt.subplots()
    try:
        st._fit_series(ax, ax, x, y, {"fit": "poly2"}, {"color": "k"}, "r", 0)
        row = ax._sciplot_results["r"]
        _, se, _ = _exact_ols(x, y, 2)
        assert row["SE(a0)"] == pytest.approx(se[-1], rel=1e-4)
    finally:
        plt.close(fig)


def _studio_row(x, y, fit, mod=st):
    fig, ax = plt.subplots()
    try:
        mod._fit_series(ax, ax, np.asarray(x, float), np.asarray(y, float), {"fit": fit}, {"color": "k"}, "r", 0)
        return ax._sciplot_results["r"]
    finally:
        plt.close(fig)


# three x within 4e-15 of each other (review of #68, B2): the same case as in tests/test_fit_band_numerics.py
B2 = ([3.5620390524317267e-16, 3.626415905035009e-15, 3.363969006925443e-15, 0.10899865128470469],
      [0.8917507366056231, 0.9692099121173088, 0.9629864806201717, 1.9941719398263251])


def test_nearly_coinciding_x_warn_like_the_other_plotting_copies():
    """The studio's own series fits had no conditioning warning; the limit is that of sciplot_core and sciplot_plots."""
    row = _studio_row(*B2, "poly2")
    assert "nearly rank-deficient" in row["fit_warning"] and "not reliable" in row["fit_warning"]
    _, se, _ = _exact_ols(np.array(B2[0]), np.array(B2[1]), 2)
    assert not row["SE(a2)"] == pytest.approx(se[0], rel=1)           # why: these digits are not there
    x, y = np.array([0, 0, 1, 2, 1e9, 1e9]), np.array([i*i + i**3/5 + (-1)**i/10 for i in range(6)])
    for unit in (1e-6, 1, 60, 1e6):                                    # the unit of x must not decide
        assert "fit_warning" in _studio_row(x * unit, y, "poly2")
        assert "fit_warning" not in _studio_row(x * unit, y, "linear")
        assert "fit_warning" not in _studio_row(np.arange(6) * unit, y, "poly2")
        assert "fit_warning" not in _studio_row(1.7e9 + np.arange(6) * unit, y, "poly3") or unit < 1e-3


def test_without_the_warning_the_standard_errors_are_exact():
    rng, warned = np.random.default_rng(68), 0
    for k in range(90):
        n, w = 5 + k % 5, 10 ** rng.uniform(-14, -1)
        m = n - 1 if k % 2 else n // 2 + 1
        x = np.r_[rng.random(m) * w, 1 + rng.random(n - m) * w] * 10 ** rng.uniform(-2, 2)
        y = (np.arange(n) >= m) + 0.05 * rng.standard_normal(n)
        row = _studio_row(x, y, "poly2")
        warned += "fit_warning" in row
        if "fit_warning" not in row and "fit_error" not in row:
            c, se, _ = _exact_ols(x, y, 2)
            for nm, cv, sv in zip(("a2", "a1", "a0"), c, se):
                assert row[f"SE({nm})"] == pytest.approx(sv, rel=1e-5), (n, w)
                assert abs(row[nm] - cv) < 1e-5 * sv, (n, w)
    assert 15 < warned < 75


def test_round_keeps_integer_decimals():
    """R44-10 (fix round 3): round(x) and round(x, 2) work; the decimals must be a literal whole number."""
    bid = book(A=("x", "", [1.234, 2.346, 3.456]))
    f = lambda e: json.loads(st.set_column_values(bid, "C", e))
    assert f("round(col(A), 2)") == [1.23, 2.35, 3.46]
    assert f("round(col(A))") == [1.0, 2.0, 3.0]
    assert f("round(i, 2)") == [1.0, 2.0, 3.0]
    assert f("round(col(A)*1000, -2)") == [1200.0, 2300.0, 3500.0]
    for bad in ("round(col(A), 2.5)", "round(col(A), col(A))", "round(col(A), 99)", "round(col(A), i)"):
        with pytest.raises(ValueError):
            st.set_column_values(bid, "Z", bad)
