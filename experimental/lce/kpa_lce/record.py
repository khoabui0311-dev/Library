"""Save, reopen and check a result folder. Stale and damaged records are reported, never repaired."""
import csv
import hashlib
import io
import json
from pathlib import Path

from ._library import code_digest, identity, tool
from .contract import CHANNELS
from .pipeline import RESULT_SCHEMA, load_json
from .quantities import LCEError, walk
from . import VERSION, headers

BOM = b'\xef\xbb\xbf'     # lets Excel on Windows read °C and µ


def _safe(v):
    """Spreadsheet programs run text that starts like a formula."""
    return "'" + v if isinstance(v, str) and v[:1] in ('=', '+', '-', '@', '\t', '\r') else v


def table(header, rows):
    buf = io.StringIO(newline='')
    w = csv.writer(buf)
    w.writerow([_safe(h) for h in header])
    w.writerows([['' if v is None else repr(v) if isinstance(v, float) else _safe(v) for v in r] for r in rows])
    return BOM + buf.getvalue().encode('utf-8')


def _cycle_table(record):
    act = record['results'].get('actuation')
    if not act:
        return None
    cols = [('amplitude', '%'), ('cold_length', 'mm'), ('hot_length', 'mm'), ('cold_end_length', 'mm'), ('cold_temperature', '°C'),
            ('hot_temperature', '°C'), ('cold_end_temperature', '°C'), ('recovery', '%'), ('cold_end_drift', '%'), ('hysteresis_area', '%·°C')]
    cols += [('largest_change', '%'), ('peak_temperature', '°C'), ('heating_rate', '°C/min')]
    head = ['cycle', 'included', 'reason', 'start_row', 'hot_row', 'end_row', 'hot_row_rule', 'cold_end_rule'] + [f'{k} [{u}]' for k, u in cols] + \
        ['largest_change_row', 'dwell_end_row', 'recovery at dwell end [%]', 'drift at dwell end [%]', 'contraction, cold reference [%]',
         'contraction, hot reference [%]', 'warnings']
    dwell = lambda c: [None] * 3 if c.get('cold_dwell') is None else [c['cold_dwell']['row']] + [c['cold_dwell'][k]['value'] for k in ('recovery', 'drift')]
    rows = [[c['number'], c['included'], c['reason'], c['start'], c['hot'], c['end'], c['row_rules']['hot'], c['row_rules']['end']]
            + [(c.get(k) or {}).get('value') for k, _ in cols] + [c['largest_change'].get('row')] + dwell(c) + [c['contraction'].get(k, {}).get('value') for k in ('cold', 'hot')] + ['; '.join(c['warnings'])] for c in act['cycles']]
    return table(head, rows)


def _coverage(q):
    if q.get('coverage_pct') is None or q['value'] is None:
        return None
    r = ', '.join(f'{n}: {x["rule"]}' for n, x in q['signals'].items())
    other = '' if q['other_rule_j'] is None else f'; {q["other_rule_j"]:.6g} J with the other rule'
    return f'{q["coverage_pct"]:.4g} % of {q["window_s"][0]:g} to {q["window_s"][1]:g} s observed; between rows {r}{other}'


def _from_record(record):
    out = {'summary.csv': table(['quantity', 'value', 'unit', 'state', 'definition', 'reason', 'coverage'],
                                [[p, q['value'], q['unit'], q['state'], q['definition'], q.get('reason'), _coverage(q)] for p, q in walk(record['results'])]),
           'context.txt': context(record).encode('utf-8')}
    c = _cycle_table(record)
    return {**out, 'cycles.csv': c} if c else out


def files(record, figures):
    """Every output file as bytes, so that the content is fixed before anything is written."""
    out = _from_record(record)
    specs = []
    for f in figures:
        name = f'series/{f["figure_id"]}.csv'
        rows = ([s['label'], r, x, y, g, s['state'], s['connect'], i] for s in f['series']
                for r, x, y, g, i in zip(s['rows'], s['x'], s['y'], s['segment'], s['included']))
        out[name] = table(['series', 'row', f'{f["x"]["quantity"]} [{f["x"]["unit"]}]', f'{f["y"]["quantity"]} [{f["y"]["unit"]}]',
                           'segment', 'state', 'connect', 'included'], rows)
        specs.append({**{k: v for k, v in f.items() if k != 'series'}, 'data': name, 'series': [
            {'label': s['label'], 'points': len(s['x']), 'state': s['state'], 'connect': s['connect']} for s in f['series']]})
    out['figures.json'] = json.dumps({'schema': 'kpa-lce-figures-1', 'record_sha256': record['record_sha256'], 'figures': specs},
                                     ensure_ascii=False, indent=1, allow_nan=False).encode('utf-8')
    out['result.json'] = json.dumps(record, ensure_ascii=False, indent=1, allow_nan=False).encode('utf-8')
    out['files.json'] = json.dumps({'schema': 'kpa-lce-files-1', 'record_sha256': record['record_sha256'],
                                    'files': {k: hashlib.sha256(v).hexdigest() for k, v in out.items()}}, indent=1).encode('utf-8')
    return out


