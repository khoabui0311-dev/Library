"""Fix round 5: with an old behaviour put back into DMA-PROTO-01, MECH-TENSILE-01 or the studio, its test must fail.

Each toolbox file is changed in memory at one place, its functions replace those the test module imported, and the
named test runs. The unchanged toolbox file must pass the same test, so the shipped copies are tested as well.
"""
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
DMA, TENSILE, STUDIO = "kpa_dma_protocols", "kpa_tensile_mech", "kpa_sciplot_studio"
TESTS = {DMA: "test_dma_protocols", TENSILE: "test_tensile_mech", STUDIO: "test_sciplot_studio"}
MUTANTS = [
    (DMA, "test_n1_a_measured_row_does_not_hide_other_crossings", "if elsewhere and method == 'linear_consecutive':", "if False:"),
    (DMA, "test_n1_a_measured_row_does_not_hide_other_crossings", "        if last != i:\n", "        if last != i:\n            continue\n        if False:\n"),
    (DMA, "test_n2_decimal_limits_keep_the_last_row", "return float(_decimal(a) + _decimal(b))", "return a + b"),
    (DMA, "test_n2_a_step_equal_to_the_limit_is_not_a_gap", "return excess > Fraction", "return abs(b - a) > step or excess > Fraction"),
    (DMA, "test_n3_slope_states_the_part_that_was_measured", "covers = first == lo * tsc and final == hi * tsc", "covers = True"),
    (DMA, "test_n4_one_sample_is_not_two_replicates", "        if t in seen and t not in repeated:", "        if False:"),
    (DMA, "test_n6_different_windows_or_definitions_are_named_not_refused", "    if differing:\n", "    if False:\n"),
    (TENSILE, "test_limits_typed_as_decimals_include_their_own_boundary", "np.flatnonzero(_within(e[:b + 1], c, h))", "np.flatnonzero(np.abs(e[:b + 1] - c) <= h)"),
    (TENSILE, "test_limits_typed_as_decimals_include_their_own_boundary", "elif _reaches(s[k], s[i], drop):", "elif s[k] - s[i] >= drop:"),
    (TENSILE, "test_limits_typed_as_decimals_include_their_own_boundary", "return d == 0 if limit == 0 else d", "return d"),
    (STUDIO, "test_nearly_coinciding_x_warn_like_the_other_plotting_copies", "    if fit_warning:\n", "    if False:\n"),
]


def _module(name, new=None, old=None):
    text = (ROOT / "toolbox" / f"{name}.py").read_text(encoding="utf-8")
    if new is not None:
        assert text.count(new) == 1, (name, new)
        text = text.replace(new, old)
    m = types.ModuleType(name + "_round5")
    m.__file__ = str(ROOT / "toolbox" / f"{name}.py")
    exec(compile(text, m.__file__, "exec"), m.__dict__)
    return m


def _run(monkeypatch, name, test, module):
    t = pytest.importorskip(TESTS[name])
    if name == STUDIO:
        monkeypatch.setattr(t._studio_row, "__defaults__", (module,))
    else:
        for k, v in vars(module).items():
            if k in vars(t) and not k.startswith("__") and getattr(vars(t)[k], "__module__", "") in ("dma_protocols", "tensile_mech"):
                monkeypatch.setattr(t, k, v)
    getattr(t, test)()


@pytest.mark.parametrize("name, test", sorted({m[:2] for m in MUTANTS}))
def test_toolbox_file_passes(monkeypatch, name, test):
    _run(monkeypatch, name, test, _module(name))


@pytest.mark.parametrize("name, test, new, old", MUTANTS)
def test_old_behaviour_fails(monkeypatch, name, test, new, old):
    with pytest.raises((AssertionError, KeyError, pytest.fail.Exception)):
        _run(monkeypatch, name, test, _module(name, new, old))
