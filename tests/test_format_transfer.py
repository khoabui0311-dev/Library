import json
from copy import deepcopy
import pytest
from format_transfer import capture, plan, replace_styles


def graph():
    return {'id':'target','revision':7,'axes':{'x':{'limits':[100,1],'scale':'log','unit':'s'}},
            'series':[{'id':'a','label':'Same','axis':'y','x':[3,1,2],'y':[9,8,7],'row_ids':[7,3,9],'fit':{'tau':2},'color':'#112233'},
                      {'id':'b','label':'Same','axis':'y2','x':[1,2],'y':[2,4],'row_ids':[1,2],'color':'#445566','linewidth':2}]}


def template():
    return capture({'series':[{'id':'s','color':'#abcdef','linewidth':3,'linestyle':'--','x':[99],'label':'not transferred'}]})


def test_capture_json_only():
    assert json.loads(json.dumps(template())) == {'version':'kpa-line-style-1','series':{'s':{'color':'#abcdef','linewidth':3,'linestyle':'--'}}}


def test_explicit_partial_mapping_and_undo_snapshot():
    g=graph(); before=deepcopy(g); old=capture(g)['series']; new=plan(g,template(),{'b':'s'}); result=replace_styles(g,new)
    assert result['series'][0]==g['series'][0]
    assert result['series'][1]['color']=='#abcdef' and result['series'][1]['linewidth']==3
    assert result['series'][1]['axis']=='y2' and result['axes']==g['axes']
    assert g==before and result['series'][1]['x'] is g['series'][1]['x']
    assert replace_styles(result,old)==g


def test_broadcast_and_missing_style():
    g=graph(); t=capture({'series':[{'id':'s','color':'#ffffff'}]}); result=replace_styles(g,plan(g,t,{'a':'s','b':'s'}))
    assert [s['color'] for s in result['series']]==['#ffffff','#ffffff']
    assert 'linewidth' not in result['series'][0] and result['series'][1]['linewidth']==2


@pytest.mark.parametrize('bad',[{'unit':'Pa'},{'x':[1]},{'scale':'linear'},{'label':'bad'},{'fit':{}},{'linewidth':True},{'linewidth':float('nan')},{'color':'red'},{'linestyle':'solid'}])
def test_reject_fields_and_values(bad):
    t=template();t['series']['s'].update(bad)
    with pytest.raises(ValueError):plan(graph(),t,{'a':'s'})


@pytest.mark.parametrize('mapping',[{}, {'a':'missing'}, {'wrong':'s'}, {'a':[]}])
def test_bad_mapping(mapping):
    with pytest.raises(ValueError):plan(graph(),template(),mapping)


def test_no_aliases_in_template():
    g=graph(); t=capture(g); t['series']['a']['color']='#000000'; assert g['series'][0]['color']=='#112233'


def test_history_atomic_roundtrip():
    from transactions import History
    h=History(graph()); original=h.document(); calls=[]
    c={'graph_id':'target','base_revision':7,'kind':'style-template','object_id':'graph','value':{'template':template(),'mapping':{'a':'s','b':'s'}}}
    h.apply(c,lambda d:calls.append(d)); changed=h.document(); assert changed['revision']==8 and len(calls)==1
    assert len(h._undo)==1 and set(h._undo[0][1]['a'])=={'color'}
    assert changed['series'][0]['fit']==original['series'][0]['fit']
    h.undo({'graph_id':'target','base_revision':8}); assert h.document()=={**original,'revision':9}
    h.redo({'graph_id':'target','base_revision':9}); assert h.document()=={**changed,'revision':10}
    with pytest.raises(ValueError):h.apply(c)
    h.apply({**c,'base_revision':10}); assert h.document()['revision']==10


def test_history_render_failure():
    from transactions import History
    h=History(graph()); c={'graph_id':'target','base_revision':7,'kind':'style-template','object_id':'graph','value':{'template':template(),'mapping':{'a':'s'}}}
    def fail(_):raise RuntimeError('render error')
    with pytest.raises(RuntimeError):h.apply(c,fail)
    assert h.document()==graph() and not h._undo