def save(record, figures, folder, *, config_dir='.', replace=False):
    folder = Path(folder)
    if (folder/'result.json').exists() and not replace:
        raise LCEError(f'{folder} already holds a result. Choose a new folder or pass --replace')
    if folder.exists() and any(folder.iterdir()) and not (folder/'result.json').exists():
        raise LCEError(f'{folder} is not empty and is not a result folder')
    old = set(load_json(folder/'files.json')['files']) if (folder/'files.json').is_file() else set()
    content = files(record, figures)
    for name, data in content.items():
        p = folder/name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    for name in old - set(content):     # outputs of the replaced run that this run does not produce
        if name in ('cycles.csv',) or (name.startswith('series/') and '..' not in name):
            (folder/name).unlink(missing_ok=True)
    return {k: len(v) for k, v in content.items()}


def reopen(folder):
    """The saved record, after its digest and schema are checked."""
    record = load_json(Path(folder)/'result.json')
    if not isinstance(record, dict) or record.get('schema') != RESULT_SCHEMA:
        raise LCEError(f'{folder}: not a {RESULT_SCHEMA} record. Results of an earlier version must be analyzed again')
    body = {k: v for k, v in record.items() if k != 'record_sha256'}
    if tool('kpa_table_import').digest(body) != record.get('record_sha256'):
        raise LCEError(f'{folder}: the record was changed after it was saved')
    return record


def doubtful_headers(record):
    """Columns whose header was taken as proof of the unit when the record was saved, but is not accepted now. The record is not changed."""
    out = []
    for s in record['manifest']['sources']:
        for c in s['columns']:
            if c['unit_from'] != 'header':
                continue
            where = f'{s["file"]}, column {c["number"]}'
            try:
                headers.check(c['header'], CHANNELS[c['channel']], c['unit'], where)
            except LCEError as exc:
                out.append(f'The saved unit {c["unit"]!r} was taken from a header that is no longer accepted. Analyze again. {exc}')
    return out


def damaged_files(folder):
    """Files that are missing, changed, or not listed. Tables that follow from the record are also written again and compared."""
    folder = Path(folder)
    record, listed = reopen(folder), load_json(folder/'files.json')
    out = [] if listed.get('record_sha256') == record['record_sha256'] else ['files.json belongs to another record']
    listed = listed['files']
    need = {'summary.csv', 'context.txt', 'figures.json', 'result.json'} | ({'cycles.csv'} if 'actuation' in record['results'] else set())
    try:
        need |= {f['data'] for f in load_json(folder/'figures.json')['figures']}
    except (LCEError, OSError, KeyError, TypeError) as exc:
        out.append(f'figures.json: {exc}')
    out += [f'{n} is missing or was changed' for n, h in listed.items()
            if not (folder/n).is_file() or hashlib.sha256((folder/n).read_bytes()).hexdigest() != h]
    out += [f'{n} is not listed in files.json' for n in sorted(need - set(listed))]
    if not out and record['manifest']['tool']['code_sha256'] == code_digest():
        out += [f'{n} does not follow from result.json' for n, v in _from_record(record).items() if (folder/n).read_bytes() != v]
    return out


def check_comparison(path):
    """Is a saved comparison unchanged, and are the results it used still the same?"""
    path, bad = Path(path), []
    c = load_json(path)
    if tool('kpa_table_import').digest({k: v for k, v in c.items() if k != 'comparison_sha256'}) != c.get('comparison_sha256'):
        return {'status': 'damaged', 'reasons': [f'{path.name} was changed after it was saved'], 'not_checked': []}
    for r in c['inputs']:
        try:
            rec = reopen(Path(path.parent)/c['records_relative_to']/r['record'])
            if rec['record_sha256'] != r['record_digest']:
                bad.append(f'{r["record"]} was analyzed again after this comparison')
            bad += [f'{r["record"]}: {w}' for w in doubtful_headers(rec)]
        except (LCEError, OSError) as exc:
            bad.append(f'{r["record"]}: {exc}')
    if c['tool_version'] != VERSION or c['code_sha256'] != code_digest():
        bad.append('The analysis code has changed')
    return {'status': 'stale' if bad else 'current', 'reasons': bad, 'not_checked': ['The data files of each result: run check on each result folder']}


