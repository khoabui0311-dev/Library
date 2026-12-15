import json
from copy import deepcopy
from pathlib import Path
import sys
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'components'/p) for p in ('workbook','graph-interaction','electrochemistry')]
from analysis_workspace import AnalysisWorkspace
from project_store import ProjectStore, snapshot_project, restore_project, digest


def ident(p):
    return dict(graph_id=p['graph_id'],view_id=p['view_id'],base_revision=p['revision'])


def example():
    w=AnalysisWorkspace()
    w.import_plot(b'E;I\n0;1\n1;3\n2;5\n3;7\n4;9\n',format='csv',dataset_id='d',graph_id='g',options=dict(encoding='utf-8',delimiter=';',header_rows=1,decimal='.',mapping=[dict(index=0,id='x',label='Potential',quantity='potential',unit='V'),dict(index=1,id='y',label='Current',quantity='current',unit='mA')]),bindings=[dict(id='scan',x_column='x',y_column='y',axis='y',color='#236b9b')])
    p=w.open('g');cmd=dict(ident(p),kind='analysis-range',panel_id='panel-1',series_id='scan',bounds=[0,4],data_sha256=p['data_sha256'])
    result=w.fit(cmd,w.select(cmd),run_id='r');assert result['result']['parameters']['slope']==pytest.approx(2)
    f=w.open(result['graphs']['fit']);f=w.edit(dict(ident(f),kind='series-color',object_id='derived',value='#008844'))
    p=w.edit(dict(ident(p),kind='title',object_id='title',value='Edited source'))
    return w,p,f


@pytest.fixture(scope='module')
def source():
    return example()


def test_frozen_roundtrip_no_solver(tmp_path,source,monkeypatch):
    w,p,f=source;old=w.result('r');store=ProjectStore(tmp_path/'project.json')
    def forbidden(*args,**kwargs):raise AssertionError('Unexpected solver replay')
    monkeypatch.setattr('analysis_workspace.run_linear',forbidden)
    rec=store.save(w,expected_generation=0);new,generation=store.restore()
    assert generation==1 and new.result('r')==old and snapshot_project(new)==snapshot_project(w)
    assert all(not g['open'] for g in new.list())
    q=new.open('g');z=new.open('g.r.fit');r=new.open('g.r.residual')
    assert q['png']==p['png'] and z['png']==f['png'] and q['view_id']!=p['view_id']
    assert q['context']=='workbook' and z['context']==r['context']=='result'
    assert new.workbook(ident(z))==w.workbook(ident(p))
    v=z['series'][1]['points'][2]
    picked=new.pick(dict(ident(z),dpi=z['dpi'],data_sha256=z['data_sha256']),dict(kind='point',seriesId='derived',rowId=v['rowId'],index=2))
    assert not picked['measured'] and picked['source_row_id']=='record-4' and picked['run_id']=='r'
    with pytest.raises(ValueError):new.edit(dict(ident(p),kind='undo'))
    assert new.edit(dict(ident(q),kind='undo'))==q
    with pytest.raises(ValueError,match='lineage-aware'):new.snapshot_documents()
    assert store.save(new,expected_generation=1)==rec


@pytest.mark.parametrize('bad',['book','import','source','result','view','measured','derived','orphan','swap'])
def test_lineage_rejection_even_with_outer_digest(tmp_path,source,bad):
    w,_,_=source;p=snapshot_project(w)
    if bad=='book':p['books'].clear()
    elif bad=='import':p['books']['g']['imported']['source_sha256']='0'*64
    elif bad=='source':p['runs']['r']['source']['revision']=99
    elif bad=='result':p['runs']['r']['result']['parameters']['slope']=999
    elif bad=='view':p['views'].pop('g.r.fit')
    elif bad=='measured':p['documents'][0]['series'][0]['y'][0]=99
    elif bad=='derived':p['documents'][1]['series'][1]['y'][2]=99
    elif bad=='orphan':p['documents'].pop()
    elif bad=='swap':p['documents'][1]['result_binding']['view']='residual'
    body=dict(schema='kpa-scientific-project-1',generation=1,project=p)
    s=ProjectStore(tmp_path/'project.json');s.path.write_text(json.dumps(dict(body,sha256=digest(body))))
    before=s.path.read_bytes()
    with pytest.raises(ValueError):s.restore()
    assert s.path.read_bytes()==before and w.result('r')['parameters']['slope']==pytest.approx(2)


def test_generation_and_replace_failure(tmp_path,source,monkeypatch):
    w,_,_=source;s=ProjectStore(tmp_path/'project.json');s.save(w,expected_generation=0);before=s.path.read_bytes()
    new,_=s.restore();p=new.open('g');new.edit(dict(ident(p),kind='title',object_id='title',value='New'))
    with pytest.raises(ValueError,match='Stale'):s.save(new,expected_generation=0)
    def fail(*args):raise OSError('simulated replacement failure')
    monkeypatch.setattr('project_store.os.replace',fail)
    with pytest.raises(OSError):s.save(new,expected_generation=1)
    assert s.path.read_bytes()==before and list(tmp_path.iterdir())==[s.path]


def test_snapshot_is_detached(source):
    w,_,_=source;p=snapshot_project(w);p['runs']['r']['result']['rows'][0]['observed_y']=99
    assert w.result('r')['rows'][0]['observed_y']==1


def test_graph_only_schema_not_accepted(tmp_path):
    s=ProjectStore(tmp_path/'project.json');s.path.write_text('{"schema":"kpa-workspace-1"}')
    with pytest.raises(ValueError):s.restore()
    assert s.path.read_text()=='{"schema":"kpa-workspace-1"}'
