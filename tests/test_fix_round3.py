"""Fix round 3: the counterexamples of the independent reviews of PR #43 and PR #44 (Codex), Python side.
Each test pins the reviewer's own input. Synthetic data only."""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
for sub in ('components/electrochemistry', 'components/plotting', 'components/workbook'):
    sys.path.insert(0, str(ROOT / sub))

import core  # noqa: E402


@pytest.mark.parametrize('x,y', [([0, 1], [True, False]), ([False, True], [1.0, 2.0]), ([0, 1], np.array([True, False]))])
def test_43_10_integrate_refuses_booleans(x, y):
    with pytest.raises(core.ValidationError, match='Boolean'):
        core.integrate(x, y)


def test_43_10_integrate_still_takes_numbers():
    assert core.integrate([0, 1], [1.0, 2.0]).value == 1.5


# ---- #44 R44-16: the guards of the toolbox builder and of the recorded patches
sys.path.insert(0, str(ROOT / "tools"))
from build_toolbox import js_imports  # noqa: E402
from kpa_patch import patch_ids_py, unpatch_py  # noqa: E402


@pytest.mark.parametrize("src,want", [
    ("export {\nx\n} from 'a'", [1]), ("let a; import 'b'", [1]), ("import\n('a')", [1]),
    ("export * as ns from 'm'", [1]), ("a = b / 2; import('q')", [1]), ("const t = `${a}`;\nimport x from 'y'", [2]),
    ("// import('x')\nconst a = 1", []), ("/* export {a} from 'b' */", []), ("const s = \"import('x')\"", []),
    ("const t = `import ${x} from 'y'`", []), ("export { a, b }\nconst from = 1", []), ("x = import.meta.url", []),
    ("o.import('a')", []), ("const r = /import('a')/g", []), ("const o = { import: 1 }", []),
])
def test_r44_16_js_imports_is_token_aware(src, want):
    assert js_imports(src) == want


def test_r44_16_unpatch_restores_exactly():
    s = 'a\n    # KPA PATCH A {\n    new\n    # } KPA PATCH A was: ["    old1", "    old2"]\nb\n# KPA PATCH B {\n# } KPA PATCH B was: []\nc\n'
    assert unpatch_py(s) == "a\n    old1\n    old2\nb\nc\n" and patch_ids_py(s) == ["A", "B"]


@pytest.mark.parametrize("s,msg", [
    ('# KPA PATCH A {\nbad\n# } KPA PATCH X was: []\nkeep\n# KPA PATCH A {\n# } KPA PATCH A was: ["a"]\n', "closes patch A"),
    ('# KPA PATCH A {\n# KPA PATCH B {\n# } KPA PATCH B was: []\n# } KPA PATCH A was: []\n', "inside patch A"),
    ('# KPA PATCH A {\n# } KPA PATCH A was: []\n# KPA PATCH A {\n# } KPA PATCH A was: []\n', "twice"),
    ('x\n# KPA PATCH A {\nnew\n', "not closed"),
    ('# } KPA PATCH A was: []\n', "none is open"),
    ('# KPA PATCH A {\n# } KPA PATCH A was: [1]\n', "list of lines"),
    ('# KPA PATCH A\n', "malformed"),
])
def test_r44_16_unpatch_fails_closed(s, msg):
    """the reviewer's case silently dropped 'keep'; nested A/B exposed only A"""
    with pytest.raises(ValueError, match=msg):
        unpatch_py(s)
