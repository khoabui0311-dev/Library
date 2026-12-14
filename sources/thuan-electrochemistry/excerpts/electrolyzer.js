// Reference excerpt: electrochemical-analysis V3.html; EC.
const F = 96485.332; // harness constant
const kWhPerKg = (U, FE = 1, n = 2, M = 2.01588) => (n * F / M) * U / FE / 3600;
const ErevWater = Tc => 1.229 - 0.00085 * (Tc - 25);
const ErevT = (E25, Etn, Tc) => (Number.isFinite(Etn) && Number.isFinite(Tc) ? E25 - (Etn - E25) * (Tc - 25) / 298.15 : E25);
const feedMol = (flow, conc, gas) => (gas ? flow / (22414 * 60) : flow * 1e-3 * conc / 60);
