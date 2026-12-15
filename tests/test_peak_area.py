from pathlib import Path
import sys
import copy
import math
import numpy as np
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'components'/p) for p in ('workbook','graph-interaction','electrochemistry')]
from peak_area import measure_window,run_peak_area
from workbook import snapshot,graph_document,with_mask
from figure_document import data_hash,edit
from analysis_bridge import propose,confirm


def measure(x,y,**kwargs):
    ids=['r'+str(i) for i in range(len(x))]
    return measure_window(x,y,ids,**dict(dict(baseline={'kind':'zero'},polarity='positive',mode='peak'),**kwargs))


def test_triangle_with_linear_baseline():
    x=[0,1,2,3,4]; y=[2,5,8,7,6]
    r=measure(x,y,baseline={'kind':'anchors','row_ids':['r0','r4']})
    assert r['peak']['position']==2 and r['peak']['signed_height']==4
    assert r['peak']['fwhm']==2 and r['area']['signed_increasing_x']==8
    assert [a['baseline_y'] for a in r['rows']]==[2,3,4,5,6]
    assert r['area']['coverage']==1


def test_descending_negative_peak_area_sign():
    r=measure([4,3,2,1,0],[6,3,0,1,2],baseline={'kind':'anchors','row_ids':['r0','r4']},polarity='negative')
    assert r['acquisition_direction']=='decreasing'
    assert r['peak']['signed_height']==-4 and r['peak']['fwhm']==2
    assert r['area']==dict(signed_increasing_x=-8,signed_acquisition=8,polarity_adjusted=8,coverage=1)
    assert [a['source_row_id'] for a in r['rows']]==['r0','r1','r2','r3','r4']


def test_gaussian_analytic_and_irregular_spacing():
    x=np.linspace(-6,6,1201).tolist(); y=[2*math.exp(-.5*t*t) for t in x]
    r=measure(x,y)
    assert r['peak']['position']==0 and r['peak']['fwhm']==pytest.approx(2*math.sqrt(2*math.log(2)),rel=1e-4)
    assert r['area']['signed_increasing_x']==pytest.approx(2*math.sqrt(2*math.pi),rel=1e-7)
    r=measure([0,.5,2,4,5],[0,1,4,2,0])
    assert r['peak']['left_half_x']==1 and r['peak']['right_half_x']==4 and r['peak']['fwhm']==3


def test_piecewise_baseline_area_only():
    r=measure([0,1,2,3,4],[1,4,3,2,1],baseline={'kind':'anchors','row_ids':['r0','r2','r4']},mode='area')
    assert r['peak'] is None and r['area']['signed_increasing_x']==2
    assert [a['corrected_y'] for a in r['rows']]==[0,2,0,0,0]


def test_area_not_rectified():
    r=measure([0,1,2],[0,2,-4],mode='area')
    assert r['area']['signed_increasing_x']==0


def test_multiple_peak_requires_row_and_full_area_warning():
    x=list(range(7));y=[0,2,0,1,3,1,0]
    with pytest.raises(ValueError,match='specific peak row'):measure(x,y)
    r=measure(x,y,peak_row_id='r4');assert r['peak']['position']==4 and len(r['peak_candidates'])==2
    assert any('complete selected interval' in w for w in r['warnings'])
    with pytest.raises(ValueError,match='not an interior peak'):measure(x,y,peak_row_id='r3')


def test_overlapping_half_height_warning():
    r=measure(list(range(7)),[0,2,1.8,3,1.8,1,0],peak_row_id='r3')
    assert any('not isolated-peak' in w for w in r['warnings'])


def test_plateau_is_not_unique_measured_position():
    r=measure([0,1,2,3,4,5],[0,1,4,4,1,0])
    assert r['peak']['position'] is None and r['peak']['row_ids']==['r2','r3']
    assert r['peak']['x_interval']==[2,3] and r['peak']['fwhm']==pytest.approx(7/3)


def test_truncated_half_height_and_edge_peak():
    r=measure([0,1,2,3,4],[3,4,5,4,0]);assert r['peak']['left_half_x'] is None and r['peak']['fwhm'] is None
    assert r['warnings']
    with pytest.raises(ValueError):measure([0,1,2],[1,2,3])


@pytest.mark.parametrize('x,y', [([0,1,0],[0,1,0]),([0,0,2],[0,1,0]),([0,1,2],[0,None,0]),([0,1,2],[0,float('nan'),0]),([0,True,2],[0,1,0])])
def test_reject_invalid_interval(x,y):
    with pytest.raises(ValueError):measure(x,y)


@pytest.mark.parametrize('baseline',[None,{'kind':'anchors','row_ids':['r0','r2']},{'kind':'anchors','row_ids':['r0','r0','r4']},{'kind':'anchors','row_ids':['r0','r4','unknown']},{'kind':'automatic'}])
def test_reject_invalid_baseline(baseline):
    with pytest.raises(ValueError):measure([0,1,2,3,4],[0,1,2,1,0],baseline=baseline)


def setup(x=None,y=None,mask=()):
    x=[0,1,2,3,4] if x is None else x; y=[2,5,8,7,6] if y is None else y
    b=snapshot('d',0,['r'+str(i) for i in range(len(x))],[dict(id='x',label='Potential',quantity='potential',unit='V',values=x),dict(id='y',label='Current',quantity='current',unit='mA',values=y)])
    if mask:b=with_mask(b,mask)
    g=graph_document(b,'g',[dict(id='scan',x_column='x',y_column='y',axis='y',color='#236b9b')],dict(x=dict(label='E (V)',limits=[0,4],scale='linear'),y=dict(label='I (mA)',limits=[-5,10],scale='linear')))
    return b,g


def receipt(b,g,**extra):
    c=dict(kind='analysis-range',graph_id='g',base_revision=g['revision'],data_sha256=data_hash(g),panel_id='panel-1',series_id='scan',bounds=[0,4],**extra)
    return confirm(b,g,c,propose(b,g,c))


def run(b,g,r,**kw):
    return run_peak_area(b,g,r,**dict(dict(run_id='peak1',baseline={'kind':'anchors','row_ids':['r0','r4']},polarity='positive',mode='peak'),**kw))


def test_reviewed_receipt_units_and_cosmetic_invariance():
    b,g=setup();r=receipt(b,g);out=run(b,g,r)
    assert out['units']['area']==dict(factors=['mA','V']) and out['measurement']['area']['signed_increasing_x']==8
    old=copy.deepcopy(out);h=edit(g,dict(graph_id='g',base_revision=0,kind='axis-label',object_id='y',value='Edited'))
    assert out==old and data_hash(g)==data_hash(h)
    with pytest.raises(ValueError):run(b,h,r)
    assert run(b,h,receipt(b,h))['measurement']==old['measurement']
    bad=copy.deepcopy(r);bad['selection']['row_ids'].pop()
    with pytest.raises(ValueError):run(b,g,bad)


@pytest.mark.parametrize('kind',['missing','masked','reversal','repeated','scope-gap'])
def test_reviewed_selection_rejects_gaps_and_branches(kind):
    kwargs={};extra={}
    if kind=='missing':kwargs['y']=[2,5,None,7,6]
    if kind=='masked':kwargs['mask']=['r2']
    if kind=='reversal':kwargs['x']=[0,1,2,1,0]
    if kind=='repeated':kwargs['x']=[0,1,1,3,4]
    if kind=='scope-gap':extra['scope_row_ids']=['r0','r1','r3','r4']
    b,g=setup(**kwargs)
    with pytest.raises(ValueError):run(b,g,receipt(b,g,**extra))
