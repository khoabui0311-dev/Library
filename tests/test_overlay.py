import importlib.util
from pathlib import Path
import numpy as np
import matplotlib as mpl
import pytest
spec = importlib.util.spec_from_file_location('kpa_overlay', Path(__file__).resolve().parents[1] / 'components/plotting/overlay.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_order_and_nan_gap(tmp_path):
    x, y = [0,1,0,-1,0], [0,1,np.nan,-1,0]
    before = mpl.rcParams['svg.fonttype']
    out, fig, ax = mod.overlay([{'x':x, 'y':y, 'label':'CV'}], xlabel='Potential (V)', ylabel='Current (A)', output=tmp_path/'cv.svg')
    assert np.array_equal(ax.lines[0].get_xdata(), x)
    assert np.array_equal(ax.lines[0].get_ydata(), y, equal_nan=True)
    assert '<text' in out.read_text() and mpl.rcParams['svg.fonttype'] == before


def test_invalid_inputs(tmp_path):
    kw = dict(xlabel='X', ylabel='Y', output=tmp_path/'x.svg')
    with pytest.raises(ValueError): mod.overlay([], **kw)
    with pytest.raises(ValueError): mod.overlay([{'x':[0,1], 'y':[0], 'label':'a'}], **kw)
    with pytest.raises(ValueError): mod.overlay([{'x':[0,1], 'y':[0,np.inf], 'label':'a'}], **kw)


def test_non_numeric_refused(tmp_path):
    """QA-25-02: Booleans and numeric strings are not coerced to numbers."""
    kw = dict(xlabel='X', ylabel='Y', output=tmp_path/'x.svg')
    for bad in ([True, False], ['0', '1'], [1+0j, 2+0j], np.array([True, False]), [0, '1'], [0, True]):
        with pytest.raises(ValueError, match='real numbers'):
            mod.overlay([{'x': bad, 'y': [0, 1], 'label': 'a'}], **kw)
        with pytest.raises(ValueError, match='real numbers'):
            mod.overlay([{'x': [0, 1], 'y': bad, 'label': 'a'}], **kw)
    out, fig, ax = mod.overlay([{'x': [0, 1, 2], 'y': [0, None, np.int64(2)], 'label': 'a'}], **kw)
    assert np.array_equal(ax.lines[0].get_ydata(), [0, np.nan, 2], equal_nan=True)
