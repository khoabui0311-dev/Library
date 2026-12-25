"""3D strip on two pads (the 'plane' example), linear response. usage: strip.py nx-scale steps"""
import sys, time
import numpy as np
from pzref import *
from disc import BASE, CASES
def run(n, m, q=1e4, Lx=20e-3, W=5e-3, H=1e-3, a=1.5e-3, x0=7e-3, pad=3e-3, ramp=.3, hold=60.):
    P = {**BASE, **CASES['charged'], 'axi': False}
    c = lambda k: max(1, int(round(k*n)))
    x = graded([(0, pad, 'r'), (pad, x0-a, 'l'), (x0-a, x0+a, 'b'), (x0+a, Lx-pad, 'l'), (Lx-pad, Lx, 'l')], [c(1.5), c(2), c(6), c(4), c(1.5)], 3)
    y = graded([(0, a, 'r'), (a, W/2, 'b')], [c(3), c(2)], 2); z = graded([(0, H, 'r')], [c(3)], 5)
    pb = Problem([x, y, z], P); X, Y, Z = [g.ravel() for g in pb.S2.grid]; i = np.arange(pb.S2.n)
    fix = np.unique(np.r_[i[Z == 0]*3, i[Z == 0]*3+1, i[Z == 0]*3+2, i[Y == 0]*3+1])
    x1, y1, z1 = [g.ravel() for g in pb.S1.grid]; ind = (x1-x0)**2+y1**2 <= a*a*(1+1e-9)
    dr = np.where(((z1 == H) & ~ind) | (y1 == W/2) | (x1 == 0) | (x1 == Lx))[0]
    right, _ = pb.face(1, 2, 0, lambda X, Y, Z: (X > Lx-pad)*1.); left, _ = pb.face(1, 2, 0, lambda X, Y, Z: (X < pad)*1.)
    _, F_ = pb.face(2, 2, 1, lambda X, Y, Z: ((X-x0)**2+Y**2 <= a*a)*1., sub=6)
    t, V, um = pb.solve(fix, dr, -F_, right, left, ramp_hold(ramp, hold, m, 5, 8), lambda t: q*min(1, t/ramp))
    g = lambda T: V[np.argmin(abs(t-T))]*1e3
    return pb.nu_+pb.n1, g(ramp), g(ramp+hold), um[-1]
if __name__ == '__main__':
    t0 = time.time(); print('strip', sys.argv[1:], *run(float(sys.argv[1]), int(sys.argv[2])), round(time.time()-t0, 1), flush=True)
