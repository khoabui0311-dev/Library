// Reference excerpt: electrochemical-analysis V3.html; Dunn.
function segments(E) {
    const n = E.length;
    let lo = Infinity, hi = -Infinity;
    for (const e of E) { if (e < lo) lo = e; if (e > hi) hi = e; }
    const tol = Math.max((hi - lo) * 0.02, 1e-12);
    const turns = [0];
    let dir = 0, ext = 0;
    for (let i = 1; i < n; i++) {
      if (dir === 0) {
        if (E[i] - E[0] > tol) { dir = 1; ext = i; } else if (E[0] - E[i] > tol) { dir = -1; ext = i; }
        continue;
      }
      if (dir === 1) {
        if (E[i] >= E[ext]) ext = i;
        else if (E[ext] - E[i] > tol) { turns.push(ext); dir = -1; ext = i; }
      } else {
        if (E[i] <= E[ext]) ext = i;
        else if (E[i] - E[ext] > tol) { turns.push(ext); dir = 1; ext = i; }
      }
    }
    if (turns[turns.length - 1] !== n - 1) turns.push(n - 1);
    const segs = [];
    for (let k = 0; k < turns.length - 1; k++) {
      const a = turns[k] + (k > 0 ? 1 : 0), b = turns[k + 1];
      if (b - a < 3) continue;
      segs.push({ a, b, dir: E[b] > E[a] ? 1 : -1, cov: Math.abs(E[b] - E[a]) });
    }
    return { segs, lo, hi };
}
function findCycles(seg) {
    const segs = seg.segs;
    if (!segs.length) return [];
    const maxCov = Math.max(...segs.map(x => x.cov));
    if (maxCov < 0.9 * (seg.hi - seg.lo)) return [];
    const full = segs.map(x => x.cov >= 0.9 * maxCov);
    const out = [];
    let i = 0;
    while (i + 1 < segs.length) {
      if (full[i] && full[i + 1] && segs[i].dir !== segs[i + 1].dir) {
        out.push(segs[i].dir > 0 ? { pos: i, neg: i + 1, first: i } : { pos: i + 1, neg: i, first: i });
        i += 2;
      } else i++;
    }
    return out;
}
function cycleInfo(E) {
    const seg = segments(E);
    return { seg, cycles: findCycles(seg) };
}
