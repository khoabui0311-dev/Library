"""Config → import → analysis → one deterministic record and figure-ready series. No clock, network or hidden default."""
import hashlib
import json
import platform
from pathlib import Path as File

import numpy as np

from . import VERSION, actuation, compare as cmp, cycles as cyc, electro, headers as hdr, mechanics, stability
from ._library import code_digest, identity, tool
from .contract import (CHANNELS, MEASUREMENT_KINDS, build_track, check_flags, check_specimen, gauge_length)
from .quantities import (STATES, LCEError, available, choice, keys, number, qualification, result, walk, weakest)

CONFIG_SCHEMA, RESULT_SCHEMA = 'kpa-lce-config-1', 'kpa-lce-result-2'
DEFINITIONS = {k: v for m in (actuation, cyc, stability, mechanics, electro) for k, v in m.DEFINITIONS.items()}
DEFINITIONS.update({
    'cross_section_v1': 'Width × thickness, π·d²/4 or the declared area, in the declared configuration.',
    'measured_extremum_v1': 'Largest or smallest recorded value in the interval.',
    'strain_at_temperature_v1': 'Strain where a leg crosses the temperature, linear between adjacent rows.',
    'owner_value_v1': 'A value typed by the owner.'})
_SOURCE = ('file', 'format', 'header_rows', 'decimal', 'columns')
_TEXT, _XLSX = ('encoding', 'delimiter'), ('sheet', 'bounds')


def load_json(path):
    def refuse(x):
        raise LCEError(f'{path}: {x} is not a valid number')
    try:
        return json.loads(File(path).read_text(encoding='utf-8-sig'), parse_constant=refuse)
    except json.JSONDecodeError as exc:
        raise LCEError(f'{path}: not valid JSON (line {exc.lineno}, column {exc.colno}: {exc.msg})') from exc


