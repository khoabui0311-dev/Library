"""SCIPLOT-01 against the original SciPlotStudio sciplot.py (sources/phong-sciplot, MIT): same numbers on the same
synthetic data. The original needs pandas, which is not a Library dependency, so this file is skipped without it."""
import importlib.util
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.colors import to_hex

pd = pytest.importorskip("pandas")
import sciplot_core as sp

SRC = Path(__file__).resolve().parents[1] / "sources/phong-sciplot/original/sciplot/sciplot.py"


@pytest.fixture(scope="module")
def ref():
    with matplotlib.rc_context():          # the original applies its theme on import
        spec = importlib.util.spec_from_file_location("sciplot_reference_original", SRC)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    yield mod
    plt.close("all")


RNG = np.random.default_rng(7)


def test_theme_palette_summary(ref):
    for th in sp.THEMES + ["legacy-in"]:
        for font in ("sans", "serif", "mono"):
            with matplotlib.rc_context():
                ref.set_theme(th, font, 10)
                want = dict(plt.rcParams)
            with matplotlib.rc_context():
                sp.set_theme(th, font, 10)
                assert dict(plt.rcParams) == want, (th, font)
    for name, cols in ref.PALETTES.items():
        assert [to_hex(c) for c in cols] == [to_hex(c) for c in sp.PALETTES[name]], name
    assert ref._palette(["a", "b", "c"], "npg", "b=red") == sp.palette(["a", "b", "c"], "npg", "b=red")
    v = list(RNG.normal(5, 2, 9))
    for err in ("sd", "se", "ci95", "none"):
        assert sp.summary(v, err) == pytest.approx(ref._summary(pd.Series(v), err))


def test_fit_line(ref):
    x = np.linspace(0, 5, 30)
    y = 1.5 * x - 0.3 * x ** 2 + RNG.normal(0, 0.2, 30)
    for kind in ("linear", "poly2"):
        fig, ax = plt.subplots()
        ref._fit_line(ax, x, y, kind, "k", ci=True)
        f = sp.fit_line(x, y, kind)
        line = ax.lines[0]
        assert np.allclose(line.get_xdata(), f["xs"]) and np.allclose(line.get_ydata(), f["ys"])
        band = ax.collections[0].get_paths()[0].vertices
        assert np.isclose(band[:, 1].max(), f["hi"].max()) and np.isclose(band[:, 1].min(), f["lo"].min())
        if kind == "linear":
            beta, r2 = ax._sciplot_fits[0]
            assert np.allclose(beta, f["beta"]) and np.isclose(r2, f["r2"])
        plt.close(fig)


def test_pca_and_ellipse(ref):
    X = np.vstack([RNG.normal(0, 1, (12, 4)), RNG.normal(2, 1.5, (12, 4))])
    df = pd.DataFrame(X, columns=list("abcd")); df["g"] = ["u"] * 12 + ["v"] * 12
    fig, ax, R = ref.pca(df, group="g", return_result=True)
    r = sp.pca(X)
    assert np.allclose(R["pve"], r["pve"])
    assert np.allclose(R["scores"][["PC1", "PC2"]].to_numpy(), r["scores"][:, :2])
    assert np.allclose(R["loadings"].to_numpy(), r["rotation"])
    ell = [p for p in ax.patches]
    for k, g in enumerate(["u", "v"]):
        m = slice(0, 12) if g == "u" else slice(12, 24)
        e = sp.conf_ellipse(r["scores"][m, 0], r["scores"][m, 1])
        assert np.allclose(ell[k].center, e["center"]) and np.isclose(ell[k].width, e["width"])
        assert np.isclose(ell[k].height, e["height"]) and np.isclose(ell[k].angle, e["angle"])
    assert ax.get_xlabel() == f"PC1: {r['pve'][0] * 100:.1f}%"
    plt.close(fig)


def test_histogram_kde(ref):
    v = RNG.normal(size=200)
    for density in (False, True):
        fig, ax = ref.histogram(pd.DataFrame({"v": v}), "v", bins=15, kde=True, density=density)
        edges = sp.hist_edges(v, 15)
        xs, ys = sp.kde_curve(v, edges, density)
        assert np.allclose(ax.lines[0].get_xdata(), xs) and np.allclose(ax.lines[0].get_ydata(), ys)
        assert len(ax.patches) == 15
        plt.close(fig)
    fig, ax = ref.histogram(pd.DataFrame({"v": v}), "v", binwidth=0.5)
    assert len(ax.patches) == len(sp.hist_edges(v, binwidth=0.5)) - 1
    plt.close(fig)


