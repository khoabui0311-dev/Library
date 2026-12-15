"""Chromium -> presentation transaction -> Matplotlib -> Chromium, without HTTP."""
import base64
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from test_transactions import sample, cmd
BASE=Path(__file__).resolve().parents[1]/'components'/'graph-interaction'
sys.path.insert(0,str(BASE))
from transactions import History
from figure_document import overlay_packet


def url(code):return 'data:text/javascript;base64,'+base64.b64encode(code.encode()).decode()


def test_drag_undo_redo_and_edit():
    h=History(sample()); start=overlay_packet(h.document()); calls=[]
    def apply(c):
        calls.append(c)
        if c['kind']=='undo':return h.undo(c,overlay_packet)
        if c['kind']=='redo':return h.redo(c,overlay_packet)
        return h.apply(c,overlay_packet)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
        try:
            page=browser.new_page(viewport={'width':1000,'height':750},device_scale_factor=2)
            page.set_content('<style>#stage{position:relative;width:min(100%,720px)}#plot{display:block;width:100%}#overlay{position:absolute;inset:0}</style><div id="stage"><img id="plot"><div id="overlay"></div></div><button id="undo">Undo</button><button id="redo">Redo</button><input id="label"><button id="apply">Apply</button>')
            page.expose_function('applyPython',apply)
            geo=url((BASE/'geometry.mjs').read_text()); module=url((BASE/'overlay.mjs').read_text().replace('./geometry.mjs',geo))
            page.evaluate('''async u=>{const {attachOverlay}=await import(u);let selected;const $=id=>document.getElementById(id);window.send=async c=>{const p=await applyPython(c);if(p)await ctrl.show(p)};window.ctrl=attachOverlay({stage:$('stage'),image:$('plot'),layer:$('overlay'),onMove:send,onEdit:h=>{selected=h;$('label').value=h.text||''}});const cmd=(kind,object_id,value)=>({graph_id:ctrl.current().graph_id,base_revision:ctrl.current().revision,kind,object_id,value});$('undo').onclick=()=>send(cmd('undo'));$('redo').onclick=()=>send(cmd('redo'));$('apply').onclick=()=>send(cmd(selected.kind,selected.object_id,$('label').value));}''',module)
            assert page.evaluate('p=>ctrl.show(p)',start)
            def at(hit_id):
                p=page.evaluate('ctrl.current()'); l,t,r,b=next(q['box'] for q in p['hits'] if q['id']==hit_id); box=page.locator('#plot').bounding_box()
                return box['x']+(l+r)/2*box['width']/p['width'],box['y']+(t+b)/2*box['height']/p['height']
            def wait(rev):
                page.wait_for_function(f'ctrl.current().revision==={rev}')
                assert page.evaluate('ctrl.current().data_sha256')==start['data_sha256']
            x,y=at('series:a');page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+90,y+40,steps=10);assert not calls;page.mouse.up();wait(1)
            moved=page.evaluate('ctrl.current().png');assert moved!=start['png'] and len(calls)==1
            page.locator('#undo').click();wait(2);assert page.evaluate('ctrl.current().png')==start['png']
            page.locator('#redo').click();wait(3);assert page.evaluate('ctrl.current().png')==moved
            page.mouse.dblclick(*at('y2-label'));page.locator('#label').fill('Loss factor');page.locator('#apply').click();wait(4)
            assert h.document()['axes']['y2']['label']=='Loss factor' and len(calls)==4
        finally:browser.close()
