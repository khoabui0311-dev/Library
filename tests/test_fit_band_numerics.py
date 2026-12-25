"""Fit curve and 95 % confidence band of SCIPLOT-01 and SCIPLOT-PLOTS-01 against exact rational least squares
(F-ORA-1 and F-PM-1, docs/FIX-ROUND-4.md).

exact() below solves the normal equations in fractions.Fraction and shares nothing with the modules: every double is
converted exactly, so its result is limited only by the final conversion to float. The band drawn by _fit_line is read
back from the Matplotlib artists. All copies are run: components, toolbox files and the two embedded ones.
"""
import importlib.util
import math
import types
import warnings
from fractions import Fraction as Fr
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest
from scipy import stats

pytest.importorskip("pandas")
ROOT = Path(__file__).resolve().parents[1]
CORE = ["components/plotting/sciplot_core.py", "toolbox/kpa_sciplot.py"]
PLOTS = ["components/plotting/sciplot_plots.py", "toolbox/kpa_sciplot_plots.py",
         "toolbox/kpa_sciplot_quick.py", "toolbox/kpa_sciplot_studio.py"]


def _load(path):
    spec = importlib.util.spec_from_file_location("fitband_" + Path(path).stem, ROOT / path)
    m = importlib.util.module_from_spec(spec)
    with matplotlib.rc_context():
        spec.loader.exec_module(m)
    return m if hasattr(m, "_fit_line") or hasattr(m, "fit_line") else m.sp   # quick and studio embed it as sp


MODS = {p: _load(p) for p in CORE + PLOTS}


def exact(x, y, x0s, deg):
    """[(fitted mean, SE of the fitted mean)] at x0s and s² by exact rational least squares."""
    k = deg + 1
    X = [[Fr(float(v)) ** j for j in range(k)] for v in x]
    Y = [Fr(float(v)) for v in y]
    M = [[sum(r[i] * r[j] for r in X) for j in range(k)] + [sum(r[i] * v for r, v in zip(X, Y))]
         + [Fr(int(i == j)) for j in range(k)] for i in range(k)]
    for i in range(k):
        p = next(q for q in range(i, k) if M[q][i] != 0)
        M[i], M[p] = M[p], M[i]
        M[i] = [v / M[i][i] for v in M[i]]
        for j in range(k):
            if j != i:
                M[j] = [v - M[j][i] * u for v, u in zip(M[j], M[i])]
    b, inv = [r[k] for r in M], [r[k + 1:] for r in M]
    s2 = sum((sum(c * v for c, v in zip(b, r)) - t) ** 2 for r, t in zip(X, Y)) / (len(X) - k)
    out = []
    for x0 in x0s:
        z = [Fr(float(x0)) ** j for j in range(k)]
        h = sum(z[i] * inv[i][j] * z[j] for i in range(k) for j in range(k))
        out.append((float(sum(c * v for c, v in zip(b, z))), math.sqrt(s2 * h)))
    return np.array(out).T, float(s2)


def core_fit(mod, x, y, kind):
    r = mod.fit_line(x, y, kind=kind)
    if r is None or r["ys"] is None:
        return None, [r["error"]] if r else []
    return (r["xs"], r["ys"], r["lo"], r["hi"]), r["warnings"]


def plot_fit(mod, x, y, kind, ci=True):
    with matplotlib.rc_context():
        fig, ax = plt.subplots()
        try:
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                mod._fit_line(ax, np.asarray(x, float), np.asarray(y, float), kind, "k", ci=ci)
            msgs = [str(i.message) for i in w]
            if not ax.lines:
                return None, msgs
            xs, ys = ax.lines[0].get_xdata(), ax.lines[0].get_ydata()
            lo = hi = None
            if ax.collections:       # fill_between polygon: start, lower edge, end, upper edge reversed, start
                v = ax.collections[0].get_paths()[0].vertices
                n = len(xs)
                assert len(v) == 2 * n + 3
                a, b = v[1:n + 1], v[n + 2:2 * n + 2][::-1]
                assert np.array_equal(a[:, 0], xs) and np.array_equal(b[:, 0], xs)
                lo, hi = np.minimum(a[:, 1], b[:, 1]), np.maximum(a[:, 1], b[:, 1])
            return (xs, ys, lo, hi), msgs
        finally:
            plt.close(fig)


