"""HTTP integration without a browser. Local synthetic data only."""
import json
from http.server import HTTPServer
import sys
import threading
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'examples'))
from figure_demo import Handler, sample

@pytest.fixture
def server():
    Handler.doc=sample()
    http=HTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
    try:yield f'http://127.0.0.1:{http.server_port}'
    finally:http.shutdown();http.server_close();thread.join()

def get(url,path='/packet'):
    with urlopen(url+path,timeout=10) as r:return r.read()

def post(url,cmd):
    req=Request(url+'/edit',json.dumps(cmd).encode(),{'Content-Type':'application/json'})
    with urlopen(req,timeout=10) as r:return json.load(r)

def test_api_transaction(server):
    p=json.loads(get(server));digest=p['data_sha256']
    cmd=dict(graph_id=p['graph_id'],base_revision=p['revision'],kind='axis-label',object_id='y2',value='Loss factor')
    p2=post(server,cmd)
    assert p2['revision']==1 and p2['axes']['y2']['label']=='Loss factor'
    assert p2['data_sha256']==digest and p2['image']!=p['image']
    with pytest.raises(HTTPError) as error:post(server,cmd)
    assert error.value.code==409 and json.loads(get(server))['revision']==1
    p3=post(server,{**cmd,'base_revision':1,'kind':'series-label','object_id':'loss','value':'Loss response'})
    assert p3['revision']==2 and p3['data_sha256']==digest
    assert next(h for h in p3['hits'] if h['id']=='series:loss')['text']=='Loss response'

def test_static_assets(server):
    assert b'KPA Figure Studio' in get(server,'/')
    assert b'function hitTest' in get(server,'/geometry.mjs')
    assert b'function nearestCurve' in get(server,'/curve-picking.mjs')
    with pytest.raises(HTTPError) as error:get(server,'/missing')
    assert error.value.code==404
