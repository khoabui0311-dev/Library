"""Import panel in real Chromium with the existing AnalysisWorkspace (no HTTP)."""
import base64
from io import BytesIO
import os
from pathlib import Path
import sys
import pytest
from openpyxl import Workbook
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'components'/'graph-interaction'
sys.path[:0]=[str(ROOT/'components'/p) for p in ('workbook','graph-interaction','electrochemistry')]
from analysis_workspace import AnalysisWorkspace
from project_store import ProjectStore


def mod(code):
    return 'data:text/javascript;base64,'+base64.b64encode(code.encode()).decode()


@pytest.fixture
def app():
    w=AnalysisWorkspace();calls=[];packets=[]
    def importer(path,body):
        calls.append(body)
        assert path=='/import'
        raw=base64.b64decode(body['raw_base64'],validate=True)
        return w.import_plot(raw,**{k:v for k,v in body.items() if k!='raw_base64'})
    def opened(gid):
        p=w.open(gid);packets.append(p);return p
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
        try:
            page=browser.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.set_content('<details open><div id="host"></div></details><div id="status"></div><img id="plot">')
            page.expose_function('pyImport',importer);page.expose_function('pyOpen',opened)
            code=(ROOT/'examples'/'analysis-ui.mjs').read_text()
            for name in ('geometry','curve-picking'):
                code=code.replace('./'+name+'.mjs',mod((BASE/(name+'.mjs')).read_text()))
            page.evaluate('''async url=>{const {mountImportPanel}=await import(url);mountImportPanel({host:document.getElementById('host'),api:pyImport,onImported:async id=>{const p=await pyOpen(id);document.getElementById('plot').src='data:image/png;base64,'+p.png;await document.getElementById('plot').decode()},report:t=>document.getElementById('status').textContent=t})}''',mod(code))
            yield page,w,calls,packets
            assert not errors,errors
        finally:browser.close()


def setup(page,raw=b'T;G;loss\n20;41;2.2\n30;61;3.2\n40;81;4.2\n50;101;5.2\n',name='data.csv'):
    page.locator('#dataFile').set_input_files({'name':name,'mimeType':'application/octet-stream','buffer':raw})
    for key,v in [('datasetId','sample'),('XQuantity','Temperature'),('XUnit','C'),('YQuantity','Modulus'),('YUnit','MPa')]:page.locator('#'+key).fill(v)


def enable(page):
    page.locator('#enableY2').check()
    page.locator('#Y2Quantity').fill('Loss factor');page.locator('#Y2Unit').fill('1')


def submit(page):
    page.get_by_role('button',name='Import & plot').click()


def wait_import(page):
    page.wait_for_function("document.getElementById('plot').naturalWidth>0")


def ident(p):
    return dict(graph_id=p['graph_id'],view_id=p['view_id'],base_revision=p['revision'])


def test_csv_dual_axis_fit_and_checkpoint(app,tmp_path,monkeypatch):
    page,w,calls,packets=app;setup(page);enable(page);submit(page);wait_import(page)
    p=packets[0];assert list(p['presentation']['axes'])==['x','y','y2']
    assert p['presentation']['axes']['y2']['label']=='Loss factor (1)'
    assert [s['axis'] for s in p['presentation']['series']]==['y','y2']
    assert calls[0]['options']['mapping'][2]['unit']=='1'
    assert calls[0]['bindings'][1]['axis']=='y2'
    book=w.workbook(ident(p))['book'];assert book['columns'][2]['values']==[2.2,3.2,4.2,5.2]
    assert w.row(dict(ident(p),dpi=p['dpi'],data_sha256=p['data_sha256']),'record-3')[1]['y']==3.2
    c=dict(ident(p),kind='analysis-range',panel_id='panel-1',series_id='measured-y2',bounds=[20,50],data_sha256=p['data_sha256'])
    review=w.select(c);assert review['binding']['y_unit']=='1' and not review['fit_executed']
    result=w.fit(c,review,run_id='loss-fit')['result'];assert result['parameters']['slope']==pytest.approx(.1)
    assert result['parameters']['intercept']==pytest.approx(.2)
    assert result['units']['slope']==dict(numerator='1',denominator='C')
    def forbidden(*args,**kwargs):raise AssertionError('No solver replay')
    monkeypatch.setattr('analysis_workspace.run_linear',forbidden)
    store=ProjectStore(tmp_path/'project.json');store.save(w,expected_generation=0)
    restored,_=store.restore();z=restored.open('sample');assert z['png']==p['png'] and restored.result('loss-fit')==result
    assert z['data_sha256']==p['data_sha256']


def test_single_axis_toggle_preserves_original_import(app):
    page,w,calls,packets=app;setup(page);enable(page);page.locator('#enableY2').uncheck()
    assert page.locator('#Y2Quantity').is_disabled();submit(page);wait_import(page)
    assert [s['id'] for s in packets[0]['series']]==['measured']
    assert len(calls[0]['options']['mapping'])==2 and 'y2' not in packets[0]['axes'][0]


def test_duplicate_secondary_column_rejected(app):
    page,w,calls,packets=app;setup(page);enable(page);page.locator('#Y2Index').fill('2');submit(page)
    page.locator('#status').filter(has_text='Choose distinct source columns').wait_for()
    assert not calls and not w.list()


def test_missing_secondary_unit_rejected(app):
    page,w,calls,packets=app;setup(page);enable(page);page.locator('#Y2Unit').fill('');submit(page)
    assert not page.locator('#Y2Unit').evaluate('(n)=>n.validity.valid')
    assert not calls and not w.list()


def test_xlsx_dual_axis_explicit_rectangle(app):
    x=Workbook();s=x.active;s.title='DMA';s.append(['omit','T','G','loss']);s.append(['omit','C','MPa','1'])
    for i in range(3):s.append(['omit',20+i,100-i,.2+i*.1])
    b=BytesIO();x.save(b)
    page,w,calls,packets=app;setup(page,b.getvalue(),'test.xlsx');enable(page)
    for key,v in [('sheet','DMA'),('headerRows','2'),('bound1','5'),('bound2','2'),('bound3','4')]:page.locator('#'+key).fill(v)
    submit(page);wait_import(page)
    p=packets[0];record=w.workbook(ident(p));assert record['book']['row_ids']==['row-3','row-4','row-5']
    assert record['book']['columns'][0]['values']==[20,21,22]
    assert record['imported']['bounds']==[1,5,2,4] and record['book']['columns'][2]['values']==pytest.approx([.2,.3,.4])
    assert p['axes'][0]['y2']['scale']=='linear'
