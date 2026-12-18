"""Explicit numeric CSV/XLSX intake for WB-SNAPSHOT-01 (local research files).
No unit guessing, formula evaluation, automatic sheet selection or row deletion.
Requires existing KPA-NUMERIC-01 core on PYTHONPATH; openpyxl for XLSX.
"""
from hashlib import sha256
from io import BytesIO
from math import isfinite
from zipfile import ZipFile
from core import parse_number, read_table
from workbook import snapshot, digest

MAX_BYTES = 16 * 1024 * 1024
MAX_CELLS = 1_000_000


def _raw(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError('Expected nonempty source bytes within 16 MiB limit')
    return sha256(raw).hexdigest()


def _assemble(dataset_id, rows, row_ids, headers, mapping, decimal, origin):
    if decimal not in ('.', ','):
        raise ValueError('Explicit decimal separator required')
    if not rows or len(rows) * len(headers) > MAX_CELLS:
        raise ValueError('Empty or oversized table')
    if not isinstance(mapping, list) or not mapping:
        raise ValueError('Explicit column mapping required')
    used, cols, frozen_mapping = set(), [], []
    for spec in mapping:
        if set(spec) != {'index', 'id', 'label', 'quantity', 'unit'}:
            raise ValueError('Invalid column mapping')
        i = spec['index']
        if type(i) is not int or not 0 <= i < len(headers) or i in used:
            raise ValueError('Invalid or duplicate source column')
        used.add(i)
        # Detach the mapping entry without copying arbitrary invalid metadata.
        spec = {k: spec[k] for k in ('index', 'id', 'label', 'quantity', 'unit')}
        frozen_mapping.append(spec)
        vals = []
        for row_id, row in zip(row_ids, rows):
            v = row[i]
            try:
                if v is None or isinstance(v, str) and not v.strip():
                    value = None
                elif type(v) in (int, float) and isfinite(v):
                    value = v
                elif isinstance(v, str):
                    value = parse_number(v, decimal=decimal)
                else:
                    raise ValueError('Not a finite numeric cell')
            except ValueError as exc:
                raise ValueError(f'{row_id}, source column {i+1}: {exc}') from exc
            vals.append(value)
        cols.append({**{k: spec[k] for k in ('id', 'label', 'quantity', 'unit')}, 'values': vals})
    book = snapshot(dataset_id, 0, row_ids, cols)
    record = dict(origin, decimal=decimal, headers=headers, mapping=frozen_mapping,
                  omitted_columns=[i for i in range(len(headers)) if i not in used],
                  row_ids=row_ids, dataset_sha256=book['sha256'])
    # Record hashes original bytes but does not store them; caller archives separately.
    return book, dict(record, import_sha256=digest(record))


def csv_snapshot(raw, dataset_id, *, encoding, delimiter, header_rows, decimal, mapping):
    source_hash = _raw(raw)
    if encoding not in ('utf-8', 'utf-8-sig', 'utf-16', 'cp1252') or type(header_rows) is not int:
        raise ValueError('Explicit supported encoding and header count required')
    text = raw.decode(encoding, errors='strict')
    table = read_table(text, delimiter=delimiter, header_rows=header_rows)
    rows = table['rows']
    ids = [f'record-{i+header_rows+1}' for i in range(len(rows))]
    return _assemble(dataset_id, rows, ids, [c['label'] for c in table['columns']], mapping, decimal,
                     dict(format='csv', source_sha256=source_hash, encoding=encoding,
                          delimiter=delimiter, header_rows=header_rows, row_id_kind='logical_record'))


def xlsx_snapshot(raw, dataset_id, *, sheet, bounds, header_rows, decimal, mapping):
    """bounds = (first_row, last_row, first_col, last_col), all inclusive, 1-based.
    Only selected numeric columns are imported. Formula cells in mapped data reject.
    """
    from openpyxl import load_workbook
    source_hash = _raw(raw)
    if len(bounds) != 4 or any(type(v) is not int or v < 1 for v in bounds):
        raise ValueError('Explicit positive sheet bounds required')
    r1, r2, c1, c2 = bounds
    if r2 < r1 or c2 < c1 or r2 > 1048576 or c2 > 16384 or (r2-r1+1)*(c2-c1+1) > MAX_CELLS:
        raise ValueError('Invalid or oversized sheet rectangle')
    if type(header_rows) is not int or not 0 <= header_rows <= 3 or r2-r1+1 <= header_rows:
        raise ValueError('Invalid header count')
    with ZipFile(BytesIO(raw)) as z:
        if sum(x.file_size for x in z.infolist()) > 64*1024*1024 or any('vbaProject' in x.filename for x in z.infolist()):
            raise ValueError('Oversized or macro-containing archive')
    wb = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        if sheet not in wb.sheetnames:
            raise ValueError('Unknown worksheet')
        ws = wb[sheet]
        cells = list(ws.iter_rows(min_row=r1, max_row=r2, min_col=c1, max_col=c2))
        if len(cells) != r2-r1+1 or any(len(row) != c2-c1+1 for row in cells):
            raise ValueError('Sheet rectangle incomplete')
        headers = [' '.join(str(row[i].value) for row in cells[:header_rows] if row[i].value is not None)
                   or f'Column {c1+i}' for i in range(c2-c1+1)]
        if not isinstance(mapping, list) or any(type(s.get('index')) is not int or not 0 <= s['index'] < len(headers) for s in mapping):
            raise ValueError('Invalid mapping indices')
        for n, row in enumerate(cells[header_rows:], r1+header_rows):
            for s in mapping:
                cell = row[s['index']]
                if cell.data_type in ('f', 'e', 'b', 'd'):
                    raise ValueError(f'Sheet row {n}, column {c1+s["index"]}: formula/error/bool/date unsupported')
        rows = [[cell.value for cell in row] for row in cells[header_rows:]]
        ids = [f'row-{i}' for i in range(r1+header_rows, r2+1)]
        return _assemble(dataset_id, rows, ids, headers, mapping, decimal,
                         dict(format='xlsx', source_sha256=source_hash, sheet=sheet,
                              bounds=list(bounds), header_rows=header_rows, row_id_kind='worksheet_row'))
    finally:
        wb.close()
