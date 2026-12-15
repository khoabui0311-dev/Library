"""Independent integration regression suite for the canonical Figure Studio demo."""
import base64
import json
import os
import sys
import threading
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError
import pytest
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'components'/'graph-interaction'
sys.path.insert(0,str(ROOT/'examples'))
from figure_studio import make_server


@pytest.fixture
def studio():
    with make_server() as http:
        thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        try:yield f'http://127.0.0.1:{http.server_port}'
        finally:http.shutdown();thread.join()


def get(url,path='/packet',headers=None):
    with urlopen(Request(url+path,headers=headers or {}),timeout=10) as r:return r.read()


def packet(url):return json.loads(get(url))


def command(url,p,kind,**kwargs):
    body=dict(graph_id=p['graph_id'],base_revision=p['revision'],kind=kind,**kwargs)
    with urlopen(Request(url+'/edit',json.dumps(body).encode(),{'Content-Type':'application/json'}),timeout=10) as r:return json.load(r)


def style(p,id):return next(s for s in p['presentation']['series'] if s['id']==id)


def test_domain_style_history(studio):
    p=packet(studio);digest=p['data_sha256']
    q=command(studio,p,'axis-domain',object_id='y2',value={'limits':[.01,2],'scale':'log'})
    assert q['axes'][0]['y2']['scale']=='log' and q['axes'][0]['y']==p['axes'][0]['y']
    r=command(studio,q,'series-color',object_id='loss',value='#008844')
    assert style(r,'loss')['color']=='#008844' and r['png']!=q['png']
    s=command(studio,r,'series-linewidth',object_id='loss',value=3)
    assert style(s,'loss')['linewidth']==3
    u=command(studio,s,'undo');assert u['png']==r['png']
    v=command(studio,u,'redo');assert v['png']==s['png']
    assert [a['revision'] for a in (p,q,r,s,u,v)]==list(range(6))
    assert all(a['data_sha256']==digest for a in (p,q,r,s,u,v))


def test_legend_anchor_and_rollback(studio):
    p=packet(studio);q=command(studio,p,'legend',object_id='legend',panel_id='panel-1',anchor={'x':.42,'y':.8})
    l,t,r,b=q['plot_box'];h=next(h for h in q['hits'] if h['id']=='legend')
    assert (h['box'][0]-l)/(r-l)==pytest.approx(.42,abs=.01)
    assert (b-h['box'][1])/(b-t)==pytest.approx(.8,abs=.01)
    with pytest.raises(HTTPError) as e:command(studio,q,'axis-domain',object_id='y',value={'limits':[0,2],'scale':'log'})
    assert e.value.code==409 and packet(studio)['revision']==1
    u=command(studio,q,'undo');assert u['png']==p['png'] and u['data_sha256']==p['data_sha256']
    v=command(studio,u,'redo');assert v['png']==q['png']


def test_noop_stale_redo(studio):
    p=packet(studio);q=command(studio,p,'series-label',object_id='loss',value=style(p,'loss')['label'])
    assert q['revision']==0
    r=command(studio,q,'title',object_id='title',value='Changed')
    u=command(studio,r,'undo')
    with pytest.raises(HTTPError):command(studio,r,'redo')
    v=command(studio,u,'title',object_id='title',value='Different')
    w=command(studio,v,'redo');assert w['revision']==v['revision'] and w['png']==v['png']


def test_local_http_boundary(studio):
    assert b'Figure Studio' in get(studio,'/') and b'function attachOverlay' in get(studio,'/overlay.mjs')
    for path,headers,code in [('/missing',{},404),('/packet',{'Origin':'https://example.org'},403),('/packet',{'Host':'example.org'},403)]:
        with pytest.raises(HTTPError) as e:get(studio,path,headers)
        assert e.value.code==code
    assert packet(studio)['revision']==0


def data_url(text):return 'data:text/javascript;base64,'+base64.b64encode(text.encode()).decode()


