"""Independent KPA seed tests; no upstream runtime dependency."""
import importlib.util
import sys
from pathlib import Path
import numpy as np
import pytest
spec = importlib.util.spec_from_file_location('kpa_electrochemistry_core', Path(__file__).resolve().parents[1] / 'components/electrochemistry/core.py')
core = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = core
spec.loader.exec_module(core)


def test_decimal():
    assert core.parse_number('0,001', decimal=',') == .001
    with pytest.raises(core.ValidationError): core.parse_number('0,001', decimal='.')

@pytest.mark.parametrize('bad', ['NaN', 'inf', '1,234.5', '2 V', True])
def test_bad_number(bad):
    with pytest.raises(core.ValidationError): core.parse_number(bad, decimal='.')


def test_csv_multiline_and_duplicates():
    t = core.read_table('A,A,A_2\n1,2,"first\nsecond"', delimiter=',')
    assert len({c['id'] for c in t['columns']}) == 3
    assert t['rows'][0][2] == 'first\nsecond'


def test_numeric_headers():
    t = core.read_table('Potential,10,20,50\n0.1,1,2,3', delimiter=',')
    assert t['columns'][1]['label'] == '10'


def test_integration():
    assert core.integrate([0,1,2], [0,1,2]).value == 2
    with pytest.raises(core.ValidationError): core.integrate([0,1,2,3,4], [1,1,np.nan,1,1])
    r = core.integrate([0,1,2,3,4], [1,1,np.nan,1,1], allow_partial=True)
    assert r.coverage == .5 and r.value == 2


@pytest.mark.parametrize('x', [[0,1,1], [0,2,1]])
def test_invalid_coordinates(x):
    with pytest.raises(core.ValidationError): core.integrate(x, [1,2,3])


def test_power():
    assert core.integrate_power([0,1], [1,3], [2,1]) == pytest.approx(17/6)


def test_conductivity():
    assert core.conductivity(100, geometry='through', thickness_um=100, area_cm2=1) == pytest.approx(1e-4)
    assert core.conductivity(100, geometry='in-plane', thickness_um=100, gap_cm=1, width_cm=1) == pytest.approx(1)
    with pytest.raises(core.ValidationError): core.conductivity(100, geometry='through', thickness_um=100)


def test_covariance():
    assert core.propagate_sum([[25,-20],[-20,25]]) == pytest.approx(np.sqrt(10))
    with pytest.raises(core.ValidationError): core.propagate_sum([[25,np.nan],[np.nan,25]])
    with pytest.raises(core.ValidationError): core.propagate_sum([[1,2],[2,1]])


def test_dunn():
    v = np.array([.005,.01,.02,.05,.1]); i = 2*v+3*np.sqrt(v)
    r = core.dunn_point(v,i)
    assert r['k1'] == pytest.approx(2) and r['k2'] == pytest.approx(3)
    assert core.dunn_point(v,-4*v-5*np.sqrt(v))['k1'] == pytest.approx(-4)
    with pytest.raises(core.ValidationError): core.dunn_point(v,[np.nan,np.nan,np.nan,1,2])
    with pytest.raises(core.ValidationError): core.dunn_point([0,.01,.02],[1,2,3])


def test_arrhenius():
    t = np.arange(293.15,354,10); s = 10*np.exp(-40000/(8.314462618*t))
    assert core.arrhenius(t,s)['Ea_J_mol'] == pytest.approx(40000)


def test_rc():
    f = 1/(2*np.pi*100*1e-4)
    z = core.rc_impedance([f,2*f],5,100,1e-4)
    assert z[0] == pytest.approx(55-50j)
    with pytest.raises(core.ValidationError): core.rc_impedance([0,1],5,100,1e-4)


def test_hydrogen():
    assert core.hydrogen_energy(2,1) == pytest.approx(53.1807074054)
    for fe in [0,1.2]:
        with pytest.raises(core.ValidationError): core.hydrogen_energy(2,fe)
