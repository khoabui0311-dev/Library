import pytest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'examples'))
from workspace_app import API, build
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"components"/"graph-interaction"))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"components"/"workbook"))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"components"/"electrochemistry"))
from project_store import ProjectStore


def make(tmp_path):
    w,r=build(tmp_path/'templates.json')
    return API(w,r,ProjectStore(tmp_path/'graphs.json'))


def ident(p):return dict(graph_id=p['graph_id'],view_id=p['view_id'],base_revision=p['revision'])


def test_save_restart_and_restore(tmp_path):
    a=make(tmp_path);assert a.checkpoint_status()==dict(enabled=True,dirty=True,generation=0)
    p=a.dispatch('/open',{'graph_id':'dma'})
    q=a.dispatch('/edit',{**ident(p),'kind':'axis-label','object_id':'y2','value':'Loss factor'})
    assert a.dispatch('/checkpoint/save',{'expected_generation':0})==dict(enabled=True,dirty=False,generation=1)
    b=make(tmp_path);assert b.checkpoint_status()==dict(enabled=True,dirty=False,generation=1)
    z=b.dispatch('/open',{'graph_id':'dma'});assert z['png']==q['png'] and z['view_id']!=q['view_id'] and z['presentation']==q['presentation']
    changed=b.dispatch('/edit',{**ident(z),'kind':'title','object_id':'title','value':'Unsaved'})
    assert b.checkpoint_status()['dirty']
    with pytest.raises(ValueError):b.dispatch('/checkpoint/restore',{'expected_generation':1,'confirm':True})
    b.dispatch('/close',ident(changed))
    with pytest.raises(ValueError):b.dispatch('/checkpoint/restore',{'expected_generation':1,'confirm':False})
    assert b.dispatch('/checkpoint/restore',{'expected_generation':1,'confirm':True})['dirty'] is False
    assert b.dispatch('/open',{'graph_id':'dma'})['png']==q['png']


def test_corrupt_startup_preserved(tmp_path):
    p=tmp_path/'graphs.json';p.write_bytes(b'{')
    with pytest.raises(ValueError):make(tmp_path)
    assert p.read_bytes()==b'{'


def test_stale_save(tmp_path):
    a=make(tmp_path);a.dispatch('/checkpoint/save',{'expected_generation':0})
    with pytest.raises(ValueError):a.dispatch('/checkpoint/save',{'expected_generation':0})
    assert not a.checkpoint_status()['dirty']


def test_browser_checkpoint(tmp_path):
    from test_workspace_app_browser import load
    from playwright.sync_api import sync_playwright
    import os
    a=make(tmp_path)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
        try:
            page=browser.new_page();load(page,a)
            status=page.locator('#checkpointStatus');status.filter(has_text='Unsaved changes').wait_for()
            page.locator('#saveWorkspace').click();status.filter(has_text='Saved · generation 1').wait_for()
            page.locator('#graphs').select_option('dma');page.locator('#open').click()
            card=page.locator('article[data-graph="dma"]');card.locator('.status').filter(has_text='Revision 0').wait_for()
            card.get_by_role('button',name='Undo',exact=True).click();status.filter(has_text='Saved · generation 1').wait_for()
            # The status text above is already there before Undo; wait until the card has finished (layer unlocked,
            # image loaded) so the double-click is not dropped while it is busy (flaky in CI otherwise).
            page.wait_for_function("""()=>{const a=document.querySelector('article[data-graph="dma"]');const l=a.querySelector('.layer'),i=a.querySelector('img');
              return l.style.pointerEvents!=='none'&&i.complete&&i.naturalWidth>0}""")
            # Rename via actual double-click on title hit.
            p=a.w.snapshot_documents()[0];assert p['revision']==0
            packet=a.w._graphs['dma']['packet'];l,t,r,b=next(h['box'] for h in packet['hits'] if h['id']=='title');box=card.locator('img').bounding_box()
            page.mouse.dblclick(box['x']+(l+r)/2*box['width']/packet['width'],box['y']+(t+b)/2*box['height']/packet['height'])
            card.locator('form input').fill('Unsaved DMA');card.get_by_role('button',name='Apply',exact=True).click();status.filter(has_text='Unsaved changes').wait_for()
            assert page.locator('#restoreWorkspace').is_disabled()
            card.get_by_role('button',name='Close',exact=True).click();card.wait_for(state='detached')
            page.on('dialog',lambda d:d.accept());page.locator('#restoreWorkspace').click();status.filter(has_text='Saved · generation 1').wait_for()
            assert a.w.snapshot_documents()[0]['title']=='Synthetic DMA'
        finally:browser.close()


def test_scientific_http_checkpoint(tmp_path,monkeypatch):
    import base64,json,threading
    from test_analysis_workspace import DATA, OPTIONS, BIND
    from test_workspace_app import req
    from workspace_app import make_server
    a=make(tmp_path);http=make_server(a);thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    base=f'http://127.0.0.1:{http.server_port}'
    def post(path,body):
        code,raw=req(base,path,body);assert code==200,raw;return json.loads(raw)
    try:
        post('/import',dict(raw_base64=base64.b64encode(DATA).decode(),format='csv',dataset_id='d',graph_id='g',options=OPTIONS,bindings=BIND))
        p=post('/open',{'graph_id':'g'});c=dict(ident(p),kind='analysis-range',panel_id='panel-1',series_id='scan',bounds=[0,4],data_sha256=p['data_sha256'])
        review=post('/selection',c);run=post('/fit',dict(command=c,reviewed=review,run_id='r'))
        f=post('/open',{'graph_id':run['graphs']['fit']});book=post('/workbook',ident(p));assert run['result']['parameters']['slope']==pytest.approx(2)
        def forbidden(*args,**kwargs):raise AssertionError('No solver replay')
        monkeypatch.setattr('analysis_workspace.run_linear',forbidden)
        assert post('/checkpoint/save',{'expected_generation':0})['dirty'] is False
        post('/close',ident(p));post('/close',ident(f))
        assert post('/checkpoint/restore',{'expected_generation':1,'confirm':True})['dirty'] is False
        new=post('/open',{'graph_id':'g'});z=post('/open',{'graph_id':run['graphs']['fit']})
        assert new['view_id']!=p['view_id'] and z['png']==f['png']
        assert post('/workbook',ident(new))==book and post('/result',{'run_id':'r'})==run['result']
        pt=z['series'][1]['points'][2];pick=post('/pick',{'command':dict(ident(z),dpi=z['dpi'],data_sha256=z['data_sha256']),'pick':dict(kind='point',seriesId='derived',rowId=pt['rowId'],index=2)})
        assert not pick['measured'] and pick['source_row_id']=='record-4'
        restarted=make(tmp_path);assert restarted.checkpoint_status()['dirty'] is False and restarted.dispatch('/result',{'run_id':'r'})==run['result']
    finally:http.shutdown();http.server_close();thread.join()
