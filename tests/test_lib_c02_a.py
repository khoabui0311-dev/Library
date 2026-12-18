"""Synthetic independent artist/export oracles; no network or new solver."""
from copy import deepcopy
import base64
import hashlib
import io
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import matplotlib as mpl
import numpy as np
import pytest
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.path import Path as MplPath
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'components'/p) for p in ('graph-interaction','publication','workbook')]
import figure_document as gd
import frozen_export as fe
from publication import publication_style
from workbook import snapshot, graph_document, with_mask
from analysis_bridge import propose, confirm
import linear_fit
from result_graph import build_result_graph, render_result, resolve_result_pick


def fixture():
    b = snapshot('dma', 0, ['r0','r1','r2','r3','r4','r5'], [
        dict(id='x',label='Temperature',quantity='Temperature',unit='C',values=[20,40,60,60,80,100]),
        dict(id='e',label='Storage modulus',quantity='Modulus',unit='MPa',values=[1000,500,200,100,None,10]),
        dict(id='loss',label='Loss factor',quantity='Loss factor',unit='1',values=[.1,.2,.4,.7,.5,.1])], excluded=['r2'])
    a = dict(x=dict(label='Temperature (C)',limits=[110,10],scale='linear'),
             y=dict(label='Modulus (MPa)',limits=[1,2000],scale='log'),
             y2=dict(label='Loss factor (1)',limits=[1,.01],scale='log'))
    bindings = [dict(id='modulus',x_column='x',y_column='e',axis='y',color='#236b9b'),
                dict(id='loss',x_column='x',y_column='loss',axis='y2',color='#b85c32')]
    d = graph_document(b,'g',bindings,a,title='Synthetic DMA')
    d['series'][0].update(linewidth=2.25,linestyle='--')
    d['series'][1].update(linewidth=1.25,linestyle=':')
    d['legend_anchor'] = [.08,.95]
    return b,d


def opts(d, **kwargs):
    return dict(dict(expected=fe.snapshot_identity(d),kind='workbook',width_mm=150,height_mm=100,font_pt=8,dpi=180),**kwargs)


def assert_lines(fig,d):
    ax,right = fig.axes
    assert ax.get_xlim() == tuple(d['axes']['x']['limits'])
    assert ax.get_ylim() == tuple(d['axes']['y']['limits'])
    assert right.get_ylim() == tuple(d['axes']['y2']['limits'])
    assert ax.get_yscale() == right.get_yscale() == 'log'
    assert ax.get_title() == d['title'] and right.get_ylabel() == d['axes']['y2']['label']
    for s,line in zip(d['series'],[ax.lines[0],right.lines[0]]):
        assert list(line.get_xdata()) == s['x'] and list(line.get_ydata()) == s['y']
        assert (line.get_label(),line.get_color(),line.get_linewidth(),line.get_linestyle()) == (s['label'],s['color'],s['linewidth'],s['linestyle'])
        # Matplotlib's numeric path retains missing values as NaN and emits
        # separate subpaths, rather than joining points across null rows.
        assert np.isnan(line.get_path().vertices[2,1])
        assert sum(code==MplPath.MOVETO for _,code in line.get_path().iter_segments(remove_nans=True,simplify=False)) >= 2


@pytest.mark.parametrize('dpi',[80,120,240])
def test_legacy_preview_geometry_and_identity(dpi):
    _,d = fixture();before=deepcopy(d);p=gd.overlay_packet(d,dpi)
    assert d==before and p['data_sha256']==gd.data_hash(d)
    assert p['crop']=='full-canvas' and Image.open(io.BytesIO(base64.b64decode(p['png']))).size==(6*dpi,4*dpi)
    hits={h['id']:h for h in p['hits']}
    assert len(hits)==len(p['hits'])
    assert {'title','x-label','y-label','y2-label','legend','series:modulus','series:loss','panel-1:x:ticks','panel-1:y2:ticks','panel-1:plot'} <= set(hits)
    l,t,r,bot=p['axes'][0]['box'];assert p['axes'][0]['id']=='panel-1'
    assert p['axes'][0]['x']['min']==110 and p['axes'][0]['y2']['min']==1
    for s,proj in zip(d['series'],p['series']):
        for i,(x,y) in enumerate(zip(s['x'],s['y'])):
            q=proj['points'][i]
            if y is None:assert q is None;continue
            lo,hi=d['axes'][s['axis']]['limits'];f=(np.log10(y)-np.log10(lo))/(np.log10(hi)-np.log10(lo))
            assert q['rowId']==s['row_ids'][i]
            assert q['x']==pytest.approx(l+(r-l)*(x-110)/(10-110))
            assert q['y']==pytest.approx(bot-(bot-t)*f)
    for h in hits.values():
        l,t,r,bot=h['box'];assert h['panel_id']=='panel-1' and 0<=l<r<=p['width'] and 0<=t<bot<=p['height']


