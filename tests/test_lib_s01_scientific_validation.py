"""LIB-S01 independent synthetic numerical and frozen-result contract probes.
Four strict xfails document known semantic validation gaps; run --runxfail to
reproduce the failures. No renderer, workspace lifecycle or browser claim.
"""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'components'/p) for p in ('workbook','graph-interaction','electrochemistry')]
import math
from copy import deepcopy
import pytest
from peak_area import measure_window, run_peak_area
from linear_fit import run_linear
from workbook import snapshot, graph_document, digest
from analysis_bridge import propose, confirm
from figure_document import data_hash
from result_graph import build_result_graph, _verify_view, result_views

ZERO={'kind':'zero'}
def measure(x,y,*,baseline=ZERO,polarity='positive',mode='area',peak_row_id=None,ids=None):
    return measure_window(x,y,ids or [f'r{i}' for i in range(len(x))],baseline=baseline,polarity=polarity,mode=mode,peak_row_id=peak_row_id)

@pytest.mark.parametrize('reverse,sign',[(False,1),(True,1),(False,-1),(True,-1)])
def test_irregular_triangle(reverse,sign):
    x=[0,1,3]; y=[2,7,5]; y=[sign*v for v in y]; ids=['r0','r1','r2']
    if reverse:x=x[::-1];y=y[::-1];ids=ids[::-1]
    m=measure(x,y,ids=ids,baseline={'kind':'anchors','row_ids':['r0','r2']},polarity='positive' if sign==1 else 'negative',mode='peak')
    assert m['area']['signed_increasing_x']==pytest.approx(sign*6)
    assert m['area']['signed_acquisition']==pytest.approx(sign*6*(-1 if reverse else 1))
    assert m['area']['polarity_adjusted']==pytest.approx(6)
    assert m['area']['coverage']==1
    assert m['actual_x_bounds']==[0,3] and [r['source_row_id'] for r in m['rows']]==ids
    assert m['peak']['position']==1 and m['peak']['signed_height']==4*sign
    assert m['peak']['left_half_x']==.5 and m['peak']['right_half_x']==2 and m['peak']['fwhm']==1.5

def test_interior_anchors():
    m=measure([0,1,2,4,5],[1,5,3,3,0],baseline={'kind':'anchors','row_ids':['r0','r2','r4']})
    assert [r['baseline_y'] for r in m['rows']]==[1,2,3,1,0]
    assert [r['corrected_y'] for r in m['rows']]==[0,3,0,2,0]
    assert m['area']['signed_increasing_x']==6
    assert [c['row_ids'] for c in m['peak_candidates']]==[['r1'],['r3']]

def test_signed_not_absolute_or_clipped():
    m=measure([0,1,2,3,4],[0,2,0,-3,0])
    assert m['area']['signed_increasing_x']==-1 and m['area']['polarity_adjusted']==-1
    n=measure([0,1,2,3,4],[0,2,0,-3,0],polarity='negative')
    assert n['area']['signed_increasing_x']==-1 and n['area']['polarity_adjusted']==1

def test_plateau():
    m=measure([0,1,3,4],[1,4,4,1],baseline={'kind':'anchors','row_ids':['r0','r3']},mode='peak')
    assert m['peak']['position'] is None and m['peak']['x_interval']==[1,3] and m['peak']['fwhm']==3
    assert m['area']['signed_increasing_x']==9 and any('Flat peak' in s for s in m['warnings'])

def test_truncated_width():
    m=measure([0,1,2],[3,4,0],mode='peak')
    assert m['peak']['fwhm'] is None and any('undefined' in s for s in m['warnings'])

def test_overlap_warning():
    m=measure([0,1,2,3,4],[0,4,3,5,0],mode='peak',peak_row_id='r1')
    assert m['peak']['fwhm']==pytest.approx(3.1)
    assert any('not isolated' in s for s in m['warnings']) and any('complete selected interval' in s for s in m['warnings'])

@pytest.mark.parametrize('x,y,kwargs',[
    ([0,1,1],[0,1,0],{}),([0,2,1],[0,1,0],{}),([0,1,2],[0,None,0],{}),
    ([0,1,2],[0,1,0],{'baseline':{'kind':'anchors','row_ids':['r0','r1']}}),
    ([0,1,2],[0,1,0],{'baseline':{'kind':'anchors','row_ids':['r0','r2','r2']}}),
    ([0,1,2],[0,1,0],{'mode':'peak','peak_row_id':'r0'}),
    ([0,1,2],[0,1,0],{'mode':'peak','polarity':'negative'}),
    ([0,1,2,3,4],[0,1,0,2,0],{'mode':'peak'}),
])
def test_invalid(x,y,kwargs):
    with pytest.raises(ValueError):measure(x,y,**kwargs)

