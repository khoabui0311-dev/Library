#!/usr/bin/env python3
"""Expected values from closed forms. Standard library only; must never import kpa_lce or a Library tool.

    python reference/analytic_reference.py            # print
    python reference/analytic_reference.py --write    # refresh reference/expected.json

Each case states the inputs and the hand derivation. Inputs are rebuilt by the tests from the same numbers.
"""
import json
import math
import sys
from fractions import Fraction as Q
from pathlib import Path


def cases():
    out = {}
    # 1. Triangle cycle. Heating 30→130 °C: L = 20 − 5 (T − 30)/100 mm. Cooling: L = 15 until 110 °C, then a line to 20 at 30 °C.
    lc, lh = Q(20), Q(15)
    out['triangle'] = {
        'cold_pct': float(100 * (lc - lh) / lc),            # 25
        'hot_pct': float(100 * (lc - lh) / lh),             # 33.33, the denominator swap must not give 25
        'fixed16_pct': float(100 * (lc - lh) / 16),         # 31.25
        't50_heating': float(30 + Q(1, 2) * 100),           # 80
        't50_cooling': float(110 - Q(1, 2) * 80),           # 70
        't10_heating': 40.0, 't10_cooling': float(30 + Q(1, 10) * 80),   # 10 % contraction: 38 on cooling
        # Contraction strain at 70 °C: heating 25·0.4 = 10; cooling 25·(70 − 30)/80 = 12.5.
        'strain70_heating': 10.0, 'strain70_cooling': 12.5,
        # ∮ε dT = ½·25·100 − 25·20 − ½·25·80 = 1250 − 500 − 1000.
        'area': float(Q(1, 2) * 25 * 100 - 25 * 20 - Q(1, 2) * 25 * 80)}
    # 2. Cold end creeps to 20.4 mm: recovery (20.4 − 15)/(20 − 15) = 108 %, drift 2 %.
    out['drift'] = {'recovery': float(100 * (Q('20.4') - lh) / (lc - lh)), 'drift': float(100 * (Q('20.4') - lc) / lc)}
    # 3. Sample SD of 2 4 4 4 5 5 7 9: mean 5, Σd² = 32, SD = √(32/7) (n − 1), not 2 (n).
    out['sd'] = {'mean': 5.0, 'sd': math.sqrt(32 / 7)}
    # 4. Unequal holds 0, 2, 8 h more: amplitudes 40, 38, 28 → 100, 95, 70 %. Rates −5/2 and −25/8 %/h. At 6 h: 95 − 25·4/8.
    out['holds'] = {'x': [0.0, 2.0, 10.0], 'retention': [100.0, 95.0, 70.0], 'rates': [-2.5, -3.125], 'at6': 82.5}
    # OLS through (0,100) (2,95) (10,70): means 4 and 265/3; Sxx = 56, Sxy = −170; slope −170/56.
    x, y = [Q(0), Q(2), Q(10)], [Q(100), Q(95), Q(70)]
    mx, my = sum(x) / 3, sum(y) / 3
    out['holds']['slope'] = float(sum((a - mx) * (b - my) for a, b in zip(x, y)) / sum((a - mx) ** 2 for a in x))
    # 5. Constant load 0.2 N, 20 → 15 → 20 mm: +1 mJ, −1 mJ, 0. Volume 5 × 0.4 × 20 = 40 mm³: 1 mJ / 40 mm³ = 25 kJ/m³.
    out['constant_load'] = {'heating_mj': 1.0, 'cooling_mj': -1.0, 'density': float(Q(1) / 40 * 1000)}
    # 6. Force falls linearly 0.5 → 0.1 N while 20 → 15 mm: mean 0.3 N · 5 mm = 1.5 mJ. Back at constant 0.5 N: −2.5 mJ. Net −1 mJ
    #    output, so +1 mJ is put into the specimen.
    out['ramp_load'] = {'out_mj': 1.5, 'back_mj': -2.5, 'loop_on_specimen_mj': 1.0}
    # 7. σ = 2ε MPa to ε = 0.1, unloading σ = 20ε². ½·2·0.01 = 0.01 MJ/m³ = 10 kJ/m³; ∫20ε² = 20·0.001/3 → 6.667 kJ/m³.
    #    Trapezoid on a quadratic with step h is high by h²/12 · (f′(b) − f′(a)) = h²/12 · 4 MPa.
    h = Q(1, 100)
    out['stress_strain'] = {'load': 10.0, 'unload_exact': float(Q(20, 3)), 'unload_trapezoid': float(Q(20, 3) + 1000 * h * h / 12 * 4)}
    # 8. V = 2t, I = t/2 → P = t², ∫0..10 = 1000/3 J. Rows missing between 4 and 6 s: 64/3 + (1000 − 216)/3.
    out['power_ramp'] = {'energy': float(Q(1000, 3)), 'with_gap': float(Q(64, 3) + Q(784, 3)), 'coverage': 80.0}
    # 9. 2 V · 0.5 A switched on at 10 s and off at 70 s: 60 J exactly for a held supply.
    out['power_step'] = {'energy': 60.0}
    # 10. After switch-on at 10 s the length falls 20 → 15 mm in 10 s: t90 = 9 s. Efficiency with 0.2 N and 1 W for 10 s: 1 mJ/10 J.
    out['joule'] = {'t90': 9.0, 'efficiency_pct': float(Q(1, 1000) / 10 * 100)}
    # 11. 0.51 N reading, 0.01 N zero, 0.05 N preload, 5 × 0.4 mm: 0.25 and 0.225 MPa. +1 % width: 1/1.01 − 1.
    #     u: 0.005/0.5, 0.05/5, 0.01/0.4 in quadrature.
    out['blocking'] = {'force': 0.5, 'stress': float(Q('0.5') / 2), 'increment': float(Q('0.45') / 2),
                       'one_pct': float(100 * (1 / Q('1.01') - 1)), 'u': 0.25 * math.sqrt(0.01 ** 2 + 0.01 ** 2 + 0.025 ** 2)}
    # 12. ½ · 0.25 MPa · 0.25 = 31.25 kJ/m³; rectangle twice that.
    out['estimate'] = {'half': 31.25, 'rectangle': 62.5}
    # 13. Programming 10 → 20 (loaded) → 18 (fixed) → 11 mm (recovered).
    out['programming'] = {'strain': 100.0, 'fixity': 80.0, 'recovery': 90.0}
    # 14. Review 6487482187, finding 1. Supply rows every 0.01 s for 10 s, main file every 1 s. V = 10 V, I = V/4 = 2.5 A, 25 W when on.
    #     Pulse A is on in rows 30..69 of each 100, pulse B in rows 0..9 (and in the last row, t = 10 s).
    #     Held rule: 40 · 0.01 · 25 = 10 J and 10 · 0.01 · 25 = 2.5 J per second. Linear V and I: flat steps 0.25 J; an edge from 0 to full
    #     has P = 25 x², so 0.25/3 J. A: 39 flat + 2 edges per second. B: 9 flat and 1 falling edge per second, plus 10 rising edges.
    out['pulses'] = {'a_held': 100.0, 'a_linear': float(10 * (39 * Q(1, 4) + 2 * Q(1, 12))), 'b_held': 25.0,
                     'b_linear': float(10 * 9 * Q(1, 4) + 20 * Q(1, 12)), 'constant': 250.0}
    # 15. Supply logged at 0, 4, 10 s: 0 W, 1 W, 1 W, held: 6 J. Window 0–100 s with 1 W recorded from 20 to 80 s: 60 J, 60 % covered.
    out['held_log'] = {'energy': 6.0}
    out['short_record'] = {'energy': 60.0, 'coverage': 60.0}
    # 16. Two clocks: V = 2t at 0, 1, .., 10 s and I = t/2 at 0, 0.5, 1.5, .., 9.5, 10 s: both straight, so ∫t² dt = 1000/3 on any rows.
    #     Clock of I late by 1 s (I = (t − 1)/2 from 1 s on): ∫1..10 t (t − 1) dt = 333 − 49.5.
    out['two_clocks'] = {'energy': float(Q(1000, 3)), 'shifted': float(Q(999, 3) - Q(99, 2))}
    # 17. Finding 6. 30 → 120 → 30 °C at 2 °C/s, 1 s rows, then 30 s at 30 °C. L(t) = 20 − 5 (T(t − 5 s) − 30)/90 mm.
    #     Peak row t = 45 s: T(40 s) = 110, L = 20 − 40/9 = 140/9. Shortest at t = 50 s: 15 mm. First 30 °C row t = 90 s: T(85 s) = 40, L = 20 − 5/9.
    length = lambda t_lagged: 20 - 5 * (Q(t_lagged) - 30) / 90
    lp, ls, le = length(110), length(120), length(40)
    out['lag'] = {'at_peak': float(100 * (20 - lp) / 20), 'largest': float(100 * (20 - ls) / 20),
                  'recovery_peak_first': float(100 * (le - lp) / (20 - lp)), 'recovery_shortest_first': float(100 * (le - ls) / (20 - ls)),
                  'drift_first': float(100 * (le - 20) / 20), 'recovery_dwell': 100.0, 'rate_c_per_min': 120.0}
    # 18. Findings 2 to 4. L = 20 − 5 (T − 30)/90 mm: contraction 25 (T − 30)/90 % at the peak. Peaks 140, 120, 100 °C.
    out['peaks'] = {str(t): float(Q(25) * (t - 30) / 90) for t in (140, 120, 100)}
    #     Specimens a, b from film 1 and c from film 2 with 24, 26 and 31 %: specimen mean 27, SD √((9 + 1 + 16)/2);
    #     film means 25 and 31: mean 28, SD √((9 + 9)/1).
    out['nested'] = {'mean': 27.0, 'sd': math.sqrt(13), 'sample_mean': 28.0, 'sample_sd': math.sqrt(18)}
    return out


if __name__ == '__main__':
    text = json.dumps(cases(), indent=1) + '\n'
    if '--write' in sys.argv:
        Path(__file__).with_name('expected.json').write_text(text, encoding='utf-8', newline='\n')
    print(text)
