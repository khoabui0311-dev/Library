"""SCIPLOT-01 (components/plotting/sciplot_core.py): analytic and synthetic checks without SciPlotStudio or pandas.
The comparison with the original sciplot.py is in test_sciplot_reference.py (needs pandas)."""
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest
from scipy import stats

import sciplot_core as sp


def test_summary_sd_se_ci():
    v = [1.0, 2.0, 3.0, 4.0, "x", None, float("nan")]
    m, e, n = sp.summary(v, "sd")
    assert (m, n) == (2.5, 4) and e == pytest.approx(np.std([1, 2, 3, 4], ddof=1))
    assert sp.summary(v, "se")[1] == pytest.approx(e / 2)
    assert sp.summary(v, "ci95")[1] == pytest.approx(stats.t.ppf(0.975, 3) * e / 2)
    assert sp.summary([5], "sd") == (5.0, 0, 1) and sp.summary(v, "none")[1] == 0
    assert list(sp.group_summary({"b": [1, 3], "a": [2]})) == ["b", "a"]


def test_fit_line_linear_and_poly2():
    x = np.linspace(0, 10, 21)
    f = sp.fit_line(x, 2 * x + 1)
    assert f["beta"] == pytest.approx([2, 1]) and f["r2"] == pytest.approx(1)
    rng = np.random.default_rng(1)
    y = 2 * x + 1 + rng.normal(0, 0.5, x.size)
    f = sp.fit_line(x, y)
    b, a, r, *_ = stats.linregress(x, y)
    assert f["beta"] == pytest.approx([b, a]) and f["r2"] == pytest.approx(r ** 2)
    assert np.all(f["lo"] < f["ys"]) and np.all(f["hi"] > f["ys"])
    # band half-width at the mean of x: t * s / sqrt(n)
    s = math.sqrt(((y - (b * x + a)) ** 2).sum() / (x.size - 2))
    k = np.argmin(abs(f["xs"] - x.mean()))
    assert (f["hi"][k] - f["ys"][k]) == pytest.approx(stats.t.ppf(0.975, x.size - 2) * s * math.sqrt(1 / x.size + (f["xs"][k] - x.mean()) ** 2 / ((x - x.mean()) ** 2).sum()))
    q = sp.fit_line(x, 0.5 * x ** 2 - x + 3, "poly2")
    assert q["beta"] == pytest.approx([0.5, -1, 3]) and q["r2"] is None
    assert sp.fit_line([1, 2], [1, 2]) is None
    lw = sp.fit_line(x, y, "lowess")
    assert lw["kind"] in ("lowess", "poly2")


def test_pca_matches_correlation_eigenvectors():
    rng = np.random.default_rng(2)
    X = rng.normal(size=(40, 4)) @ np.array([[3, 1, 0, 0], [0, 1, 0.5, 0], [0, 0, 1, 0.2], [0, 0, 0, 0.3]])
    X[5, 2] = np.nan
    r = sp.pca(X)
    A = X[np.isfinite(X).all(1)]
    Z = (A - A.mean(0)) / A.std(0, ddof=1)
    w, V = np.linalg.eigh(np.corrcoef(A.T))
    assert r["keep"].sum() == 39 and r["pve"].sum() == pytest.approx(1)
    assert np.sort(r["sdev"] ** 2)[::-1] == pytest.approx(np.sort(w)[::-1])
    assert np.abs(r["rotation"][:, 0]) == pytest.approx(np.abs(V[:, -1]))
    assert r["scores"] == pytest.approx(Z @ r["rotation"])


def test_conf_ellipse_axes_and_angle():
    rng = np.random.default_rng(3)
    x, y = rng.normal(0, 3, 400), rng.normal(0, 1, 400)
    e = sp.conf_ellipse(x, y, 0.95)
    assert e["width"] > e["height"] and (abs(e["angle"]) < 5 or abs(abs(e["angle"]) - 180) < 5)
    r = math.sqrt(2 * 399 / 398 * stats.f.ppf(0.95, 2, 398))
    assert e["width"] == pytest.approx(2 * r * math.sqrt(np.linalg.eigvalsh(np.cov(x, y)).max()))
    e2 = sp.conf_ellipse(x + y, x + y + 0.1 * y, 0.95)
    assert abs(e2["angle"] - 45) < 3 or abs(e2["angle"] + 135) < 3


