import json
from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'components'/'graph-interaction'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'examples'))
from workspace_app import samples
from workspace import Workspace
from workspace_store import Store, digest


def make():
    w=Workspace()
    for d in samples():w.add(d)
    return w


def cmd(p,**extra):return dict(graph_id=p['graph_id'],view_id=p['view_id'],base_revision=p['revision'],**extra)


def test_save_restore_actual_renderer(tmp_path):
    w=make();p=w.open('dma');q=w.edit(cmd(p,kind='series-color',object_id='loss',value='#00aa00'))
    ft=w.open('ftir');ft=w.edit(cmd(ft,kind='axis-domain',object_id='x',value={'limits':[3500,1000],'scale':'linear'}))
    s=Store(tmp_path/'graphs.json');r=s.save(w,expected_generation=0)
    restored,generation=s.restore();assert generation==1 and restored.snapshot_documents()==w.snapshot_documents()
    assert all(not x['open'] for x in restored.list())
    a=restored.open('dma');b=restored.open('ftir')
    assert a['png']==q['png'] and a['data_sha256']==p['data_sha256'] and a['revision']==1
    assert b['png']==ft['png'] and b['axes'][0]['x']['min']==3500
    assert a['view_id']!=q['view_id']
    with pytest.raises(ValueError):restored.edit(cmd(q,kind='undo'))
    assert restored.edit(cmd(a,kind='undo'))==a
    assert 'view_id' not in s.path.read_text() and 'png' not in r


def test_snapshot_is_detached():
    w=make();d=w.snapshot_documents();d[0]['series'][0]['x'][0]=999
    assert w.snapshot_documents()[0]['series'][0]['x'][0]==20


def test_generation_and_noop(tmp_path):
    w=make();s=Store(tmp_path/'graphs.json');r=s.save(w,expected_generation=0);before=s.path.read_bytes()
    assert s.save(w,expected_generation=1)==r and s.path.read_bytes()==before
    p=w.open('dma');w.edit(cmd(p,kind='title',object_id='title',value='New'))
    with pytest.raises(ValueError,match='Stale'):s.save(w,expected_generation=0)
    assert s.path.read_bytes()==before
    assert s.save(w,expected_generation=1)['generation']==2


@pytest.mark.parametrize('bad',[b'{',b'{"schema":"future"}',b'{"schema":1,"schema":2}'])
def test_bad_file_preserved(tmp_path,bad):
    s=Store(tmp_path/'graphs.json');s.path.write_bytes(bad)
    with pytest.raises(ValueError):s.save(make(),expected_generation=0)
    assert s.path.read_bytes()==bad


def test_digest_tamper(tmp_path):
    s=Store(tmp_path/'graphs.json');r=s.save(make(),expected_generation=0)
    r['documents'][0]['series'][0]['x'][0]=999;s.path.write_text(json.dumps(r));before=s.path.read_bytes()
    with pytest.raises(ValueError,match='integrity'):s.restore()
    assert s.path.read_bytes()==before


def test_invalid_document_with_valid_hash(tmp_path):
    s=Store(tmp_path/'graphs.json');w=make();r=s.save(w,expected_generation=0)
    r['documents'][1]['axes']['x']['limits']=[0,0]
    r['sha256']=digest({k:v for k,v in r.items() if k!='sha256'});s.path.write_text(json.dumps(r))
    with pytest.raises(ValueError):s.restore()
    assert len(w.list())==4 and not any(g['open'] for g in w.list())


def test_replace_failure(tmp_path,monkeypatch):
    import workspace_store
    w=make();s=Store(tmp_path/'graphs.json');s.save(w,expected_generation=0);before=s.path.read_bytes()
    p=w.open('dma');w.edit(cmd(p,kind='title',object_id='title',value='New'))
    def fail(*args):raise OSError('simulated replacement failure')
    monkeypatch.setattr(workspace_store.os,'replace',fail)
    with pytest.raises(OSError):s.save(w,expected_generation=1)
    assert s.path.read_bytes()==before and list(tmp_path.iterdir())==[s.path]


def test_invalid_candidate_does_not_replace_checkpoint(tmp_path):
    s=Store(tmp_path/'graphs.json');w=make();s.save(w,expected_generation=0);before=s.path.read_bytes()
    bad=samples()[0];bad['id']='broken';bad['axes']['y']['limits']=[0,0];w.add(bad)
    with pytest.raises(ValueError):s.save(w,expected_generation=1)
    assert s.path.read_bytes()==before
