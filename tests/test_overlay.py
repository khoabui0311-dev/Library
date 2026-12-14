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
