"""The independent solver of research/pzsim-qualification (test data for tests/pzsim-analysis.test.mjs): closed forms, and the stored numbers."""
import json
import pathlib
import sys

import numpy as np
import pytest

HERE = pathlib.Path(__file__).parent.parent/'research'/'pzsim-qualification'
sys.path.insert(0, str(HERE))
import disc  # noqa: E402
import layer  # noqa: E402

REF = json.loads((HERE/'reference.json').read_text())
HA = 1e5*.7/(1.3*.4)                                     # E (1 - nu)/((1 + nu)(1 - 2 nu))
VT = 8.314462618*298.15/96485.33212


def odd(T, f, n=400):
    a = (2*np.arange(n)+1)*np.pi/2
    return np.sum(f(a)*np.exp(-a*a*T))


def ramped(g, cv, t, ramp=.3, L=1e-3, n=200):
    """mean of g(cv age/L2) over the ages of a ramped load"""
    return np.mean([g(cv*(t-ramp*(j+.5)/n)/L**2) for j in range(n)])


def test_settlement_is_terzaghi():
    um = layer.run('charged', 200, 32)[2]
    U = ramped(lambda T: 1-odd(T, lambda a: 2/a**2), 1e-15/.05*HA, 60.3)
    assert -um == pytest.approx(1e4*1e-3/HA*U, rel=2e-3)


def test_streaming_potential_of_a_fixed_charge_gel():
    """h = 1, no barodiffusion: V = RT/F (c+ - c-) k p_bottom/(phi0 (D+ c+ + D- c-)). The salt and fixed charge moved at the
    drained wall add shares that fall as 1/k (fixed charge) and 1/sqrt(k) (salt), so this is the limit of a high k."""
    rest = []
    for k in (1e-15/.05, 1e-14/.05, 1e-13/.05):
        ramp = layer.run('charged', 200, 32, hold=.3, over={'baro': False, 'k': k})[0]
        pb = ramped(lambda T: odd(T, lambda a: 2/a*np.sin(a)), k*HA, .3)
        rest.append(abs(ramp)/(1e3*VT*300*k*1e4*pb/(.7*(20e-12*1300+10e-12*1000)))-1)
    a, b, c = np.abs(rest)
    assert c < 2.5e-3 and 10**.5 < a/b < 10 and b > c, rest


def test_capacitance_that_follows_the_pressure_needs_a_closed_wall():
    """p = 0 where the liquid leaves, so kC does nothing there; at a closed wall p is the load during a short ramp and
    V = -U0 kC q, less what leaks through the interface (r_p C = 2 s, ramp 0.3 s: factor (1-exp(-x))/x)"""
    on, off = (layer.run('eutecto', 200, 8, over=o) for o in ({}, {'kC': 0.}))
    assert on[0] == pytest.approx(off[0], rel=1e-9) and on[1] == pytest.approx(off[1], rel=1e-9)
    shut, none = (layer.run('eutecto', 200, 8, over=o, wall='bottom')[0] for o in ({}, {'kC': 0.}))
    assert shut-none == pytest.approx(.15*.05e-5*1e4*1e3*(1-np.exp(-.15))/.15, rel=5e-3)


def test_potential_that_follows_the_pressure_needs_a_closed_wall():
    """the same for s_p = 100 mV/MPa behind a leak: nothing at an open wall; at a closed one V -> s_p q = 1 mV with the time
    constant r_p C = 2 s, whatever the liquid does elsewhere"""
    on, off = (layer.run('eutecto', 200, 8, over={'kC': 0., 'sp': s}) for s in (1e-7, 0.))
    assert on[0] == pytest.approx(off[0], rel=1e-9) and on[1] == pytest.approx(off[1], rel=1e-9)
    shut, none = (layer.run('eutecto', 200, 32, over={'kC': 0., 'sp': s}, wall='bottom') for s in (1e-7, 0.))
    assert shut[0]-none[0] == pytest.approx(1-(1-np.exp(-.15))/.15, rel=0.02) and shut[1]-none[1] == pytest.approx(1, rel=1e-6)


@pytest.mark.parametrize('case', ['charged', 'neutral', 'eutecto'])
def test_layer_reproduces_the_stored_values(case):
    r = layer.run(case, 200, 32)
    assert r[0] == pytest.approx(REF['layer'][case]['ramp'], rel=5e-3)
    assert r[1] == pytest.approx(REF['layer'][case]['hold'], rel=1e-3)


@pytest.mark.parametrize('case', ['charged', 'neutral', 'eutecto'])
def test_disc_reproduces_the_stored_values(case):
    r = disc.run(case, 1, 32)
    assert r['ramp'] == pytest.approx(REF['disc'][case]['ramp'], rel=0.01)
    assert r['hold'] == pytest.approx(REF['disc'][case]['hold'], rel=0.02)
