"""Synthetic illustrative data. Every number is invented; none describes a real LCE, vitrimer or IPN."""
import json
import math
import random
from pathlib import Path

GAPS = {'max_gap_s': 60, 'max_step_c': 10}
ACTUATION = {'reference': {'kind': 'cold'}, 'positive': 'contraction', 'state_rule': {'kind': 'endpoint'}, 'gaps': GAPS,
             'transition_fractions': [0.1, 0.5, 0.9], 'crossing_rule': 'first', 'loop_closure_c': 0.5, 'reversal_tolerance_c': 1}


def _s(t, mid, width):
    return 1 / (1 + math.exp(-(t - mid) / width))


def _csv(header, rows):
    return header + '\n' + '\n'.join(','.join(f'{v:.6f}' if isinstance(v, float) else str(v) for v in r) for r in rows) + '\n'


def cycles_csv(amplitudes, *, per_leg=30, l0=20.0, creep=0.0, noise=0.0, seed=1, cold=30.0, hot=120.0, force=None, dt=10.0):
    """Cold → hot → cold cycles; contraction fraction of l0 per cycle; heating midpoint 80 °C, cooling midpoint 72 °C."""
    rng, rows, t, base = random.Random(seed), [], 0.0, l0
    for a in amplitudes:
        lo, hi = _s(cold, 80, 5), _s(hot, 80, 5)
        clo, chi = _s(cold, 72, 5), _s(hot, 72, 5)
        for leg in (0, 1):
            for k in range(0 if not rows or leg else 1, per_leg + 1):
                if leg and k == 0:
                    continue
                f = k / per_leg
                T = cold + (hot - cold) * (f if leg == 0 else 1 - f)
                g = (_s(T, 80, 5) - lo) / (hi - lo) if leg == 0 else (_s(T, 72, 5) - clo) / (chi - clo)
                L = base * (1 - a * g) + (base * creep * f if leg else 0.0) + (rng.gauss(0, noise) if noise else 0.0)
                rows.append([t, T, L] + ([] if force is None else [force]))
                t += dt
        base *= 1 + creep
    return _csv('Time (s),Temperature (degC),Length (mm)' + ('' if force is None else ',Force (N)'), rows)


def _col(name, channel, unit):
    return {'column': name, 'channel': channel, 'unit': unit, 'origin': 'measured'}


TTL = [_col('Time (s)', 'time', 's'), _col('Temperature (degC)', 'temperature', 'degC'), _col('Length (mm)', 'length', 'mm')]
FORCE = _col('Force (N)', 'force', 'N')


def config(name, file, columns, *, kind, analyses, specimen=None, material='LCE', **extra):
    return {'schema': 'kpa-lce-config-1', 'dataset_id': name, 'experiment_id': f'synthetic-{name}', 'measurement_kind': kind,
            'source': {'file': file, 'format': 'csv', 'encoding': 'utf-8', 'delimiter': ',', 'header_rows': 1, 'decimal': '.', 'columns': columns},
            'specimen': {'specimen_id': specimen or f'{name}-s1', 'sample_id': f'{name}-sample', 'material_class': material, 'synthetic': True},
            **extra, 'analyses': analyses}


