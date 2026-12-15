import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'components'/'graph-interaction'))
from analysis_selection import preview_selection
from figure_document import data_hash


def sample():
    return dict(id='cv',revision=3,series=[dict(id='scan',axis='y',x=[0,.25,.5,.75,1,.75,.5,.25,0],y=[0,1,2,None,4,-3,-2,-1,0],row_ids=list(range(100,109)))])


def intent(doc,**kw):
    return dict(kind='analysis-range',graph_id=doc['id'],base_revision=doc['revision'],data_sha256=data_hash(doc),panel_id='panel-1',series_id='scan',bounds=[.25,.75],**kw)


def test_cv_multiple_sweeps_and_missing():
    d=sample();p=preview_selection(d,intent(d));assert p['row_ids']==[101,102,105,106,107]
    assert p['runs']==[[101,102],[105,106,107]] and p['missing_row_ids']==[103]
    assert len(p['warnings'])==3 and p['requires_review'] and not p['fit_executed']
    assert d['revision']==3 and p['data_sha256']==data_hash(d)


def test_explicit_reverse_branch():
    d=sample();p=preview_selection(d,intent(d,scope_row_ids=[104,105,106,107,108]))
    assert p['row_ids']==[105,106,107] and p['runs']==[[105,106,107]] and not p['warnings']
    assert p['requires_review']


@pytest.mark.parametrize('change',[{'base_revision':2},{'data_sha256':'wrong'},{'series_id':'unknown'},{'panel_id':'unknown'},{'bounds':[.5,.5]},{'bounds':[True,2]},{'scope_row_ids':[999]},{'scope_row_ids':[101,101]},{'kind':'axis-domain'}])
def test_reject_incompatible(change):
    d=sample()
    with pytest.raises(ValueError):preview_selection(d,{**intent(d),**change})


def test_no_selection_is_explicit():
    d=sample();p=preview_selection(d,{**intent(d),'bounds':[2,3]});assert p['row_ids']==[] and p['warnings'] and not p['fit_executed']