def test_browser_dom_http(studio,tmp_path):
    # The browser runs real production demo JS and pointer events; a test shim
    # forwards JSON requests to the actual local HTTP server. No direct localhost navigation.
    geometry=data_url((BASE/'geometry.mjs').read_text())
    picking=data_url((BASE/'curve-picking.mjs').read_text())
    overlay=data_url((BASE/'overlay.mjs').read_text().replace('./geometry.mjs',geometry))
    range_tool=data_url((BASE/'range-tool.mjs').read_text().replace('./geometry.mjs',geometry))
    js=data_url((ROOT/'examples'/'figure_studio.mjs').read_text().replace('./range-tool.mjs',range_tool).replace('./geometry.mjs',geometry).replace('./curve-picking.mjs',picking).replace('./overlay.mjs',overlay))
    html=(ROOT/'examples'/'figure_studio.html').read_text().replace('./studio.mjs',js)
    def transport(path,body=None):
        assert path in ('/packet','/edit')
        req=studio+path if body is None else Request(studio+path,body.encode(),{'Content-Type':'application/json'})
        try:
            with urlopen(req,timeout=10) as r:return {'ok':True,'data':json.load(r)}
        except HTTPError as e:return {'ok':False,'data':json.load(e)}
    digest=packet(studio)['data_sha256']
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1000,'height':750},device_scale_factor=2)
        errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        page.expose_function('testTransport',transport)
        page.evaluate("() => {window.fetch=async (path,opts)=>{const r=await window.testTransport(path,opts?.body??null);return {ok:r.ok,json:async()=>r.data}}}")
        page.set_content(html)
        def revision(n):
            page.wait_for_function(f"document.querySelector('#status').textContent.startsWith('Revision {n} ·')")
            assert packet(studio)['data_sha256']==digest
        def coords(x,y):
            p=packet(studio);r=page.locator('#plot').bounding_box();return r['x']+x*r['width']/p['width'],r['y']+y*r['height']/p['height']
        def edit_hit(id):
            h=next(h for h in packet(studio)['hits'] if h['id']==id);l,t,r,b=h['box'];page.mouse.dblclick(*coords((l+r)/2,(t+b)/2))
            page.locator('#editor').wait_for(state='visible')
        revision(0)
        edit_hit('y2-label');page.locator('#value').fill('Loss factor');page.locator('#apply').click();revision(1)
        page.set_viewport_size({'width':650,'height':800})
        edit_hit('panel-1:y2:ticks');page.locator('#low').fill('0.01');page.locator('#high').fill('2');page.locator('#scale').select_option('log');page.locator('#apply').click();revision(2)
        assert packet(studio)['axes'][0]['y2']['scale']=='log'
        # Double-click the actual measured curve, not the legend.
        v=packet(studio)['series'][1]['points'][40];page.mouse.dblclick(*coords(v['x'],v['y']));page.locator('#editor').wait_for(state='visible')
        page.locator('#property').select_option('color');page.locator('#value').fill('#008844');page.locator('#apply').click();revision(3)
        assert style(packet(studio),'loss')['color']=='#008844'
        p=packet(studio);h=next(h for h in p['hits'] if h['id']=='legend');l,t,r,b=h['box'];x,y=coords((l+r)/2,(t+b)/2)
        page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+55,y+45,steps=6);page.mouse.up();revision(4)
        moved=packet(studio)['png'];page.locator('#undo').click();revision(5);assert packet(studio)['png']==p['png']
        page.locator('#redo').click();revision(6);assert packet(studio)['png']==moved
        page.locator('#target').select_option('title|title');page.locator('#editObject').click();page.locator('#value').fill('Not committed');page.keyboard.press('Escape');assert packet(studio)['revision']==6
        v=packet(studio)['series'][1]['points'][40];page.mouse.click(*coords(v['x'],v['y']));assert page.locator('#status').inner_text()=='loss · source row 40'
        assert not errors,errors
        page.set_viewport_size({'width':1000,'height':750});page.screenshot(path=os.environ.get('KPA_SCREENSHOT',str(tmp_path/'studio.png')))
        browser.close()
