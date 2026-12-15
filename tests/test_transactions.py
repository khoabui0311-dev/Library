import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'components'/'graph-interaction'))
from transactions import History


def sample():
    return dict(id='g',revision=0,title='DMA',axes={'x':dict(label='T',limits=[20,100],scale='linear'),'y':dict(label='G',limits=[1,2000],scale='log'),'y2':dict(label='Loss',limits=[0,1.2],scale='linear')},series=[dict(id='a',axis='y',label='Same',color='#123456',x=[20,40,60],y=[900,500,2],row_ids=[7,3,9]),dict(id='b',axis='y2',label='Same',color='#654321',x=[20,40,60],y=[.1,.9,.2],row_ids=[7,3,9])])


def cmd(rev,kind=None,key=None,value=None,**extra):
    return dict(graph_id='g',base_revision=rev,kind=kind,object_id=key,value=value,**extra)


def test_legend_undo_redo():
    h=History(sample()); h.apply(cmd(0,'legend','legend',panel_id='panel-1',anchor={'x':.42,'y':.8})); assert h.document()['legend_anchor']==[.42,.8]
    h.undo(cmd(1)); assert 'legend_anchor' not in h.document() and h.document()['revision']==2
    h.redo(cmd(2)); assert h.document()['legend_anchor']==[.42,.8] and h.document()['revision']==3


def test_stable_id_and_data():
    d=sample(); h=History(d); h.apply(cmd(0,'series-color','b','#abcdef')); h.apply(cmd(1,'series-linewidth','a',2.5))
    now=h.document(); assert now['series'][0]['color']==d['series'][0]['color'] and now['series'][1]['color']=='#abcdef'
    for a,b in zip(now['series'],d['series']):
        for k in ('id','axis','x','y','row_ids'): assert a[k]==b[k]
    assert h._undo[0][0]==('series',1,'color')
    h.undo(cmd(2)); assert 'linewidth' not in h.document()['series'][0]


def test_axis_independent_and_reversed():
    h=History(sample()); h.apply(cmd(0,'axis-domain','y2',{'limits':[100,1],'scale':'log'})); d=h.document()
    assert d['axes']['y']==sample()['axes']['y'] and d['axes']['y2']['limits']==[100,1]
    h.undo(cmd(1)); assert h.document()['axes']==sample()['axes']


@pytest.mark.parametrize('bad',[cmd(1,'title','title','new'),cmd(0,'replace-data','a',[3]),cmd(0,'series-color','a','red'),cmd(0,'axis-domain','y',{'limits':[0,10],'scale':'log'}),cmd(0,'legend','legend',panel_id='panel-1',anchor={'x':float('nan'),'y':.5})])
def test_invalid_atomic(bad):
    h=History(sample()); before=h.document()
    with pytest.raises(ValueError):h.apply(bad)
    assert h.document()==before and not h._undo


def test_renderer_failure_and_noop():
    h=History(sample())
    def fail(_):raise RuntimeError('render failed')
    with pytest.raises(RuntimeError):h.apply(cmd(0,'title','title','new'),fail)
    assert h.document()==sample() and not h._undo
    h.apply(cmd(0,'title','title','DMA')); assert h.document()['revision']==0
    h.apply(cmd(0,'title','title','new'))
    with pytest.raises(RuntimeError):h.undo(cmd(1),fail)
    assert h.document()['title']=='new' and len(h._undo)==1


def test_branch_and_capacity():
    h=History(sample(),capacity=1); h.apply(cmd(0,'title','title','one'));h.apply(cmd(1,'title','title','two'));h.undo(cmd(2));h.undo(cmd(3));assert h.document()['title']=='one'
    h.apply(cmd(3,'title','title','three')); h.redo(cmd(4)); assert h.document()['title']=='three' and h.document()['revision']==4


def test_external_aliases():
    d=sample();h=History(d);d['series'][0]['x'][0]=999; h.document()['series'][0]['x'][0]=999
    def mutate(candidate):candidate['series'][0]['x'][0]=999
    h.apply(cmd(0,'title','title','new'),mutate)
    assert h.document()['series'][0]['x'][0]==20


def test_rendered_legend_and_undo():
    from figure_document import overlay_packet
    h=History(sample()); start=overlay_packet(h.document()); p=h.apply(cmd(0,'legend','legend',panel_id='panel-1',anchor={'x':.42,'y':.8}),overlay_packet)
    b=next(q['box'] for q in p['hits'] if q['id']=='legend'); a=p['axes'][0]['box']
    assert (b[0]-a[0])/(a[2]-a[0])==pytest.approx(.42,abs=.01)
    assert (a[3]-b[1])/(a[3]-a[1])==pytest.approx(.8,abs=.01)
    assert p['png']!=start['png'] and p['data_sha256']==start['data_sha256']
    undo=h.undo(cmd(1),overlay_packet); redo=h.redo(cmd(2),overlay_packet)
    assert undo['png']==start['png'] and redo['png']==p['png']
    assert [start['revision'],p['revision'],undo['revision'],redo['revision']]==[0,1,2,3]


def test_rendered_style_and_domain():
    from figure_document import overlay_packet
    h=History(sample()); start=overlay_packet(h.document()); p=h.apply(cmd(0,'series-color','b','#00ff00'),overlay_packet)
    assert p['png']!=start['png'] and p['series']==start['series'] and p['data_sha256']==start['data_sha256']
    q=h.apply(cmd(1,'axis-domain','y2',{'limits':[1,.01],'scale':'log'}),overlay_packet)
    assert q['axes'][0]['y2']['scale']=='log' and q['axes'][0]['y2']['min']==1 and q['data_sha256']==start['data_sha256']
