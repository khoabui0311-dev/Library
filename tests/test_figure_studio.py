"""HTTP and real Chromium integration using actual app assets and synthetic DMA.
Browser navigation is blocked in this environment. Actual local HTML and JS
are loaded into an about:blank DOM; a test-only fetch adapter uses real HTTP.
"""
import json
import base64
import os
import sys
import threading
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError
import pytest
from playwright.sync_api import sync_playwright
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'examples'))
from figure_studio import make_server


@pytest.fixture
def server():
    http=make_server(); t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
    try:yield f'http://127.0.0.1:{http.server_port}',http
    finally:http.shutdown();http.server_close();t.join()


def request(base,path='/packet',cmd=None,headers=None):
    h={} if headers is None else dict(headers)
    data=None if cmd is None else json.dumps(cmd).encode()
    if data is not None:h.setdefault('Content-Type','application/json')
    try:
        with urlopen(Request(base+path,data=data,headers=h),timeout=15) as r:return r.status,r.read(),r.headers.get('Content-Type')
    except HTTPError as e:return e.code,e.read(),e.headers.get('Content-Type')


def packet(base):return json.loads(request(base)[1])


def command(p,kind,key=None,value=None,**extra):return dict(graph_id=p['graph_id'],base_revision=p['revision'],kind=kind,object_id=key,value=value,**extra)


def post(base,p,kind,key=None,value=None,**extra):return request(base,'/edit',command(p,kind,key,value,**extra))


def test_http_history_and_axis(server):
    base,_=server;p=packet(base);start=p
    code,body,_=post(base,p,'legend','legend',panel_id='panel-1',anchor={'x':.45,'y':.8});assert code==200;p=json.loads(body)
    assert p['revision']==1 and p['png']!=start['png']
    p=json.loads(post(base,p,'undo')[1]);assert p['revision']==2 and p['png']==start['png']
    p=json.loads(post(base,p,'redo')[1]);assert p['revision']==3
    code,body,_=post(base,p,'axis-domain','y2',{'limits':[2,.01],'scale':'log'});assert code==200;p=json.loads(body)
    assert p['revision']==4 and p['axes'][0]['y2']['min']==2 and p['axes'][0]['y2']['scale']=='log'
    assert p['axes'][0]['y']==start['axes'][0]['y'] and p['data_sha256']==start['data_sha256']


def test_http_reject_and_noop(server):
    base,_=server;p=packet(base)
    assert post(base,p,'series-color','loss','red')[0]==409
    assert post(base,p,'axis-domain','y2',{'limits':[0,1],'scale':'log'})[0]==409
    assert post(base,p,'replace-data','loss',[1,2])[0]==409
    assert post(base,p,'undo')[0]==200 and packet(base)==p
    assert post(base,p,'series-label','loss','tan δ')[0]==200 and packet(base)==p
    assert post(base,p,'series-color','loss','#00aa00')[0]==200
    assert post(base,p,'title','title','stale')[0]==409
    q=packet(base);assert q['revision']==1 and q['data_sha256']==p['data_sha256']
    assert q['presentation']['series'][1]['color']=='#00aa00'


def test_http_scope(server):
    base,_=server
    for path in ['/','/studio.mjs','/overlay.mjs','/geometry.mjs','/curve-picking.mjs']:assert request(base,path)[0]==200
    assert request(base,'/missing')[0]==404
    assert request(base,'/packet',headers={'Host':'external.invalid'})[0]==403
    assert request(base,'/edit',{},headers={'Origin':'https://external.invalid'})[0]==403
    assert request(base,'/edit',{},headers={'Content-Type':'text/plain'})[0]==415