def write_demo(folder):
    """Input files and configs only. Cycle selections are left for the user to propose and confirm."""
    d = Path(folder)
    d.mkdir(parents=True, exist_ok=True)
    out = {}
    # 20 repeated cycles: cycle 1 is a conditioning cycle, cycle 11 is disturbed; both stay in the file.
    amp = [0.30 * (1 - 0.002 * k) for k in range(20)]
    amp[0], amp[10] = 0.36, 0.22
    out['cycles20.csv'] = cycles_csv(amp, creep=0.0005, noise=0.002, force=0.05)
    rep = {'baseline_cycle': 2, 'cold_tolerance_c': 1, 'hot_tolerance_c': 1}
    area = {'width_mm': 5.0, 'thickness_mm': 0.4, 'configuration': 'cold', 'u_width_mm': 0.05, 'u_thickness_mm': 0.01}
    work = {'path': 'force_length', 'force': {'mode': 'column', 'force_zero': {'mode': 'declared', 'force_n': 0.0}},
            'reference_configuration': 'cold', 'reference_length_mm': 20.0, 'loop_closure_mm': 0.05, 'gaps': GAPS}
    out['cycles20.config.json'] = config('cycles20', 'cycles20.csv', TTL + [FORCE], kind='constant_load', geometry=area,
        length_source={'source': 'length'}, cycles={'file': 'cycles20.cycles.json'}, conditions={'load_mpa': 0.025},
        analyses={'actuation': ACTUATION, 'repeatability': rep, 'work': work})
    # Unequal thermal holds between the measuring cycles.
    out['holds.csv'] = cycles_csv([0.30, 0.294, 0.285, 0.270, 0.240], creep=0.002)
    out['holds.config.json'] = config('holds', 'holds.csv', TTL, kind='constant_load', length_source={'source': 'length'},
        cycles={'file': 'holds.cycles.json'}, conditions={'load_mpa': 0.025}, analyses={'actuation': ACTUATION, 'stability': {
            'axis': 'thermal_hold', 'hold_kind': 'incremental', 'hold_unit': 'h', 'baseline': 'cycle 1',
            'fit_range_h': [0, 30], 'retention_thresholds_pct': [95, 90, 50], 'estimate_at_h': [6, 100],
            'entries': [{'cycle': n, 'hold': h, 'hold_temperature_c': 120} for n, h in zip(range(1, 6), (0, 1, 2, 5, 16))]}})
    # Held length: force rises with temperature on top of a preload and a load-cell offset of 0.01 N.
    rows = [[float(10 * k), 30 + 90 * min(k / 60, 1), 24.0, 0.01 if k < 5 else 0.01 + 0.02 + 0.5 * _s(30 + 90 * min(k / 60, 1), 85, 6)]
            for k in range(91)]
    out['blocked.csv'] = _csv('Time (s),Temperature (degC),Length (mm),Force (N)', rows)
    out['blocked.config.json'] = config('blocked', 'blocked.csv', TTL + [FORCE], kind='blocked', length_source={'source': 'length'},
        geometry={**area, 'configuration': 'programmed'}, analyses={'blocking': {
            'force_zero': {'mode': 'rows', 'first': 'record-2', 'last': 'record-6'}, 'preload': {'mode': 'declared', 'force_n': 0.02},
            'statistic': 'mean', 'time_window_s': [650, 900], 'temperature_window_c': [118, 122], 'length_tolerance_pct': 0.1,
            'programmed_strain_pct': 20, 'held_from_row': 'record-2', 'u_force_n': 0.002, 'gaps': GAPS}})
    # Joule step: 2 V, 0.5 A from 10 s to 70 s; first-order temperature and length.
    rows = []
    for k in range(141):
        t = float(k)
        on = 10 <= t < 70
        g = 0.0 if t < 10 else 1 - math.exp(-(t - 10) / 8) if t <= 70 else (1 - math.exp(-60 / 8)) * math.exp(-(t - 70) / 12)
        rows.append([t, 2.0 if on else 0.0, 0.5 if on else 0.0, 25 + 95 * g, 20 * (1 - 0.25 * g), 0.2])
    out['joule.csv'] = _csv('Time (s),Voltage (V),Current (A),Temperature (degC),Length (mm),Force (N)', rows)
    g5 = {'max_gap_s': 5}
    out['joule.config.json'] = config('joule', 'joule.csv', [TTL[0], _col('Voltage (V)', 'voltage', 'V'), _col('Current (A)', 'current', 'A'),
        *TTL[1:], FORCE], kind='electrothermal', length_source={'source': 'length'}, geometry=area,
        cycles={'file': 'joule.cycles.json'}, analyses={'work': {**work, 'gaps': g5}, 'electrical': {
            'signal_type': 'dc_instantaneous', 'interpolation': 'previous', 'window_s': [0, 140], 'gaps': g5,
            'response': {'signal': 'length', 'switch_on_s': 10, 'baseline_window_s': [0, 9], 'plateau_window_s': [60, 70], 'fractions': [0.5, 0.9]},
            'retention': {'signal': 'length', 'baseline_window_s': [0, 9], 'early_window_s': [40, 50], 'late_window_s': [60, 70]},
            'efficiency': {'leg': 'start_to_turn'}}})
    # Four material classes, three specimens each; one specimen is measured to a lower hot temperature on purpose.
    names = []
    for m, (cls, a) in enumerate((('LCE', 0.32), ('LCE-TBD', 0.30), ('LCE-no-TBD', 0.31), ('IPN', 0.18))):
        for s in range(3):
            n = f'{cls}-{s + 1}'.lower()
            out[f'{n}.csv'] = cycles_csv([a * (1 + 0.03 * (s - 1)) * (1 - 0.01 * c) for c in range(3)], force=0.05,
                                         hot=110.0 if n == 'ipn-3' else 120.0, l0=20.0 + s)
            out[f'{n}.config.json'] = config(n, f'{n}.csv', TTL + [FORCE], kind='constant_load', material=cls, geometry=area,
                length_source={'source': 'length'}, cycles={'file': f'{n}.cycles.json'}, conditions={'load_mpa': 0.025},
                analyses={'actuation': ACTUATION, 'work': {**work, 'reference_length_mm': 20.0 + s}})
            names.append(n)
    out['compare.json'] = {'schema': 'kpa-lce-compare-1', 'records': [f'results/{n}' for n in names], 'metric': 'contraction_cold_pct',
        'reference_conditions': {'hot_temperature_c': 120, 'cold_temperature_c': 30, 'load_mpa': 0.025},
        'tolerances': {'hot_temperature_c': 2, 'cold_temperature_c': 2, 'load_mpa': 0.001}, 'cycles': [2, 3]}
    for name, body in out.items():
        # Bytes, so that Windows does not change the line endings and the hashes.
        (d/name).write_bytes((body if isinstance(body, str) else json.dumps(body, indent=2, ensure_ascii=False) + '\n').encode('utf-8'))
    return sorted(out), names
