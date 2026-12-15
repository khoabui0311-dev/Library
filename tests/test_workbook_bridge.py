import copy
import sys
from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'components'/'workbook'), str(ROOT/'components'/'graph-interaction')]
from workbook import snapshot, verify, with_mask, graph_document, validate_binding, point_to_row, row_to_points
from analysis_bridge import propose, confirm, resolve_pick, project_row
from figure_document import overlay_packet, data_hash, edit


def col(id, label, quantity, unit, values):
    return dict(id=id, label=label, quantity=quantity, unit=unit, values=values)


def sample():
    rows = ['r'+str(i) for i in range(9)]
    return snapshot('cv', 0, rows, [col('E','Potential','potential','V',[0,.25,.5,.75,1,.75,.5,.25,0]),
        col('I','Current','current','mA',[0,1,2,None,4,-3,-2,-1,0]),
        col('t','Time','time','s',list(range(9)))])


def binding(id='scan', x='E', y='I', axis='y'):
    return dict(id=id,x_column=x,y_column=y,axis=axis,color='#236b9b')


def axes(dual=False):
    a = dict(x=dict(label='Potential (V)',limits=[0,1],scale='linear'),
             y=dict(label='Current (mA)',limits=[-4,5],scale='linear'))
    if dual: a['y2'] = dict(label='Time (s)',limits=[0,9],scale='linear')
    return a


def graph(b, dual=False):
    bindings = [binding()]
    if dual: bindings.append(binding('clock',y='t',axis='y2'))
    return graph_document(b,'g',bindings,axes(dual),title='Synthetic CV')


def intent(g, **kw):
    return dict(kind='analysis-range',graph_id='g',base_revision=g['revision'],data_sha256=data_hash(g),
                panel_id='panel-1',series_id='scan',bounds=[.25,.75],**kw)


def test_snapshot_isolated_and_mask_non_destructive():
    b = sample(); masked = with_mask(b,['r6','r2']); assert masked['excluded']==['r2','r6']
    assert masked['revision']==1 and masked['sha256']!=b['sha256'] and not b['excluded']
    assert masked['columns']==b['columns']
    masked['columns'][1]['values'][0]=99
    assert b['columns'][1]['values'][0]==0
    with pytest.raises(ValueError): verify(masked)


@pytest.mark.parametrize('bad',[float('nan'),float('inf'),True,'0.5'])
def test_reject_implicit_numeric_values(bad):
    with pytest.raises(ValueError): snapshot('d',0,['r'],[col('a','A','potential','V',[bad])])


def test_reject_duplicate_and_untyped():
    with pytest.raises(ValueError): snapshot('d',0,['r','r'],[col('a','A','potential','V',[1,2])])
    with pytest.raises(ValueError): snapshot('d',0,['r'],[col('a','A','potential','',[1])])
    with pytest.raises(ValueError): with_mask(sample(),['unknown'])


def test_shared_axis_quantity_and_unit_guard():
    b=sample()
    with pytest.raises(ValueError): graph_document(b,'g',[binding(),binding('clock',y='t')],axes())
    with pytest.raises(ValueError): graph_document(b,'g',[binding(),binding('clock',x='t')],axes())
    cols=copy.deepcopy(b['columns']);cols.append(col('I2','I2','current','A',[0]*9))
    other=snapshot('cv',1,b['row_ids'],cols)
    with pytest.raises(ValueError): graph_document(other,'g',[binding(),binding('other',y='I2')],axes())


def test_cv_order_and_mask():
    b=with_mask(sample(),['r2']);g=graph(b)
    assert g['series'][0]['x']==[0,.25,.5,.75,1,.75,.5,.25,0]
    assert g['series'][0]['row_ids']==b['row_ids'] and g['series'][0]['y'][2] is None
    assert b['columns'][1]['values'][2]==2
    assert row_to_points(b,g,'r2')==[]
    with pytest.raises(ValueError): point_to_row(b,g,'scan','r2')


def test_tamper_and_revision_guard():
    b=sample();g=graph(b)
    with pytest.raises(ValueError): validate_binding(with_mask(b,['r2']),g)
    tampered=copy.deepcopy(g);tampered['series'][0]['y'][1]=9
    with pytest.raises(ValueError): validate_binding(b,tampered)
    tampered=copy.deepcopy(g);tampered['workbook']['lineage']['scan']['y_unit']='A'
    with pytest.raises(ValueError): validate_binding(b,tampered)


def test_actual_matplotlib_bidirectional_mapping():
    b=sample();g=graph(b,True);p=overlay_packet(g)
    assert p['png'] and p['axes'][0]['y2']['scale']=='linear'
    projected=project_row(b,g,p,'r6')
    assert len(projected)==2 and all(r['visible'] for r in projected)
    assert projected[0]['screen']['y']!=projected[1]['screen']['y']
    pick=dict(kind='point',seriesId='scan',rowId='r6',index=6)
    r=resolve_pick(b,g,p,pick)
    assert (r['row_id'],r['x'],r['y'])==('r6',.5,-2) and r['binding']['y_unit']=='mA'
    assert point_to_row(b,g,'scan','r2')['y']==2
    with pytest.raises(ValueError): resolve_pick(b,g,p,{**pick,'kind':'segment'})
    with pytest.raises(ValueError): resolve_pick(b,g,p,{**pick,'index':2})
    assert [r['series_id'] for r in project_row(b,g,p,'r3')]==['clock']
    g2=copy.deepcopy(g);g2['axes']['x']['limits']=[0,.3];g2['revision']=1;p2=overlay_packet(g2)
    assert all(not r['visible'] and r['screen'] is None for r in project_row(b,g2,p2,'r6'))
    with pytest.raises(ValueError): resolve_pick(b,g2,p,pick)


def test_proposal_receipt_and_sweep_scope():
    b=with_mask(sample(),['r2']);g=graph(b);c=intent(g)
    p=propose(b,g,c)
    assert p['row_ids']==['r1','r5','r6','r7'] and p['masked_row_ids']==['r2'] and p['missing_row_ids']==['r3']
    assert len(p['runs'])==2 and p['requires_review'] and not p['fit_executed']
    receipt=confirm(b,g,c,p);assert receipt['status']=='reviewed_selection_only' and not receipt['fit_executed']
    assert receipt['selection']['dataset_sha256']==b['sha256']
    bad=copy.deepcopy(p);bad['row_ids']=['r1']
    with pytest.raises(ValueError): confirm(b,g,c,bad)
    scoped=intent(g,scope_row_ids=['r4','r5','r6','r7','r8']);q=propose(b,g,scoped)
    assert q['row_ids']==['r5','r6','r7'] and not q['warnings']


def test_cosmetic_edit_does_not_change_science_but_old_proposal_stale():
    b=sample();g=graph(b);p=propose(b,g,intent(g));before=overlay_packet(g)
    h=edit(g,dict(graph_id='g',base_revision=0,kind='axis-label',object_id='y',value='Edited display label'))
    after=overlay_packet(h);assert before['data_sha256']==after['data_sha256'] and before['png']!=after['png']
    assert point_to_row(b,h,'scan','r6')['binding']['y_unit']=='mA'
    with pytest.raises(ValueError): confirm(b,h,intent(g),p)
    assert propose(b,h,intent(h))['row_ids']==p['row_ids']


def test_empty_proposal_cannot_be_confirmed():
    b=sample();g=graph(b);c=intent(g);c['bounds']=[2,3]
    p=propose(b,g,c);assert p['row_ids']==[]
    with pytest.raises(ValueError): confirm(b,g,c,p)