def load_track(spec, base, dataset_id, excluded_rows=None):
    """Read one file through WB-IMPORT-01. Returns (track, provenance)."""
    fmt = choice(spec.get('format') if isinstance(spec, dict) else None, 'source.format', ('csv', 'xlsx'))
    extra = _TEXT if fmt == 'csv' else _XLSX
    keys(spec, 'source', _SOURCE + extra, ('clock_offset_s', 'max_gap_s', 'basis', 'experiment_id', 'specimen_id'))
    path = File(base)/spec['file']
    if not path.is_file():
        raise LCEError(f'Source file not found: {path}')
    raw, T = path.read_bytes(), tool('kpa_table_import')
    if not isinstance(spec['columns'], list) or not spec['columns']:
        raise LCEError('source.columns: map at least one column')
    if fmt == 'csv':
        try:
            head = raw.decode(spec['encoding'])
        except (UnicodeDecodeError, LookupError) as exc:
            raise LCEError(f'{path.name}: cannot be read as {spec["encoding"]}') from exc
        n = spec['header_rows']
        # Header names only; the full table is parsed once, by the importer.
        headers = [c['label'] for c in T.read_table('\n'.join(head.splitlines()[:n + 1]), delimiter=spec['delimiter'], header_rows=n)['columns']]
    else:
        headers = None
    mapping, seen = [], set()
    for c in spec['columns']:
        keys(c, 'source.columns entry', ('column', 'channel', 'unit', 'origin'), ('unit_basis',))
        ch = c['channel']
        if ch not in CHANNELS or ch in seen:
            raise LCEError(f'source.columns: channel {ch!r} is unknown or mapped twice; use {", ".join(CHANNELS)}')
        seen.add(ch)
        col = c['column']
        if type(col) is int and col >= 1:
            i = col - 1
        elif isinstance(col, str) and headers is not None:
            if headers.count(col) != 1:
                raise LCEError(f'Column {col!r} appears {headers.count(col)} times in {path.name}; headers: {headers}')
            i = headers.index(col)
        else:
            raise LCEError('source.columns.column: give the exact header text or the column number from 1'
                           + (' (Excel: number within the bounds)' if fmt == 'xlsx' else ''))
        mapping.append(dict(index=i, id=ch, label=ch, quantity=CHANNELS[ch], unit=c['unit']))
    kw = dict(header_rows=spec['header_rows'], decimal=spec['decimal'], mapping=mapping)
    try:
        if fmt == 'csv':
            book, rec = T.csv_snapshot(raw, dataset_id, encoding=spec['encoding'], delimiter=spec['delimiter'], **kw)
        else:
            book, rec = T.xlsx_snapshot(raw, dataset_id, sheet=spec['sheet'], bounds=tuple(spec['bounds']), **kw)
    except LCEError:
        raise
    except ValueError as exc:
        raise LCEError(f'{path.name}: {exc}') from exc
    proof = [hdr.check(rec['headers'][m['index']], m['quantity'], c['unit'], f'{path.name}, column {m["index"] + 1}', c.get('unit_basis'))
             for m, c in zip(mapping, spec['columns'])]
    values = {c['id']: c['values'] for c in book['columns']}
    track = build_track(dataset_id, book['row_ids'], {c['channel']: {'values': values[c['channel']], 'unit': c['unit'],
                                                                   'origin': c['origin']} for c in spec['columns']}, excluded_rows)
    prov = {'file': spec['file'], 'bytes': len(raw), 'sha256': rec['source_sha256'], 'dataset_sha256': book['sha256'],
            'import_sha256': rec['import_sha256'], 'row_id_kind': rec['row_id_kind'], 'rows': len(track),
            'first_row': track.row_ids[0], 'last_row': track.row_ids[-1],
            'columns': [{'number': m['index'] + 1, 'header': rec['headers'][m['index']], 'channel': c['channel'],
                         'unit': c['unit'], 'unit_from': u, **({'unit_basis': c['unit_basis']} if c.get('unit_basis') else {}),
                         'origin': c['origin'], 'empty_cells': track.missing[c['channel']]}
                        for m, c, u in zip(mapping, spec['columns'], proof)],
            'unused_columns': [rec['headers'][i] for i in rec['omitted_columns']]}
    return track, prov


CONFIG_REQUIRED = ('schema', 'dataset_id', 'experiment_id', 'measurement_kind', 'source', 'specimen', 'analyses')
CONFIG_OPTIONAL = ('excluded_rows', 'additional_sources', 'geometry', 'flags', 'length_source', 'cycles', 'conditions', 'notes')
ANALYSES = ('actuation', 'repeatability', 'stability', 'blocking', 'work', 'electrical', 'programming', 'estimate')


def prepare(config, base):
    keys(config, 'config', CONFIG_REQUIRED, CONFIG_OPTIONAL)
    if config['schema'] != CONFIG_SCHEMA:
        raise LCEError(f'config.schema must be {CONFIG_SCHEMA!r}')
    choice(config['measurement_kind'], 'measurement_kind', MEASUREMENT_KINDS)
    check_specimen(config['specimen'])
    check_flags(config.get('flags'))
    if not isinstance(config['experiment_id'], str) or not config['experiment_id'].strip():
        raise LCEError('experiment_id is required')
    for k, v in (config.get('conditions') or {}).items():
        number(v, f'conditions.{k}')
    ex = {}
    for r in config.get('excluded_rows') or []:
        keys(r, 'excluded_rows entry', ('row', 'reason'))
        ex[r['row']] = r['reason']
    if any(k in config['source'] for k in ('clock_offset_s', 'max_gap_s', 'basis')):
        raise LCEError('source: clock settings belong to additional_sources; the main source sets the time base')
    track, prov = load_track(config['source'], base, config['dataset_id'], ex)
    sources = [prov]
    for i, s in enumerate(config.get('additional_sources') or [], 2):
        for k in ('clock_offset_s', 'max_gap_s', 'basis'):
            if k not in s:
                raise LCEError(f'additional_sources: {k} is required; clocks are never assumed equal')
        mine = {'experiment_id': config['experiment_id'], 'specimen_id': config['specimen']['specimen_id']}
        for k, v in mine.items():
            if s.get(k) not in (None, v):
                raise LCEError(f'additional_sources: {s["file"]} belongs to {k} {s[k]!r}, the main file to {v!r}')
        other, p = load_track(s, base, f'{config["dataset_id"]}.{i}')
        track = electro.align(track, other, offset_s=s['clock_offset_s'], max_gap_s=s['max_gap_s'], basis=s['basis'])
        sources.append({**p, 'clock_offset_s': s['clock_offset_s'], 'max_gap_s': s['max_gap_s'], 'offset_basis': s['basis'],
                        **{k: s.get(k) for k in mine}})
    L = gauge_length(track, config['length_source']) if config.get('length_source') else (None, None, None)
    return track, sources, L


