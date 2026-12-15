"""Actual app assets, browser gestures and Python AnalysisWorkspace.
Fetch adapter to Python API; separate tests cover HTTP. No native navigation claim.
"""
import base64
import json
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'components'/'graph-interaction'
sys.path.insert(0,str(ROOT/'examples'))
from workspace_app import API,build


class TrackingAPI(API):
    def __init__(self,w,r):
        super().__init__(w,r);self.packets={};self.calls=[]
    def dispatch(self,path,body):
        self.calls.append(path)
        value=super().dispatch(path,body)
        if path in ('/open','/preview','/edit'):self.packets[value['graph_id']]=value
        return value


def load(page,api):
    def forward(path,opts):
        try:
            if path=='/graphs':value=api.w.list()
            elif path=='/templates':value=api.r.list()
            else:value=api.dispatch(path,json.loads(opts['body']))
            return dict(code=200,body=json.dumps(value,allow_nan=False))
        except (ValueError,KeyError,TypeError) as e:
            return dict(code=409,body=json.dumps({'error':str(e)}))
    page.expose_function('httpTestAdapter',forward)
    html=(ROOT/'examples'/'workspace_app.html').read_text().replace('<script type="module" src="./workspace-app.mjs"></script>','')
    page.set_content(html)
    page.evaluate("()=>{window.fetch=async(path,opts={})=>{const r=await httpTestAdapter(path,opts);return new Response(r.body,{status:r.code})}}")
    def mod(code):return 'data:text/javascript;base64,'+base64.b64encode(code.encode()).decode()
    geo=mod((BASE/'geometry.mjs').read_text());sched=mod((BASE/'render-scheduler.mjs').read_text())
    deps={'geometry':geo,'curve-picking':mod((BASE/'curve-picking.mjs').read_text())}
    for name in ('overlay','range-tool','viewport','workspace-views'):
        deps[name]=mod((BASE/(name+'.mjs')).read_text().replace('./geometry.mjs',geo).replace('./render-scheduler.mjs',sched))
    code=(ROOT/'examples'/'analysis-ui.mjs').read_text()
    for name,value in deps.items():code=code.replace('./'+name+'.mjs',value)
    deps['analysis-ui']=mod(code)
    js=(ROOT/'examples'/'workspace-app.mjs').read_text()
    for name,value in deps.items():js=js.replace('./'+name+'.mjs',value)
    page.evaluate('async u=>{await import(u)}',mod(js))
    page.wait_for_selector('#graphs option',state='attached')