def test_browser_app(server):
    base,http=server
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
        try:
            page=browser.new_page(viewport={'width':1000,'height':900},device_scale_factor=2)
            errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
            posts=[]
            def forward(path,opts):
                assert path in ('/packet','/edit')
                cmd=json.loads(opts['body']) if opts.get('method')=='POST' else None
                if cmd is not None:posts.append(cmd)
                code,body,mime=request(base,path,cmd)
                return dict(code=code,body=body.decode(),mime=mime)
            page.expose_function('httpTestAdapter',forward)
            root=Path(__file__).resolve().parents[1]
            html=(root/'examples'/'figure_studio.html').read_text().replace('<script type="module" src="./studio.mjs"></script>','')
            page.set_content(html)
            page.evaluate("""()=>{window.fetch=async (path,opts={})=>{const r=await httpTestAdapter(path,opts);return new Response(r.body,{status:r.code,headers:{'Content-Type':r.mime}})}}""")
            def module(code):return 'data:text/javascript;base64,'+base64.b64encode(code.encode()).decode()
            component=root/'components'/'graph-interaction'
            geo=module((component/'geometry.mjs').read_text())
            picking=module((component/'curve-picking.mjs').read_text())
            overlay=module((component/'overlay.mjs').read_text().replace('./geometry.mjs',geo))
            range_tool=module((component/'range-tool.mjs').read_text().replace('./geometry.mjs',geo))
            studio=module((root/'examples'/'figure_studio.mjs').read_text().replace('./range-tool.mjs',range_tool).replace('./geometry.mjs',geo).replace('./curve-picking.mjs',picking).replace('./overlay.mjs',overlay))
            page.evaluate('async u=>{await import(u)}',studio)
            page.wait_for_function("document.querySelector('#status').textContent.startsWith('Revision 0 ·')")
            start=packet(base)
            def at(x,y,p):
                box=page.locator('#plot').bounding_box();return box['x']+x*box['width']/p['width'],box['y']+y*box['height']/p['height']
            def hit(id):
                p=packet(base);l,t,r,b=next(h['box'] for h in p['hits'] if h['id']==id);return at((l+r)/2,(t+b)/2,p)
            def wait(n):
                page.wait_for_function(f"document.querySelector('#status').textContent.startsWith('Revision {n} ·')")
                p=packet(base);assert p['revision']==n and p['data_sha256']==start['data_sha256'];return p
            x,y=hit('series:modulus');page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+90,y+40,steps=10);assert not posts;page.mouse.up();p=wait(1);moved=p['png'];assert moved!=start['png'] and len(posts)==1
            page.locator('#undo').click();assert wait(2)['png']==start['png']
            page.locator('#redo').click();assert wait(3)['png']==moved
            page.mouse.dblclick(*hit('y2-label'));page.locator('#value').fill('Loss factor');page.locator('#apply').click();assert wait(4)['axes'][0]['y2']['label']=='Loss factor'
            page.set_viewport_size({'width':650,'height':900})
            page.locator('#target').select_option('axis-domain|y2');page.locator('#editObject').click();page.locator('#low').fill('1.5');page.locator('#high').fill('0.01');page.locator('#scale').select_option('log');page.locator('#apply').click();p=wait(5);assert p['axes'][0]['y2']['min']==1.5 and p['axes'][0]['y2']['scale']=='log'
            # Direct curve editing: use a measured vertex of the right-hand series.
            q=p['series'][1]['points'][40];page.mouse.dblclick(*at(q['x'],q['y'],p));page.locator('#property').select_option('color');page.locator('#value').fill('#00aa00');page.locator('#apply').click();p=wait(6);assert p['presentation']['series'][1]['color']=='#00aa00'
            q=p['series'][1]['points'][50];page.mouse.click(*at(q['x'],q['y'],p));assert page.locator('#status').inner_text()=='loss · source row 50'
            page.mouse.dblclick(*hit('series:loss'));page.locator('#property').select_option('linewidth');page.locator('#value').fill('2.5');page.locator('#apply').click();p=wait(7);assert p['presentation']['series'][1]['linewidth']==2.5
            page.mouse.dblclick(*hit('x-label'));page.locator('#value').fill('Draft');page.locator('#cancel').click();assert packet(base)['revision']==7 and not page.locator('#editor').is_visible()
            assert len(posts)==7 and not errors,errors
            screenshot=os.environ.get('STUDIO_SCREENSHOT')
            if screenshot:page.set_viewport_size({'width':1000,'height':850});page.screenshot(path=screenshot)
        finally:browser.close()
