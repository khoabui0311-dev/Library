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