def test_import_review_fit_pick_and_style(tmp_path):
    w,r=build(tmp_path/'templates.json');api=TrackingAPI(w,r)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
        try:
            page=browser.new_page(viewport={'width':1450,'height':1250},device_scale_factor=2)
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.set_default_timeout(12000)
            load(page,api)
            page.get_by_text('Import data & plot',exact=True).click()
            page.locator('#dataFile').set_input_files({'name':'test.csv','mimeType':'text/csv','buffer':b'E;I\n0;1\n1;3\n2;5\n3;7\n4;9\n'})
            for id,value in [('datasetId','sample'),('XQuantity','Potential'),('XUnit','V'),('YQuantity','Current'),('YUnit','mA')]:page.locator('#'+id).fill(value)
            page.get_by_role('button',name='Import & plot').click()
            def card(id):return page.locator('article[data-graph="'+id+'"]')
            def status(id,text):card(id).locator('.status').filter(has_text=text).wait_for()
            a=card('sample');a.get_by_text('Workbook · sample · 5 rows').wait_for()
            a.get_by_role('button',name='record-4',exact=True).click();status('sample','Source row record-4');assert a.locator('.row-marker').count()==1
            a.get_by_label('Tool',exact=True).select_option('analysis')
            def at(id,x,y):
                p=api.packets[id];im=card(id).locator('img');im.scroll_into_view_if_needed();box=im.bounding_box();return box['x']+x*box['width']/p['width'],box['y']+y*box['height']/p['height']
            p=api.packets['sample'];l,t,rr,b=p['axes'][0]['box'];yy=t+(b-t)*.65
            page.mouse.move(*at('sample',l+1,yy));page.mouse.down();page.mouse.move(*at('sample',rr-1,yy),steps=8);page.mouse.up()
            review=a.locator('.review-form');review.get_by_text('5 measured rows',exact=False).wait_for();assert '/fit' not in api.calls
            review.get_by_label('Run ID').fill('fit1');review.get_by_role('button',name='Run linear fit').click()
            f=card('sample.fit1.fit');q=card('sample.fit1.residual');q.get_by_text('Workbook · sample · 5 rows').wait_for(state='attached')
            assert w.result('fit1')['parameters']['slope']==2 and w.result('fit1')['parameters']['intercept']==1
            before=w.result('fit1');fp=api.packets['sample.fit1.fit'];assert fp['context']=='result'
            assert 'analysis' not in f.get_by_label('Tool',exact=True).locator('option').evaluate_all('(o)=>o.map(x=>x.value)')
            f.get_by_label('Tool',exact=True).select_option('pick');f.get_by_label('Series',exact=True).select_option('derived')
            vertex=fp['series'][1]['points'][2];page.mouse.click(*at('sample.fit1.fit',vertex['x'],vertex['y']));status('sample.fit1.fit','fitted_y · source row record-4')
            assert f.locator('tr.selected').get_attribute('data-row')=='record-4' and f.locator('.row-marker').count()==2
            f.get_by_label('Tool',exact=True).select_option('edit')
            h=next(h for h in fp['hits'] if h['kind']=='series-label' and h['object_id']=='derived');l,t,rr,b=h['box'];page.mouse.dblclick(*at('sample.fit1.fit',(l+rr)/2,(t+b)/2))
            editor=f.locator('form').first;editor.get_by_label('Property').select_option('color');editor.get_by_label('color',exact=True).fill('#008844');editor.get_by_role('button',name='Apply',exact=True).click();status('sample.fit1.fit','Revision 1')
            assert api.packets['sample.fit1.fit']['presentation']['series'][1]['color']=='#008844'
            assert api.packets['sample.fit1.fit']['data_sha256']==fp['data_sha256'] and w.result('fit1')==before
            f.get_by_role('button',name='Undo',exact=True).click();status('sample.fit1.fit','Revision 2');assert api.packets['sample.fit1.fit']['png']==fp['png']
            assert api.calls.count('/fit')==1 and not errors,errors
            screenshot=os.environ.get('ANALYSIS_UI_SCREENSHOT')
            if screenshot:page.evaluate('window.scrollTo(0,0)');page.screenshot(path=screenshot,full_page=True)
        finally:browser.close()


def test_xlsx_import_and_warning_gate(tmp_path):
    from io import BytesIO
    from openpyxl import Workbook
    wb=Workbook();ws=wb.active;ws.title='Data';ws.append(['E','I']);ws.append(['V','mA'])
    for row in [(0,1),(1,3),(2,5),(3,7),(2,-5),(1,-3),(0,-1)]:ws.append(row)
    buf=BytesIO();wb.save(buf)
    w,r=build(tmp_path/'templates.json');api=TrackingAPI(w,r)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
        try:
            page=browser.new_page(viewport={'width':1400,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.set_default_timeout(12000)
            load(page,api);page.get_by_text('Import data & plot',exact=True).click()
            page.locator('#dataFile').set_input_files({'name':'test.xlsx','mimeType':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','buffer':buf.getvalue()})
            assert page.locator('#dataFormat').input_value()=='xlsx'
            for id,value in [('datasetId','cv-test'),('XQuantity','Potential'),('XUnit','V'),('YQuantity','Current'),('YUnit','mA'),('sheet','Data'),('bound1','9'),('headerRows','2')]:page.locator('#'+id).fill(value)
            page.get_by_role('button',name='Import & plot').click()
            a=page.locator('article[data-graph="cv-test"]');a.get_by_text('Workbook · cv-test · 7 rows').wait_for()
            a.get_by_label('Tool',exact=True).select_option('analysis');p=api.packets['cv-test'];l,t,rr,b=p['axes'][0]['box'];im=a.locator('img');im.scroll_into_view_if_needed();box=im.bounding_box()
            def at(x):return box['x']+x*box['width']/p['width'],box['y']+(t+(b-t)*.65)*box['height']/p['height']
            page.mouse.move(*at(l+1));page.mouse.down();page.mouse.move(*at(rr-1),steps=8);page.mouse.up()
            review=a.locator('.review-form');review.get_by_text('Nonmonotonic X',exact=False).wait_for();review.get_by_label('Run ID').fill('blocked')
            review.get_by_role('button',name='Run linear fit').click();a.locator('.status').filter(has_text='acknowledge selection warnings').wait_for();assert '/fit' not in api.calls
            a.get_by_label('Tool',exact=True).select_option('edit');assert review.count()==0 and len(w.list())==5 and not errors,errors
        finally:browser.close()