def test_hist_kde_heatmap_volcano():
    rng = np.random.default_rng(4)
    v = rng.normal(size=500)
    assert len(sp.hist_edges(v, 20)) == 21
    e = sp.hist_edges([0, 1, 2.5], binwidth=1)
    assert list(e) == [0, 1, 2, 3]
    xs, ys = sp.kde_curve(v, sp.hist_edges(v, 20))
    assert np.trapezoid(ys, xs) == pytest.approx(500 * (sp.hist_edges(v, 20)[1] - sp.hist_edges(v, 20)[0]), rel=0.02)
    assert sp.kde_curve([1, 2], [0, 1]) is None
    # two blocks of rows and of columns
    M = np.vstack([rng.normal(5, 0.1, (4, 6)) + np.r_[0, 0, 0, 3, 3, 3], rng.normal(0, 0.1, (4, 6)) + np.r_[3, 3, 3, 0, 0, 0]])
    h = sp.heatmap_order(M, cutree_rows=2, cutree_cols=2)
    assert h["M"].mean(1) == pytest.approx(np.zeros(8), abs=1e-12) and h["M"].std(1, ddof=1) == pytest.approx(np.ones(8))
    assert set(h["row_order"][:4]) in ({0, 1, 2, 3}, {4, 5, 6, 7}) and set(h["col_order"][:3]) in ({0, 1, 2}, {3, 4, 5})
    assert len(set(h["row_clusters"][:4])) == 1 and h["row_clusters"][0] != h["row_clusters"][-1]
    assert sp.heatmap_order(M[:2], cluster_rows=True)["Zr"] is None
    vc = sp.volcano_classes([2, -2, 0.5, 3, None], [0.01, 0.001, 0.001, 0.2, 0.01])
    assert vc["counts"] == {"Up": 1, "Down": 1, "NS": 2} and vc["nlp"][1] == pytest.approx(3)


