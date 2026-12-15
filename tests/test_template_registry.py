import json
from copy import deepcopy
import pytest
from template_registry import Registry, capture_slots
from transactions import History


def graph(id='target'):
    return dict(id=id, revision=0, axes={'x':{'limits':[100,1],'scale':'log','unit':'s'}},
                series=[dict(id='private-id-A',label='Sample',axis='y',x=[3,1,2],y=[9,8,7],row_ids=[7,3,9],color='#112233',fit={'tau':2}),
                        dict(id='private-id-B',label='Sample',axis='y2',x=[1,2],y=[2,4],row_ids=[1,2],color='#445566',linewidth=2)])


def style():
    t, _ = capture_slots(graph())
    return t


def test_anonymous_slots():
    t, mapping = capture_slots(graph())
    assert mapping == {'private-id-A':'slot-1','private-id-B':'slot-2'}
    assert 'private-id' not in json.dumps(t) and 'Sample' not in json.dumps(t)
    assert set(t['series']['slot-1']) == {'color'}


def test_versions_reload_and_old_revision(tmp_path):
    p=tmp_path/'templates.json'; r=Registry(p); t=style()
    v1=r.save('Paper',t,expected_version=0)
    t['series']['slot-1']['color']='#abcdef'
    v2=Registry(p).save('Paper',t,expected_version=1)
    assert v1['revision']==1 and v2['revision']==2
    assert Registry(p).get('Paper',1)==v1 and Registry(p).get('Paper')==v2
    assert Registry(p).list()==[{'id':'Paper','revision':2,'sha256':v2['sha256']}]
    assert 'private-id' not in p.read_text()


def test_noop_and_stale(tmp_path):
    r=Registry(tmp_path/'templates.json'); t=style(); one=r.save('Paper',t,expected_version=0)
    before=r.path.read_bytes(); assert r.save('Paper',t,expected_version=1)==one and r.path.read_bytes()==before
    with pytest.raises(ValueError):r.save('Paper',t,expected_version=0)
    assert r.get('Paper')==one


@pytest.mark.parametrize('bad',[{'schema':'future','templates':{}}, {'schema':'kpa-template-registry-1','templates':[]}, {'schema':'kpa-template-registry-1','templates':{'Paper':[]}}])
def test_invalid_registry_preserved(tmp_path,bad):
    r=Registry(tmp_path/'templates.json');r.path.write_text(json.dumps(bad));before=r.path.read_bytes()
    with pytest.raises(ValueError):r.save('Paper',style(),expected_version=0)
    assert r.path.read_bytes()==before


def test_corrupt_json_and_duplicate_keys(tmp_path):
    r=Registry(tmp_path/'templates.json')
    for data in [b'{',b'{"schema":"kpa-template-registry-1","schema":"kpa-template-registry-1","templates":{}}']:
        r.path.write_bytes(data)
        with pytest.raises(ValueError):r.list()
        assert r.path.read_bytes()==data


def test_tamper_detected(tmp_path):
    r=Registry(tmp_path/'templates.json');r.save('Paper',style(),expected_version=0)
    state=json.loads(r.path.read_text());state['templates']['Paper'][0]['template']['series']['slot-1']['color']='#ffffff'
    r.path.write_text(json.dumps(state));before=r.path.read_bytes()
    with pytest.raises(ValueError,match='integrity'):r.get('Paper')
    assert r.path.read_bytes()==before


@pytest.mark.parametrize('name',['../paper','a/b','', 'a'*65])
def test_invalid_name(tmp_path,name):
    r=Registry(tmp_path/'templates.json')
    with pytest.raises(ValueError):r.save(name,style(),expected_version=0)
    assert not r.path.exists()


@pytest.mark.parametrize('bad',[{'slot-1':{'x':[1]}},{'slot-1':{'linewidth':True}},{'real-id':{'color':'#ffffff'}},{'slot-2':{'color':'#ffffff'}}])
def test_invalid_template(tmp_path,bad):
    r=Registry(tmp_path/'templates.json'); t=style();t['series']=bad
    with pytest.raises(ValueError):r.save('Paper',t,expected_version=0)
    assert not r.path.exists()


def test_replace_failure_preserves_previous(tmp_path,monkeypatch):
    import template_registry
    r=Registry(tmp_path/'templates.json');t=style();r.save('Paper',t,expected_version=0);before=r.path.read_bytes()
    t['series']['slot-1']['color']='#ffffff'
    def fail(*args):raise OSError('simulated replace failure')
    monkeypatch.setattr(template_registry.os,'replace',fail)
    with pytest.raises(OSError):r.save('Paper',t,expected_version=1)
    assert r.path.read_bytes()==before and list(tmp_path.iterdir())==[r.path]


def test_apply_pinned_template_with_actual_matplotlib(tmp_path):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    import io
    source=graph('source');source['series'][0].update(color='#abcdef',linewidth=3,linestyle='--')
    t,_=capture_slots(source);r=Registry(tmp_path/'templates.json');r.save('Paper',t,expected_version=0)
    h=History(graph()); original=h.document()
    def render(d):
        fig=Figure(figsize=(4,3),dpi=100);canvas=FigureCanvasAgg(fig);ax=fig.subplots()
        for s in d['series']:
            ax.plot(s['x'],s['y'],**{k:s[k] for k in ('color','linewidth','linestyle') if k in s})
        ax.set_xscale(d['axes']['x']['scale']);ax.set_xlim(d['axes']['x']['limits'])
        buf=io.BytesIO();canvas.print_png(buf);return buf.getvalue()
    initial=render(original)
    cmd=dict(graph_id='target',base_revision=0,kind='style-template',object_id='graph',value=dict(template=r.get('Paper',1)['template'],mapping={'private-id-B':'slot-1'}))
    changed=h.apply(cmd,render);assert changed!=initial
    d=h.document();assert d['axes']==original['axes'] and d['series'][0]==original['series'][0]
    for k in ('id','x','y','row_ids','axis','label'):assert d['series'][1][k]==original['series'][1][k]
    assert h.undo(dict(graph_id='target',base_revision=1),render)==initial
    assert h.redo(dict(graph_id='target',base_revision=2),render)==changed
