import ast
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

from kpa_lce._library import PINS, identity
from kpa_lce.contract import cross_section, gauge_length
from kpa_lce.quantities import LCEError, result, unit_rule
from helpers import no, track, val

ROOT = Path(__file__).resolve().parents[1]


def test_reference_is_independent_and_current():
    path = ROOT/'reference'/'analytic_reference.py'
    names = {a.name.split('.')[0] for n in ast.walk(ast.parse(path.read_text(encoding='utf-8'))) if isinstance(n, ast.Import) for a in n.names} | \
            {n.module.split('.')[0] for n in ast.walk(ast.parse(path.read_text(encoding='utf-8'))) if isinstance(n, ast.ImportFrom)}
    assert names <= {'json', 'math', 'sys', 'fractions', 'pathlib'}
    printed = subprocess.run([sys.executable, '-X', 'utf8', '-I', str(path)], capture_output=True, text=True, encoding='utf-8', check=True).stdout
    assert json.loads(printed) == json.loads((ROOT/'reference'/'expected.json').read_text(encoding='utf-8'))


def test_library_tools_are_the_pinned_ones():
    assert all(v['matches_pin'] for v in identity().values()) and len(identity()) == len(PINS['tools'])


@pytest.mark.parametrize('q,unit', [('force', 'kg'), ('force', 'g'), ('stress', 'mPa'), ('stress', 'psi'), ('temperature', 'F'),
                                    ('time', 'm'), ('length', 'inch'), ('strain', ''), ('voltage', None)])
def test_wrong_or_ambiguous_units_refused(q, unit):
    with pytest.raises(LCEError):
        unit_rule(q, unit)


def test_unit_conversion():
    t = track(units=dict(time='min', temperature='K', length='um', force='mN', stress='kPa'), time=[1], temperature=[373.15],
              length=[2500], force=[50], stress=[1500])
    assert [float(t.data[k][0]) for k in ('time', 'temperature', 'length', 'force', 'stress')] == pytest.approx([60, 100, 2.5, .05, 1.5])


@pytest.mark.parametrize('bad', [math.nan, math.inf, -math.inf, True, '3', 1j])
def test_nonfinite_and_nonnumeric_cells_refused(bad):
    with pytest.raises(LCEError):
        track(temperature=[30, bad])


@pytest.mark.parametrize('bad', [math.nan, math.inf, None, True])
def test_nonfinite_can_never_be_a_result(bad):
    with pytest.raises(LCEError):
        result(bad, 'mm', 'x')


def test_missing_and_masked_rows_stay_visible():
    t = track({'r3': 'spike'}, temperature=[30, None, 50], time=[0, 0, 1])
    assert t.missing['temperature'] == 1 and t.excluded == {'r3': 'spike'} and len(t) == 3
    assert any('empty' in w for w in t.warnings) and any('repeated time' in w for w in t.warnings)
    with pytest.raises(LCEError, match='reason'):
        track({'r1': ''}, temperature=[1])


def test_length_must_be_absolute():
    with pytest.raises(LCEError, match='displacement'):
        track(length=[0.0, 1.0])
    with pytest.raises(LCEError, match='absolute zero'):
        track(units={'temperature': 'K'}, temperature=[-5])


def test_gauge_length_sources_agree():
    want = [20.0, 15.0]
    specs = [({'length': want}, {'source': 'length'}),
             ({'displacement': [0, -5]}, {'source': 'displacement', 'zero_length_mm': 20, 'positive': 'elongation'}),
             ({'displacement': [0, 5]}, {'source': 'displacement', 'zero_length_mm': 20, 'positive': 'contraction'}),
             ({'strain': [0, -.25]}, {'source': 'strain', 'reference_length_mm': 20, 'measure': 'engineering', 'positive': 'elongation'}),
             ({'strain': [0, math.log(.75)]}, {'source': 'strain', 'reference_length_mm': 20, 'measure': 'true', 'positive': 'elongation'})]
    for cols, spec in specs:
        assert gauge_length(track(**cols), spec)[0].tolist() == pytest.approx(want)
    with pytest.raises(LCEError, match='missing positive'):
        gauge_length(track(displacement=[0]), {'source': 'displacement', 'zero_length_mm': 20})
    with pytest.raises(LCEError, match='not positive'):
        gauge_length(track(displacement=[25]), {'source': 'displacement', 'zero_length_mm': 20, 'positive': 'contraction'})


def test_geometry():
    no(cross_section(None), 'No specimen geometry')
    no(cross_section({'width_mm': 5}), 'both needed')
    assert val(cross_section({'diameter_mm': 2, 'configuration': 'initial'})) == pytest.approx(math.pi)
    for g in ({'width_mm': 5, 'thickness_mm': .4, 'area_mm2': 2, 'configuration': 'initial'}, {'width_mm': 5, 'thickness_mm': .4},
              {'width_mm': 0, 'thickness_mm': 1, 'configuration': 'initial'}, {'widht_mm': 5}):
        with pytest.raises(LCEError):
            cross_section(g)
