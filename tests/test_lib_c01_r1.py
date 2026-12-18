"""LIB-C01-R1: frozen summary integrity, not a second analysis engine."""
from copy import deepcopy
from pathlib import Path
import sys
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'components'/p) for p in ('workbook','graph-interaction','electrochemistry')]
from workbook import snapshot, graph_document, digest, with_mask
from analysis_bridge import propose, confirm
from figure_document import data_hash
from peak_area import run_peak_area
from linear_fit import run_linear
from result_graph import build_result_graph, render_result, result_views, _verify_view

AXES = dict(x=dict(label='E (V)', limits=[-1, 6], scale='linear'),
            y=dict(label='I (mA)', limits=[-10, 10], scale='linear'))


def fixture(x, y, masked=()):
    ids = [f'r{i}' for i in range(len(x))]
    b = snapshot('d', 0, ids, [
        dict(id='x', label='E', quantity='potential', unit='V', values=x),
        dict(id='y', label='I', quantity='current', unit='mA', values=y)], masked)
    g = graph_document(b, 'g', [dict(id='s', x_column='x', y_column='y', axis='y', color='#123456')], AXES)
    xs = [v for v in x if v is not None]
    c = dict(kind='analysis-range', graph_id='g', base_revision=0, data_sha256=data_hash(g),
             panel_id='panel-1', series_id='s', bounds=[min(xs), max(xs)], scope_row_ids=None)
    p = propose(b, g, c)
    return b, g, confirm(b, g, c, p)


def peak_fixture(x=(0, 1, 3), y=(2, 7, 5), **options):
    b, g, receipt = fixture(list(x), list(y))
    r = run_peak_area(b, g, receipt, run_id='peak', **dict(
        dict(baseline={'kind':'anchors', 'row_ids':['r0', f'r{len(x)-1}']},
             polarity='positive', mode='peak'), **options))
    return b, g, r


def ols_fixture(x=(0, 1, 2), y=(1, 3, 4), masked=()):
    b, g, receipt = fixture(list(x), list(y), masked)
    return b, g, run_linear(b, g, receipt, run_id='ols', acknowledge_warnings=True)


def seal(r):
    r['result_sha256'] = digest({k:v for k,v in r.items() if k != 'result_sha256'})


def alter(record, path, value):
    for k in path[:-1]:
        record = record[k]
    record[path[-1]] = value


@pytest.mark.parametrize('path,value', [
    (('area','signed_increasing_x'), 999),
    (('area','signed_acquisition'), -6),
    (('area','polarity_adjusted'), 7),
    (('area','coverage'), .5),
    (('peak','fwhm'), 999),
    (('peak','left_half_x'), .25),
    (('peak','right_half_x'), None),
    (('peak','half_height_magnitude'), 3),
    (('peak','position'), 2),
    (('peak','signed_height'), -4),
    (('peak','row_ids'), ['r0']),
    (('peak','unique_position'), False),
    (('peak_candidates',0,'row_ids'), ['r0']),
    (('peak_candidates',), []),
    (('acquisition_direction',), 'decreasing'),
    (('actual_x_bounds',), [-1,3]),
    (('polarity',), 'negative'),
    (('mode',), 'area'),
    (('warnings',), ['untrue warning']),
    (('baseline','row_ids'), ['r0','r1']),
])
def test_resealed_peak_summary_rejected(path, value):
    b,g,r = peak_fixture()
    v = build_result_graph(b,g,r,graph_id='frozen',view='corrected',axes=AXES)
    alter(r['measurement'], path, value)
    seal(r); v['result_binding']['result_sha256'] = r['result_sha256']
    with pytest.raises(ValueError):
        _verify_view(b,g,r,v)


@pytest.mark.parametrize('path,value', [
    (('parameters','slope'), 999),
    (('parameters','intercept'), 5),
    (('parameters','slope_se'), 99),
    (('parameters','intercept_se'), -1),
    (('units','slope','numerator'), 'A'),
    (('units','residual'), 'A'),
    (('statistics','rss'), 0),
    (('statistics','r_squared'), .2),
    (('statistics','r_squared'), None),
    (('statistics','n'), 4),
    (('statistics','degrees_of_freedom'), True),
    (('roles','fitted_y'), 'measured'),
    (('warnings',), ['untrue warning']),
    (('acknowledged_selection_warnings',), 'true'),
    (('rows',0,'fitted_y'), 7),
    (('rows',0,'residual_y'), 7),
    (('rows',0,'source_row_id'), 'r1'),
    (('run_id',), 'invalid/id'),
])
def test_resealed_ols_summary_rejected(path, value):
    b,g,r = ols_fixture()
    v = build_result_graph(b,g,r,graph_id='frozen',view='fit',axes=AXES)
    alter(r, path, value)
    seal(r); v['result_binding']['result_sha256'] = r['result_sha256']
    with pytest.raises(ValueError):
        _verify_view(b,g,r,v)