def propose(config, base, *, method, **kw):
    track, sources, (length, _, _) = prepare(config, base)
    p = (cyc.propose_from_marker if method == 'marker' else cyc.propose_from_temperature)(track, length=length, **kw)
    return {**p, 'dataset_sha256': sources[0]['dataset_sha256']}


def _selection(config, base, track, sources):
    sel = config.get('cycles')
    if isinstance(sel, dict) and set(sel) == {'file'}:
        sel = load_json(File(base)/sel['file'])
    if sel is None:
        return None, None
    checked = cyc.check_selection(track, sel)
    pinned = sel.get('dataset_sha256')
    if pinned and pinned != sources[0]['dataset_sha256']:
        raise LCEError('The cycles were selected on different data (source or mapping changed). Propose and review them again')
    return sel, checked


def _worst(quantities):
    return weakest('derived', *(q['state'] for q in quantities))


def _print_of(values):
    """SHA-256 of recorded values to 1e-9, or None for a constant signal, which different specimens may share."""
    v = np.round(values, 9) + 0.0
    return None if not len(v) or np.isnan(v).all() or np.nanmin(v) == np.nanmax(v) else hashlib.sha256(v.astype('<f8').tobytes()).hexdigest()


def fingerprints(config, track, sources, cy, blocking_rows):
    """Which recorded values each cycle rests on, so that a comparison can recognise one recording under two names."""
    def one(name, a, b):
        at = next(((s['sha256'], c['number']) for s in sources for c in s['columns'] if c['channel'] == name), None)
        v = track.data[name]
        return {'channel': name, 'rows': [int(a), int(b)], 'cycle_sha256': _print_of(v[a:b + 1]), 'column_sha256': whole[name],
                'file_column': None if at is None else [at[0], at[1]]}
    signal = (config.get('length_source') or {}).get('source') or ('strain' if 'strain' in track.data else None)
    whole = {n: _print_of(track.data[n]) for n in {signal, 'force'} if n in track.data}
    return {'cycles': {str(c['number']): one(signal, c['s'], c['h'] if c['e'] is None else c['e']) for c in cy or []
                       if c['s'] is not None} if signal in track.data else {},
            'blocking': None if blocking_rows is None else one('force', *blocking_rows)}