def fit_with(path, x, y, kind="poly2", mod=None):
    return (core_fit if path in CORE else plot_fit)(mod or MODS[path], x, y, kind)


def errors(path, x, y, kind="poly2", mod=None, at=(0, 57, 100, 199)):
    """Worst relative error of the curve (on the y span) and of the band half-width, against exact()."""
    deg = {"linear": 1, "poly2": 2}[kind]
    got, _ = fit_with(path, x, y, kind, mod)
    assert got is not None, "no fit drawn"
    xs, ys, lo, hi = (np.asarray(v, float)[list(at)] for v in got)
    (mean, se), _ = exact(x, y, xs, deg)
    t = stats.t.ppf(0.975, len(x) - deg - 1)
    with np.errstate(invalid="ignore"):
        half = np.abs((hi - lo) / 2 / (t * se) - 1)
        curve = np.abs(ys - mean) / np.ptp(y)
    return np.max(np.nan_to_num(curve, nan=np.inf)), np.max(np.nan_to_num(half, nan=np.inf))


def offset_data(t0):
    x = t0 + np.arange(12) * 0.5
    u = x - t0
    return x, 0.3 + 0.2 * u - 0.05 * u ** 2 + 0.02 * np.array([1, -1, 2, -2, 1, 0, -1, 2, -1, 1, -2, 0])


CLUSTER_Y = [i * i + i ** 3 / 5 + (-1) ** i / 10 for i in range(6)]


def cluster_data(eps):
    return np.array([0, 0, eps, 2 * eps, 1, 1.0]), np.array(CLUSTER_Y)


OFFSETS = [0, 300, 2000, 1e4, 1e6, 1.7e9]


@pytest.mark.parametrize("path", CORE + PLOTS)
@pytest.mark.parametrize("kind", ["linear", "poly2"])
def test_curve_and_band_match_exact_least_squares_at_any_offset(path, kind):
    for t0 in OFFSETS:
        curve, band = errors(path, *offset_data(t0), kind)
        assert curve < 1e-9 and band < 1e-8, (t0, curve, band)


@pytest.mark.parametrize("path", CORE + PLOTS)
def test_wide_range_in_kelvin(path):
    x = np.linspace(300, 2000, 18)
    y = 1e-6 * (x - 900) ** 2 + 0.01 * np.cos(x)
    curve, band = errors(path, x, y)
    assert curve < 1e-9 and band < 1e-8


@pytest.mark.parametrize("path", CORE + PLOTS)
def test_band_with_clustered_x(path):
    """Two groups of nearly equal x. The closest ones also carry the conditioning warning (tests below)."""
    for eps in np.logspace(-13, -3, 21):
        curve, band = errors(path, *cluster_data(eps), at=(0, 199))
        assert curve < 1e-3 and band < 1e-3, (eps, curve, band)


# Review of #68, B2: three x within 4e-15 of each other and one residual degree of freedom; band about 250 times too wide.
B2 = ([3.5620390524317267e-16, 3.626415905035009e-15, 3.363969006925443e-15, 0.10899865128470469],
      [0.8917507366056231, 0.9692099121173088, 0.9629864806201717, 1.9941719398263251])


def nearly_deficient(msgs):
    return any("nearly rank-deficient" in m and "band are not reliable" in m for m in msgs)


@pytest.mark.parametrize("path", CORE + PLOTS)
def test_nearly_coinciding_x_warn(path):
    got, msgs = fit_with(path, *B2)
    assert nearly_deficient(msgs), msgs
    assert errors(path, *B2, at=(0,))[1] > 100          # why: the arithmetic cannot give this band
    for eps in (1e-14, 1e-12, 1e-9):
        assert nearly_deficient(fit_with(path, *cluster_data(eps))[1]), eps
    for x, y in [cluster_data(1e-6), cluster_data(1e-3), offset_data(0), offset_data(1.7e9)]:
        assert fit_with(path, x, y)[1] == []
    assert fit_with(path, *cluster_data(1e-12), "linear")[1] == []      # a line stays well conditioned


