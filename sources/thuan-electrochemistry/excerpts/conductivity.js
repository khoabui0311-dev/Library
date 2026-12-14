// Reference excerpt: electrochemical-analysis V3.html; Memb.sigma, geoRel.
function sigma(R, g) {
    if (!(R > 0) || !g) return NaN;
    if (g.kind === 'in') return g.gap > 0 && g.width > 0 && g.thick > 0 ? g.gap / (R * g.width * g.thick * 1e-4) : NaN;
    return g.thick > 0 && g.area > 0 ? g.thick * 1e-4 / (R * g.area) : NaN;
}
function geoRel(g) {
    const p = v => (v > 0 ? v / 100 : 0);
    return g.kind === 'in' ? Math.hypot(p(g.dGap), p(g.dWidth), p(g.dThick)) : Math.hypot(p(g.dThick), p(g.dArea));
}
