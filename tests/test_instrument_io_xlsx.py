"""KPA-INSTRUMENT-IO-01: .xlsx round trips checked against an independent reader and writer (openpyxl), and the
workbook reader run in Chromium (it needs DOMParser). Tests the generated toolbox file, the one agents copy."""
import base64
import functools
import json
import os
import shutil
import subprocess
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

openpyxl = pytest.importorskip('openpyxl')
ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / 'toolbox' / 'kpa_instrument_io.mjs'
NODE = shutil.which('node')


def node_write(path):
    js = f"""
import {{writeXlsx}} from {json.dumps(TOOL.as_uri())};
import {{writeFileSync}} from 'node:fs';
const x = await writeXlsx([{{name: 'CV 1', rows: [['E (V)', 'I (mA)'], [0.1, 1.5], [0.2, -2e-7], ['note & <x> µ', null]]}},
                          {{name: 'Info', rows: [['operator'], ['synthetic']]}}]);
writeFileSync({json.dumps(str(path))}, x);
"""
    subprocess.run([NODE, '--input-type=module', '-e', js], check=True, timeout=60)


@pytest.mark.skipif(NODE is None, reason='node not installed')
def test_js_written_workbook_reads_in_openpyxl(tmp_path):
    p = tmp_path / 'out.xlsx'
    node_write(p)
    wb = openpyxl.load_workbook(p)
    assert wb.sheetnames == ['CV 1', 'Info']
    rows = [list(r) for r in wb['CV 1'].iter_rows(values_only=True)]
    assert rows[0] == ['E (V)', 'I (mA)']
    assert rows[1] == [0.1, 1.5] and rows[2] == [0.2, -2e-7]
    assert rows[3][0] == 'note & <x> µ' and rows[3][1] is None
    assert [r[0] for r in wb['Info'].iter_rows(values_only=True)] == ['operator', 'synthetic']


def cv_book(path):
    """openpyxl workbook: a summary sheet (skipped by the reader) and a CV at 100 mV/s with time, potential, current (mA)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Info'
    ws.append(['Test information'])
    ws.append(['Instrument', 'synthetic'])
    ws.append(['Rate', 100])
    ws.append(['Rate 2', 200])
    ws.append(['Rate 3', 300])
    cv = wb.create_sheet('CV')
    cv.append(['Time (s)', 'Potential (V)', 'Current (mA)'])
    t = 0.0
    for k in range(101):
        cv.append([round(t, 3), k / 100, k / 10]); t += 0.1
    for k in range(1, 101):
        cv.append([round(t, 3), 1 - k / 100, -k / 10]); t += 0.1
    wb.save(path)


@pytest.fixture(scope='module')
def page():
    if not TOOL.exists():
        pytest.fail('toolbox/kpa_instrument_io.mjs is missing: run python tools/build_toolbox.py')
    pw_mod = pytest.importorskip('playwright.sync_api')
    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(ROOT))
    handler.log_message = lambda *a, **k: None
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), handler)
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    with pw_mod.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH', '/usr/bin/chromium'), args=['--no-sandbox'])
        pg = browser.new_page()
        pg.goto(f'http://127.0.0.1:{httpd.server_port}/toolbox/')
        try:
            yield pg
        finally:
            browser.close()
            httpd.shutdown()
            th.join()


READ = """async ([b64, name]) => {
  const IO = await import('/toolbox/kpa_instrument_io.mjs');
  const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  const sheets = await IO.readSheets(name, bytes);
  const o = await IO.readInstrumentFile(name, bytes);
  return {sheets: sheets.map(s => ({name: s.name, rows: s.rows.slice(0, 4), n: s.rows.length})),
          tables: o.tables.map(t => ({label: t.label, format: t.tab.format, nData: t.datasets.length, sr: t.datasets[0].sr,
                                      unit: t.datasets[0].unit.label, I10: t.datasets[0].Iraw[10], n: t.datasets[0].E.length})),
          messages: o.messages};
}"""


def test_openpyxl_workbook_reads_in_chromium(page, tmp_path):
    p = tmp_path / 'book.xlsx'
    cv_book(p)
    r = page.evaluate(READ, [base64.b64encode(p.read_bytes()).decode(), 'book.xlsx'])
    assert [s['name'] for s in r['sheets']] == ['Info', 'CV']
    assert r['sheets'][1]['rows'][0] == ['Time (s)', 'Potential (V)', 'Current (mA)'] and r['sheets'][1]['n'] == 202
    assert len(r['tables']) == 1, r                       # the Info sheet is skipped as a summary sheet
    t = r['tables'][0]
    assert t['label'] == 'book.xlsx › CV' and t['format'] == 'labelled table'
    assert t['nData'] == 1 and t['sr'] == 100 and t['unit'] == 'mA' and abs(t['I10'] - 1) < 1e-12 and t['n'] == 201


@pytest.mark.skipif(NODE is None, reason='node not installed')
def test_js_round_trip_in_chromium(page, tmp_path):
    p = tmp_path / 'out.xlsx'
    node_write(p)
    r = page.evaluate(READ.replace('const o = await IO.readInstrumentFile(name, bytes);', 'const o = {tables: [], messages: []};'),
                      [base64.b64encode(p.read_bytes()).decode(), 'out.xlsx'])
    assert [s['name'] for s in r['sheets']] == ['CV 1', 'Info']
    rows = r['sheets'][0]['rows']
    assert rows[0] == ['E (V)', 'I (mA)'] and rows[1] == [0.1, 1.5] and rows[2] == [0.2, -2e-7]
    assert rows[3][0] == 'note & <x> µ'
