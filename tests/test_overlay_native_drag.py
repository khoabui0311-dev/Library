"""GI-DOM-01: native drag-and-drop must not abort an object move (pointercancel after dragstart)."""
import base64, os
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE=Path(__file__).resolve().parents[1]/'components'/'graph-interaction'


def data_url(text):return 'data:text/javascript;base64,'+base64.b64encode(text.encode()).decode()


def test_layer_cancels_native_dragstart_and_dispose_removes_it():
    geometry=data_url((BASE/'geometry.mjs').read_text())
    overlay=data_url((BASE/'overlay.mjs').read_text().replace('./geometry.mjs',geometry))
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
        try:
            page=browser.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.set_content('<div id="stage" style="position:relative"><img id="plot"><div id="layer" style="position:absolute;inset:0"></div></div>')
            result=page.evaluate("""async(url)=>{const {attachOverlay}=await import(url);const $=id=>document.getElementById(id);
              const fire=()=>{const e=new Event('dragstart',{bubbles:true,cancelable:true});$('layer').dispatchEvent(e);return e.defaultPrevented};
              const before=fire();const c=attachOverlay({stage:$('stage'),image:$('plot'),layer:$('layer'),onEdit(){},onMove(){}});
              const attached=fire();c.dispose();return [before,attached,fire()]}""",overlay)
            assert result==[False,True,False] and not errors,errors
        finally:browser.close()
