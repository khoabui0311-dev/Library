from copy import deepcopy
import base64
import io
import pytest
from PIL import Image
from figure_document import overlay_packet
from template_registry import Registry
from workspace import Workspace


def axis(label, limits, scale='linear'):
    return dict(label=label, limits=limits, scale=scale)


def series(id, x, y, axis='y', color='#112233'):
    return dict(id=id, label=id, axis=axis, color=color, linewidth=1.5,
                linestyle='-', x=x, y=y, row_ids=list(range(len(x))))


def docs():
    return [dict(id='dma',revision=0,title='Synthetic DMA',axes={'x':axis('Temperature (C)',[20,100]),'y':axis('G (MPa)',[1,2000],'log'),'y2':axis('tan delta',[.01,2])},series=[series('modulus',[20,60,100],[1000,50,3]),series('loss',[20,60,100],[.05,1,.05],'y2','#aa5533')]),
            dict(id='ftir',revision=0,title='Synthetic FTIR',axes={'x':axis('Wavenumber (cm^-1)',[4000,500]),'y':axis('Absorbance',[0,2])},series=[series('spectrum',[4000,3000,1700,500],[.1,.3,1,.2])]),
            dict(id='relax',revision=0,title='Synthetic relaxation',axes={'x':axis('Time (s)',[1,1000],'log'),'y':axis('Normalized modulus',[0,1.1])},series=[series('relaxation',[1,10,100,1000],[1,.8,.4,.1])]),
            dict(id='cv',revision=0,title='Synthetic CV',axes={'x':axis('Potential (V)',[-1,1]),'y':axis('Current (A)',[-2,2])},series=[series('sweep',[-1,0,1,0,-1],[0,1,.5,-1,0])])]


def command(p,kind,object_id=None,value=None,**extra):
    return dict(graph_id=p['graph_id'],view_id=p['view_id'],base_revision=p['revision'],kind=kind,object_id=object_id,value=value,**extra)


@pytest.fixture
def setup(tmp_path):
    r=Registry(tmp_path/'templates.json'); w=Workspace(r)
    for d in docs():w.add(d)
    return w,r


def test_four_graph_packets(setup):
    w,_=setup
    for d in docs():
        p=w.open(d['id']);im=Image.open(io.BytesIO(base64.b64decode(p['png'])))
        assert im.size==(p['width'],p['height']) and p['graph_id']==d['id']
        assert p['hits'] and p['series']
    assert len(w.list())==4 and all(g['open'] for g in w.list())


def test_isolation_and_undo(setup):
    w,_=setup;a=w.open('dma');b=w.open('ftir')
    x=w.edit(command(a,'series-color','loss','#00aa00'))
    assert x['png']!=a['png'] and x['data_sha256']==a['data_sha256']
    assert w.preview(command(b,'preview'))==b
    assert w.edit(command(x,'undo'))['png']==a['png']
    assert w.preview(command(b,'preview'))==b


def test_close_reopen_stale_view(setup):
    w,_=setup;a=w.open('dma');x=w.edit(command(a,'title','title','New DMA'))
    w.close(command(x,'close'))
    with pytest.raises(ValueError):w.edit(command(x,'undo'))
    new=w.open('dma');assert new['view_id']!=x['view_id'] and new['revision']==x['revision'] and new['png']==x['png']
    with pytest.raises(ValueError):w.edit(command(x,'undo'))
    assert w.edit(command(new,'undo'))['png']==a['png']


def test_preview_exact_revision_and_dpi(setup):
    w,_=setup;a=w.open('ftir');p=w.preview(command(a,'preview'),dpi=200)
    assert p['dpi']==200 and p['width']>a['width'] and p['revision']==0
    b=w.edit(command(a,'title','title','New FTIR'))
    with pytest.raises(ValueError):w.preview(command(a,'preview'))
    assert b['dpi']==120


def test_pinned_cross_graph_template(setup):
    w,r=setup;a=w.open('dma');b=w.open('relax')
    a=w.edit(command(a,'series-color','modulus','#00aa00'))
    v1,m=w.save_template(command(a,'save'),'Paper',0)
    a=w.edit(command(a,'series-color','modulus','#bb0000'))
    v2,_=w.save_template(command(a,'save'),'Paper',1);assert v2['revision']==2
    c=command(b,'paste-template','graph',dict(name='Paper',revision=1,sha256=v1['sha256'],mapping={'relaxation':m['modulus']}))
    out=w.edit(c);assert out['png']!=b['png'] and out['data_sha256']==b['data_sha256'] and out['axes']==b['axes']
    assert w.preview(command(a,'preview'))==a
    assert w.edit(command(out,'undo'))['png']==b['png']
    assert r.get('Paper',1)==v1


def test_invalid_digest_and_stale_template_capture(setup):
    w,_=setup;a=w.open('dma');b=w.open('ftir');v,_=w.save_template(command(a,'save'),'Paper',0)
    with pytest.raises(ValueError):w.edit(command(b,'paste-template','graph',dict(name='Paper',revision=1,sha256='wrong',mapping={'spectrum':'slot-1'})))
    assert w.preview(command(b,'preview'))==b
    w.edit(command(a,'title','title','New'))
    with pytest.raises(ValueError):w.save_template(command(a,'save'),'Other',0)


def test_cv_selection_is_read_only(setup):
    w,_=setup;p=w.open('cv')
    c=command(p,'analysis-range',panel_id='panel-1',series_id='sweep',data_sha256=p['data_sha256'],bounds=[-.5,.5])
    s=w.select(c);assert s['row_ids']==[1,3] and s['requires_review'] and not s['fit_executed'] and s['warnings']
    assert w.preview(command(p,'preview'))==p
    c['scope_row_ids']=[1];assert w.select(c)['row_ids']==[1]


def test_ftir_zoom_preserves_reversal(setup):
    w,_=setup;p=w.open('ftir');q=w.edit(command(p,'axis-domain','x',{'limits':[3500,1000],'scale':'linear'}))
    assert q['axes'][0]['x']['min']==3500 and q['axes'][0]['x']['max']==1000 and q['data_sha256']==p['data_sha256']
    assert w.edit(command(q,'undo'))['png']==p['png']


def test_failure_atomic():
    def renderer(d,dpi):
        p=overlay_packet(d,dpi)
        if d['title']=='Fail':p['graph_id']='wrong'
        return p
    w=Workspace(renderer=renderer);w.add(docs()[0]);a=w.open('dma')
    with pytest.raises(ValueError):w.edit(command(a,'title','title','Fail'))
    assert w.preview(command(a,'preview'))==a and w.edit(command(a,'undo'))==a


def test_caller_cannot_mutate_state(setup):
    w,_=setup;a=w.open('dma');original=deepcopy(a);a['hits'].clear();a['axes'][0]['x']['min']=99
    assert w.edit(command(original,'undo'))==original
    with pytest.raises(ValueError):w.add(docs()[0])