AXES={'x':{'label':'E (V)','limits':[-1,5],'scale':'linear'},'y':{'label':'I (mA)','limits':[-1,10],'scale':'linear'}}
def fixture(x=[0,1,3],y=[2,7,5],excluded=(),bounds=None):
    ids=[f'r{i}' for i in range(len(x))]
    b=snapshot('d',0,ids,[dict(id='x',label='E',quantity='potential',unit='V',values=x),dict(id='y',label='I',quantity='current',unit='mA',values=y)],excluded)
    g=graph_document(b,'g',[dict(id='s',x_column='x',y_column='y',axis='y',color='#123456')],AXES)
    c=dict(kind='analysis-range',graph_id='g',base_revision=0,data_sha256=data_hash(g),panel_id='panel-1',series_id='s',bounds=bounds or [-.5,4.5],scope_row_ids=None)
    p=propose(b,g,c);r=confirm(b,g,c,p)
    return b,g,c,p,r

def peak(b,g,r):return run_peak_area(b,g,r,run_id='peak',baseline={'kind':'anchors','row_ids':['r0','r2']},polarity='positive',mode='peak')

def test_units_and_actual_bounds():
    b,g,c,p,r=fixture();m=peak(b,g,r)
    assert p['bounds']==[-.5,4.5] and m['measurement']['actual_x_bounds']==[0,3]
    assert m['units']==dict(position='V',fwhm='V',height='mA',area=dict(factors=['mA','V']))
    # Independent constant signed scan rate .2 V/s -> .03 C, not 6 C.
    assert m['measurement']['area']['signed_increasing_x']*.001/.2==pytest.approx(.03)

def test_stale_and_modified_receipts():
    b,g,c,p,r=fixture();old=deepcopy(g);g['revision']=1
    with pytest.raises(ValueError):peak(b,g,r)
    g=old;r['status']='forged'
    with pytest.raises(ValueError):peak(b,g,r)

@pytest.mark.parametrize('x,y,masked', [([0,1,2],[0,1,0],('r1',)),([0,1,2],[0,None,0],()),([0,1,0],[0,1,0],())])
def test_incomplete_receipt(x,y,masked):
    b,g,c,p,r=fixture(x,y,masked)
    assert p['warnings']
    with pytest.raises(ValueError):peak(b,g,r)

def test_ols_known_answer():
    b,g,c,p,r=fixture([0,1,2],[1,3,4]);o=run_linear(b,g,r,run_id='linear')
    assert o['parameters']['slope']==pytest.approx(1.5) and o['parameters']['intercept']==pytest.approx(7/6)
    assert o['statistics']['rss']==pytest.approx(1/6) and o['statistics']['r_squared']==pytest.approx(27/28)
    assert o['parameters']['slope_se']==pytest.approx(math.sqrt(1/12))
    assert o['units']['slope']=={'numerator':'mA','denominator':'V'}

def test_ols_repeated_x_warning():
    b,g,c,p,r=fixture([0,1,1,2],[1,3,3,5]);o=run_linear(b,g,r,run_id='linear')
    assert not p['warnings'] and any('Repeated X' in s for s in o['warnings'])

def test_mixed_frozen_graph_data(monkeypatch):
    b,g,c,p,r=fixture();a=peak(b,g,r);o=run_linear(b,g,r,run_id='linear')
    def forbidden(*args,**kwargs):raise AssertionError('solver replay')
    monkeypatch.setattr('peak_area.run_peak_area',forbidden);monkeypatch.setattr('linear_fit.run_linear',forbidden)
    for result in (a,o):
        for view in result_views(result):
            v=build_result_graph(b,g,result,graph_id='g.'+result['run_id']+'.'+view,view=view,axes=AXES)
            before=data_hash(v);v['title']='presentation edit';v['revision']=1
            _verify_view(b,g,result,v)
            assert data_hash(v)==before and v['result_binding']['run_id']==result['run_id']

# Negative regression probes: semantic integrity should survive recomputed digests.
@pytest.mark.xfail(strict=True, reason='LIB-S01: resealed summary not checked against frozen scientific rows')
@pytest.mark.parametrize('kind',['area','fwhm','ols_slope','ols_units'])
def test_resealed_inconsistent_summary_rejected(kind):
    b,g,c,p,r=fixture();a=peak(b,g,r) if kind in ('area','fwhm') else run_linear(b,g,r,run_id='linear')
    view='corrected' if kind in ('area','fwhm') else 'fit'
    v=build_result_graph(b,g,a,graph_id='result',view=view,axes=AXES)
    if kind=='area':a['measurement']['area']['signed_increasing_x']=999
    elif kind=='fwhm':a['measurement']['peak']['fwhm']=999
    elif kind=='ols_slope':a['parameters']['slope']=999
    else:a['units']['slope']['numerator']='A'
    a['result_sha256']=digest({k:v for k,v in a.items() if k!='result_sha256'});v['result_binding']['result_sha256']=a['result_sha256']
    with pytest.raises(ValueError):_verify_view(b,g,a,v)