def test_tables_and_series(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text("E;A;B\n0.1;1;4\n0.0;2;5\n0.2;3;\n")
    t = sp.load_table(p)
    assert list(t) == ["E", "A", "B"] and t["E"] == [0.1, 0.0, 0.2] and t["B"][2] is None
    wide = sp.series(t)
    assert [s[0] for s in wide] == ["A", "B"] and list(wide[0][1]) == [0.0, 0.1, 0.2] and list(wide[1][2]) == [5, 4]
    pairs = {"x1": [1, 2], "s1": [10, 20], "x2": [3, None], "s2": [30, 40]}
    lg = sp.pairs_to_long(pairs)
    assert lg == {"x": [1, 2, 3], "y": [10, 20, 30], "sample": ["s1", "s1", "s2"]}
    assert [(n, list(x)) for n, x, _ in sp.series(pairs, pairs=True)] == [("s1", [1, 2]), ("s2", [3])]
    longt = {"x": [2, 1, 1], "y": [5, 4, 7], "g": ["b", "b", "a"]}
    assert [n for n, *_ in sp.series(longt, "x", "y", "g")] == ["b", "a"]
    assert [n for n, *_ in sp.series(longt, "x", "y", "g", order="a,b")] == ["a", "b"]
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook(); ws = wb.active; ws.append(["P/P0", "V"]); ws.append([0.1, 50.0]); wb.save(tmp_path / "b.xlsx")
    assert sp.load_table(tmp_path / "b.xlsx") == {"P/P0": [0.1], "V": [50.0]}
    (tmp_path / "t.tsv").write_text("a\tb\n1\t2\n")
    assert sp.load_table(tmp_path / "t.tsv") == {"a": [1.0], "b": [2.0]}


def test_smooth_and_stack():
    x = np.linspace(0, 1, 50)
    assert sp.smooth(3 * x ** 2 + x, 7) == pytest.approx(3 * x ** 2 + x)   # order-2 Savitzky-Golay keeps a parabola
    assert sp.smooth(x, 2) is not None and len(sp.smooth(x[:4], 5)) == 4
    ser = [("a", x, 10 + 5 * x), ("b", x, 2 * x)]
    st = sp.stack_spectra(ser)
    assert st["offset"] == 1.05
    assert st["traces"][0][2] == pytest.approx(x) and st["traces"][1][2] == pytest.approx(x + 1.05)
    raw = sp.stack_spectra(ser, normalize=False)
    assert raw["offset"] == pytest.approx(1.1 * 5) and raw["traces"][1][2].min() == pytest.approx(raw["offset"])
    assert [t[0] for t in sp.stack_spectra(ser, first_on_top=True)["traces"]] == ["b", "a"]
    assert sp.stack_spectra(ser, xlim=(0.2, 0.5))["traces"][0][1].max() <= 0.5


def bet_isotherm(vm, C, x):
    return vm * C * x / ((1 - x) * (1 - x + C * x))


def test_bet_recovers_area_and_C():
    x = np.linspace(0.02, 0.95, 40)
    v = bet_isotherm(100.0, 80.0, x)
    area, C = sp.bet_area(x, v)
    assert C == pytest.approx(80) and area == pytest.approx(100 * 6.022e23 * 0.162e-18 / 22414)   # about 435 m2/g
    # adsorption then desorption: the branch ends at the largest P/P0
    p = np.r_[x, x[::-1][1:]]
    vv = np.r_[v, v[::-1][1:] + 5]
    r = sp.bet(p, vv)
    assert r["ads"].sum() == 40 and r["S_BET_m2_g"] == pytest.approx(area)
    r2 = sp.bet(p, vv, branch=["ads"] * 40 + ["des"] * 39)
    assert r2["S_BET_m2_g"] == pytest.approx(area)
    assert all(math.isnan(z) for z in sp.bet_area([0.5, 0.6], [1, 2]))


def test_tauc_direct_and_indirect_gap():
    wl = np.linspace(300, 600, 601)
    hv = 1239.84 / wl
    A = np.sqrt(np.clip(hv - 3.0, 0, None) * 5) / hv                 # (A hv)^2 = 5 (hv - 3)
    r = sp.tauc(wl, A, fit_range=(3.2, 3.8))
    assert r["Eg_eV"] == pytest.approx(3.0, abs=1e-9)
    assert sp.tauc(wl, A)["Eg_eV"] == pytest.approx(3.0, abs=0.01)
    Ai = (np.clip(hv - 2.5, 0, None) * 2) ** 2 / hv                   # (A hv)^(1/2) = 2 (hv - 2.5)
    assert sp.tauc(wl, Ai, "indirect", (2.7, 3.5))["Eg_eV"] == pytest.approx(2.5, abs=1e-9)
    assert sp.tauc(hv, A, fit_range=(3.2, 3.8), energy_input=True)["Eg_eV"] == pytest.approx(3.0, abs=1e-9)
    assert math.isnan(sp.tauc(wl, A, fit_range=(9, 10))["Eg_eV"])


def test_theme_and_palette():
    for th in sp.THEMES:
        rc = sp.theme_rc(th)
        assert rc["svg.fonttype"] == "none" and rc["pdf.fonttype"] == 42
    assert sp.theme_rc("boxed-in")["xtick.direction"] == "in" and sp.theme_rc("boxed")["xtick.direction"] == "out"
    assert sp.theme_rc("old-in") == sp.theme_rc("boxed-in") and sp.theme_rc("minimal")["axes.grid"] is True
    with matplotlib.rc_context():
        sp.set_theme("classic", "serif", 9)
        assert plt.rcParams["axes.spines.top"] is False and plt.rcParams["font.size"] == 9
    pal = sp.palette(["a", "b", "c"], "okabe", "b=#123456")
    assert pal == {"a": "#0072B2", "b": "#123456", "c": "#009E73"}
    assert sp.palette([1, 2], colors="red,blue") == {1: "red", 2: "blue"}
    assert len(sp.palette(range(3), "magma")) == 3


def test_plots(tmp_path):
    rng = np.random.default_rng(5)
    x = np.linspace(0, 1, 20)
    fig, ax, fits = sp.plot_scatter_fit({"a": (x, 2 * x + rng.normal(0, .05, 20)), "b": (x, -x)})
    assert len(ax.collections) >= 4 and fits["a"]["beta"][0] == pytest.approx(2, abs=0.1)
    fig.savefig(tmp_path / "s.svg"); plt.close(fig)
    fig, ax, st = sp.plot_bar({"A": [1, 2, 3], "B": [4, 5, 6]}, "se", points=True)
    assert [round(p.get_height(), 9) for p in ax.patches] == [2, 5] and st["B"][1] == pytest.approx(1 / math.sqrt(3))
    plt.close(fig)
    fig, ax, edges = sp.plot_hist(rng.normal(size=100), bins=10, kde=True)
    assert len(ax.patches) == 10 and len(ax.lines) == 1; plt.close(fig)
    X = np.vstack([rng.normal(0, 1, (10, 3)), rng.normal(4, 1, (10, 3))])
    fig, ax, r = sp.plot_pca(X, ["g1"] * 10 + ["g2"] * 10)
    assert len(ax.patches) == 2 and ax.get_xlabel().startswith("PC1: ") and r["pve"][0] > 0.5; plt.close(fig)
    xx = np.linspace(10, 80, 300)
    fig, ax, st = sp.plot_spectra([("s1", xx, np.exp(-(xx - 30) ** 2)), ("s2", xx, np.exp(-(xx - 40) ** 2))])
    assert len(ax.lines) == 2 and len(ax.texts) == 2 and ax.get_xlim() == (10, 80); plt.close(fig)
    fig, ax, st = sp.plot_spectra([("s1", xx, xx)], kind="ftir")
    assert ax.get_xlim() == (80, 10); plt.close(fig)
    wl = np.linspace(300, 600, 300); hv = 1239.84 / wl
    fig, ax, r = sp.plot_tauc(wl, np.sqrt(np.clip(hv - 3, 0, None)) / hv, fit_range=(3.2, 3.8))
    assert "3.00 eV" in ax.get_legend().get_texts()[0].get_text(); fig.savefig(tmp_path / "t.png"); plt.close(fig)


# ---------------------------------------------------------------- review #34 (fix round 2)

def _exact_line(x, y, deg):
    """Exact least squares (fractions) on x shifted by its first value, mapped back: an oracle independent of numpy."""
    from fractions import Fraction as Fr
    x0 = Fr(float(x[0])); X = [Fr(float(v)) - x0 for v in x]; Y = [Fr(float(v)) for v in y]
    k = deg + 1
    A = [[sum(xi ** (i + j) for xi in X) for j in range(k)] for i in range(k)]
    b = [sum(xi ** i * yi for xi, yi in zip(X, Y)) for i in range(k)]
    for c in range(k):
        for r in range(c + 1, k):
            g = A[r][c] / A[c][c]; A[r] = [a - g * bb for a, bb in zip(A[r], A[c])]; b[r] -= g * b[c]
    u = [Fr(0)] * k
    for i in reversed(range(k)):
        u[i] = (b[i] - sum(A[i][j] * u[j] for j in range(i + 1, k))) / A[i][i]
    # u: ascending powers of (x - x0); expand to powers of x
    from math import comb
    asc = [sum(u[j] * comb(j, i) * (-x0) ** (j - i) for j in range(i, k)) for i in range(k)]
    return [float(v) for v in asc[::-1]]


@pytest.mark.parametrize("deg,kind", [(1, "linear"), (2, "poly2")])
@pytest.mark.parametrize("t0", [0.0, 1e6, 1e8, 1.7e9])
def test_fit_line_with_large_x_offset(deg, kind, t0):
    """SP-H1: slope and R2 survive an absolute time axis."""
    rng = np.random.default_rng(34)
    x = t0 + np.arange(0, 3600, 60.0)
    y = 2e-3 * (x - t0) + 1e-7 * (x - t0) ** 2 + 1 + rng.normal(0, 1e-3, x.size)
    f = sp.fit_line(x, y, kind)
    assert f["beta"] == pytest.approx(_exact_line(x, y, deg), rel=1e-8)
    assert np.allclose(f["ys"], np.polyval(np.polyfit(x - t0, y, deg), f["xs"] - t0), rtol=1e-9, atol=1e-9)
    if kind == "linear":
        assert f["r2"] == pytest.approx(np.corrcoef(x - t0, y)[0, 1] ** 2, abs=1e-12)
        assert f["lo"] is not None and np.all(f["lo"] < f["ys"]) and np.all(f["ys"] < f["hi"])


def test_fit_line_rank_deficient_and_zero_dof():
    """SP-M1: one distinct x refuses with a reason; 3 points for poly2 give no band and a warning."""
    f = sp.fit_line([2, 2, 2, 2], [1, 2, 3, 4])
    assert f["beta"] is None and "rank-deficient" in f["error"]
    f = sp.fit_line([0, 1, 1, 0], [1, 2, 3, 4], "poly2")
    assert f["beta"] is None and "2 distinct" in f["error"]
    f = sp.fit_line([0, 1, 2], [1, 3, 2], "poly2")
    assert f["lo"] is None and "degree of freedom" in f["warnings"][0] and f["beta"] == pytest.approx([-1.5, 3.5, 1])
    fig, ax, fits = sp.plot_scatter_fit({"a": ([2, 2, 2], [1, 2, 3])})                 # no curve, no crash
    assert fits["a"]["error"] and len(ax.lines) == 0
    plt.close(fig)


def test_volcano_invalid_p_values_are_dropped():
    """SP-H3: negative, -inf and > 1 p-values are not hits."""
    r = sp.volcano_classes([2, -2, 2, 2, 2, 2], [0.01, 0.01, -0.5, -np.inf, 1.5, 0.0])
    assert r["cls"].tolist() == ["Up", "Down", "Up"] and r["invalid_p"] == 3
    assert r["keep"].tolist() == [True, True, False, False, False, True]


def test_pca_degenerate_inputs_refused():
    """SP-M3."""
    with pytest.raises(ValueError, match="2 complete rows"):
        sp.pca([[1, 2, 3]])
    with pytest.raises(ValueError, match="constant"):
        sp.pca([[1, 2], [1, 2], [1, 2]])


def test_hist_binwidth_keeps_the_maximum():
    """QA-M1: every value is counted, on the reviewer's grid of round-number cases too."""
    fig, ax, e = sp.plot_hist([0, .3, .45, .6, .9], binwidth=0.3)
    assert sum(p.get_height() for p in ax.patches) == 5 and e[-1] >= 0.9
    plt.close(fig)
    lost = 0
    for lo in np.round(np.arange(-1, 1, 0.1), 10):
        for span in (0.3, 0.7, 0.9, 1.1, 2.1, 3.3):
            for bw in (0.1, 0.2, 0.3, 0.7):
                v = np.r_[lo, lo + span * 0.37, lo + span]
                e = sp.hist_edges(v, binwidth=bw)
                lost += len(v) - np.histogram(v, e)[0].sum()
                assert np.allclose(np.diff(e), bw)
    assert lost == 0
    with pytest.raises(ValueError):
        sp.hist_edges([1, 2], binwidth=-1)


def test_tauc_drops_missing_points_and_flags_bad_windows():
    """QA-M2 and SP-M2 (Tauc): NaN inside or outside the window leaves Eg exact; a negative slope is flagged."""
    hv = np.linspace(2.0, 4.0, 401)
    A = np.sqrt(np.clip(hv - 3.0, 0, None)) / hv                                    # (A hv)^2 = hv - 3
    wl = 1239.84 / hv
    for k in (152, 330):                                                             # 2.76 eV and 3.65 eV
        a = A.copy(); a[k] = np.nan
        for fr in (None, (3.2, 3.9)):
            r = sp.tauc(wl, a, fit_range=fr)
            assert r["Eg_eV"] == pytest.approx(3.0, abs=1e-9) and (~r["keep"]).sum() == 1 and not r["keep"][k]
    r = sp.tauc(wl, A[::-1].copy(), fit_range=(2.2, 2.8))
    assert not r["admissible"] and "slope" in r["warnings"][0]
    assert sp.tauc(np.r_[wl, -5.0], np.r_[A, 1.0])["keep"][-1] == False


def test_bet_inadmissible_fit_flagged():
    """SP-M2 (BET): a range where the BET line gives C <= 0 is reported."""
    p = np.linspace(0.05, 0.3, 12)
    v = 100 - 100 * p                                                                # not a BET isotherm: C < 0
    r = sp.bet(p, v)
    assert not r["admissible"] and "inadmissible" in r["warnings"][0]
    vm, C = 100.0, 80.0
    p = np.linspace(0.02, 0.95, 60)
    assert sp.bet(p, vm * C * p / ((1 - p) * (1 - p + C * p)))["admissible"]


def test_load_table_review_findings(tmp_path):
    """SP-H2 duplicate headers (CSV, TSV, XLSX, long table), QA-M3 strict decoding, QA-L1 ragged rows,
    QA-L2 quoted multiline cells, QA-L3 1e400 and Booleans."""
    p = tmp_path / "long.csv"
    p.write_text("sample,E,j,E\nA,0.1,1,9.1\nA,0.2,2,9.1\nB,0.3,3,9.2\nB,0.4,4,9.2\n")
    t = sp.load_table(p)
    assert list(t) == ["sample", "E", "j", "E.1"] and t["E"] == [0.1, 0.2, 0.3, 0.4]
    s = dict((n, xv.tolist()) for n, xv, _ in sp.series(t, x="E", y="j", sample="sample"))
    assert s == {"A": [0.1, 0.2], "B": [0.3, 0.4]}
    p = tmp_path / "d.tsv"; p.write_text("x\tx\tx\t\n1\t2\t3\t4\n")
    assert list(sp.load_table(p)) == ["x", "x.1", "x.2", "col4"]
    p = tmp_path / "cp.csv"; p.write_bytes("Temp (°C),µA\n20,1\n".encode("cp1252"))
    with pytest.raises(ValueError, match="encoding="):
        sp.load_table(p)
    assert list(sp.load_table(p, encoding="cp1252")) == ["Temp (°C)", "µA"]
    p = tmp_path / "r.csv"; p.write_text("x,y\n1,10,999\n")
    with pytest.raises(ValueError, match="row 2"):
        sp.load_table(p)
    p = tmp_path / "q.csv"; p.write_text('name,v\n"A\nbatch 2",1\nB,2\n')
    assert sp.load_table(p)["name"] == ["A\nbatch 2", "B"]
    p = tmp_path / "big.csv"; p.write_text("x,y\n1,1e400\n2,3\n")
    t = sp.load_table(p)
    assert t["y"][0] == math.inf and [n for n, *_ in sp.series(t)] == ["y"]
    assert [n for n, *_ in sp.series({"x": [1, 2], "flag": [True, False], "y": [1.0, 2.0]})] == ["y"]
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook(); ws = wb.active
    for row in (["x", "y", "x"], [1, 2, 3], [None, None, None], [4, 5, 6]):
        ws.append(row)
    wb.save(tmp_path / "d.xlsx")
    t = sp.load_table(tmp_path / "d.xlsx")
    assert t == {"x": [1, 4], "y": [2, 5], "x.1": [3, 6]}


def test_stack_spectra_empty_window_is_explained():
    """QA-L4."""
    with pytest.raises(ValueError, match="no points inside xlim"):
        sp.stack_spectra([("a", np.arange(5.0), np.arange(5.0))], xlim=(10, 20))


def test_r44_6_numerical_rank_loss_is_refused():
    """Fix round 3, R44-6: four distinct x values, but 0, 1e-18 and 2e-18 are equal after scaling; the fit gave
    ys[0] = 32 against the exact 0.2818. Now refused like the studio, without estimates or band."""
    y = [i * i + i ** 3 / 5 + (-1) ** i / 10 for i in range(6)]
    for d in (1e-18, 1e-12):
        f = sp.fit_line([0, 0, d, 2 * d, 1, 1], y, "poly2")
        assert f["beta"] is None and f["ys"] is None and f["lo"] is None and f["error"], (d, f)
    f = sp.fit_line([0, 0, 1e-3, 2e-3, 1, 1], y, "poly2")      # well conditioned: still fitted, finite band
    assert f["beta"] is not None and np.all(np.isfinite(f["lo"]))
    t0 = 1.7e9                                                 # a large offset is not ill-conditioning
    x = t0 + np.arange(0, 3600, 60.0)
    assert sp.fit_line(x, 1e-7 * (x - t0) ** 2 + 1, "poly2")["beta"] is not None


@pytest.mark.parametrize("rows", [3, 10])
def test_r44_8_decimal_constant_rows_have_no_variance(rows):
    """Fix round 3, R44-8: identical decimal observations gave pve ~ [1, 0]; now refused as constant."""
    with pytest.raises(ValueError, match="constant"):
        sp.pca([[0.1, 0.1]] * rows)
    with pytest.raises(ValueError, match="constant"):
        sp.pca([[0.1, 0.7, 1.3]] * rows, scale=False)
    X = [[0.1, 0.1 * k + 0.3] for k in range(rows)]            # one constant decimal column, one varying
    r = sp.pca(X)
    assert r["pve"] == pytest.approx([1.0, 0.0], abs=1e-15) and r["pve"][1] == 0.0
    assert np.allclose(np.abs(r["rotation"][:, 0]), [0, 1])


def test_r44_9_bet_without_a_fit_is_not_admissible():
    """Fix round 3, R44-9: two points or an empty window gave NaN area, admissible true and no warning."""
    for p, v in (([.06, .1], [1, 2]), ([.5, .6, .7], [1, 2, 3]), ([], [])):
        r = sp.bet(p, v)
        assert not r["admissible"] and "no BET fit" in r["warnings"][0] and np.isnan(r["S_BET_m2_g"])


@pytest.mark.parametrize("d", [",", ";", "\t"])
def test_r44_14_extra_cell_refused_for_each_delimiter(tmp_path, d):
    """Fix round 3, R44-14: 'x;z' over '1;2;3' was one column named 'x;z' holding the text '1;2;3'."""
    f = tmp_path / "t.csv"
    f.write_text(f"x{d}z\n1{d}2{d}3")
    with pytest.raises(ValueError, match="header has 2"):
        sp.load_table(f)
    f.write_text(f"x{d}z\n1{d}2\n3")                         # a missing trailing value is padded
    assert sp.load_table(f) == {"x": [1.0, 3.0], "z": [2.0, None]}
    assert sp.load_table(f, delimiter=d) == {"x": [1.0, 3.0], "z": [2.0, None]}


def test_r44_14_explicit_delimiter_and_ambiguous_header(tmp_path):
    f = tmp_path / "t.csv"
    f.write_text("x\n1;2;3")
    with pytest.raises(ValueError, match="cannot be inferred"):
        sp.load_table(f)
    with pytest.raises(ValueError, match="header has 1"):
        sp.load_table(f, delimiter=";")
    with pytest.raises(ValueError, match="delimiter must be"):
        sp.load_table(f, delimiter="|")
