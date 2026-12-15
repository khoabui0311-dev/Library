"""Actual Chromium demo integration test, run as python tests/browser_renderer_smoke.py.
Requires playwright + installed Chromium, or CHROMIUM_PATH. No external network.
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
with socket.socket() as s:
    s.bind(('127.0.0.1',0));port=s.getsockname()[1]
url=f'http://127.0.0.1:{port}'
proc=subprocess.Popen([sys.executable,str(root/'examples/figure_demo.py'),str(port)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    for _ in range(80):
        try:
            with urlopen(url+'/packet',timeout=2) as r: initial=json.load(r)
            break
        except OSError:time.sleep(.1)
    else:raise RuntimeError('Demo server not available')
    digest=initial['data_sha256']
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
        page=browser.new_page(viewport={'width':1000,'height':750},device_scale_factor=2)
        errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
        page.goto(url);page.wait_for_function("document.querySelector('#status').textContent.startsWith('Revision')")
        def packet():return page.request.get(url+'/packet').json()
        def click_image(x,y,double=False):
            p=packet();r=page.locator('#overlay').bounding_box();fn=page.mouse.dblclick if double else page.mouse.click
            fn(r['x']+x*r['width']/p['width'],r['y']+y*r['height']/p['height'])
        def edit_hit(id,label,rev):
            h=next(h for h in packet()['hits'] if h['id']==id);l,t,r,b=h['box'];click_image((l+r)/2,(t+b)/2,True)
            page.locator('#value').fill(label);page.get_by_role('button',name='Apply').click()
            page.wait_for_function(f"document.querySelector('#status').textContent.startsWith('Revision {rev} ·')")
            assert packet()['data_sha256']==digest
        edit_hit('y2-label','Loss factor',1)
        assert packet()['axes']['y2']['label']=='Loss factor'
        page.set_viewport_size({'width':510,'height':680})
        edit_hit('x-label','Temperature (deg C)',2)
        assert packet()['axes']['x']['label']=='Temperature (deg C)'
        edit_hit('series:loss','Loss response',3)
        p=packet();v=p['series'][1]['points'][40];click_image(v['x'],v['y']);assert page.locator('#status').inner_text()=='loss · source row 40'
        stale=page.request.post(url+'/edit',data=dict(graph_id='dma-demo',base_revision=0,kind='title',object_id='title',value='Stale'))
        assert stale.status==409 and packet()['revision']==3
        assert not errors,errors
        page.set_viewport_size({'width':1000,'height':750});page.screenshot(path=str(root/'examples'/'bridge_browser_preview.png'))
        browser.close()
    print('PASS Chromium DPR=2: axis and legend edits, resize, row picking, stale rejection, unchanged data SHA256')
finally:
    proc.terminate();proc.wait(timeout=10)
