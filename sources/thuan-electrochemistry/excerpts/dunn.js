// Reference excerpt: electrochemical-analysis V3.html; Dunn.
function linfit(xs, ys) {
    const n = xs.length;
    if (n < 2) return null;
    let sx = 0, sy = 0;
    for (let i = 0; i < n; i++) { sx += xs[i]; sy += ys[i]; }
    const mx = sx / n, my = sy / n;
    let sxx = 0, sxy = 0, syy = 0;
    for (let i = 0; i < n; i++) { const dx = xs[i] - mx, dy = ys[i] - my; sxx += dx * dx; sxy += dx * dy; syy += dy * dy; }
    if (!(sxx > 0)) return null;
    const m = sxy / sxx, c = my - m * mx;
    let ssr = 0;
    for (let i = 0; i < n; i++) { const r = ys[i] - (m * xs[i] + c); ssr += r * r; }
    const r2 = syy > 0 ? 1 - ssr / syy : (ssr < 1e-30 ? 1 : 0);
    return { m, c, r2, n };
}
function fitPoint(items, sel, branch, j) {
    const xs = [], ys = [];
    for (const k of sel) {
      const it = items[k], y = it[branch][j];
      if (!Number.isFinite(y)) continue;
      const sv = Math.sqrt(it.v);
      xs.push(sv); ys.push(y / sv);
    }
    const f = linfit(xs, ys);
    if (!f) return null;
    return { k1: f.m, k2: f.c, r2: f.r2, n: f.n };
}
function bValue(items, sel, branch, j) {
    const xs = [], ys = [];
    let sign = 0;
    for (const k of sel) {
      const y = items[k][branch][j];
      if (!Number.isFinite(y) || y === 0) return null;
      const s = Math.sign(y);
      if (sign && s !== sign) return null;
      sign = s;
      xs.push(Math.log10(items[k].v)); ys.push(Math.log10(Math.abs(y)));
    }
    const f = linfit(xs, ys);
    return f ? { b: f.m, r2: f.r2 } : null;
}
function trapz(E, f) {
    let s = 0;
    for (let j = 1; j < E.length; j++) {
      const a = f(j - 1), b = f(j);
      if (Number.isFinite(a) && Number.isFinite(b)) s += (a + b) / 2 * (E[j] - E[j - 1]);
    }
    return s;
}
function charges(grid, items, mode) {
    return items.map(it => {
      const ap = trapz(grid, j => it.pos[j]), an = trapz(grid, j => it.neg[j]);
      const area = mode === 'pos' ? Math.abs(ap) : mode === 'neg' ? Math.abs(an) : Math.abs(ap - an) / 2;
      return area / (it.v / 1000);
    });
}
function contributions(grid, items, fit) {
    return items.map(it => {
      const v = it.v, sv = Math.sqrt(v);
      const aExp = trapz(grid, j => it.pos[j] - it.neg[j]);
      const aSurf = trapz(grid, j => v * (fit.pos.k1[j] - fit.neg.k1[j]));
      const aDiff = trapz(grid, j => sv * (fit.pos.k2[j] - fit.neg.k2[j]));
      const surf = aExp !== 0 ? 100 * aSurf / aExp : NaN;
      return { v, aExp, aSurf, aDiff, surf, diff: 100 - surf, diffFit: aExp !== 0 ? 100 * aDiff / aExp : NaN };
    });
}