def check(folder, data_dir, config_path=None):
    """{'status': 'current' | 'stale' | 'damaged' | 'source_missing', 'reasons': [...], 'not_checked': [...]}"""
    folder = Path(folder)
    try:
        record, bad = reopen(folder), damaged_files(folder)
    except (LCEError, OSError, KeyError, TypeError, AttributeError) as exc:
        return {'status': 'damaged', 'reasons': [str(exc)], 'not_checked': []}
    if bad:
        return {'status': 'damaged', 'reasons': bad, 'not_checked': []}
    m, stale, gone = record['manifest'], [], []
    for s in m['sources']:
        p = Path(data_dir)/s['file']
        if not p.is_file():
            gone.append(f'{s["file"]} not found in {data_dir}')
        elif hashlib.sha256(p.read_bytes()).hexdigest() != s['sha256']:
            stale.append(f'{s["file"]} has changed since the analysis')
    if m['tool']['version'] != VERSION or m['tool']['code_sha256'] != code_digest():
        stale.append('The analysis code has changed')
    stale += doubtful_headers(record)
    if m['tool']['library'] != identity():
        stale.append('A Library tool has changed')
    if config_path:
        cfg = load_json(config_path)
        if tool('kpa_table_import').digest(cfg) != m['config_sha256']:
            stale.append('The config has changed')
        ref = cfg.get('cycles')
        if isinstance(ref, dict) and set(ref) == {'file'}:
            p = Path(config_path).parent/ref['file']
            if not p.is_file() or load_json(p) != m['cycle_selection']:
                stale.append('The cycle selection has changed')
    status = 'source_missing' if gone else 'stale' if stale else 'current'
    return {'status': status, 'reasons': gone + stale,
            'not_checked': [] if config_path else ['The config and the cycle file: pass --config to check them']}


def _fmt(q):
    return 'unavailable (' + q['reason'] + ')' if q['value'] is None else f'{q["value"]:.6g} {q["unit"]} [{q["state"]}]' + (f' ({_coverage(q)})' if _coverage(q) else '')


def context(record):
    """A short text for a reader or a language model. Traces are left out; the hashes say where they are."""
    m, R = record['manifest'], record['results']
    s = m['specimen']
    out = [f'KPA LCE {m["tool"]["version"]} | {m["dataset_id"]} | experiment {m["experiment_id"]} | {m["measurement_kind"]}',
           f'specimen {s["specimen_id"]} | sample {s["sample_id"]} | {s["material_class"]}' + (' | SYNTHETIC' if s['synthetic'] else ''),
           *(f'source {x["file"]} | {x["rows"]} rows | sha256 {x["sha256"]}' for x in m['sources']),
           f'record {record["record_sha256"]} | {record["qualification"]["status"]} | experimental, not reviewed']
    if 'actuation' in R:
        a = R['actuation']
        out.append(f'cycles, {a["positive"]} positive, reference {a["reference"]["kind"]}: number, amplitude %, recovery %, hot °C, largest change %, recovery at dwell end %')
        used = lambda k: ', '.join(sorted({c['row_rules'][k] for c in a['cycles']}))
        out.append(f'  hot row: {used("hot")} | cold end: {used("end")}')
        for c in a['cycles']:
            q = [c['amplitude'], c['recovery'], c['hot_temperature'], c['largest_change'], (c.get('cold_dwell') or {}).get('recovery')]
            out.append(f'  {c["number"]}: ' + ', '.join('n/a' if not x or x['value'] is None else f'{x["value"]:.5g}' for x in q) + ('' if c['included'] else f' EXCLUDED: {c["reason"]}'))
    if 'work' in R:
        out.append('work per cycle: number, output start→turn, output turn→end, net output of the loop')
        for c in R['work']['cycles']:
            q = [c[k].get('output_density') or c[k]['output_work'] for k in ('start_to_turn', 'turn_to_end', 'loop')]
            out.append(f'  {c["number"]}: ' + '; '.join(map(_fmt, q)) + ('' if c['included'] else ' EXCLUDED'))
    for name, r in R.items():
        if name == 'actuation':
            continue
        for p, q in walk(r):
            if name not in ('repeatability', 'work') or not p.startswith('cycles['):
                out.append(f'{name}.{p}: {_fmt(q)}')
    return '\n'.join(out + ['warnings:'] + ['  ' + w for w in record['warnings']] + ['limitations:'] + ['  ' + w for w in m['limitations']]) + '\n'
