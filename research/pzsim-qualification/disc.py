"""2D disc: neutral/charged/eutecto examples, end of ramp and hold. usage: disc.py case level"""
import sys, json, time
import numpy as np
from pzref import *
CASES = {'neutral': {}, 'charged': dict(cF=300., zF=-1, Op=150e-6, Om=150e-6, hm=1., k=1e-15/.05),
 'eutecto': dict(c0=3e3, phi0=.8, Dp=5e-12, Dm=15e-12, Op=120e-6, Om=25e-6, hm=1., E=50e3, k=1e-16/.4, Cdl=.2, rp=10., sc=-.118, kC=.05e-5, U0=-.15, pSide='top')}
BASE = dict(axi=True, E=1e5, nu=.3, k=1e-16/.05, c0=1e3, cF=0., zF=0, Dp=20e-12, Dm=10e-12, Op=200e-6, Om=150e-6, hp=1., hm=.95, phi0=.7, T=298.15, Cdl=.1, rp=100., U0=-.1, baro=True)
def run(case, lvl, m, q=1e4, R=5e-3, L=1e-3, a=2e-3, ramp=.3, hold=60., over={}):
    P = {**BASE, **CASES[case], **over}
    n = 2**lvl
    r = graded([(0, a, 'r'), (a, R, 'b')], [4*n, 6*n], 25) if a < R else graded([(0, R, 'r')], [8*n], 40)
    z = graded([(0, L, 'b')], [4*n], 25)
    pb = Problem([r, z], P); X, Z = pb.S2.grid; i = np.arange(pb.S2.n)
    fr = (X.ravel() == 0) | ((Z.ravel() == 0)); fz = Z.ravel() == 0
    fix = np.r_[i[fr]*2, i[fz]*2+1]
    x1 = pb.S1.grid[0].ravel(); dr = np.where(x1 == R)[0]
    top, _ = pb.face(1, 1, 1); bot, _ = pb.face(1, 1, 0)
    _, F_ = pb.face(2, 1, 1, lambda rr, zz: (rr < a).astype(float))
    t, V, um = pb.solve(fix, dr, -F_, top, bot, ramp_hold(ramp, hold, m), lambda t: q*min(1, t/ramp))
    g = lambda T: V[np.argmin(abs(t-T))]
    return dict(ramp=g(ramp)*1e3, hold=g(ramp+hold)*1e3, um=um[-1], t=t, V=V)
if __name__ == '__main__':
    case, lvl = sys.argv[1], int(sys.argv[2])
    for m in ([int(x) for x in sys.argv[3:]] or [8]):
        t0 = time.time(); r = run(case, lvl, m); print(case, lvl, m, r['ramp'], r['hold'], r['um'], round(time.time()-t0, 1), flush=True)