@pytest.mark.parametrize("path", [CORE[0], PLOTS[0]])
def test_without_the_warning_the_band_is_accurate(path):
    """Random clusters, 1 to 5 residual degrees of freedom: without a warning the band is right to 1e-5, and so is the
    curve in units of the band (far between the groups both can be huge)."""
    rng, warned = np.random.default_rng(68), 0
    for k in range(120):
        n, w = 4 + k % 5, 10 ** rng.uniform(-15.5, -1)
        m = n - 1 if k % 2 else n // 2 + 1
        x = np.r_[rng.random(m) * w, 1 + rng.random(n - m) * w] * 10 ** rng.uniform(-2, 2)
        y = (np.arange(n) >= m) + 0.05 * rng.standard_normal(n)
        got, msgs = fit_with(path, x, y)
        warned += nearly_deficient(msgs)
        if got is not None and not msgs:
            xs, ys, lo, hi = (v[[0, 100, 199]] for v in got)
            (mean, se), _ = exact(x, y, xs, 2)
            half = stats.t.ppf(0.975, n - 3) * se
            assert np.max(np.abs((hi - lo) / 2 / half - 1)) < 1e-5 and np.max(np.abs(ys - mean) / half) < 1e-5, (n, w)
    assert 20 < warned < 100


@pytest.mark.parametrize("path, start", [(CORE[0], "    if cond >= 1 / np.sqrt("), (PLOTS[0], "    if cond >= 1 / np.sqrt(")])
def test_mutant_without_the_conditioning_check_is_silent(path, start):
    m = _mutant(path, start, "    if False and cond >= 1 / np.sqrt(")
    assert not nearly_deficient(fit_with(path, *B2, mod=m)[1])


@pytest.mark.parametrize("path", CORE + PLOTS)
@pytest.mark.parametrize("x, kind", [([1, 1, 1, 2, 2], "poly2"), ([5, 5, 5, 5], "linear"), ([0, 0, 1e-17, 1, 1], "poly2")])
def test_rank_deficient_x_is_refused_with_a_reason(path, x, kind):
    got, msgs = fit_with(path, x, np.arange(len(x)) ** 1.5, kind)
    assert got is None
    assert any("rank" in m for m in msgs), msgs


@pytest.mark.parametrize("path", CORE + PLOTS)
def test_no_residual_freedom_gives_the_curve_without_a_band(path):
    got, msgs = fit_with(path, [300.0, 301, 303], [1.0, 4, 2])
    xs, ys, lo, hi = got
    assert abs(ys[0] - 1) < 1e-9 and abs(ys[-1] - 2) < 1e-9
    assert lo is None and hi is None and any("no residual degree of freedom" in m for m in msgs)


@pytest.mark.parametrize("path", PLOTS)
def test_too_few_points_warn_and_draw_nothing(path):
    got, msgs = plot_fit(MODS[path], [1, 2, np.nan], [1, 2, 3], "linear")
    assert got is None and len(msgs) == 1 and "2 complete point(s)" in msgs[0]
    assert plot_fit(MODS[path], [1, 2, 3, 4], [1, 2, 2, 4], "linear")[1] == []      # a normal fit does not warn


@pytest.mark.parametrize("path", CORE + PLOTS)
def test_the_band_is_the_confidence_interval_of_the_mean_not_a_prediction_interval(path):
    x, y = offset_data(300)
    (xs, ys, lo, hi), _ = fit_with(path, x, y)
    (_, se), s2 = exact(x, y, [xs[100]], 2)
    t = stats.t.ppf(0.975, len(x) - 3)
    half = (hi[100] - lo[100]) / 2
    assert half == pytest.approx(t * se[0], rel=1e-8)
    assert t * math.sqrt(s2 + se[0] ** 2) > 1.5 * half       # what a prediction interval would be


@pytest.mark.parametrize("path", PLOTS)
def test_reported_line_is_in_powers_of_x(path):
    x, _ = offset_data(2000)
    y = 3.0 - 0.25 * x + 0.01 * np.sin(np.arange(12))
    with matplotlib.rc_context():
        fig, ax = plt.subplots()
        MODS[path]._fit_line(ax, x, y, "linear", "k")
        (beta, r2), = ax._sciplot_fits
        plt.close(fig)
    ref = stats.linregress(x, y)
    assert beta[0] == pytest.approx(ref.slope, rel=1e-10) and beta[1] == pytest.approx(ref.intercept, rel=1e-10)
    assert r2 == pytest.approx(ref.rvalue ** 2, rel=1e-9)