def test_coordinated_forgery_not_just_view_hash():
    b,g,r = ols_fixture()
    # Row arithmetic and RSS are self-consistent, but not OLS.
    r['parameters']['slope'] = 1
    # Choose intercept to satisfy the mean equation; slope is still wrong.
    r['parameters']['intercept'] = 5/3
    for row in r['rows']:
        row['fitted_y'] = 5/3 + row['x']
        row['residual_y'] = row['observed_y'] - row['fitted_y']
    r['statistics']['rss'] = sum(row['residual_y']**2 for row in r['rows'])
    seal(r)
    with pytest.raises(ValueError, match='normal equation'):
        build_result_graph(b,g,r,graph_id='forged',view='fit',axes=AXES)
    b,g,r = peak_fixture()
    # A changed baseline and corrected row preserve subtraction identity.
    row = r['measurement']['rows'][1]
    row['baseline_y'] = 4
    row['corrected_y'] = row['observed_y'] - 4
    seal(r)
    with pytest.raises(ValueError, match='baseline'):
        build_result_graph(b,g,r,graph_id='forged',view='corrected',axes=AXES)


@pytest.mark.parametrize('reverse,sign', [(False,1),(True,1),(False,-1),(True,-1)])
def test_valid_irregular_direction_and_polarity(reverse,sign):
    x=[0,1,3]; y=[sign*v for v in [2,7,5]]
    if reverse:
        x=x[::-1]; y=y[::-1]
    b,g,r = peak_fixture(x,y,polarity='positive' if sign==1 else 'negative')
    before=deepcopy(r)
    for view in result_views(r):
        v=build_result_graph(b,g,r,graph_id='frozen-'+view,view=view,axes=AXES)
        assert v['series'][-1]['x']==x
    m=r['measurement']
    assert m['area']['signed_increasing_x']==sign*6
    assert m['area']['signed_acquisition']==sign*6*(-1 if reverse else 1)
    assert m['area']['polarity_adjusted']==6
    assert m['peak']['fwhm']==1.5
    assert r==before


@pytest.mark.parametrize('x,y,options', [
    ([0,1,2,3,4], [0,2,0,-3,0], dict(mode='area',baseline={'kind':'zero'})),
    ([0,1,2,3,4], [0,2,0,-3,0], dict(mode='area',baseline={'kind':'zero'},polarity='negative')),
    ([0,1,2], [3,4,0], dict(baseline={'kind':'zero'})),  # truncated FWHM
    ([0,1,3,4], [1,4,4,1], {}),  # plateau
    ([0,1,2,3,4], [0,4,3,5,0], dict(baseline={'kind':'zero'},peak_row_id='r1')),
    ([0,1,2,4,5], [1,5,3,3,0], dict(mode='area',baseline={'kind':'anchors','row_ids':['r0','r2','r4']})),
    ([0,1,2], [0,1e-15,0], dict(baseline={'kind':'zero'})),
    ([1e9,1e9+1,1e9+2], [0,2,0], dict(baseline={'kind':'zero'})),
])
def test_valid_peak_controls_and_tiny_scale(x,y,options):
    b,g,r=peak_fixture(x,y,**options)
    v=build_result_graph(b,g,r,graph_id='frozen',view='corrected',axes=AXES)
    _verify_view(b,g,r,v)
    if max(y)==1e-15:
        r['measurement']['area']['signed_increasing_x']=0
        seal(r)
        with pytest.raises(ValueError,match='area'):
            build_result_graph(b,g,r,graph_id='small',view='corrected',axes=AXES)
    if x[0]==1e9:
        r['measurement']['peak']['left_half_x']+=.01
        seal(r)
        with pytest.raises(ValueError,match='crossing'):
            build_result_graph(b,g,r,graph_id='offset',view='corrected',axes=AXES)


