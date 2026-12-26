"""1D layer, confined, drained at the top electrode (or, wall='bottom', at the other one). usage: layer.py case cells steps"""
import sys
import numpy as np
from pzref import *
from disc import BASE, CASES
def run(case, n, m, q=1e4, L=1e-3, ramp=.3, hold=60., over={}, wall='top'):
    P = {**BASE, **CASES[case], 'axi': False, **over}; z = graded([(0, L, 'b')], [n], 40)
    pb = Problem([z], P); Z = pb.S2.grid[0].ravel()
    top, _ = pb.face(1, 0, 1); bot, _ = pb.face(1, 0, 0); _, F_ = pb.face(2, 0, 1)
    t, V, um = pb.solve(np.where(Z == 0)[0], np.where(pb.S1.grid[0].ravel() == (L if wall == 'top' else 0))[0], -F_, top, bot, ramp_hold(ramp, hold, m, 8, 11), lambda t: q*min(1, t/ramp))
    g = lambda T: V[np.argmin(abs(t-T))]*1e3
    return g(ramp), g(ramp+hold), um[-1]
if __name__ == '__main__':
    for c in ('charged', 'neutral', 'eutecto'):
        for n, m in ((100, 8), (200, 8), (200, 32), (400, 64)): print('layer', c, n, m, *run(c, n, m), flush=True)
