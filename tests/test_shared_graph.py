"""Real DOM range gestures with local HTTP test transport, no native navigation."""
import json
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from playwright.sync_api import sync_playwright
from test_studio_canonical import studio, packet, command, data_url, ROOT, BASE
import pytest


def test_range_read_only_api(studio):
    p=packet(studio);intent=dict(kind='analysis-range',graph_id=p['graph_id'],base_revision=p['revision'],data_sha256=p['data_sha256'],panel_id='panel-1',series_id='loss',bounds=[40,60])
    def request(body):
        with urlopen(Request(studio+'/selection',json.dumps(body).encode(),{'Content-Type':'application/json'}),timeout=10) as r:return json.load(r)
    q=request(intent);assert q['row_ids']==list(range(20,41)) and not q['fit_executed']
    assert packet(studio)==p
    v=command(studio,p,'axis-domain',object_id='x',value={'limits':[30,80],'scale':'linear'})
    assert v['data_sha256']==p['data_sha256']
    with pytest.raises(HTTPError) as e:request(intent)
    assert e.value.code==409


def test_shared_range_browser(studio,tmp_path):
    geometry=data_url((BASE/'geometry.mjs').read_text());picking=data_url((BASE/'curve-picking.mjs').read_text())
    overlay=data_url((BASE/'overlay.mjs').read_text().replace('./geometry.mjs',geometry));range_tool=data_url((BASE/'range-tool.mjs').read_text().replace('./geometry.mjs',geometry))
    js=data_url((ROOT/'examples'/'figure_studio.mjs').read_text().replace('./geometry.mjs',geometry).replace('./curve-picking.mjs',picking).replace('./overlay.mjs',overlay).replace('./range-tool.mjs',range_tool))
    html=(ROOT/'examples'/'figure_studio.html').read_text().replace('./studio.mjs',js)
    posts=[]
    def transport(path,body=None):
        assert path in ('/packet','/edit','/selection')
        if body:posts.append((path,json.loads(body)))
        req=studio+path if body is None else Request(studio+path,body.encode(),{'Content-Type':'application/json'})
        try:
            with urlopen(req,timeout=10) as r:return {'ok':True,'data':json.load(r)}
        except HTTPError as e:return {'ok':False,'data':json.load(e)}
    p=packet(studio);digest=p['data_sha256']
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1000,'height':900},device_scale_factor=2)
        errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        page.expose_function('testTransport',transport)
        page.evaluate("() => {window.fetch=async (path,opts)=>{const r=await window.testTransport(path,opts?.body??null);return {ok:r.ok,json:async()=>r.data}}}")
        page.set_content(html);page.wait_for_function("document.querySelector('#status').textContent.startsWith('Revision 0 ·')")
        def drag(a,b,cancel=False):
            q=packet(studio);l,t,r,d=q['plot_box'];rect=page.locator('#plot').bounding_box();sx=rect['width']/q['width'];sy=rect['height']/q['height']
            x=lambda f:rect['x']+(l+f*(r-l))*sx
            y=rect['y']+(t+.8*(d-t))*sy
            page.mouse.move(x(a),y);page.mouse.down();page.mouse.move(x(b),y,steps=6)
            if cancel:page.keyboard.press('Escape')
            page.mouse.up()
        page.locator('#tool').select_option('analysis');page.locator('#seriesTarget').select_option('loss')
        drag(.251,.749);page.wait_for_function("document.querySelector('#selectionReview').textContent.includes('no fit executed')")
        assert posts[-1][0]=='/selection' and packet(studio)==p
        assert '39 measured rows' in page.locator('#selectionReview').inner_text()
        count=len(posts);drag(.3,.7,True);assert len(posts)==count
        page.set_viewport_size({'width':650,'height':900});page.locator('#tool').select_option('zoom');drag(.25,.75)
        page.wait_for_function("document.querySelector('#status').textContent.startsWith('Revision 1 ·')")
        q=packet(studio);assert q['data_sha256']==digest and q['axes'][0]['x']['min']==pytest.approx(40,abs=.4) and q['axes'][0]['x']['max']==pytest.approx(80,abs=.4)
        assert posts[-1][0]=='/edit' and not page.locator('#selectionReview').inner_text()
        page.locator('#undo').click();page.wait_for_function("document.querySelector('#status').textContent.startsWith('Revision 2 ·')")
        assert packet(studio)['png']==p['png']
        page.locator('#tool').select_option('edit');q=packet(studio);h=next(h for h in q['hits'] if h['id']=='y2-label');l,t,r,b=h['box'];rect=page.locator('#plot').bounding_box()
        page.mouse.dblclick(rect['x']+(l+r)/2*rect['width']/q['width'],rect['y']+(t+b)/2*rect['height']/q['height']);page.locator('#value').fill('Loss factor');page.locator('#apply').click();page.wait_for_function("document.querySelector('#status').textContent.startsWith('Revision 3 ·')")
        assert packet(studio)['data_sha256']==digest and not errors,errors
        browser.close()
