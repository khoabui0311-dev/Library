"""Actual workspace UI and Matplotlib integration via Python callback.
Native HTTP browser navigation is not verified.
"""
import base64
import json
import os
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'examples'))
from workspace_app import API, BASE, ROOT, build


class TrackingAPI(API):
    def __init__(self,w,r):
        super().__init__(w,r);self.packets={};self.selections=[]
    def dispatch(self,path,body):
        value=super().dispatch(path,body)
        if path in ('/open','/preview','/edit'):self.packets[value['graph_id']]=value
        if path=='/selection':self.selections.append(value)
        return value


def load(page,api):
    # Native localhost navigation is administrator-blocked in the test environment.
    # The browser exercises actual app assets against the actual Python API object;
    # separate HTTP tests exercise the serialized server transport.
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
    geo=mod((BASE/'geometry.mjs').read_text())
    sched=mod((BASE/'render-scheduler.mjs').read_text())
    deps={name:mod((BASE/(name+'.mjs')).read_text().replace('./geometry.mjs',geo).replace('./render-scheduler.mjs',sched)) for name in ('overlay','range-tool','viewport','workspace-views')}
    js=(ROOT/'examples'/'workspace-app.mjs').read_text()
    for name,value in deps.items():js=js.replace('./'+name+'.mjs',value)
    page.evaluate('async u=>{await import(u)}',mod(js))
    page.wait_for_selector('#graphs option',state='attached')
    return 'python-callback'


def test_workspace_ui(tmp_path):
    w,r=build(tmp_path/'templates.json');api=TrackingAPI(w,r)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
        try:
            page=browser.new_page(viewport={'width':1450,'height':1250},device_scale_factor=2)
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.set_default_timeout(7000)
            mode=load(page,api);print('Browser transport:',mode)
            def card(id):return page.locator('article[data-graph="'+id+'"]')
            def button(id,name):return card(id).get_by_role('button',name=name,exact=True)
            def status(id,text):card(id).locator('.status').filter(has_text=text).wait_for()
            def open_graph(id):
                page.locator('#graphs').select_option(id);page.locator('#open').click();status(id,'Revision ')
                page.wait_for_function("!document.querySelector('#open').disabled || !document.querySelector('#graphs').options.length")
            def drag(id,x0,x1):
                p=api.packets[id];l,t,rr,b=p['axes'][0]['box'];im=card(id).locator('img');im.scroll_into_view_if_needed();box=im.bounding_box()
                def at(f):return box['x']+(l+(rr-l)*f)*box['width']/p['width'],box['y']+(t+(b-t)*.6)*box['height']/p['height']
                page.mouse.move(*at(x0));page.mouse.down();page.mouse.move(*at(x1),steps=8);page.mouse.up()
            for id in ('dma','ftir','relax','cv'):open_graph(id)
            assert page.locator('article').count()==4
            original={k:v['data_sha256'] for k,v in api.packets.items()}
            button('dma','Copy format').click();button('ftir','Paste format').click()
            card('ftir').locator('form select').select_option('slot-2');button('ftir','Apply format').click();status('ftir','Revision 1')
            assert api.packets['ftir']['presentation']['series'][0]['color']=='#b85c32'
            assert api.packets['dma']['revision']==0
            button('ftir','Undo').click();status('ftir','Revision 2');assert api.packets['ftir']['presentation']['series'][0]['color']=='#236b9b'
            card('ftir').get_by_label('Tool',exact=True).select_option('zoom');drag('ftir',.2,.7);status('ftir','Revision 3')
            x=api.packets['ftir']['axes'][0]['x'];assert 4000>x['min']>x['max']>500
            button('ftir','Reset view').click();status('ftir','Revision 4');assert api.packets['ftir']['axes'][0]['x']['min']==4000
            # The actual prompt-based template UI uses an exact version and explicit mapping.
            answers=iter(['Paper','Paper','1']);page.on('dialog',lambda d:d.accept(next(answers)))
            button('dma','Save template').click();status('dma','Saved Paper v1')
            button('relax','Load template').click();card('relax').locator('form select').select_option('slot-2')
            button('relax','Apply format').click();status('relax','Revision 1');assert api.packets['relax']['presentation']['series'][0]['color']=='#b85c32'
            card('cv').get_by_label('Tool',exact=True).select_option('analysis');drag('cv',.3,.7);status('cv','no fit.')
            s=api.selections[-1];assert len(s['runs'])==2 and s['warnings'] and not s['fit_executed']
            assert api.packets['cv']['revision']==0
            card('dma').get_by_label('Preview DPI').select_option('180');button('dma','Preview').click();status('dma','180 DPI')
            assert api.packets['dma']['dpi']==180
            view=api.packets['ftir']['view_id'];button('ftir','Close').click();card('ftir').wait_for(state='detached');page.locator('#graphs option[value="ftir"]').wait_for(state='attached');open_graph('ftir')
            assert api.packets['ftir']['view_id']!=view and api.packets['ftir']['revision']==4
            assert {k:v['data_sha256'] for k,v in api.packets.items()}==original and not errors,errors
            screenshot=os.environ.get('WORKSPACE_SCREENSHOT')
            if screenshot:page.evaluate('window.scrollTo(0,0)');page.screenshot(path=screenshot,full_page=True)
        finally:browser.close()