def test_builder_on_target_axes():
    _,d=fixture();fig=Figure(figsize=(6,4),layout='constrained');FigureCanvasAgg(fig);ax=fig.subplots()
    right,axes,lines,objects=gd._build_artists(ax,d,'custom')
    assert right is fig.axes[1] and set(axes)=={'x','y','y2'} and len(lines)==2
    assert [o[0] for o in objects]==['custom:legend','custom:series:modulus','custom:series:loss']
    assert all(o[1]=='custom' for o in objects)
    assert_lines(fig,d)


@pytest.mark.parametrize('ext',['png','svg'])
def test_shared_artists_and_export(tmp_path,monkeypatch,ext):
    b,d=fixture();before=deepcopy((b,d));path=tmp_path/('dma.'+ext);seen=[]
    original=gd._build_artists
    def track(ax,doc,panel_id):
        seen.append((doc['id'],panel_id));return original(ax,doc,panel_id)
    monkeypatch.setattr(gd,'_build_artists',track);monkeypatch.setattr(fe,'_build_artists',track)
    save=fe.save_exact
    def inspect(fig,*a,**kw):
        assert_lines(fig,d);assert fig.axes[0].xaxis.label.get_fontsize()==8
        assert fig.axes[0].get_legend().get_texts()[0].get_fontsize()==8
        return save(fig,*a,**kw)
    monkeypatch.setattr(fe,'save_exact',inspect)
    rc=mpl.rcParams['font.size'];gd.render(d);out=fe.export_graph(d,path,book=b,**opts(d))
    assert seen==[('g','panel-1'),('g','panel-1')] and (b,d)==before and mpl.rcParams['font.size']==rc
    assert out['identity']==fe.snapshot_identity(d) and out['lineage']==d['workbook']
    assert out['artifact_sha256']==hashlib.sha256(path.read_bytes()).hexdigest()
    if ext=='png':
        with Image.open(path) as im:assert all(abs(a-b)<=1 for a,b in zip(im.size,(150/25.4*180,100/25.4*180)))
    else:
        root=ET.parse(path).getroot();ns={'s':'http://www.w3.org/2000/svg'}
        assert float(root.attrib['width'][:-2])==pytest.approx(150/25.4*72,abs=1e-4)
        assert float(root.attrib['height'][:-2])==pytest.approx(100/25.4*72,abs=1e-4)
        assert root.findall('.//s:path',ns) and not root.findall('.//s:image',ns)
        assert {'Synthetic DMA','Temperature (C)','Modulus (MPa)','Loss factor (1)'} <= {''.join(n.itertext()) for n in root.findall('.//s:text',ns)}


def frozen_fixture(view):
    b=snapshot('linear',0,['r0','r1','r2','r3','r4','r5'],[
        dict(id='x',label='E',quantity='Potential',unit='V',values=[0,1,2,3,4,5]),
        dict(id='y',label='I',quantity='Current',unit='mA',values=[1,3,5,7,9,11])])
    axes=dict(x=dict(label='E (V)',limits=[5.5,-.5],scale='linear'),y=dict(label='I (mA)',limits=[-1,12],scale='linear'))
    g=graph_document(b,'measured',[dict(id='scan',x_column='x',y_column='y',axis='y',color='#236b9b')],axes)
    c=dict(graph_id=g['id'],base_revision=0,data_sha256=gd.data_hash(g),kind='analysis-range',panel_id='panel-1',series_id='scan',bounds=[1,4])
    r=linear_fit.run_linear(b,g,confirm(b,g,c,propose(b,g,c)),run_id='fit')
    assert r['parameters']['slope']==pytest.approx(2)
    return b,g,r,build_result_graph(b,g,r,graph_id='frozen',view=view,axes=axes)


