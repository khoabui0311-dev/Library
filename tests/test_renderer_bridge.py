"""Independent checks of PNG geometry and presentation-only editing."""
import base64
import io
import sys
from pathlib import Path
import pytest
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'examples'))
from figure_demo import bridge, sample

@pytest.mark.parametrize('dpi',[80,120,240])
def test_image_and_hits(dpi):
    p=bridge.render(sample(),dpi)
    im=Image.open(io.BytesIO(base64.b64decode(p['image'].split(',',1)[1])))
    assert im.size==(6*dpi,4*dpi)==(p['width'],p['height'])
    hits={h['id']:h for h in p['hits']}
    for id in ('x-label','y-label','y2-label','title','series:modulus','series:loss'):
        l,t,r,b=hits[id]['box']
        assert 0<=l<r<=p['width'] and 0<=t<b<=p['height']
        pixels=im.crop((int(l),int(t),int(r)+1,int(b)+1)).convert('RGB')
        assert np.min(np.asarray(pixels))<180
    assert len(hits)==len(p['hits'])

def test_dual_axis_projection():
    d=sample();p=bridge.render(d);l,t,r,b=p['plot_box']
    assert p['axes']['y']['scale']=='log' and p['axes']['y2']['scale']=='linear'
    import math
    for s,proj in zip(d['series'],p['series']):
        for i in [3,20,40,70]:
            v=proj['points'][i];assert v['rowId']==i
            x=l+(r-l)*(s['x'][i]-20)/80
            f=math.log10(s['y'][i])/math.log10(2000) if s['axis']=='y' else s['y'][i]/1.2
            assert v['x']==pytest.approx(x) and v['y']==pytest.approx(b-f*(b-t))

def test_reversed_nonmonotonic_missing():
    d=sample();d['axes']['x']['limits']=[100,20]
    s=d['series'][0];s.update(x=[25,80,40,60],y=[20,200,None,40],row_ids=[11,12,13,14])
    p=bridge.render(d);v=p['series'][0]['points'];assert v[0]['x']>v[1]['x'] and v[2] is None
    assert v[3]['rowId']==14 and p['axes']['x']['min']==100

def test_transaction_and_stale():
    d=sample();p=bridge.render(d);cmd=dict(graph_id=d['id'],base_revision=0,kind='axis-label',object_id='y2',value='Loss factor')
    d2=bridge.edit(d,cmd);p2=bridge.render(d2)
    assert d['axes']['y2']['label']=='tan δ' and p2['axes']['y2']['label']=='Loss factor'
    assert p['data_sha256']==p2['data_sha256'] and p2['revision']==1
    assert p2['image']!=p['image']
    with pytest.raises(ValueError):bridge.edit(d2,cmd)
    with pytest.raises(ValueError):bridge.edit(d,{**cmd,'kind':'replace-data'})

def test_invalid_inputs():
    d=sample();d['axes']['y']['limits']=[0,100]
    with pytest.raises(ValueError):bridge.render(d)
    d=sample();d['series'][0]['row_ids'][1]=0
    with pytest.raises(ValueError):bridge.render(d)
