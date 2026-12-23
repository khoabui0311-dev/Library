#!/usr/bin/env python3
"""Optional cross-check against a read-only VitriFit checkout: the same synthetic cycles through both codes.

    python reference/compare_host.py PATH_TO_K_VITRIMER_ANALYSIS

Uses only the host's pure functions. Not part of the test suite, because the host is another repository.
"""
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), sys.argv[1]]
from vitrifit2.actuation import propose_cycles            # noqa: E402
from vitrifit2.actuation_comparison import _work          # noqa: E402
from kpa_lce import actuation, cycles, mechanics, synthetic   # noqa: E402
from kpa_lce.contract import build_track                  # noqa: E402

rows = [list(map(float, r.split(','))) for r in synthetic.cycles_csv([.30, .27, .25], creep=.002, noise=.003, force=.05).splitlines()[1:]]
t, T, L, F = zip(*rows)
track = build_track('x', [str(i + 1) for i in range(len(t))], {
    k: {'values': v, 'unit': u, 'origin': 'measured'} for k, v, u in (('time', t, 's'), ('temperature', T, 'degC'), ('length', L, 'mm'), ('force', F, 'N'))})
host = propose_cycles([{'index': i + 1, 'temperature_c': v} for i, v in enumerate(T)], 30.5, 100)['cycles']
mine = cycles.propose_from_temperature(track, cold_at_or_below_c=30.5, hot_at_or_above_c=100, hot_row='last_in_range', cold_end_row='first_return')
assert [(c['number'], c['start'], c['hot'], c['end']) for c in host] == [(c['number'], int(c['start']), int(c['hot']), int(c['end'])) for c in mine['items']]
sel = cycles.check_selection(track, cycles.confirm(mine, confirmed_by='x'))
length = track.data['length']
out, _ = actuation.analyze(track, length, 'measured', sel, {**synthetic.ACTUATION})
w = mechanics.work(track, sel, {'path': 'force_length', 'force': {'mode': 'column', 'force_zero': {'mode': 'declared', 'force_n': 0}},
                                'reference_configuration': 'cold', 'reference_length_mm': None, 'loop_closure_mm': 1, 'gaps': synthetic.GAPS},
                   length=length, length_state='measured', geometry={'area_mm2': 2, 'configuration': 'cold'}, measurement_kind='constant_load')
for h, c, k in zip(host, out, w['cycles']):
    a, b, e = (L[h[x] - 1] for x in ('start', 'hot', 'end'))
    # Host formulas, vitrifit2/actuation.py build_actuation_report.
    for got, want in ((c['contraction']['cold'], 100 * (a - b) / a), (c['contraction']['hot'], 100 * (a - b) / b), (c['cold_end_drift'], 100 * (e - a) / a)):
        assert abs(got['value'] - want) < 1e-9
    hw = _work({'mode': 'constant_force_cold_area', 'confirmed': True, 'force_n': .05, 'cold_area_mm2': 2}, a, b, e)
    for leg, key in (('start_to_turn', 'heating'), ('turn_to_end', 'cooling'), ('loop', 'net')):
        assert abs(k[leg]['output_work']['value'] - hw[f'{key}_work_mj']) < 1e-9
        assert abs(k[leg]['output_work']['value'] / (2 * a) * 1000 - hw[f'{key}_density_kj_m3']) < 1e-9
peak = cycles.propose_from_temperature(track, cold_at_or_below_c=30.5, hot_at_or_above_c=100, hot_row='last_at_maximum', cold_end_row='first_return')['items'][0]
i = [int(x) - 1 for x in (mine['items'][0]['hot'], peak['hot'])]
print(f'agree on {len(host)} cycles. Hot row by the host rule: {T[i[0]]:g} °C; at the peak: {T[i[1]]:g} °C (threshold 100 °C, no dwell)')
