"""Known-answer peak/area integration with frozen views and real project storage."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import threading
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'components'/p) for p in ('workbook','graph-interaction','electrochemistry')]
from analysis_workspace import AnalysisWorkspace
from project_store import ProjectStore, snapshot_project, restore_project
from workbook import digest
from test_analysis_workspace import OPTIONS, BIND, ident, context, intent


def example(raw=b'E;I\n-1;1\n0;1\n1;3\n2;5\n3;3\n4;1\n5;1\n'):
    w=AnalysisWorkspace();w.import_plot(raw,format='csv',dataset_id='d',graph_id='g',options=OPTIONS,bindings=BIND)
    p=w.open('g');return w,p,intent(p,[0,4])


def run(w,c,rid='peak',**kwargs):
    return w.measure_peak(c,w.select(c),run_id=rid,**dict(dict(baseline={'kind':'anchors','row_ids':['record-3','record-7']},polarity='positive',mode='peak'),**kwargs))


def test_known_peak_views_and_row_mapping():
    w,p,c=example();out=run(w,c);r=out['result'];m=r['measurement']
    assert m['peak']['position']==2 and m['peak']['fwhm']==2 and m['peak']['signed_height']==4
    assert m['area']['signed_increasing_x']==8 and r['units']['area']['factors']==['mA','V']
    a=w.open(out['graphs']['baseline']);b=w.open(out['graphs']['corrected'])
    assert {s['role'] for s in a['series']}=={'measured','baseline_y'}
    assert b['series'][0]['role']=='corrected_y' and b['series'][0]['points'][0] is None and b['series'][0]['points'][-1] is None
    v=b['series'][0]['points'][3];picked=w.pick(context(b),dict(kind='point',seriesId='derived',rowId=v['rowId'],index=3))
    assert not picked['measured'] and picked['source_row_id']=='record-5' and picked['y']==4
    assert w.workbook(ident(b))==w.workbook(ident(p))
    assert w.preview(ident(p))==p
    edited=w.edit(dict(ident(a),kind='series-color',object_id='derived',value='#008844'))
    assert edited['data_sha256']==a['data_sha256'] and w.result('peak')==r
    assert w.edit(dict(ident(edited),kind='undo'))['png']==a['png']


def test_mixed_checkpoint_without_execution(tmp_path,monkeypatch):
    w,p,c=example();a=run(w,c);b=w.fit(c,w.select(c),run_id='linear');q=w.open(a['graphs']['corrected'])
    def forbidden(*args,**kwargs):raise AssertionError('No analysis replay')
    monkeypatch.setattr('analysis_workspace.run_peak_area',forbidden);monkeypatch.setattr('analysis_workspace.run_linear',forbidden)
    store=ProjectStore(tmp_path/'p.json');store.save(w,expected_generation=0);new,g=store.restore()
    assert g==1 and snapshot_project(new)==snapshot_project(w)
    assert new.result('peak')==a['result'] and new.result('linear')==b['result']
    z=new.open(a['graphs']['corrected']);assert z['png']==q['png'] and z['view_id']!=q['view_id']


def test_stale_review_and_duplicate_run():
    w,p,c=example();review=w.select(c);q=w.edit(dict(ident(p),kind='title',object_id='title',value='Edited'))
    with pytest.raises(ValueError):w.measure_peak(c,review,run_id='old',baseline={'kind':'zero'},polarity='positive',mode='peak')
    c=intent(q,[0,4]);run(w,c)
    with pytest.raises(ValueError):run(w,c)
    with pytest.raises(ValueError):w.fit(c,w.select(c),run_id='peak')
    assert len(w.list())==3


def test_nonmonotonic_and_atomic_failure():
    w,p,c=example(b'E;I\n0;1\n1;3\n2;5\n1;3\n0;1\n');assert w.select(c)['warnings']
    with pytest.raises(ValueError):run(w,c,baseline={'kind':'zero'})
    assert len(w.list())==1
    with pytest.raises(KeyError):w.result('peak')
    w,p,c=example();d=w.document(ident(p));d['id']='g.peak.corrected';w.add(d)
    with pytest.raises(ValueError):run(w,c)
    assert {g['id'] for g in w.list()}=={'g','g.peak.corrected'}


@pytest.mark.parametrize('bad',['view','method','units','row'])
def test_invalid_frozen_peak_lineage(bad):
    w,p,c=example();run(w,c);project=snapshot_project(w);r=project['runs']['peak']['result']
    if bad=='view':project['views'].pop('g.peak.corrected')
    elif bad=='method':r['method']='unknown'
    elif bad=='units':r['units']['position']='wrong'
    else:r['measurement']['rows'][2]['corrected_y']=99
    if bad!='view':
        r['result_sha256']=digest({k:v for k,v in r.items() if k!='result_sha256'})
        for d in project['documents']:
            if 'result_binding' in d:d['result_binding']['result_sha256']=r['result_sha256']
    with pytest.raises(ValueError):restore_project(project)


def test_http_peak_endpoint():
    from test_workspace_app import req
    from workspace_app import API, make_server
    w,p,c=example();server=make_server(API(w,None));t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
    try:
        base=f'http://127.0.0.1:{server.server_port}'
        body=dict(command=c,reviewed=w.select(c),run_id='http',baseline={'kind':'zero'},polarity='positive',mode='area')
        status,raw=req(base,'/peak-area',body);assert status==200,raw
        out=json.loads(raw);assert out['result']['measurement']['area']['signed_increasing_x']==12
        assert out['result']['measurement']['peak'] is None
        assert req(base,'/peak-area',body)[0]==409
        assert req(base,'/result',{'run_id':'http'})[0]==200
    finally:server.shutdown();server.server_close();t.join()
