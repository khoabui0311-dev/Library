"""HTTP adapter tests; real renderer path is tested when repo dependencies exist."""
import json
from pathlib import Path
import sys
import threading
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'examples'))
from workspace_app import API, BASE, build, make_server, samples

class Fake:
    def __init__(self):self.calls=[]
    def __getattr__(self,name):
        def call(*args):
            self.calls.append((name,args))
            if name=='save_template':return {'revision':1},{}
            if name=='list':return []
            return {'method':name}
        return call

@pytest.fixture
def server():
    w,r=Fake(),Fake();http=make_server(API(w,r))
    th=threading.Thread(target=http.serve_forever,daemon=True);th.start()
    try:yield f'http://127.0.0.1:{http.server_port}',w,r
    finally:http.shutdown();http.server_close();th.join()

def req(base,path,body=None,headers=None):
    h={} if headers is None else dict(headers)
    data=None if body is None else json.dumps(body).encode()
    if data is not None:h.setdefault('Content-Type','application/json')
    try:
        with urlopen(Request(base+path,data=data,headers=h),timeout=10) as r:return r.status,r.read()
    except HTTPError as e:return e.code,e.read()

@pytest.mark.parametrize('path,body,method',[('/open',{'graph_id':'dma'},'open'),('/close',{'graph_id':'dma'},'close'),('/preview',{'graph_id':'dma','dpi':180},'preview'),('/edit',{'kind':'undo'},'edit'),('/selection',{'kind':'analysis-range'},'select'),('/template/save',{'name':'Paper','expected_version':0},'save_template')])
def test_http_dispatch(server,path,body,method):
    base,w,r=server;assert req(base,path,body)[0]==200
    assert w.calls[0][0]==method
    if method=='preview':assert w.calls[0][1]==(body,180)
    if method in ('edit','select','close'):assert w.calls[0][1]==(body,)

def test_registry_routes(server):
    base,w,r=server;assert req(base,'/templates')[0]==200
    assert req(base,'/template/get',{'name':'Paper','revision':1})[0]==200
    assert r.calls==[('list',()),('get',('Paper',1))]

def test_bad_requests(server):
    base,w,r=server
    assert req(base,'/edit',[])[0]==409
    assert req(base,'/preview',{})[0]==409
    assert req(base,'/edit',{},headers={'Content-Type':'text/plain'})[0]==415
    assert req(base,'/edit',{},headers={'Origin':'https://external.invalid'})[0]==403
    assert req(base,'/graphs',headers={'Host':'external.invalid'})[0]==403
    assert req(base,'/missing',{})[0]==404
    assert not w.calls and not r.calls

def test_samples():
    d={x['id']:x for x in samples()};assert set(d)=={'dma','ftir','relax','cv'}
    assert d['ftir']['axes']['x']['limits']==[4000,500]
    assert d['relax']['axes']['x']['scale']=='log'
    assert d['dma']['series'][1]['axis']=='y2'
    x=d['cv']['series'][0]['x'];assert x[0]==x[-1] and max(x)==1
    for g in d.values():
        for s in g['series']:assert len(s['x'])==len(s['y'])==len(set(s['row_ids']))

@pytest.mark.skipif(not (BASE/'workspace.py').is_file(),reason='requires repository components')
def test_real_workspace_roundtrip(tmp_path):
    w,r=build(tmp_path/'templates.json');a=API(w,r)
    p=a.dispatch('/open',{'graph_id':'dma'});q=a.dispatch('/open',{'graph_id':'ftir'})
    def identity(p):return dict(graph_id=p['graph_id'],view_id=p['view_id'],base_revision=p['revision'])
    rec=a.dispatch('/template/save',{**identity(p),'name':'Paper','expected_version':0})
    # First change destination color so paste is not a no-op.
    edited=a.dispatch('/edit',{**identity(q),'kind':'series-color','object_id':'spectrum','value':'#00aa00'})
    pasted=a.dispatch('/edit',{**identity(edited),'kind':'paste-template','object_id':'graph','value':{'name':'Paper','revision':1,'sha256':rec['sha256'],'mapping':{'spectrum':'slot-1'}}})
    assert pasted['revision']==2 and pasted['data_sha256']==q['data_sha256']
    assert pasted['presentation']['series'][0]['color']==p['presentation']['series'][0]['color']
    assert a.dispatch('/edit',{**identity(pasted),'kind':'undo'})['png']==edited['png']
    assert a.dispatch('/preview',{**identity(p),'dpi':120})==p
    a.dispatch('/close',identity(p));new=a.dispatch('/open',{'graph_id':'dma'})
    assert new['view_id']!=p['view_id']
    with pytest.raises(ValueError):a.dispatch('/edit',{**identity(p),'kind':'undo'})


@pytest.mark.skipif(not (BASE/'workspace.py').is_file(),reason='requires repository components')
def test_actual_http_workspace(tmp_path):
    w,r=build(tmp_path/'templates.json');http=make_server(API(w,r))
    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    base=f'http://127.0.0.1:{http.server_port}'
    try:
        def post(path,body):
            code,raw=req(base,path,body);assert code==200,raw;return json.loads(raw)
        for path in ('/','/workspace-app.mjs','/overlay.mjs','/geometry.mjs','/range-tool.mjs','/viewport.mjs','/workspace-views.mjs','/render-scheduler.mjs'):
            assert req(base,path)[0]==200
        a=post('/open',{'graph_id':'dma'});b=post('/open',{'graph_id':'cv'})
        def ident(p):return dict(graph_id=p['graph_id'],view_id=p['view_id'],base_revision=p['revision'])
        q=post('/edit',{**ident(a),'kind':'axis-label','object_id':'y2','value':'Loss factor'})
        assert q['revision']==1 and q['data_sha256']==a['data_sha256']
        assert q['presentation']['axes']['y2']['label']=='Loss factor'
        high=post('/preview',{**ident(q),'dpi':180});assert high['dpi']==180 and high['revision']==1
        selected=post('/selection',{**ident(b),'kind':'analysis-range','panel_id':'panel-1','series_id':'sweep','data_sha256':b['data_sha256'],'bounds':[-.4,.4]})
        assert len(selected['runs'])==2 and selected['requires_review'] and not selected['fit_executed']
        assert post('/preview',{**ident(b),'dpi':120})==b
        assert req(base,'/edit',{**ident(a),'kind':'undo'})[0]==409
    finally:http.shutdown();http.server_close();thread.join()
