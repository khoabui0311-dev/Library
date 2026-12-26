"""SCIPLOT-PLOTS-01 (components/plotting/sciplot_plots.py = SciPlotStudio sciplot.py with two recorded patches).

The numbers behind each figure are read back from the Matplotlib artists (bar heights, error bars, box quartiles,
image values, tick order, legend counts) or from ax._sciplot_results, and compared with references computed here
without the module: numpy/scipy statistics, eigen-decomposition for PCA, and analytic synthetic data for the
electrochemistry and materials plots (LSV overpotential, Tafel slope, Cdl, BET area, Tauc gap). Needs pandas.
"""
import hashlib
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.collections import LineCollection
from matplotlib.container import ErrorbarContainer
from matplotlib.patches import PathPatch, Rectangle
from scipy import stats

pd = pytest.importorskip("pandas")
with matplotlib.rc_context():          # the module calls set_theme() on import: keep that out of the other tests
    import sciplot_plots as sp  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _close():
    with matplotlib.rc_context():
        sp.set_theme()                 # the module's default look, as after a plain import
        yield
    plt.close("all")


def test_import_sets_the_global_theme():
    # documented limit: importing the module changes matplotlib.rcParams for the whole process (set_theme())
    import importlib.util
    spec = importlib.util.spec_from_file_location("_sp_fresh", ROOT / "components/plotting/sciplot_plots.py")
    with matplotlib.rc_context():
        matplotlib.rcdefaults()
        before = plt.rcParams["axes.linewidth"]
        spec.loader.exec_module(importlib.util.module_from_spec(spec))
        after = dict(plt.rcParams)
    assert after["axes.linewidth"] != before or after["font.size"] != 10.0


def test_component_is_the_upstream_file_with_the_recorded_patches():
    """Upstream byte for byte once the two recorded patches of _fit_line (fix round 4) are taken out."""
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location("kpa_patch_tool", ROOT / "tools/kpa_patch.py")
    kp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kp)
    text = (ROOT / "components/plotting/sciplot_plots.py").read_bytes().decode("utf-8")
    b = (ROOT / "sources/phong-sciplot/original/sciplot/sciplot.py").read_bytes()
    assert kp.patch_ids_py(text) == ["PL-F2", "PL-F1"]
    assert kp.unpatch_py(text).encode("utf-8") == b
    blob = hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()
    src = json.loads((ROOT / "sources/phong-sciplot/SOURCE.json").read_text())
    assert any(f["path"] == "sciplot/sciplot.py" and f["git_blob_sha"] == blob for f in src["files"])


def _groups(seed=3):
    rng = np.random.default_rng(seed)
    rows = []
    for g, mu in (("ctrl", 10.0), ("drug", 13.0), ("high", 7.0)):
        for h, dm in (("m", 0.0), ("f", 1.5)):
            for v in rng.normal(mu + dm, 1.2, 9):
                rows.append({"group": g, "sex": h, "y": v})
    return pd.DataFrame(rows)


def _errbars(ax):
    out = []
    for c in ax.containers:
        if isinstance(c, ErrorbarContainer):
            segs = [s for lc in c.lines[2] if isinstance(lc, LineCollection) for s in lc.get_segments()]
            out += [(s[1][1] - s[0][1]) / 2 for s in segs]
    return np.array(out)


@pytest.mark.parametrize("error", ["sd", "se", "ci95"])
def test_bar_means_and_error_bars(error):
    df = _groups()
    fig, ax = sp.bar(df, "group", "y", hue="sex", error=error)
    bars = [p for p in ax.patches if isinstance(p, Rectangle) and p.get_width() > 0]
    want_m, want_e = [], []
    for h in ("m", "f"):
        for g in ("ctrl", "drug", "high"):
            v = df.loc[(df.group == g) & (df.sex == h), "y"].to_numpy()
            s = v.std(ddof=1)
            want_m.append(v.mean())
            want_e.append({"sd": s, "se": s / np.sqrt(len(v)), "ci95": stats.t.ppf(0.975, len(v) - 1) * s / np.sqrt(len(v))}[error])
    assert np.allclose([b.get_height() for b in bars[:6]], want_m)
    assert np.allclose(_errbars(ax), want_e)


