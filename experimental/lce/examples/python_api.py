#!/usr/bin/env python3
"""The pure functions without files or the command line. Synthetic numbers. Run: python examples/python_api.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kpa_lce import actuation, cycles, mechanics   # noqa: E402
from kpa_lce.contract import build_track, gauge_length   # noqa: E402

T = [30, 60, 90, 120, 90, 60, 30]
L = [20, 19, 16, 15, 15.5, 18, 20]                 # mm; None would mark a missing cell
track = build_track('demo', [f'row-{i}' for i in range(1, 8)], {
    'time': {'values': [0, 1, 2, 3, 4, 5, 6], 'unit': 'min', 'origin': 'measured'},
    'temperature': {'values': T, 'unit': 'degC', 'origin': 'measured'},
    'length': {'values': L, 'unit': 'mm', 'origin': 'measured'}})
proposal = cycles.propose_from_temperature(track, cold_at_or_below_c=31, hot_at_or_above_c=100, hot_row='last_at_maximum', cold_end_row='first_return')
selection = cycles.check_selection(track, cycles.confirm(proposal, confirmed_by='you, after looking at the curve'))
length, state, _ = gauge_length(track, {'source': 'length'})
gaps = {'max_gap_s': 90}
rows, _ = actuation.analyze(track, length, state, selection, {
    'reference': {'kind': 'cold'}, 'positive': 'contraction', 'state_rule': {'kind': 'endpoint'}, 'gaps': gaps, 'transition_fractions': [0.5]})
print('contraction', rows[0]['amplitude']['value'], '%')                      # (20 - 15) / 20
assert rows[0]['amplitude']['value'] == 25.0
work = mechanics.work(track, selection, {
    'path': 'force_length', 'force': {'mode': 'declared_constant', 'force_n': 0.2, 'confirmed': True}, 'reference_configuration': 'cold',
    'reference_length_mm': None, 'loop_closure_mm': 0.01, 'gaps': gaps}, length=length, length_state=state, measurement_kind='constant_load')
first = work['cycles'][0]['start_to_turn']
print('output work', first['output_work']['value'], 'mJ,', first['output_work']['state'])       # 0.2 N x 5 mm
print('work density:', first['output_density']['reason'])