def test_heatmap_order(ref):
    M = RNG.normal(size=(9, 6)); M[:4] += 3; M[:, :2] -= 2
    df = pd.DataFrame(M, index=[f"r{i}" for i in range(9)], columns=[f"c{j}" for j in range(6)])
    for scale in ("row", "column", "none"):
        for method in ("complete", "average", "ward"):
            fig, ax = ref.heatmap(df, scale=scale, method=method)
            hm = [a for a in ax.child_axes if a.images][0]
            h = sp.heatmap_order(M, scale=scale, method=method)
            assert [t.get_text() for t in hm.get_yticklabels()] == [f"r{i}" for i in h["row_order"]]
            assert [t.get_text() for t in hm.get_xticklabels()] == [f"c{j}" for j in h["col_order"]]
            assert np.allclose(hm.images[0].get_array(), h["M"][np.ix_(h["row_order"], h["col_order"])])
            plt.close(fig)


def test_volcano(ref):
    fc = RNG.normal(0, 1.5, 300); p = 10 ** -RNG.uniform(0, 5, 300)
    fig, ax = ref.volcano(pd.DataFrame({"logFC": fc, "FDR": p}))
    labels = [t.get_text() for t in ax.get_legend().get_texts()]
    c = sp.volcano_classes(fc, p)["counts"]
    assert labels == [f"NS ({c['NS']})", f"Down ({c['Down']})", f"Up ({c['Up']})"]
    plt.close(fig)


def test_series_and_spectra(ref):
    x = np.linspace(10, 70, 200)
    wide = {"2theta": list(x), "A": list(np.exp(-(x - 30) ** 2) + 0.1), "B": list(2 * np.exp(-(x - 45) ** 2))}
    longt = {"x": list(x) * 2, "y": wide["A"] + wide["B"], "s": ["A"] * 200 + ["B"] * 200}
    pairs = {"x1": list(x), "A": wide["A"], "x2": list(x[::-1]), "B": wide["B"][::-1]}
    for tab, kw in ((wide, {}), (longt, dict(x="x", y="y", sample="s")), (pairs, dict(pairs=True))):
        a = ref._series(pd.DataFrame(tab), **kw)
        b = sp.series(tab, **kw)
        assert [n for n, *_ in a] == [n for n, *_ in b]
        for (_, xa, ya), (_, xb, yb) in zip(a, b):
            assert np.allclose(xa, xb) and np.allclose(ya, yb)
    for normalize, smooth in ((True, 0), (False, 9)):
        fig, ax = ref.spectra(pd.DataFrame(wide), normalize=normalize, smooth=smooth)
        st = sp.stack_spectra(sp.series(wide), normalize, None, smooth)
        for line, (n, xv, yv, _) in zip(ax.lines, st["traces"]):
            assert line.get_label() == n and np.allclose(line.get_ydata(), yv)
        plt.close(fig)


def test_bet_and_tauc(ref):
    x = np.linspace(0.02, 0.98, 50)
    v = 120 * 60 * x / ((1 - x) * (1 - x + 60 * x)) * (1 + RNG.normal(0, 0.01, 50))
    p = np.r_[x, x[::-1][1:]]; vv = np.r_[v, v[::-1][1:] + 8]
    fig, ax = ref.bet(pd.DataFrame({"P/P0": p, "V": vv}))
    want = ax._sciplot_results["sample"]
    got = sp.bet(p, vv)
    assert np.isclose(got["S_BET_m2_g"], want["S_BET_m2_g"]) and np.isclose(got["C"], want["C"])
    assert np.allclose(sp.bet_area(x, v, 0.05, 0.25), ref._bet_area(x, v, 0.05, 0.25))
    plt.close(fig)
    wl = np.linspace(280, 650, 400); hv = 1239.84 / wl
    A = np.sqrt(np.clip(hv - 3.1, 0, None) * 4) / hv + RNG.normal(0, 0.002, 400) + 0.01
    for tr, rng_ in (("direct", None), ("direct", (3.3, 3.9)), ("indirect", None)):
        fig, ax = ref.tauc(pd.DataFrame({"wl": wl, "A": A}), transition=tr, fit_range=rng_)
        want = ax._sciplot_results["A"]["Eg_eV"]
        assert np.isclose(sp.tauc(wl, A, tr, rng_)["Eg_eV"], want), tr
        plt.close(fig)
