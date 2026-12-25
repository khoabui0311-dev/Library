"""Independent reference for KPA-PZSIM-01: linear-response finite elements (Taylor-Hood Q2/Q1 poroelasticity, Q1 ions).

Shares no code, no discretisation and no time integrator with the JavaScript engine (Q1/Q1 stabilised elements +
finite volumes with Scharfetter-Gummel fluxes + superposition of a unit response). It solves the SAME model equations,
linearised for a small load, so it verifies the solution of the equations and says nothing on whether they describe a gel.

Unknowns: displacement u, liquid pressure p; then co-ion concentration change a (per c0), potential s (per RT/F) and the
potential V of the floating electrode.
  div(C:grad u) - grad p = 0 ;  div(u_t) = div(k grad p) ; w = -k grad p
  phi0 a_t + div(u_t) = -div N_co ;  div(z_co N_co + z_ct N_ct) = 0 ;  c_ct = c_co + cF phi0/phi
  N_i = h_i c_i w - phi0 D_i (grad c_i + z_i c_i grad s + c_i Om_i/RT grad p)
Electrodes: j = C dx/dt + C kC (x-U0) dp/dt + (x + Ec)/rp, x = s_wall - V_metal, half of j carried by each ion
(the engine's convention). Drained faces: neutral salt leaves, h_co c_co w.n for both ions.
"""
import itertools
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sla

F, RG = 96485.33212, 8.314462618
G3, W3 = np.polynomial.legendre.leggauss(3)


def lag(order, x):
    if order == 1:
        return np.array([(1-x)/2, (1+x)/2]), np.array([-.5+0*x, .5+0*x])
    return np.array([x*(x-1)/2, 1-x*x, x*(x+1)/2]), np.array([x-.5, -2*x, x+.5])


def graded(points, n, ratio):
    """edges over consecutive segments (a, b, side) with cells shrinking by `ratio` in total toward side 'l','r','b' or ''"""
    out = [points[0][0]]
    for (a, b, side), m in zip(points, n):
        if side == '':
            s = np.linspace(0, 1, m+1)
        elif side == 'b':
            h = (m+1)//2; g = np.geomspace(1, ratio, h); g = np.r_[g, g[::-1][(1 if m % 2 else 0):]]
            s = np.r_[0, np.cumsum(g)]/g.sum()
        else:
            g = np.geomspace(1, ratio, m); g = g if side == 'l' else g[::-1]
            s = np.r_[0, np.cumsum(g)]/g.sum()
        out += list(a+(b-a)*s[1:-1])+[b]                 # the end exactly: boundary nodes are found by equality
    return np.array(out)


class Space:
    """tensor-product nodes of order 1 or 2 on given edges"""
    def __init__(self, edges, order):
        self.o = order
        self.x = [e if order == 1 else np.sort(np.r_[e, (e[1:]+e[:-1])/2]) for e in edges]
        self.shape = tuple(len(x) for x in self.x); self.n = int(np.prod(self.shape))
        self.grid = np.meshgrid(*self.x, indexing='ij')
        ne = [len(e)-1 for e in edges]
        loc = list(itertools.product(*[range(order+1)]*len(edges)))
        E = np.array(list(itertools.product(*[range(k) for k in ne])))
        self.conn = np.stack([np.ravel_multi_index(tuple((E*order+np.array(l)).T), self.shape) for l in loc], 1)
        self.loc = loc