@pytest.mark.parametrize('x,y,masked', [
    ([0,1,1,2],[1,3,3,5],()),
    ([0,1,2],[4,4,4],()),
    ([0,1,2,3,4],[1,None,5,7,9],()),
    ([0,1,2,3,4],[1,3,5,7,9],('r2',)),
    ([4,3,2,1,0],[1,4,3,8,7],()),
    ([0,1,2],[1e-20,3e-20,4e-20],()),
    ([0,1,2,3],[1,3,5,7.000000001],()),
    ([1e9,1e9+1,1e9+2],[1,3,4],()),
    ([0,1,2,3],[1,-1,-1,1],()),  # exact zero covariance
])
def test_valid_ols_controls(x,y,masked):
    b,g,r=ols_fixture(x,y,masked)
    v=build_result_graph(b,g,r,graph_id='frozen',view='fit',axes=AXES)
    _verify_view(b,g,r,v)
    if len(set(x))<len(x):
        assert any('Repeated X' in w for w in r['warnings'])
    if len(set(y))==1:
        assert r['statistics']['r_squared'] is None
    if masked or None in y:
        assert None in v['series'][-1]['y']
        r['acknowledged_selection_warnings']=False
        seal(r)
        with pytest.raises(ValueError,match='acknowledgement'):
            build_result_graph(b,g,r,graph_id='bad',view='fit',axes=AXES)


def test_stale_identity_and_future_receipt():
    b,g,r=peak_fixture()
    v=build_result_graph(b,g,r,graph_id='frozen',view='corrected',axes=AXES)
    with pytest.raises(ValueError):
        _verify_view(with_mask(b,['r1']),g,r,v)
    future=deepcopy(g);future['revision']=5
    p=deepcopy(r['selection']['selection'])
    cmd=dict(kind='analysis-range',graph_id='g',base_revision=5,data_sha256=data_hash(future),
             panel_id='panel-1',series_id='s',bounds=p['bounds'],scope_row_ids=None)
    receipt=confirm(b,future,cmd,propose(b,future,cmd))
    r['selection']=receipt
    seal(r)
    with pytest.raises(ValueError,match='source revision'):
        build_result_graph(b,g,r,graph_id='bad',view='corrected',axes=AXES)


def test_render_and_project_restore_no_analysis_replay(tmp_path,monkeypatch):
    from test_peak_workspace import example,run
    from project_store import ProjectStore,snapshot_project,restore_project
    w,p,c=example();a=run(w,c);o=w.fit(c,w.select(c),run_id='ols')
    baseline=snapshot_project(w)
    def forbidden(*args,**kwargs):
        raise AssertionError('Analysis replay')
    for target in ('analysis_workspace.run_peak_area','analysis_workspace.run_linear',
                   'peak_area.run_peak_area','peak_area.measure_window','linear_fit.run_linear',
                   'linear_fit._ols','ols.linregress','peak_measure.integrate'):
        monkeypatch.setattr(target,forbidden)
    store=ProjectStore(tmp_path/'p.json')
    store.save(w,expected_generation=0);new,generation=store.restore()
    assert generation==1 and snapshot_project(new)==baseline
    for run_result in (a,o):
        for gid in run_result['graphs'].values():
            q=new.open(gid)
            assert q['png'] and q['context']=='result'
    forged=deepcopy(baseline)
    r=forged['runs']['peak']['result'];r['measurement']['area']['signed_increasing_x']=999
    seal(r)
    for d in forged['documents']:
        if d.get('result_binding',{}).get('run_id')=='peak':
            d['result_binding']['result_sha256']=r['result_sha256']
    with pytest.raises(ValueError,match='area'):
        restore_project(forged)
    assert snapshot_project(new)==baseline


def test_dual_axis_frozen_ols_unit_binding():
    b=snapshot('dual',0,['r0','r1','r2'],[
        dict(id='x',label='T',quantity='temperature',unit='C',values=[20,30,40]),
        dict(id='y',label='G',quantity='modulus',unit='MPa',values=[41,61,81]),
        dict(id='loss',label='loss',quantity='loss factor',unit='1',values=[2.2,3.2,4.2])])
    g=graph_document(b,'dual-source',[
        dict(id='primary',x_column='x',y_column='y',axis='y',color='#123456'),
        dict(id='secondary',x_column='x',y_column='loss',axis='y2',color='#654321')],
        dict(AXES,y2=dict(label='loss',limits=[0,5],scale='linear')))
    cmd=dict(kind='analysis-range',graph_id='dual-source',base_revision=0,data_sha256=data_hash(g),
             panel_id='panel-1',series_id='secondary',bounds=[20,40],scope_row_ids=None)
    r=run_linear(b,g,confirm(b,g,cmd,propose(b,g,cmd)),run_id='dual')
    v=build_result_graph(b,g,r,graph_id='dual-fit',view='fit',axes=AXES)
    assert r['units']['slope']==dict(numerator='1',denominator='C')
    assert v['result_binding']['binding']['axis']=='y2'
    r['units']['slope']['numerator']='MPa'
    seal(r)
    with pytest.raises(ValueError,match='unit'):
        build_result_graph(b,g,r,graph_id='bad',view='fit',axes=AXES)
