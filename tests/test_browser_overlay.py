"""Real Chromium DOM gestures against an actual Matplotlib PNG, no localhost navigation."""
import base64
import os
import sys
from pathlib import Path
import pytest
from matplotlib.figure import Figure
from playwright.sync_api import sync_playwright

BASE=Path(__file__).resolve().parents[1]/'components'/'graph-interaction'
sys.path.insert(0,str(BASE))
from render_bridge import preview


def packet(rev=0, anchor=None):
    fig=Figure(figsize=(6,4),dpi=120,layout='constrained')
    ax=fig.subplots(); ax2=ax.twinx()
    ax.plot([20,40,60,80,100],[1000,900,80,10,3],label='Modulus')
    ax2.plot([20,40,60,80,100],[.05,.2,1,.2,.05],label='Loss')
    ax.set_yscale('log'); ax.set_xlabel('Temperature (°C)'); ax.set_ylabel('Modulus (MPa)'); ax2.set_ylabel('Loss factor')
    kw={} if anchor is None else dict(bbox_to_anchor=(anchor['x'],anchor['y']),bbox_transform=ax.transAxes,borderaxespad=0)
    leg=ax.legend(loc='upper left',**kw)
    return preview(fig,'dma',rev,[('p',ax,ax2)],[('legend','p','legend',leg,3),('entry','p','legend_entry',leg.get_texts()[0],4)])


def url(code):return 'data:text/javascript;base64,'+base64.b64encode(code.encode()).decode()

@pytest.fixture(scope='module')
def browser():
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox']);yield b;b.close()

@pytest.fixture
def demo(browser):
    page=browser.new_page(viewport={'width':1000,'height':750},device_scale_factor=2)
    page.set_content('<style>#stage{position:relative;width:min(100%,720px)}#plot{display:block;width:100%}#overlay{position:absolute;inset:0}</style><div id="stage"><img id="plot"><div id="overlay"></div></div><button id="keyboard">Edit right axis</button>')
    geo=url((BASE/'geometry.mjs').read_text()); module=url((BASE/'overlay.mjs').read_text().replace('./geometry.mjs',geo))
    page.evaluate('''async u=>{const {attachOverlay}=await import(u);window.events=[];window.ctrl=attachOverlay({stage:document.querySelector('#stage'),image:document.querySelector('#plot'),layer:document.querySelector('#overlay'),onEdit:h=>events.push(['edit',h.id]),onMove:c=>events.push(['move',c])});document.querySelector('#keyboard').onclick=()=>ctrl.editById('p:y2:label')}''',module)
    p=packet();assert page.evaluate('p=>ctrl.show(p)',p);yield page,p;page.close()


def at(page,p,box):
    r=page.locator('#plot').bounding_box();return r['x']+(box[0]+box[2])/2*r['width']/p['width'],r['y']+(box[1]+box[3])/2*r['height']/p['height']

def hit(p,id):return next(h for h in p['hits'] if h['id']==id)['box']


def test_doubleclick_resize_and_keyboard(demo):
    page,p=demo
    page.mouse.dblclick(*at(page,p,hit(p,'p:y2:label')))
    page.set_viewport_size({'width':510,'height':680})
    page.mouse.dblclick(*at(page,p,hit(p,'entry')))
    page.locator('#keyboard').focus();page.keyboard.press('Enter')
    assert page.evaluate('events')==[['edit','p:y2:label'],['edit','entry'],['edit','p:y2:label']]


def test_drag_once_and_rerender(demo):
    page,p=demo; x,y=at(page,p,hit(p,'entry'));page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+90,y+40,steps=10)
    assert page.evaluate('events')==[]
    page.mouse.up();events=page.evaluate('events');assert len(events)==1 and events[0][0]=='move'
    c=events[0][1];assert c['object_id']=='legend' and c['base_revision']==0
    next=packet(1,c['anchor']);assert page.evaluate('p=>ctrl.show(p)',next)
    a=next['axes'][0]['box'];b=hit(next,'legend');assert (b[0]-a[0])/(a[2]-a[0])==pytest.approx(c['anchor']['x'],abs=.01)
    assert (a[3]-b[1])/(a[3]-a[1])==pytest.approx(c['anchor']['y'],abs=.01)
    assert page.evaluate('ctrl.current().revision')==1


def test_cancel_and_small_move(demo):
    page,p=demo;l,t,r,b=hit(p,'legend');x,y=at(page,p,[l,t,l+4,b])
    page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+80,y+30);page.keyboard.press('Escape');page.mouse.up()
    page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+1,y+1);page.mouse.up()
    assert page.evaluate('events')==[]


def test_stale_and_invalid_packet(demo):
    page,p=demo;assert page.evaluate('p=>ctrl.show(p)',packet(2))
    assert not page.evaluate('p=>ctrl.show(p)',p)
    assert page.evaluate('async p=>{try{await ctrl.show({...p,revision:3,width:p.width+1});return false}catch{return true}}',p)
    assert page.evaluate('ctrl.current().revision')==2


def test_latest_decode_wins(demo):
    page,p=demo
    result=page.evaluate('async ([a,b])=>await Promise.all([ctrl.show(a),ctrl.show(b)])',[packet(1),packet(2)])
    assert result==[False,True] and page.evaluate('ctrl.current().revision')==2


def test_pending_newer_rejects_old(demo):
    page,p=demo
    result=page.evaluate('async ([a,b])=>await Promise.all([ctrl.show(a),ctrl.show(b)])',[packet(2),packet(1)])
    assert result==[True,False] and page.evaluate('ctrl.current().revision')==2


def test_pointercancel(demo):
    page,p=demo;x,y=at(page,p,hit(p,'entry'))
    page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+80,y+30)
    page.evaluate("document.querySelector('#overlay').dispatchEvent(new PointerEvent('pointercancel',{pointerId:1,bubbles:true}))")
    page.mouse.up();assert page.evaluate('events')==[]
