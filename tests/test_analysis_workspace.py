"""Shared Workspace integration using real Matplotlib and the existing OLS path."""
import copy
from io import BytesIO
from pathlib import Path
import sys
import pytest
from openpyxl import Workbook
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'components'/p) for p in ('workbook','graph-interaction','electrochemistry')]
from analysis_workspace import AnalysisWorkspace
from workspace import Workspace

MAP=[dict(index=0,id='x',label='Potential',quantity='potential',unit='V'),
     dict(index=1,id='y',label='Current',quantity='current',unit='mA')]
BIND=[dict(id='scan',x_column='x',y_column='y',axis='y',color='#236b9b')]
OPTIONS=dict(encoding='utf-8',delimiter=';',header_rows=1,decimal='.',mapping=MAP)
DATA=b'E;I\n0;1\n1;3\n2;5\n3;7\n4;9\n'


def ident(p):
    return dict(graph_id=p['graph_id'],view_id=p['view_id'],base_revision=p['revision'])


def context(p):
    return dict(ident(p),dpi=p['dpi'],data_sha256=p['data_sha256'])


def intent(p,bounds=None):
    return dict(ident(p),kind='analysis-range',panel_id='panel-1',series_id='scan',
                bounds=[0,4] if bounds is None else bounds,data_sha256=p['data_sha256'])


def setup(raw=DATA):
    w=AnalysisWorkspace();w.import_plot(raw,format='csv',dataset_id='d',graph_id='g',options=OPTIONS,bindings=BIND)
    return w,w.open('g')


def test_real_import_fit_result_graphs_and_picking():
    w,p=setup();assert p['context']=='workbook' and p['png']
    c=intent(p);review=w.select(c);assert review['row_ids']==['record-'+str(i) for i in range(2,7)]
    assert len(w.list())==1 and not review['fit_executed']
    out=w.fit(c,review,run_id='r');assert out['result']['parameters']['slope']==pytest.approx(2)
    assert out['result']['parameters']['intercept']==pytest.approx(1)
    assert len(w.list())==3
    f=w.open(out['graphs']['fit']);r=w.open(out['graphs']['residual']);assert f['png'] and r['png']
    assert f['context']==r['context']=='result'
    assert {s['role'] for s in f['series']}=={'measured','fitted_y'}
    vertex=f['series'][1]['points'][2];assert vertex is not None
    picked=w.pick(context(f),dict(kind='point',seriesId='derived',rowId=vertex['rowId'],index=2))
    assert not picked['measured'] and picked['source_row_id']=='record-4' and picked['run_id']=='r'
    assert len(w.row(context(f),'record-4'))==2
    assert w.workbook(ident(r))['book']['sha256']==w.workbook(ident(p))['book']['sha256']
    with pytest.raises(ValueError):w.select(intent(f))


def test_independent_edit_undo_and_frozen_run():
    w,p=setup();c=intent(p);out=w.fit(c,w.select(c),run_id='r');old=copy.deepcopy(out['result'])
    f=w.open(out['graphs']['fit']);q=w.edit(dict(ident(f),kind='series-color',object_id='derived',value='#008844'))
    assert q['png']!=f['png'] and q['data_sha256']==f['data_sha256'] and w.result('r')==old
    assert w.edit(dict(ident(q),kind='undo'))['png']==f['png']
    h=w.edit(dict(ident(p),kind='axis-domain',object_id='x',value=dict(limits=[1,3],scale='linear')))
    assert h['data_sha256']==p['data_sha256'] and w.result('r')==old
    assert w.preview(ident(h))['png']==h['png']
    old['rows'][0]['fitted_y']=999
    assert w.result('r')['rows'][0]['fitted_y']!=999


def test_stale_review_and_view_reopen():
    w,p=setup();c=intent(p);review=w.select(c)
    q=w.edit(dict(ident(p),kind='title',object_id='title',value='Edited'))
    with pytest.raises(ValueError):w.fit(c,review,run_id='r')
    c=intent(q);review=w.select(c);w.close(ident(q));new=w.open('g')
    assert new['view_id']!=q['view_id']
    with pytest.raises(ValueError):w.fit(intent(new),review,run_id='r')
    assert len(w.list())==1


def test_tamper_and_failed_fit_do_not_register_views():
    w,p=setup();c=intent(p);review=w.select(c);review['row_ids'].pop()
    with pytest.raises(ValueError):w.fit(c,review,run_id='r')
    short=intent(p,[0,1]);review=w.select(short)
    with pytest.raises(ValueError):w.fit(short,review,run_id='r')
    assert len(w.list())==1
    with pytest.raises(KeyError):w.result('r')


def test_atomic_duplicate_graph_and_run_id():
    w,p=setup();d=w.document(ident(p));d['id']='g.r.residual';w.add(d)
    c=intent(p)
    with pytest.raises(ValueError):w.fit(c,w.select(c),run_id='r')
    assert {g['id'] for g in w.list()}=={'g','g.r.residual'}
    with pytest.raises(KeyError):w.result('r')
    w.fit(c,w.select(c),run_id='r2')
    with pytest.raises(ValueError):w.fit(c,w.select(c),run_id='r2')
    assert len(w.list())==4


def test_guarded_document_and_batch_atomicity():
    w,p=setup();d=w.document(ident(p));d['series'][0]['y'][0]=99
    assert w.document(ident(p))['series'][0]['y'][0]==1
    d['id']='new';bad=copy.deepcopy(d);bad['id']='g'
    with pytest.raises(ValueError):w.add_many([d,bad])
    assert len(w.list())==1


def test_xlsx_to_full_fit():
    x=Workbook();s=x.active;s.title='Data';s.append(['E','I'])
    for i in range(5):s.append([i,2*i+1])
    f=BytesIO();x.save(f)
    w=AnalysisWorkspace();w.import_plot(f.getvalue(),format='xlsx',dataset_id='d',graph_id='g',
        options=dict(sheet='Data',bounds=(1,6,1,2),header_rows=1,decimal='.',mapping=MAP),bindings=BIND)
    p=w.open('g');c=intent(p);r=w.fit(c,w.select(c),run_id='excel')
    assert r['result']['parameters']['slope']==pytest.approx(2)
    assert r['result']['rows'][2]['source_row_id']=='row-4'


def test_nonmonotonic_requires_explicit_acknowledgement():
    raw=b'E;I\n0;1\n1;3\n2;5\n3;7\n2;-5\n1;-3\n0;-1\n'
    w,p=setup(raw);c=intent(p,[0,3]);review=w.select(c);assert review['warnings']
    with pytest.raises(ValueError):w.fit(c,review,run_id='r')
    c['scope_row_ids']=['record-6','record-7','record-8'];review=w.select(c)
    out=w.fit(c,review,run_id='r');assert out['result']['parameters']['slope']==pytest.approx(-2)
    assert out['result']['rows'][0]['source_row_id']=='record-6'


def test_graph_only_checkpoint_rejects_bound_workbook():
    w,p=setup()
    with pytest.raises(ValueError,match='lineage-aware'):w.snapshot_documents()
    assert w.workbook(ident(p))['book']['dataset_id']=='d'
    assert AnalysisWorkspace().snapshot_documents()==[]