class Problem:
    def __init__(self, edges, P):
        """edges: per axis; the LAST axis is the thickness z. P: SI parameters (see the runners below)"""
        self.P, self.d, self.edges = P, len(edges), edges
        self.axi = P.get('axi', False)
        self.S2, self.S1 = Space(edges, 2), Space(edges, 1)
        d = self.d
        E = np.array(list(itertools.product(*[range(len(e)-1) for e in edges])))
        lo = np.stack([edges[a][E[:, a]] for a in range(d)], 1); h = np.stack([np.diff(edges[a])[E[:, a]] for a in range(d)], 1)
        self.E, self.lo, self.h = E, lo, h
        ne = len(E); d_u = d
        n1, n2 = self.S1.n, self.S2.n
        L1, L2 = len(self.S1.loc), len(self.S2.loc)
        lam = P['E']*P['nu']/((1+P['nu'])*(1-2*P['nu'])); mu = P['E']/(2*(1+P['nu']))
        self.HA = lam+2*mu
        Kuu = np.zeros((ne, L2*d_u, L2*d_u)); Gup = np.zeros((ne, L2*d_u, L1)); Lap = np.zeros((ne, L1, L1)); Mas = np.zeros((ne, L1, L1)); Div = np.zeros((ne, L1, L2*d_u))
        for q in itertools.product(range(3), repeat=d):
            xi = [G3[i] for i in q]; w = np.prod([W3[i] for i in q])*np.prod(h, 1)/2**d
            if self.axi:
                r = lo[:, 0]+(1+xi[0])/2*h[:, 0]; w = w*r
            def shp(order, locs):
                b = [lag(order, x) for x in xi]
                N = np.array([np.prod([b[a][0][l[a]] for a in range(d)]) for l in locs])
                D = np.array([[np.prod([b[c][1 if c == a else 0][l[c]] for c in range(d)]) for a in range(d)] for l in locs])
                return N, D[None]*(2/h)[:, None, :]            # ne, L, d
            N1, D1 = shp(1, self.S1.loc); N2, D2 = shp(2, self.S2.loc)
            dv = np.zeros((ne, L2, d_u))                         # divergence operator
            dv += D2
            if self.axi:
                dv[:, :, 0] += N2[None]/r[:, None]
            dvf = dv.reshape(ne, -1)
            gg = np.einsum('eia,eja->eij', D2, D2)
            K = lam*np.einsum('ei,ej->eij', dvf, dvf)
            for a in range(d_u):
                for b in range(d_u):
                    blk = mu*np.einsum('ei,ej->eij', D2[:, :, b], D2[:, :, a])
                    if a == b:
                        blk = blk+mu*gg
                        if self.axi and a == 0:
                            blk = blk+2*mu*np.einsum('i,j->ij', N2, N2)[None]/r[:, None, None]**2
                    K[:, a::d_u, b::d_u] += blk
            Kuu += K*w[:, None, None]
            Gup += np.einsum('ei,j,e->eij', dvf, N1, w)
            Lap += np.einsum('eia,eja,e->eij', D1, D1, w)
            Mas += np.einsum('i,j,e->eij', N1, N1, w)
        cu = (self.S2.conn[:, :, None]*d_u+np.arange(d_u)).reshape(ne, -1); c1 = self.S1.conn
        def asm(M, r, c, shape):
            R = np.repeat(r[:, :, None], c.shape[1], 2); C = np.repeat(c[:, None, :], r.shape[1], 1)
            return sp.csr_matrix((M.ravel(), (R.ravel(), C.ravel())), shape=shape)
        nu_ = n2*d_u
        self.K, self.G = asm(Kuu, cu, cu, (nu_, nu_)), asm(Gup, cu, c1, (nu_, n1))
        self.L, self.M = asm(Lap, c1, c1, (n1, n1)), asm(Mas, c1, c1, (n1, n1))
        self.nu_, self.n1 = nu_, n1

    def face(self, order, axis, end, where=None, sub=1):
        """boundary mass matrix (Q1) or load vector (order 2) over a face, weight where(x)"""
        d, S = self.d, self.S1 if order == 1 else self.S2
        sel = self.E[:, axis] == (0 if end == 0 else len(self.edges[axis])-2)
        xi_a = -1. if end == 0 else 1.; others = [a for a in range(d) if a != axis]
        conn, lo, h = S.conn[sel], self.lo[sel], self.h[sel]
        L = len(S.loc); M = np.zeros((len(conn), L, L)); V = np.zeros((len(conn), L))
        pts = [((2*k+1+g)/sub-1, w/sub) for k in range(sub) for g, w in zip(G3, W3)]
        for q in itertools.product(pts, repeat=len(others)):
            xi = np.zeros(d); xi[axis] = xi_a; w = np.ones(len(conn))
            for a, (g, wg) in zip(others, q):
                xi[a] = g; w = w*wg*h[:, a]/2
            X = [lo[:, a]+(1+xi[a])/2*h[:, a] for a in range(d)]
            if self.axi:
                w = w*X[0]
            if where is not None:
                w = w*where(*X)
            N = np.array([np.prod([lag(S.o, xi[a])[0][l[a]] for a in range(d)]) for l in S.loc])
            M += np.einsum('i,j,e->eij', N, N, w); V += np.einsum('i,e->ei', N, w)
        vec = np.zeros(S.n); np.add.at(vec, conn.ravel(), V.ravel())
        R = np.repeat(conn[:, :, None], L, 2); C = np.repeat(conn[:, None, :], L, 1)
        return sp.csr_matrix((M.ravel(), (R.ravel(), C.ravel())), shape=(S.n, S.n)), vec

    def solve(self, fixu, drained, Fz, Mt, Mb, blocks, load):
        """fixu: fixed displacement dofs; drained: Q1 nodes with p = 0; Fz: load vector per Pa on dof u_z (Q2 nodes);
        Mt, Mb: boundary mass matrices of the floating and the reference electrode; blocks: [(dt, steps)...];
        load(t) in Pa. Backward Euler -> t, V, um, and the last fields."""
        P, d, n1, nu_ = self.P, self.d, self.n1, self.nu_
        VT = RG*P['T']/F; RT = RG*P['T']
        zco = 1 if P['zF'] > 0 else -1; zct = -zco
        cF = P['cF']/P['c0']; a0 = 1.; b0 = 1.+cF
        ion = lambda z: (P['Dp'], P['Op'] if P['baro'] else 0, P['hp']) if z > 0 else (P['Dm'], P['Om'] if P['baro'] else 0, P['hm'])
        (Dc, Oc, hc), (Dt, Ot, ht) = ion(zco), ion(zct); f0 = P['phi0']; k = P['k']
        fl = np.zeros(nu_); fl[np.arange(self.S2.n)*d+d-1] = Fz
        fu = np.zeros(nu_, bool); fu[fixu] = True; fp = np.zeros(n1, bool); fp[drained] = True
        frm = np.r_[~fu, ~fp]; Zu = sp.csr_matrix((nu_, n1))
        Me = Mt+Mb; one = np.ones(n1); jn = 1/(F*P['c0'])
        C, ir = P['Cdl'], (1/P['rp'] if np.isfinite(P['rp']) else 0.)
        # E_c = sc log10(c/c_rest) + sp p ; ion the electrode follows
        sc = P.get('sc', 0)/np.log(10); sel_co = (P.get('scIon', '-') == '+') == (zco > 0)
        sp_, kC, U0 = P.get('sp', 0), P.get('kC', 0), P.get('U0', 0)
        Mp = Mt if P.get('pSide') == 'top' else Me                           # where the pressure acts on the electrode
        x_u, x_p, eps = np.zeros(nu_), np.zeros(n1), np.zeros(n1)
        a, s, V, dphi = np.zeros(n1), np.zeros(n1), 0., np.zeros(n1)
        T, Vs, Um, Cs = [0.], [0.], [0.], [0.]
        t = 0.; At = Mt.sum()
        # projection of div u on Q1 (cct follows the liquid fraction: c_ct = a + cF(1 - eps/phi0))
        Mlu = sla.splu(self.M.tocsc()); Lh = k/self.HA*1.0
        for dt, steps in blocks:
            A = sp.bmat([[self.K, -self.G], [self.G.T, dt*k*self.L]], format='csr')
            sc_u, sc_p = 1/np.sqrt(self.HA), np.sqrt(self.HA)
            Dg = sp.diags(np.r_[np.full(nu_, sc_u), np.full(n1, sc_p)])
            Af = (Dg@A@Dg)[frm][:, frm].tocsc(); lu = sla.splu(Af, permc_spec='MMD_AT_PLUS_A', diag_pivot_thresh=0., options=dict(SymmetricMode=True))
            # ions: unknown (a, s, V) ; rows co-ion balance, current balance, total current of the top electrode
            Lm = self.L; ed = C/dt+ir
            Jcs = lambda Mq: jn*VT*ed*Mq                                       # d j / d s_wall
            Jca = lambda Mq: jn*ir*sc*Mq/(a0 if sel_co else b0)               # d j / d a
            R11 = f0*self.M/dt+f0*Dc*Lm+zco/2*Jca(Me); R12 = f0*Dc*zco*a0*Lm+zco/2*Jcs(Me); v1 = -zco/2*(Jcs(Mt)@one)
            R21 = f0*(zco*Dc+zct*Dt)*Lm+Jca(Me); R22 = f0*(Dc*a0+Dt*b0)*Lm+Jcs(Me); v2 = -(Jcs(Mt)@one)
            r31 = one@Jca(Mt); r32 = one@Jcs(Mt); r33 = -jn*VT*ed*At
            S_ = sp.bmat([[R11, R12, v1[:, None]], [R21, R22, v2[:, None]], [sp.csr_matrix(r31), sp.csr_matrix(r32), sp.csr_matrix([[r33]])]], format='csr')
            rs = 1/np.abs(S_).max(axis=1).toarray().ravel(); Slu = sla.splu((sp.diags(rs)@S_).tocsc())
            for _ in range(steps):
                t += dt; q = load(t)
                rhs = np.r_[fl*q, self.G.T@x_u]
                bq = (Dg.diagonal()*rhs)[frm]; y0 = lu.solve(bq); y0 += lu.solve(bq-Af@y0); y = Dg.diagonal()[frm]*y0; full = np.zeros(nu_+n1); full[frm] = y
                nu, np_ = full[:nu_], full[nu_:]
                de = self.G.T@(nu-x_u)/dt                                       # (div u_t, v)
                wn = -(de+k*(self.L@np_))                                       # boundary flux of the liquid, consistent
                eps_n = Mlu.solve(self.G.T@nu); dct = -cF*eps_n/f0              # change of c_ct from the fixed charge
                gp = self.L@np_                                                 # (grad p, grad v)
                # known parts of (N, grad v) moved to the right
                Nco = -k*hc*a0*gp-f0*Dc*a0*Oc/RT*gp
                Nct = -k*ht*b0*gp-f0*Dt*b0*Ot/RT*gp-f0*Dt*(self.L@dct)
                dp = (np_-x_p)/dt
                xo = lambda Mq: Mq@(s*VT)-(Mt@one)*V if Mq is Me else Mt@(s*VT)-(Mt@one)*V
                ecn = 0 if sel_co else dct
                jk = lambda Mq, Mpr: jn*(-C/dt*xo(Mq)-C*kC*U0*(Mpr@dp)+ir*(sp_*(Mpr@np_)+(sc/(a0 if sel_co else b0))*(Mq@(ecn*one))))
                je, jt = jk(Me, Mp), jk(Mt, Mt)
                b1 = f0*(self.M@a)/dt-a0*de+Nco-hc*a0*wn-zco/2*je
                b2 = zco*Nco+zct*Nct-je
                b3 = -one@jt
                z = Slu.solve(rs*np.r_[b1, b2, b3])
                a, s, V = z[:n1], z[n1:2*n1], z[-1]*VT
                s = s
                x_u, x_p = nu, np_
                T.append(t); Vs.append(V); Um.append(fl@x_u/fl.sum())
        self.last = dict(p=x_p, a=a, s=s, u=x_u, eps=eps_n)
        return np.array(T), np.array(Vs), np.array(Um)


def ramp_hold(ramp, hold, m, lev_r=6, lev_h=9):
    """time blocks, steps doubling from a fine start at every corner of the load; m steps per block"""
    b = []
    for D, L in ((ramp, lev_r), (hold, lev_h)):
        dt = D/(m*(2**L-1)); b += [(dt*2**i, m) for i in range(L)]
    return b
