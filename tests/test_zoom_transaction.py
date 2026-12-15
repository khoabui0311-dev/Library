"""Atomic multi-axis zoom transaction against real Matplotlib packets."""
import pytest
from test_transactions import sample, cmd
from transactions import History
from figure_document import overlay_packet


def test_zoom_undo_redo_and_reset():
    d=sample(); d['axes']['x']['limits']=[100,20]
    h=History(d); start=overlay_packet(h.document())
    zoom={'x':{'limits':[80,40],'scale':'linear'},'y':{'limits':[10,1000],'scale':'log'},'y2':{'limits':[.3,.9],'scale':'linear'}}
    p=h.apply(cmd(0,'axis-domains','panel-1',zoom),overlay_packet)
    assert p['revision']==1 and p['png']!=start['png'] and p['data_sha256']==start['data_sha256']
    for key,v in zoom.items():
        a=p['axes'][0][key];assert [a['min'],a['max']]==v['limits'] and a['scale']==v['scale']
    u=h.undo(cmd(1),overlay_packet);assert u['revision']==2 and u['png']==start['png']
    r=h.redo(cmd(2),overlay_packet);assert r['revision']==3 and r['png']==p['png']
    original={key:{'limits':a['limits'],'scale':a['scale']} for key,a in d['axes'].items()}
    reset=h.apply(cmd(3,'axis-domains','panel-1',original),overlay_packet)
    assert reset['revision']==4 and reset['png']==start['png'] and reset['data_sha256']==start['data_sha256']


def test_invalid_axis_in_batch_rolls_back_everything():
    h=History(sample());before=h.document()
    v={'x':{'limits':[30,70],'scale':'linear'},'y2':{'limits':[0,10],'scale':'log'}}
    with pytest.raises(ValueError):h.apply(cmd(0,'axis-domains','panel-1',v),overlay_packet)
    assert h.document()==before and not h._undo
    for key in ('unknown','y3'):
        with pytest.raises(ValueError):h.apply(cmd(0,'axis-domains','panel-1',{key:{'limits':[1,2],'scale':'linear'}}))
    with pytest.raises(ValueError):h.apply(cmd(0,'axis-domains','other-panel',v))
    assert h.document()==before


def test_partial_zoom_and_noop():
    h=History(sample()); d=h.document()
    h.apply(cmd(0,'axis-domains','panel-1',{'x':{'limits':[20,100],'scale':'linear'}}))
    assert h.document()==d
    h.apply(cmd(0,'axis-domains','panel-1',{'x':{'limits':[30,90],'scale':'linear'}}))
    assert h.document()['axes']['y']==d['axes']['y'] and h.document()['axes']['y2']==d['axes']['y2']
    assert len(h._undo)==1
