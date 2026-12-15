"""Real Chromium multi-graph overlay + scheduler + Python workspace callback.
No native HTTP navigation: local modules loaded directly in about:blank.
"""
import base64
import os
import sys
from pathlib import Path
import pytest
from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parents[1] / 'components' / 'graph-interaction'
sys.path.insert(0, str(BASE))
from workspace import Workspace
from test_workspace import docs


def url(code):
    return 'data:text/javascript;base64,' + base64.b64encode(code.encode()).decode()


@pytest.fixture
def app():
    w = Workspace()
    for d in docs():
        w.add(d)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'), args=['--no-sandbox'])
        page = browser.new_page(viewport={'width':1100,'height':800}, device_scale_factor=2)
        errors=[]
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.set_content('''<style>main{display:grid;grid-template-columns:1fr 1fr;gap:12px}.stage{position:relative}.stage img{display:block;width:100%}.layer{position:absolute;inset:0}</style><main><div class="stage" id="dma"><img><div class="layer"></div></div><div class="stage" id="ftir"><img><div class="layer"></div></div></main>''')
        page.expose_function('pyPreview', w.preview)
        page.expose_function('pyEdit', w.edit)
        page.expose_function('pyClose', w.close)
        page.expose_function('pyOpen', w.open)
        geo = url((BASE/'geometry.mjs').read_text())
        overlay = url((BASE/'overlay.mjs').read_text().replace('./geometry.mjs', geo))
        sched = url((BASE/'render-scheduler.mjs').read_text())
        views = url((BASE/'workspace-views.mjs').read_text().replace('./render-scheduler.mjs', sched))
        page.evaluate('''async ([o,v])=>{
          const {attachOverlay}=await import(o),{createWorkspaceViews}=await import(v);
          window.controls={}; window.edits=[]; window.picks=[]; window.calls=[]; window.gates={};
          window.waitGate=key=>new Promise(resolve=>gates[key]=resolve);
          window.manager=createWorkspaceViews(async(c,dpi)=>{
            calls.push([c.graph_id,c.base_revision,dpi]);
            const p=await pyPreview(c,dpi);
            if(window.hold===dpi)await waitGate('preview');
            return p;
          });
          window.cmd=(p,extra={})=>({...extra,graph_id:p.graph_id,view_id:p.view_id,base_revision:p.revision});
          window.apply=async(id,c)=>{const p=controls[id].current();edits.push(c);const next=await pyEdit(cmd(p,c));return manager.publishEdit(next);};
          window.openGraph=async id=>{
            const stage=document.getElementById(id);
            const ctrl=attachOverlay({stage,image:stage.querySelector('img'),layer:stage.querySelector('.layer'),onEdit:(h,p)=>picks.push([id,h.id,p.revision]),onMove:c=>apply(id,c)});
            controls[id]=ctrl;return manager.mount(await pyOpen(id),ctrl);
          };
          window.closeGraph=async id=>{const p=controls[id].current();await pyClose(cmd(p));manager.detach(id);delete controls[id];};
          await openGraph('dma');await openGraph('ftir');
        }''',[overlay,views])
        try:
            yield page,w
            assert not errors,errors
        finally:
            browser.close()


def at(page, gid, hitid):
    p=page.evaluate('id=>controls[id].current()',gid)
    l,t,r,b=next(h['box'] for h in p['hits'] if h['id']==hitid)
    box=page.locator('#'+gid+' img').bounding_box()
    return box['x']+(l+r)/2*box['width']/p['width'],box['y']+(t+b)/2*box['height']/p['height']


def test_two_overlays_drag_and_previews(app):
    page,_=app
    a,b=page.evaluate("()=>[controls.dma.current(),controls.ftir.current()]")
    page.mouse.dblclick(*at(page,'ftir','x-label'))
    page.mouse.dblclick(*at(page,'dma','y2-label'))
    assert page.evaluate('picks')==[['ftir','x-label',0],['dma','y2-label',0]]
    x,y=at(page,'dma','series:modulus');page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+55,y+20,steps=8);page.mouse.up()
    page.wait_for_function('controls.dma.current().revision===1')
    assert page.evaluate('edits.length')==1
    assert page.evaluate('controls.ftir.current()')==b
    result=page.evaluate("async()=>await Promise.all([manager.preview('dma',180),manager.preview('ftir',160)])")
    assert [r['status'] for r in result]==['displayed','displayed']
    assert page.evaluate('controls.dma.current().data_sha256')==a['data_sha256']
    assert page.evaluate('controls.ftir.current().data_sha256')==b['data_sha256']
    assert page.evaluate('controls.dma.current().dpi')==180
    assert page.evaluate('controls.ftir.current().dpi')==160
    page.mouse.dblclick(*at(page,'ftir','x-label'))
    assert page.evaluate('picks.at(-1)')==['ftir','x-label',0]


def test_close_reopen_during_preview(app):
    page,_=app
    old=page.evaluate('controls.dma.current().view_id')
    page.evaluate("()=>{window.hold=180;window.oldPreview=manager.preview('dma',180)}")
    page.wait_for_function('!!gates.preview')
    page.evaluate("async()=>{await closeGraph('dma');await openGraph('dma')}")
    new=page.evaluate('controls.dma.current().view_id');assert new!=old
    page.evaluate('()=>gates.preview()')
    assert page.evaluate('async()=>await oldPreview')['status']=='closed'
    assert page.evaluate('controls.dma.current().view_id')==new
    assert page.evaluate('controls.dma.current().dpi')==120


def test_latest_ticket_rechecked_after_actual_decode(app):
    page,_=app
    # Delay completion after real native PNG decode, not before renderer reply.
    page.evaluate('''()=>{const decode=Image.prototype.decode;let first=true;Image.prototype.decode=async function(){await decode.call(this);if(first){first=false;await waitGate('decode')}}}''')
    page.evaluate("()=>{window.oldPreview=manager.preview('dma',180)}")
    page.wait_for_function('!!gates.decode')
    page.evaluate("()=>{window.hold=200;window.newPreview=manager.preview('dma',200)}")
    page.wait_for_function('!!gates.preview')
    page.evaluate('()=>gates.decode()')
    assert page.evaluate('async()=>await oldPreview')['status']=='superseded'
    assert page.evaluate('controls.dma.current().dpi')==120
    page.evaluate('()=>gates.preview()')
    assert page.evaluate('async()=>await newPreview')['status']=='displayed'
    assert page.evaluate('controls.dma.current().dpi')==200


def test_edit_invalidates_pending_preview(app):
    page,_=app
    page.evaluate("()=>{window.hold=180;window.oldPreview=manager.preview('dma',180)}")
    page.wait_for_function('!!gates.preview')
    assert page.evaluate("async()=>await apply('dma',{kind:'series-color',object_id:'loss',value:'#00aa00'})")
    changed=page.evaluate('controls.dma.current()');assert changed['revision']==1
    page.evaluate('()=>gates.preview()')
    assert page.evaluate('async()=>await oldPreview')['status']=='superseded'
    assert page.evaluate('controls.dma.current()')==changed