def test_all_copies_give_the_same_curve_and_band():
    for kind in ("linear", "poly2"):
        for x, y in [offset_data(t) for t in OFFSETS] + [cluster_data(e) for e in (1e-9, 1e-5)]:
            ref, _ = fit_with(CORE[0], x, y, kind)
            for path in CORE[1:] + PLOTS:
                got, _ = fit_with(path, x, y, kind)
                for a, b in zip(ref, got):
                    np.testing.assert_allclose(b, a, rtol=1e-12, atol=1e-12 * np.ptp(y), err_msg=f"{path} {kind}")


# Mutation checks: with the old arithmetic back, the comparisons above must fail.
def _mutant(path, new, old):
    text = (ROOT / path).read_text(encoding="utf-8")
    assert text.count(new) == 1, (path, new)
    m = types.ModuleType("mutant")
    m.__file__ = str(ROOT / path)
    with matplotlib.rc_context():
        exec(compile(text.replace(new, old), path, "exec"), m.__dict__)
    return m


CORE_SE = "se = np.sqrt(s2) * np.linalg.norm(Zs @ np.linalg.inv(rr), axis=1)"
PLOT_SE = "se = np.sqrt(resid @ resid / (n - p)) * np.linalg.norm(Zs @ np.linalg.inv(rr), axis=1)"


@pytest.mark.filterwarnings("ignore::RuntimeWarning")
@pytest.mark.parametrize("path, new, old", [
    (CORE[0], CORE_SE, "ri = np.linalg.inv(rr); se = np.sqrt(np.einsum('ij,jk,ik->i', Zs, s2 * ri @ ri.T, Zs))"),
    (PLOTS[0], PLOT_SE, "se = np.sqrt(np.einsum('ij,jk,ik->i', Zs, resid @ resid / (n - p) * np.linalg.pinv(Z.T @ Z), Zs))"),
])
def test_mutant_with_the_formed_covariance_fails_on_clusters(path, new, old):
    m = _mutant(path, new, old)
    assert max(errors(path, *cluster_data(e), mod=m, at=(0, 199))[1] for e in np.logspace(-13, -3, 21)) > 1e-2


def test_mutant_with_uncentred_x_fails_on_offsets():
    m = _mutant(PLOTS[0], "    xm = float(xv.mean())\n    xsc = float(np.abs(xv - xm).max())\n",
                "    xm = 0.0\n    xsc = 1.0 if np.ptp(xv) else 0.0\n")
    assert errors(PLOTS[0], *offset_data(0), mod=m)[1] < 1e-8               # the ordinary case hides it
    got, _ = plot_fit(m, *offset_data(1e6), "poly2")
    assert got is None or errors(PLOTS[0], *offset_data(1e6), mod=m)[1] > 1e-6


@pytest.mark.parametrize("path, new, old", [
    (CORE[0], CORE_SE, "se = np.sqrt(s2 + s2 * np.linalg.norm(Zs @ np.linalg.inv(rr), axis=1) ** 2)"),
    (PLOTS[0], PLOT_SE, "se = np.sqrt(resid @ resid / (n - p) * (1 + np.linalg.norm(Zs @ np.linalg.inv(rr), axis=1) ** 2))"),
])
def test_mutant_prediction_interval_fails(path, new, old):
    assert errors(path, *offset_data(300), mod=_mutant(path, new, old))[1] > 0.5


def test_the_upstream_fit_fails_the_same_comparisons():
    """The archived upstream _fit_line, run as it is: wrong band from an offset of 300, wrong curve at 1e4."""
    m = _load("sources/phong-sciplot/original/sciplot/sciplot.py")
    path = PLOTS[0]
    assert errors(path, *offset_data(0), mod=m)[1] < 1e-6
    assert errors(path, *offset_data(300), mod=m)[1] > 0.05
    assert errors(path, *offset_data(1e4), mod=m)[0] > 0.05