@pytest.mark.parametrize('view',['fit','residual'])
def test_frozen_result_no_solver(tmp_path,monkeypatch,view):
    b,g,r,d=frozen_fixture(view);d['series'][-1].update(color='#008844',linewidth=2.5,linestyle='--');d['revision']=1
    before=deepcopy((b,g,r,d));p=render_result(b,g,r,d)
    assert p['series'][-1]['role']==d['result_binding']['roles']['derived']
    q=resolve_result_pick(b,g,r,d,p,dict(kind='point',seriesId='derived',index=2,rowId=d['series'][-1]['row_ids'][2]))
    assert not q['measured'] and q['source_row_id']=='r2'
    def forbidden(*a,**kw):raise AssertionError('No solver replay')
    monkeypatch.setattr(linear_fit,'run_linear',forbidden);monkeypatch.setattr(linear_fit,'_ols',forbidden)
    monkeypatch.setattr('ols.linregress',forbidden)
    save=fe.save_exact
    def inspect(fig,*a,**kw):
        line=fig.axes[0].lines[-1];assert list(line.get_ydata())==d['series'][-1]['y']
        assert list(line.get_xdata())==[0,1,2,3,4,5] and line.get_ydata()[0] is None and line.get_ydata()[-1] is None
        assert line.get_color()=='#008844' and line.get_linewidth()==2.5 and line.get_linestyle()=='--'
        assert fig.axes[0].get_xlim()==(5.5,-.5)
        return save(fig,*a,**kw)
    monkeypatch.setattr(fe,'save_exact',inspect)
    out=fe.export_graph(d,tmp_path/'frozen.svg',book=b,source=g,result=r,**opts(d,kind='result'))
    assert out['lineage']==d['result_binding'] and (b,g,r,d)==before
    assert render_result(b,g,r,d)==p


@pytest.mark.parametrize('bad',['stale','style','book','rows','roles','result','source','kind','format','axis','dimensions','font','dpi','composition'])
def test_reject_invalid_export(tmp_path,bad):
    b,g,r,d=frozen_fixture('fit');o=opts(d,kind='result');path=tmp_path/'out.svg'
    if bad=='stale':o['expected']['revision']=1
    elif bad=='style':d['series'][0]['color']='#000000' # unchanged data hash, stale full snapshot
    elif bad=='book':b=with_mask(b,['r0'])
    elif bad=='rows':d['series'][-1]['y'][1]=999;o['expected']=fe.snapshot_identity(d)
    elif bad=='roles':d['result_binding']['roles']['derived']='measured';o['expected']=fe.snapshot_identity(d)
    elif bad=='result':r['rows'][0]['fitted_y']=999
    elif bad=='source':g['series'][0]['x'][0]=99
    elif bad=='kind':o['kind']='reference'
    elif bad=='format':path=tmp_path/'out.pdf'
    elif bad=='axis':d['axes']['x']['limits']=[0,0];o['expected']=fe.snapshot_identity(d)
    elif bad=='dimensions':o['width_mm']=0
    elif bad=='font':o['font_pt']=False
    elif bad=='dpi':o['dpi']=True
    elif bad=='composition':d['panels']=[];o['expected']=fe.snapshot_identity(d)
    with pytest.raises(ValueError):fe.export_graph(d,path,book=b,source=g,result=r,**o)
    assert not list(tmp_path.iterdir())


def test_reference_is_explicit_and_unverified(tmp_path):
    _,d=fixture();d.pop('workbook')
    out=fe.export_graph(d,tmp_path/'reference.png',**opts(d,kind='reference'))
    assert out['kind']=='reference' and out['lineage'] is None
    with pytest.raises(ValueError):fe.export_graph(d,tmp_path/'bad.png',**opts(d))


def test_save_failure_preserves_existing_destination(tmp_path,monkeypatch):
    b,d=fixture();path=tmp_path/'existing.png';path.write_bytes(b'old')
    def fail(fig,p,*a,**kw):Path(p).write_bytes(b'partial');raise OSError('synthetic write failure')
    monkeypatch.setattr(fe,'save_exact',fail)
    with pytest.raises(OSError):fe.export_graph(d,path,book=b,**opts(d))
    assert path.read_bytes()==b'old' and list(tmp_path.iterdir())==[path]
