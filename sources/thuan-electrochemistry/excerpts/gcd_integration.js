// Reference excerpt: electrochemical-analysis V3.html; GCD.integ.
function integ(t, V, a, b) {
    let s = 0;
    for (let k = a + 1; k <= b; k++) s += (V[k] + V[k - 1]) / 2 * (t[k] - t[k - 1]);
    return s;
}
// cycleMetrics measured-current interval, excerpt only:
// for (let k = top + 1; k <= Math.min(end + 1, last); k++) { const dt = t[k] - t[k - 1], i = Math.max(0, sd * (A[k] + A[k - 1]) / 2); qd += i * dt; ed += i * (V[k] + V[k - 1]) / 2 * dt; }
