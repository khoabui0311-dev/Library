from io import BytesIO
from pathlib import Path
import sys
import copy
import hashlib
import pytest
from openpyxl import Workbook
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'components'/p) for p in ('workbook','graph-interaction','electrochemistry')]
from table_import import csv_snapshot, xlsx_snapshot
from workbook import graph_document, with_mask, verify
from figure_document import overlay_packet, data_hash, edit
from analysis_bridge import propose, confirm
from linear_fit import run_linear

MAP=[dict(index=0,id='x',label='Potential',quantity='potential',unit='V'),
     dict(index=1,id='y',label='Current',quantity='current',unit='mA')]


def csvbook(raw=b'E;I;note\n0;1;a\n1;3;b\n2;5;c\n3;7;d\n4;9;e\n', **kw):
    return csv_snapshot(raw,'d',**dict(dict(encoding='utf-8',delimiter=';',header_rows=1,decimal='.',mapping=MAP),**kw))


def graph(b):
    return graph_document(b,'g',[dict(id='scan',x_column='x',y_column='y',axis='y',color='#236b9b')],
                          dict(x=dict(label='E (V)',limits=[0,5],scale='linear'),y=dict(label='I (mA)',limits=[-1,12],scale='linear')))


def receipt(b,g,**extra):
    cmd=dict(kind='analysis-range',graph_id='g',base_revision=g['revision'],data_sha256=data_hash(g),panel_id='panel-1',series_id='scan',bounds=[0,4])
    cmd.update(extra)
    return confirm(b,g,cmd,propose(b,g,cmd))


def xlsx_bytes(formula=False):
    w=Workbook();w.active.title='Ignore';s=w.create_sheet('Data');s.append(['E','I']);s.append(['V','mA'])
    for i in range(5):s.append([i, '=2*A3+1' if formula and i==0 else 2*i+1])
    out=BytesIO();w.save(out);return out.getvalue()


def test_csv_explicit_decimal_bom_quoted_and_source_hash():
    raw='\ufeffE;I;note\n0,001;1,002;"a;b"\n0,002;;"line\nnext"\n'.encode()
    b,r=csvbook(raw,decimal=',');assert b['columns'][0]['values']==[.001,.002]
    assert b['columns'][1]['values']==[1.002,None] and b['row_ids']==['record-2','record-3']
    assert r['source_sha256']==hashlib.sha256(raw).hexdigest() and r['omitted_columns']==[2]
    assert r['row_id_kind']=='logical_record' and verify(b)==b


@pytest.mark.parametrize('raw',[b'E;I\n1;2\n3\n',b'E;I\n0,001;1\n',b'E;I\n1;NaN\n',b'E;I\n1;1 V\n',b'E;I\n1;=1+2\n'])
def test_csv_rejects_bad_data(raw):
    with pytest.raises(ValueError):csvbook(raw)


def test_xlsx_explicit_sheet_and_native_numbers():
    raw=xlsx_bytes();b,r=xlsx_snapshot(raw,'d',sheet='Data',bounds=(1,7,1,2),header_rows=2,decimal=',',mapping=MAP)
    assert b['row_ids']==['row-3','row-4','row-5','row-6','row-7'] and b['columns'][1]['values']==[1,3,5,7,9]
    assert r['headers']==['E V','I mA'] and r['source_sha256']==hashlib.sha256(raw).hexdigest()
    with pytest.raises(ValueError):xlsx_snapshot(raw,'d',sheet='Unknown',bounds=(1,7,1,2),header_rows=2,decimal='.',mapping=MAP)
    with pytest.raises(ValueError):xlsx_snapshot(xlsx_bytes(True),'d',sheet='Data',bounds=(1,7,1,2),header_rows=2,decimal='.',mapping=MAP)


def test_csv_to_real_graph_to_fit_and_style_invariance():
    b,r=csvbook();g=graph(b);p=overlay_packet(g);assert p['png']
    result=run_linear(b,g,receipt(b,g),run_id='fit-1');assert result['parameters']['slope']==pytest.approx(2)
    assert result['parameters']['intercept']==pytest.approx(1) and result['statistics']['r_squared']==pytest.approx(1)
    assert result['units']['slope']==dict(numerator='mA',denominator='V')
    assert result['roles']['fitted_y']=='fit_at_measured_x' and result['rows'][2]['source_row_id']=='record-4'
    old=copy.deepcopy(result);h=edit(g,dict(graph_id='g',base_revision=0,kind='axis-label',object_id='y',value='Edited display label'))
    q=overlay_packet(h);assert q['data_sha256']==p['data_sha256'] and q['png']!=p['png'] and result==old
    with pytest.raises(ValueError):run_linear(b,h,result['selection'],run_id='stale')
    assert run_linear(b,h,receipt(b,h),run_id='fit-2')['parameters']==result['parameters']


def test_noisy_known_ols_uncertainty():
    b,_=csvbook(b'E;I\n0;2\n1;2\n2;5\n3;8\n4;8\n');g=graph(b);r=run_linear(b,g,receipt(b,g),run_id='noisy')
    # Residuals [0.6,-1.2,0,1.2,-0.6] are orthogonal to intercept and X.
    assert r['parameters']['slope']==pytest.approx(1.8) and r['parameters']['intercept']==pytest.approx(1.4)
    assert r['statistics']['rss']==pytest.approx(3.6)
    assert r['parameters']['slope_se']==pytest.approx((3.6/3/10)**.5)
    assert r['parameters']['intercept_se']==pytest.approx((3.6/3*(1/5+4/10))**.5)


def test_mask_warning_and_tamper_guard():
    b,_=csvbook();b=with_mask(b,['record-4']);g=graph(b);r=receipt(b,g)
    with pytest.raises(ValueError):run_linear(b,g,r,run_id='unreviewed')
    q=run_linear(b,g,r,run_id='reviewed',acknowledge_warnings=True)
    assert q['statistics']['n']==4 and q['parameters']['slope']==pytest.approx(2)
    assert 'record-4' not in [row['source_row_id'] for row in q['rows']]
    bad=copy.deepcopy(r);bad['selection']['row_ids'].pop()
    with pytest.raises(ValueError):run_linear(b,g,bad,run_id='tamper',acknowledge_warnings=True)
    with pytest.raises(ValueError):run_linear(with_mask(b,[]),g,r,run_id='stale',acknowledge_warnings=True)


def test_constant_y_and_rank_deficient_x():
    b,_=csvbook(b'E;I\n0;2\n1;2\n2;2\n');g=graph(b);r=run_linear(b,g,receipt(b,g),run_id='constant')
    assert r['statistics']['r_squared'] is None and r['parameters']['slope']==0
    b,_=csvbook(b'E;I\n1;1\n1;2\n1;3\n');g=graph(b)
    with pytest.raises(ValueError):run_linear(b,g,receipt(b,g),run_id='rank')


def test_less_than_three_observations():
    b,_=csvbook();g=graph(b)
    with pytest.raises(ValueError):run_linear(b,g,receipt(b,g,bounds=[0,1]),run_id='short')