def test_bar_count_and_stack_and_text_values():
    df = _groups()
    df["y"] = df["y"].astype(object)
    df.loc[0, "y"] = "n/a"                                   # a text cell: left out of the mean, as pd.to_numeric
    fig, ax = sp.bar(df, "group", stat="count")
    assert [p.get_height() for p in ax.patches if isinstance(p, Rectangle)][:3] == [18, 18, 18]
    fig, ax = sp.bar(df, "group", "y", error="sd")
    v = pd.to_numeric(df.loc[df.group == "ctrl", "y"], errors="coerce").dropna()
    assert len(v) == 17 and ax.patches[0].get_height() == pytest.approx(v.mean())
    fig, ax = sp.bar(_groups(), "group", "y", hue="sex", position="stack")
    r = [p for p in ax.patches if isinstance(p, Rectangle)]
    assert r[3].get_y() == pytest.approx(r[0].get_height())   # second hue stacked on the first


def test_box_quartiles_medians_and_welch_stars():
    df = _groups(5)
    fig, ax = sp.box(df, "group", "y", hue="sex", stats_test="t", points=False)
    boxes = [p for p in ax.patches if isinstance(p, PathPatch)]
    assert len(boxes) == 6
    k = 0
    stars = []
    for h in ("m", "f"):
        for g in ("ctrl", "drug", "high"):
            v = df.loc[(df.group == g) & (df.sex == h), "y"].to_numpy()
            ys = boxes[k].get_path().vertices[:, 1]
            assert (ys.min(), ys.max()) == pytest.approx(tuple(np.percentile(v, [25, 75])))
            k += 1
    for g in ("ctrl", "drug", "high"):                     # Welch t by hand, distribution from scipy
        a = df.loc[(df.group == g) & (df.sex == "m"), "y"].to_numpy()
        b = df.loc[(df.group == g) & (df.sex == "f"), "y"].to_numpy()
        va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
        t = (a.mean() - b.mean()) / np.sqrt(va + vb)
        dof = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
        p = 2 * stats.t.sf(abs(t), dof)
        stars.append("***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else "ns")
    assert [t.get_text() for t in ax.texts] == stars
    meds = sorted(round(l.get_ydata()[0], 9) for l in ax.lines if l.get_linewidth() == 1.6)
    want = sorted(round(float(np.median(df.loc[(df.group == g) & (df.sex == h), "y"])), 9)
                  for h in ("m", "f") for g in ("ctrl", "drug", "high"))
    assert np.allclose(meds, want)
    fig, ax = sp.box(df, "group", "y", kind="violin")            # violin runs, one body per group
    assert len(ax.collections) >= 3


def test_histogram_counts_and_binwidth():
    rng = np.random.default_rng(1)
    df = pd.DataFrame({"x": rng.normal(0, 1, 500)})
    fig, ax = sp.histogram(df, "x", bins=20)
    h = [p.get_height() for p in ax.patches]
    assert np.array_equal(h, np.histogram(df.x, bins=20)[0])
    fig, ax = sp.histogram(df, "x", binwidth=0.5, density=True, kde=True)
    edges = np.arange(df.x.min(), df.x.max() + 0.5, 0.5)
    assert np.allclose([p.get_height() for p in ax.patches], np.histogram(df.x, edges, density=True)[0])


def test_pca_matches_eigen_decomposition_of_the_correlation_matrix():
    rng = np.random.default_rng(2)
    z = rng.normal(size=(60, 2))
    X = np.column_stack([z[:, 0], 2 * z[:, 0] + 0.3 * rng.normal(size=60), z[:, 1], z[:, 1] - z[:, 0]])
    df = pd.DataFrame(X, columns=list("abcd")).assign(g=np.repeat(["u", "v", "w"], 20))
    fig, ax, r = sp.pca(df, group="g", return_result=True)
    ev = np.sort(np.linalg.eigvalsh(np.corrcoef(X.T)))[::-1]
    assert np.allclose(r["pve"], ev / ev.sum())
    Zs = (X - X.mean(0)) / X.std(0, ddof=1)
    assert np.allclose(np.abs(r["scores"]["PC1"]), np.abs(Zs @ r["loadings"]["PC1"].to_numpy()))
    assert ax.get_xlabel() == f"PC1: {100 * ev[0] / ev.sum():.1f}%"


def test_volcano_counts_in_legend():
    rng = np.random.default_rng(4)
    df = pd.DataFrame({"gene": [f"g{i}" for i in range(400)], "logFC": rng.normal(0, 1.2, 400),
                       "FDR": rng.uniform(0, 0.2, 400) ** 2})
    fig, ax = sp.volcano(df, label="gene", top=5)
    up = ((df.logFC >= 1) & (df.FDR < 0.05)).sum()
    down = ((df.logFC <= -1) & (df.FDR < 0.05)).sum()
    labels = [t.get_text() for t in ax.get_legend().get_texts()]
    assert labels == [f"NS ({400 - up - down})", f"Down ({down})", f"Up ({up})"]


def test_heatmap_values_and_order():
    rng = np.random.default_rng(6)
    M = np.vstack([rng.normal(0, 1, 6) + k for k in (0, 0.1, 5, 5.2, 9)])
    M[:, 3:] += np.array([[1], [1], [-4], [-4], [2]])
    df = pd.DataFrame(M, index=[f"r{i}" for i in range(5)], columns=[f"s{j}" for j in range(6)])
    fig, ax = sp.heatmap(df)
    hm = [a for a in ax.child_axes if a.images][0]
    img = hm.images[0].get_array()
    rows = [t.get_text() for t in hm.get_yticklabels()]
    cols = [t.get_text() for t in hm.get_xticklabels()]
    Z = (M - M.mean(1, keepdims=True)) / M.std(1, ddof=1, keepdims=True)
    want = Z[[int(r[1:]) for r in rows]][:, [int(c[1:]) for c in cols]]
    assert np.allclose(img, want)
    assert sorted(rows) == sorted(df.index) and sorted(cols) == sorted(df.columns)
    pairs = {frozenset(rows[i:i + 2]) for i in range(4)}
    assert frozenset({"r0", "r1"}) in pairs and frozenset({"r2", "r3"}) in pairs   # close rows stay together


def test_heatmap_missing_value_is_drawn_as_the_row_mean():
    # documented limit: np.nan_to_num after z-scoring turns a missing cell into 0 (the row mean), not a gap
    df = pd.DataFrame([[1.0, 2.0, np.nan, 4.0], [2.0, 1.0, 0.0, 3.0], [5.0, 6.0, 7.0, 8.0]],
                      index=list("abc"), columns=list("wxyz"))
    fig, ax = sp.heatmap(df, cluster_rows=False, cluster_cols=False)
    img = [a for a in ax.child_axes if a.images][0].images[0].get_array()
    assert img[0, 2] == 0 and np.isfinite(img).all()


def test_line_aggregates_replicates():
    df = pd.DataFrame({"t": np.repeat([0, 1, 2, 3], 4), "y": np.arange(16.0) ** 1.1})
    fig, ax = sp.line(df, "t", "y", agg="mean", error="se")
    c = [c for c in ax.containers if isinstance(c, ErrorbarContainer)][0]
    want = df.groupby("t").y.agg(["mean", "std", "count"])
    assert np.allclose(c.lines[0].get_ydata(), want["mean"])
    assert np.allclose(_errbars(ax), want["std"] / np.sqrt(want["count"]))


def test_scatter_linear_fit_and_r2():
    rng = np.random.default_rng(8)
    x = np.linspace(0, 10, 40)
    df = pd.DataFrame({"x": x, "y": 3 * x + 2 + rng.normal(0, 1, 40)})
    fig, ax = sp.scatter(df, "x", "y", fit="linear")
    (beta, r2), = ax._sciplot_fits
    k, b = np.polyfit(x, df.y, 1)
    assert np.allclose(beta, [k, b])
    assert r2 == pytest.approx(stats.pearsonr(x, df.y)[0] ** 2)
    fig, axes = sp.scatter(df.assign(f=np.repeat(["a", "b"], 20)), "x", "y", facet="f")
    assert axes.shape == (1, 2)


def test_lsv_overpotential_reference_conversion_and_ir():
    # j = 10 * exp((E_RHE - 1.53) / 0.04) mA cm-2: j = 10 at 1.53 V vs RHE, eta10 = 300 mV
    e_rhe = np.linspace(1.3, 1.65, 351)
    j = 10 * np.exp((e_rhe - 1.53) / 0.04)
    df = pd.DataFrame({"E": e_rhe, "j": j})
    fig, ax = sp.lsv(df, "E", "j")
    assert sp.results(ax)["eta_mV"].iloc[0] == pytest.approx(300, abs=0.05)
    # measured vs Hg/HgO at pH 14: E_RHE = E + 0.098 + 0.0591 * 14
    fig, ax = sp.lsv(df.assign(E=e_rhe - 0.098 - 0.0591 * 14), "E", "j", ref="Hg/HgO", pH=14)
    assert sp.results(ax)["eta_mV"].iloc[0] == pytest.approx(300, abs=0.05)
    # iR: 2 ohm on 1 cm2 adds 2 * j / 1000 V to the measured potential
    fig, ax = sp.lsv(df.assign(E=e_rhe + 2 * j / 1000), "E", "j", R=2.0, area=1.0)
    assert sp.results(ax)["eta_mV"].iloc[0] == pytest.approx(300, abs=0.05)


def test_tafel_slope():
    lj = np.linspace(-1, 2, 200)
    eta = 0.25 + 0.065 * lj
    df = pd.DataFrame({"E": 1.23 + eta, "j": 10 ** lj})
    fig, ax = sp.tafel(df, "E", "j")
    r = sp.results(ax).iloc[0]
    assert r["slope_mV_dec"] == pytest.approx(65) and r["intercept_V"] == pytest.approx(0.25) and r["R2"] == pytest.approx(1)


def test_cdl_from_anodic_and_cathodic_currents():
    v = np.array([10, 20, 40, 60, 80, 100.0])               # mV/s
    C = 0.0012                                               # F cm-2 -> j (mA cm-2) = C * v
    df = pd.DataFrame({"scan_rate": v, "ja": C * v + 0.01, "jc": -C * v + 0.01})
    fig, ax = sp.cdl(df, ja="ja", jc="jc")
    assert sp.results(ax).iloc[0] == pytest.approx(1.2)      # mF cm-2


def test_bet_area_from_a_bet_isotherm():
    vm, C = 100.0, 80.0
    p = np.linspace(0.02, 0.95, 60)
    v = vm * C * p / ((1 - p) * (1 - p + C * p))
    fig, ax = sp.bet(pd.DataFrame({"p": p, "v": v}))
    r = sp.results(ax).iloc[0]
    assert r["S_BET_m2_g"] == pytest.approx(vm * 6.022e23 * 0.162e-18 / 22414) and r["C"] == pytest.approx(C)


@pytest.mark.parametrize("transition,pw", [("direct", 2), ("indirect", 0.5)])
def test_tauc_gap(transition, pw):
    wl = np.linspace(300, 700, 801)
    hv = 1239.84 / wl
    Eg = 2.40
    A = np.where(hv > Eg, np.clip(hv - Eg, 0, None) ** (1 / pw) / hv, 0)
    fig, ax = sp.tauc(pd.DataFrame({"wl": wl, "A": A}), transition=transition, fit_range=(2.6, 3.4))
    assert sp.results(ax).iloc[0]["Eg_eV"] == pytest.approx(Eg, abs=1e-9)
    fig, ax = sp.tauc(pd.DataFrame({"wl": wl, "A": A}), transition=transition)     # automatic window
    assert sp.results(ax).iloc[0]["Eg_eV"] == pytest.approx(Eg, abs=0.01)


def test_unknown_current_unit_is_taken_as_mA():
    # documented limit: _CUR_FACTOR knows A, mA, uA/µA, nA; any other unit (pA, "mA/g") is read as mA
    df = pd.DataFrame({"E": [1.0, 1.1, 1.2], "j": [1.0, 2.0, 3.0]})
    a = sp._echem(df, "E", "j", current_unit="pA")[0][2]
    b = sp._echem(df, "E", "j", current_unit="mA")[0][2]
    assert np.array_equal(a, b)


@pytest.mark.parametrize("unit,factor", [("A/cm2", 1e3), ("A/cm²", 1e3), ("uA/cm2", 1e-3), ("mA cm-2", 1.0),
                                         ("A cm-2", 1.0), ("A cm⁻²", 1.0), ("uA cm-2", 1.0), ("µA cm-2", 1.0)])
def test_current_unit_spellings_pinned(unit, factor):
    """Review #36 M1 (upstream behaviour, documented in limits): with a space or cm-2 the base unit is not
    recognised and the values are read as mA cm-2. The last four are WRONG by 1e3 or 1e-3; a fix upstream
    makes this test fail on purpose."""
    df = pd.DataFrame({"E": [1.0, 1.1], "j": [1.0, 2.0]})
    assert sp._echem(df, "E", "j", current_unit=unit)[0][2][1] == pytest.approx(2.0 * factor)


def test_current_unit_without_area_is_divided_by_one():
    """Review #36 L2 (documented): current_unit='mA' and area=None are labelled mA cm-2, area 1, no warning."""
    df = pd.DataFrame({"E": [1.0, 1.1], "j": [1.0, 2.0]})
    assert sp._echem(df, "E", "j", current_unit="mA")[0][2][1] == pytest.approx(2.0)


def test_cdl_with_a_delta_j_column_is_pinned():
    """Review #36 M2 (upstream behaviour, documented in limits): y is taken as Δj/2 already, so a Δj column
    gives 2 x C_dl unless half='always' is passed."""
    v = np.array([10, 20, 40, 60, 80, 100.0])
    df = pd.DataFrame({"v": v, "dj": 2 * 0.0012 * v})
    fig, ax = sp.cdl(df, x="v", y="dj")
    assert sp.results(ax).iloc[0] == pytest.approx(2.4)                    # 2 x 1.2: the documented trap
    fig, ax = sp.cdl(df, x="v", y="dj", half="always")
    assert sp.results(ax).iloc[0] == pytest.approx(1.2)


def test_nyquist_equal_hides_inductive_points():
    """Review #36 L1 (documented): equal=True sets ylim(0, ...), so points with -Z'' < 0 stay in the data
    but are outside the view."""
    f = np.logspace(5, -1, 30)
    Z = 10 + 100 / (1 + 1j * 2 * np.pi * f * 1e-4)
    im = Z.imag.copy(); im[:3] = np.abs(im[:3]) + 1.0                   # inductive tail at high frequency
    fig, ax = sp.nyquist(pd.DataFrame({"re": Z.real, "im": im}), equal=True)
    off = ax.collections[0].get_offsets()
    assert (off[:, 1] < 0).sum() == 3 and ax.get_ylim()[0] == 0


def test_spectra_nyquist_cv_and_panel_run_and_save(tmp_path):
    x = np.linspace(10, 80, 400)
    df = pd.DataFrame({"x": x, "A": np.exp(-(x - 30) ** 2), "B": np.exp(-(x - 45) ** 2 / 2)})
    fig, ax = sp.xrd(df, hkl={30: "(111)"})
    assert len(ax.lines) >= 2
    f = np.logspace(5, -1, 50)
    Z = 10 + 100 / (1 + 1j * 2 * np.pi * f * 1e-4)
    fig, ax = sp.nyquist(pd.DataFrame({"re": Z.real, "im": Z.imag}))     # -Z'' turned positive
    off = ax.collections[0].get_offsets()
    assert (off[:, 1] >= 0).all() and off[:, 1].max() == pytest.approx(50, rel=0.02)
    E = np.r_[np.linspace(0, 1, 50), np.linspace(1, 0, 50)]
    sp.cv(pd.DataFrame({"E": E, "j": np.sin(6 * E)}), "E", "j", convert=False)
    (tmp_path / "a.csv").write_text(_groups().to_csv(index=False))
    fig, axd = sp.panel({"layout": [["A", "B"]], "figsize": [8, 3],
                         "panels": {"A": {"type": "bar", "data": "a.csv", "x": "group", "y": "y"},
                                    "B": {"type": "box", "data": "a.csv", "x": "group", "y": "y"}}}, tmp_path)
    assert set(axd) == {"A", "B"} and [t.get_text() for t in axd["A"].texts] == ["(a)"]
    for ext in ("png", "pdf", "svg", "tif"):
        out = sp.save(fig, tmp_path / f"f.{ext}", dpi=100)
        assert out.stat().st_size > 1000


def test_load_table_sniffs_separators(tmp_path):
    (tmp_path / "a.txt").write_text("x;y\n1;2\n3;4\n")
    (tmp_path / "b.tsv").write_text("x\ty\n1\t2\n")
    assert sp.load_table(tmp_path / "a.txt").y.tolist() == [2, 4]
    assert list(sp.load_table(tmp_path / "b.tsv").columns) == ["x", "y"]