def analyze(config, base='.'):
    """Run the requested analyses. Returns (record, figures)."""
    track, sources, (length, lstate, ltext) = prepare(config, base)
    sel, cy = _selection(config, base, track, sources)
    A = keys(config['analyses'], 'analyses', (), ANALYSES)
    if not A:
        raise LCEError('analyses: request at least one')
    kind, geo, flags = config['measurement_kind'], config.get('geometry'), config.get('flags') or []
    R, figs, warnings, limits = {}, [], list(track.warnings), []
    for p in sources[1:]:
        gone = [k for k in ('experiment_id', 'specimen_id') if p[k] is None]
        if gone:
            limits.append(f'{p["file"]}: no {" or ".join(gone)} is stated; that it belongs to the same test is assumed.')
    syn, fid = config['specimen']['synthetic'], config['specimen']['specimen_id']

    def need_cycles(name):
        if cy is None:
            raise LCEError(f'{name} needs a confirmed cycle selection')

    if cy is not None:
        warnings += cyc.selection_warnings(track, cy, thermal='actuation' in A)
    rows = None
    if 'actuation' in A:
        need_cycles('actuation')
        if length is None:
            raise LCEError('actuation needs a length_source')
        if kind == 'blocked':
            raise LCEError('A blocked (held-length) test has no free actuation strain')
        if 'specimen_failed' in flags or 'slip' in flags:
            raise LCEError(f'Actuation refused: the owner flagged this test as {", ".join(flags)}')
        rows, curves = actuation.analyze(track, length, lstate, cy, A['actuation'])
        R['actuation'] = {'length_source': ltext, 'reference': A['actuation']['reference'], 'positive': A['actuation']['positive'],
                          'cycles': rows}
        warnings += [f'Cycle {r["number"]}: {w}' for r in rows for w in r['warnings']]
        limits += actuation.LIMITATIONS
        pos = A['actuation']['positive'].capitalize()
        figs.append(cmp.figure('strain_temperature', f'{pos} against temperature', ('Temperature', '°C'), (pos, '%'), [
            {'label': f'cycle {c["cycle"]} {c["leg"]}', 'x': c['x'].tolist(), 'y': c['y'].tolist(), 'rows': c['rows'],
             'segment': c['segment'].tolist(), 'state': c['state'], 'connect': True, 'included': [c['included']] * len(c['rows'])}
            for c in curves], ['Segments are separated by gaps; do not join them'], syn))
        ok = [r for r in rows if available(r['amplitude'])]
        figs.append(cmp.figure('cycle_amplitude', f'{pos} by original cycle number', ('Cycle', '1'), (f'{pos} amplitude', '%'), [
            cmp.points(fid, [r['number'] for r in ok], [r['amplitude']['value'] for r in ok], [r['hot'] for r in ok], _worst(r['amplitude'] for r in ok),
                       [r['included'] for r in ok])], ['Cycles of one specimen. Excluded cycles are marked, not removed'], syn))
    if 'repeatability' in A:
        if rows is None:
            raise LCEError('repeatability needs actuation in the same run')
        R['repeatability'] = cyc.repeatability(rows, A['repeatability'])
        warnings += R['repeatability']['warnings']
    if 'stability' in A:
        s = dict(A['stability'])
        entries = s.pop('entries', None)
        if not isinstance(entries, list):
            raise LCEError('stability.entries is required')
        built = []
        for e in entries:
            e = dict(e)
            if 'cycle' in e:
                if rows is None:
                    raise LCEError('stability entries that name a cycle need actuation in the same run')
                r = next((r for r in rows if r['number'] == e['cycle']), None)
                if r is None:
                    raise LCEError(f'stability: cycle {e["cycle"]} is not in the selection')
                if 'amplitude' in e or 'included' in e:
                    raise LCEError('stability: an entry that names a cycle takes its amplitude and inclusion from that cycle')
                e.pop('cycle')
                e.update(amplitude=r['amplitude'], included=r['included'], reason=r['reason'],
                         cold_length_mm=r['cold_length']['value'], conditions={
                             n: r[k]['value'] for n, k in (('cold', 'cold_temperature'), ('hot', 'hot_temperature'), ('peak', 'peak_temperature'))
                             if available(r[k])}, hot_row_rule=r['row_rules']['hot'])
                e.setdefault('label', f'cycle {r["number"]}')
            else:
                e.setdefault('reason', '')
            built.append(e)
        R['stability'] = stability.series(built, s)
        warnings += R['stability']['warnings']
        us = [r for r in R['stability']['entries'] if available(r['retention'])]
        figs.append(cmp.figure('hold_stability', 'Retention', ('Cumulative hold' if s['axis'] == 'thermal_hold' else 'Cycle',
                    R['stability']['x_unit']), ('Retention', '%'), [cmp.points(fid, [r['x'] for r in us],
                    [r['retention']['value'] for r in us], [r['label'] for r in us], _worst(r['retention'] for r in us))],
                    ['Markers only: nothing was measured between the points'], syn))
    if 'programming' in A:
        recs = keys(A['programming'], 'programming', ('records',), ('compare',))
        R['programming'] = {'records': [stability.programming(r) for r in recs['records']]}
        if 'compare' in recs:
            c = dict(keys(recs['compare'], 'programming.compare', ('reference', 'strain_tolerance_pct', 'temperature_tolerance_c', 'dwell_tolerance_h')))
            ref = c.pop('reference')
            by = {r['specimen_id']: r for r in R['programming']['records']}
            if ref not in by or len(by) != len(recs['records']):
                raise LCEError('programming.compare: the reference must be one of the records, one record per specimen')
            R['programming']['comparisons'] = [stability.compare_programming(by[ref], r, **c) for k, r in by.items() if k != ref]
            warnings += [w for x in R['programming']['comparisons'] for w in x['warnings']]
    if 'blocking' in A:
        R['blocking'] = b = mechanics.blocking(track, A['blocking'], geometry=geo, flags=flags, measurement_kind=kind, length=length)
        warnings += b['warnings']
        t, F, T = track.need('time', 'force', 'temperature')
        ok = (t == t) & (F == F)
        net = F - b['force_zero']['value']
        area = b['area']['value'] if available(b['area']) else None
        ids = [r for r, k in zip(track.row_ids, ok) if k]
        figs.append(cmp.figure('blocking', 'Held-length response', ('Time', 's'), ('Engineering stress', 'MPa') if area else ('Net force', 'N'),
                    [{'label': fid, 'x': t[ok].tolist(), 'y': (net[ok] / (area or 1)).tolist(), 'rows': ids, 'segment': [0] * len(ids),
                      'state': weakest('derived', *(track.origin[k] for k in ('time', 'force'))), 'connect': False, 'included': [True] * len(ids)}],
                    [] if area else ['No geometry: force only'], syn))
    if 'work' in A:
        need_cycles('work')
        R['work'] = w = mechanics.work(track, cy, A['work'], length=length, length_state=lstate, geometry=geo, flags=flags, measurement_kind=kind)
        warnings += w['warnings']
        key = 'output_density' if w['path'] == 'force_length' else 'output_work'
        series = []
        for leg in ('start_to_turn', 'turn_to_end', 'loop'):
            ok = [c for c in w['cycles'] if available(c[leg][key])]
            series.append(cmp.points(leg, [c['number'] for c in ok], [c[leg][key]['value'] for c in ok],
                                     [f'cycle {c["number"]}' for c in ok], _worst(c[leg][key] for c in ok), [c['included'] for c in ok]))
        figs.append(cmp.figure('work_density', 'Output work density by cycle', ('Cycle', '1'), ('Output work density', 'kJ/m³'), series, (), syn))
    if 'electrical' in A:
        s = A['electrical']
        R['electrical'] = e = electro.analyze(track, s, length=length, length_state=lstate)
        warnings += e['warnings']
        limits += electro.LIMITATIONS
        if 'efficiency' in s:
            need_cycles('efficiency')
            if 'work' not in R:
                raise LCEError('efficiency needs work in the same run')
            by = {c['number']: c for c in R['work']['cycles']}
            e['efficiency'] = [{'number': c['number'], 'included': c['included'], 'efficiency': electro.efficiency(
                track, c, by[c['number']], R['work']['path'], s['efficiency'], s)} for c in cy]
            warnings += [f'Cycle {x["number"]}: efficiency {x["efficiency"]["value"]:.4g} % is above 100 %. Electrical energy cannot be the only '
                         'source of this work: check force units, clocks and wiring, or heat from outside'
                         for x in e['efficiency'] if available(x['efficiency']) and x['efficiency']['value'] > 100]
        t = track.data['time']
        pt, P, pids, pstate = electro.power_series(track, gaps=s['gaps'], interpolation=s['interpolation'])
        figs.append(cmp.figure('joule_power', 'Joule response: power', ('Time', 's'), ('Power', 'W'), [
            {'label': fid, 'x': pt.tolist(), 'y': P.tolist(), 'rows': pids, 'segment': [0] * len(pids), 'state': pstate, 'connect': False,
             'included': [True] * len(pids)}], (), syn))
        tracks = [(n, track.data[n], u) for n, u in (('temperature', '°C'), ('force', 'N')) if n in track.data]
        if length is not None:
            tracks.append(('length', length, 'mm'))
        for name, y, unit in tracks:
            ok = (t == t) & (y == y)
            ids = [r for r, k in zip(track.row_ids, ok) if k]
            figs.append(cmp.figure(f'joule_{name}', f'Joule response: {name}', ('Time', 's'), (name.capitalize(), unit), [
                {'label': fid, 'x': t[ok].tolist(), 'y': y[ok].tolist(), 'rows': ids, 'segment': [0] * len(ids), 'state':
                 weakest(track.origin['time'], lstate if name == 'length' else track.origin[name]), 'connect': False, 'included': [True] * len(ids)}], (), syn))
    if 'estimate' in A:
        s = dict(A['estimate'])
        fc, bs = s.pop('free_contraction_pct', None), s.pop('blocking_stress_mpa', None)
        R['estimate'] = {'blocked_free': mechanics.blocked_free_estimate(
            result(number(bs, 'estimate.blocking_stress_mpa'), 'MPa', 'owner_value_v1', 'declared'),
            result(number(fc, 'estimate.free_contraction_pct'), '%', 'owner_value_v1', 'declared'), s)}
        warnings.append('An assumption-based work estimate is included; it is not measured work')
    warnings = list(dict.fromkeys(warnings))
    digest = tool('kpa_table_import').digest
    used = sorted({q['definition'] for _, q in walk(R)})
    lib = identity()
    if not all(v['matches_pin'] for v in lib.values()):
        warnings.append('A Library tool differs from its pinned version; see manifest.tool.library')
    record = {
        'schema': RESULT_SCHEMA,
        'manifest': {
            'tool': {'name': 'kpa-lce', 'version': VERSION, 'code_sha256': code_digest(), 'library': lib,
                     'python': platform.python_version(), 'numpy': np.__version__},
            'dataset_id': config['dataset_id'], 'experiment_id': config['experiment_id'], 'measurement_kind': kind,
            'specimen': config['specimen'], 'conditions': config.get('conditions') or {}, 'sources': sources,
            'masked_rows': [{'row': k, 'reason': v} for k, v in track.excluded.items()],
            'config': config, 'config_sha256': digest(config), 'cycle_selection': sel, 'definitions': {k: DEFINITIONS[k] for k in used},
            'fingerprints': fingerprints(config, track, sources, cy, None if 'window_rows' not in R.get('blocking', {}) else
                                         [track.row(r) for r in R['blocking']['window_rows']]),
            'cycle_rules': None if sel is None else {k: DEFINITIONS[k] for k in ('hot_row_rules_v1', 'cold_end_rules_v1') +
                                                     ((sel['definition'],) if sel.get('definition') in DEFINITIONS else ())},
            'evidence_states': STATES,
            'limitations': ['Experimental toolkit without independent scientific review.'] + limits},
        'results': R, 'warnings': warnings, 'qualification': qualification(R, warnings)}
    record['record_sha256'] = digest(record)
    return record, figs
