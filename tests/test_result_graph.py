import copy
import pytest
from test_import_fit import csvbook, graph, receipt
from linear_fit import run_linear
from workbook import with_mask, digest
from figure_document import edit
from result_graph import build_result_graph, render_result, resolve_result_pick

AXES=dict(x=dict(label='E (V)',limits=[0,5],scale='linear'),y=dict(label='I (mA)',limits=[-2,12],scale='linear'))


def setup(view='fit', masked=False):
    b,_=csvbook(b'E;I\n0;2\n1;2\n2;5\n3;8\n4;8\n')
    if masked:b=with_mask(b,['record-4'])
    g=graph(b);r=run_linear(b,g,receipt(b,g),run_id='fit-1',acknowledge_warnings=masked)
    d=build_result_graph(b,g,r,graph_id='result-1',view=view,axes=AXES)
    return b,g,r,d


@pytest.mark.parametrize('view',['fit','residual'])
def test_render_and_pick_roles(view):
    b,g,r,d=setup(view);p=render_result(b,g,r,d)
    s=d['series'][-1];i=2
    q=resolve_result_pick(b,g,r,d,p,dict(kind='point',seriesId='derived',index=i,rowId=s['row_ids'][i]))
    assert p['png'] and not q['measured'] and q['source_row_id']=='record-4'
    key='fitted_y' if view=='fit' else 'residual_y'
    assert q['role']==key and q['y']==pytest.approx(r['rows'][i][key])
    if view=='fit':
        q=resolve_result_pick(b,g,r,d,p,dict(kind='point',seriesId='observed',index=i,rowId='record-4'))
        assert q['measured'] and q['y']==5


def test_mask_gap_and_no_extrapolation():
    b,g,r,d=setup(masked=True);s=d['series'][-1]
    assert s['y'][2] is None and d['series'][0]['y'][2] is None
    assert len(s['row_ids'])==5 and s['row_ids'][2]!='record-4'
    r=run_linear(b,g,receipt(b,g,bounds=[0,3]),run_id='short',acknowledge_warnings=True)
    h=build_result_graph(b,g,r,graph_id='other',view='fit',axes=AXES)
    assert h['series'][-1]['y'][-1] is None


def test_cosmetic_edits_do_not_refit_and_stale_packet_rejected():
    b,g,r,d=setup();before=copy.deepcopy(r);p=render_result(b,g,r,d)
    h=edit(d,dict(graph_id=d['id'],base_revision=0,kind='axis-label',object_id='y',value='Edited display'))
    g2=edit(g,dict(graph_id=g['id'],base_revision=0,kind='axis-label',object_id='y',value='New label'))
    q=render_result(b,g2,r,h)
    assert p['data_sha256']==q['data_sha256'] and p['png']!=q['png'] and r==before
    pick=dict(kind='point',seriesId='derived',index=2,rowId=d['series'][-1]['row_ids'][2])
    with pytest.raises(ValueError):resolve_result_pick(b,g2,r,h,p,pick)
    assert not resolve_result_pick(b,g2,r,h,q,pick)['measured']
    with pytest.raises(ValueError):resolve_result_pick(b,g2,r,h,q,{**pick,'kind':'segment'})


def test_result_and_view_integrity():
    b,g,r,d=setup();bad=copy.deepcopy(r);bad['rows'][0]['fitted_y']=9
    with pytest.raises(ValueError):render_result(b,g,bad,d)
    bad=copy.deepcopy(r);bad['rows'][0]['source_row_id']='record-4';bad['result_sha256']=digest({k:v for k,v in bad.items() if k!='result_sha256'})
    with pytest.raises(ValueError):render_result(b,g,bad,d)
    bad=copy.deepcopy(d);bad['series'][-1]['y'][0]=99
    with pytest.raises(ValueError):render_result(b,g,r,bad)
    with pytest.raises(ValueError):render_result(with_mask(b,['record-3']),g,r,d)


def test_workbook_row_to_both_result_roles():
    from result_graph import project_result_row
    b,g,r,d=setup();p=render_result(b,g,r,d)
    hits=project_result_row(b,g,r,d,p,'record-3')
    assert [v['role'] for v in hits]==['measured','fitted_y']
    assert [v['measured'] for v in hits]==[True,False]
    assert hits[0]['screen']['y']!=hits[1]['screen']['y']
    b,g,r,d=setup(masked=True);p=render_result(b,g,r,d)
    assert project_result_row(b,g,r,d,p,'record-4')==[]
    with pytest.raises(ValueError):project_result_row(b,g,r,d,p,'unknown')


def test_reverse_sweep_explicit_scope_keeps_source_order():
    from test_workbook_bridge import sample, graph as cv_graph, intent
    from analysis_bridge import propose, confirm
    b=sample();g=cv_graph(b)
    c=intent(g,scope_row_ids=['r4','r5','r6','r7','r8'])
    r=run_linear(b,g,confirm(b,g,c,propose(b,g,c)),run_id='reverse')
    axes=dict(x=dict(label='E (V)',limits=[0,1],scale='linear'),y=dict(label='I (mA)',limits=[-4,5],scale='linear'))
    d=build_result_graph(b,g,r,graph_id='reverse-plot',view='fit',axes=axes)
    assert d['series'][1]['x']==[0,.25,.5,.75,1,.75,.5,.25,0]
    assert d['series'][1]['y'][:5]==[None]*5 and d['series'][1]['y'][-1] is None
    assert d['series'][1]['y'][5:8]==pytest.approx([-3,-2,-1])
    p=render_result(b,g,r,d)
    q=resolve_result_pick(b,g,r,d,p,dict(kind='point',seriesId='derived',index=6,rowId=d['series'][1]['row_ids'][6]))
    assert q['source_row_id']=='r6' and q['y']==pytest.approx(-2) and not q['measured']
