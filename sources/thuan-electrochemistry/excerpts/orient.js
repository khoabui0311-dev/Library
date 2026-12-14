// Reference excerpt: electrochemical-analysis V3.html; Memb.orient.
// fin and mean are source dependencies; supply in test harness.
function orient(s) {
    const n = s.x.length;
    let idx = [...Array(n).keys()];
    if (s.f && s.f.length === n && s.f.every(fin)) idx.sort((a, b) => s.f[b] - s.f[a]);
    else {
      const k = Math.max(1, Math.floor(n / 5));
      const a = mean(s.y.slice(0, k)), b = mean(s.y.slice(n - k));
      if (a > b) idx.reverse();
    }
    const pick = arr => (arr ? idx.map(i => arr[i]) : null);
    return { f: s.f && s.f.length === n ? pick(s.f) : null, x: pick(s.x), y: pick(s.y) };
}
