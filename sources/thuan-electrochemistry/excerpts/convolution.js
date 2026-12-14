// Reference excerpt from piezoionic-analysis-simulation V3.html; PzGlobal.filt.
// Transcribed from indexed passages; original file bytes unavailable.
function filt(t, X, tau, out) {
    const n = t.length, z = out || new Float64Array(n);
    z[0] = 0;
    for (let i = 1; i < n; i++) {
      const dt = t[i] - t[i - 1], dX = X[i] - X[i - 1];
      if (!(dt > 0)) { z[i] = z[i - 1] + dX; continue; }
      const r = dt / tau, e = Math.exp(-r);
      z[i] = z[i - 1] * e + dX * (r > 1e-8 ? (1 - e) / r : 1 - r / 2);
    }
    return z;
  }
