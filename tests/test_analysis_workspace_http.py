"""Live HTTP integration of the existing workspace app and analysis adapter."""
import base64
import json
import threading
from pathlib import Path
import sys
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import pytest
from test_analysis_workspace import MAP,BIND,OPTIONS,DATA,ident,context,intent
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'examples'))
from workspace_app import API,build,make_server


@pytest.fixture
def server(tmp_path):
    w,r=build(tmp_path/'templates.json')
    with make_server(API(w,r)) as http:
        thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        try:yield f'http://127.0.0.1:{http.server_port}'
        finally:http.shutdown();thread.join()


def request(url,path,body=None,headers=None):
    data=None if body is None else json.dumps(body).encode()
    req=Request(url+path,data,{'Content-Type':'application/json',**(headers or {})})
    try:
        with urlopen(req,timeout=15) as r:return r.status,json.load(r)
    except HTTPError as e:return e.code,e.read().decode()


def post(url,path,body):
    status,value=request(url,path,body);assert status==200,value;return value


def test_http_import_fit_and_result_edit(server):
    payload=dict(raw_base64=base64.b64encode(DATA).decode(),format='csv',dataset_id='d',graph_id='g',options=OPTIONS,bindings=BIND)
    assert post(server,'/import',payload)['graph_id']=='g'
    p=post(server,'/open',{'graph_id':'g'});assert p['context']=='workbook'
    b=post(server,'/workbook',ident(p));assert b['book']['columns'][1]['values']==[1,3,5,7,9]
    c=intent(p);review=post(server,'/selection',c)
    assert not review['fit_executed']
    assert request(server,'/result',{'run_id':'r'})[0]==409
    out=post(server,'/fit',dict(command=c,reviewed=review,run_id='r'))
    assert out['result']['parameters']['slope']==pytest.approx(2)
    f=post(server,'/open',{'graph_id':out['graphs']['fit']});q=post(server,'/open',{'graph_id':out['graphs']['residual']})
    assert f['context']==q['context']=='result'
    point=f['series'][1]['points'][2]
    pick=post(server,'/pick',dict(command=context(f),pick=dict(kind='point',seriesId='derived',rowId=point['rowId'],index=2)))
    assert not pick['measured'] and pick['source_row_id']=='record-4'
    assert len(post(server,'/row',dict(command=context(f),row_id='record-4')))==2
    edit=post(server,'/edit',dict(ident(f),kind='series-color',object_id='derived',value='#008844'))
    assert edit['data_sha256']==f['data_sha256'] and edit['png']!=f['png']
    assert post(server,'/result',{'run_id':'r'})==out['result']
    assert request(server,'/fit',dict(command=c,reviewed=review,run_id='r'))[0]==409
    assert request(server,'/selection',intent(q))[0]==409
    assert request(server,'/import',payload)[0]==409


def test_http_import_rejects_bad_bytes_and_external_origin(server):
    payload=dict(raw_base64='!!!',format='csv',dataset_id='d',graph_id='g',options=OPTIONS,bindings=BIND)
    assert request(server,'/import',payload)[0]==409
    assert request(server,'/import',payload,{'Origin':'https://external.invalid'})[0]==403
    code,graphs=request(server,'/graphs');assert code==200 and len(graphs)==4
