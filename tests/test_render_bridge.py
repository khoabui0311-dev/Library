import base64
import io
import unittest
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image
from render_bridge import preview

class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.fig,self.ax=plt.subplots(figsize=(5,4),dpi=101)
        self.ax2=self.ax.twinx()
        self.ax.plot([1,2,3],[2,4,3],label='A')
        self.ax2.plot([1,2,3],[1,10,100],label='B')
        self.ax2.set_yscale('log'); self.ax2.set_ylim(1,100)
        self.ax.set_xlim(3,1); self.ax.set_xlabel('Temperature'); self.ax.set_ylabel('Modulus'); self.ax2.set_ylabel('Loss'); self.ax.set_title('DMA')
        self.leg=self.ax.legend(); self.txt=self.ax.text(.5,.4,'note',transform=self.ax.transAxes)
    def tearDown(self): plt.close(self.fig)
    def packet(self,**kwargs):
        return preview(self.fig,'g1',3,[('p',self.ax,self.ax2)],[('legend','p','legend',self.leg,3),('entry-A','p','legend_entry',self.leg.get_texts()[0],4),('note','p','text',self.txt,5)],**kwargs)
    def test_png_and_metadata(self):
        p=self.packet(); im=Image.open(io.BytesIO(base64.b64decode(p['png']))); self.assertEqual(im.size,(505,404)); self.assertEqual(im.size,(p['width'],p['height'])); self.assertEqual(p['revision'],3)
        self.assertTrue({'p:x:label','p:y:label','p:y2:label','p:x:ticks','p:y2:ticks','legend','entry-A','note','p:title','p:plot'} <= {x['id'] for x in p['hits']})
    def test_axis_mapping(self):
        p=self.packet(); a=p['axes'][0]; self.assertEqual(a['x'],dict(min=3.,max=1.,scale='linear')); self.assertEqual(a['y2'],dict(min=1.,max=100.,scale='log'))
        l,t,r,b=a['box']; x,y=self.ax2.transData.transform((2,10)); self.assertAlmostEqual(x,(l+r)/2); self.assertAlmostEqual(p['height']-y,(t+b)/2)
    def test_crop(self):
        full=self.packet(); cropped=self.packet(crop=(10,20,490,390)); self.assertEqual((cropped['width'],cropped['height']),(480,370)); self.assertEqual(cropped['axes'][0]['box'],[v-(10 if i%2==0 else 20) for i,v in enumerate(full['axes'][0]['box'])]); self.assertTrue(all(0<=q['box'][0]<q['box'][2]<=480 and 0<=q['box'][1]<q['box'][3]<=370 for q in cropped['hits']))
        a=Image.open(io.BytesIO(base64.b64decode(full['png']))); b=Image.open(io.BytesIO(base64.b64decode(cropped['png']))); self.assertEqual(a.crop((10,20,490,390)).tobytes(),b.tobytes())
    def test_data_and_canvas(self):
        c=self.fig.canvas; d=self.ax.lines[0].get_xydata().copy(); self.packet(); self.assertIs(self.fig.canvas,c); self.assertTrue((d==self.ax.lines[0].get_xydata()).all())
    def test_invalid_crop(self):
        with self.assertRaises(ValueError): self.packet(crop=(0,0,999,999))
    def test_duplicate_identity(self):
        with self.assertRaises(ValueError): preview(self.fig,'g1',0,[('p',self.ax,None)],[('p:plot','p','text',self.txt,5)])
    def test_multi_panel(self):
        f,aa=plt.subplots(2,1)
        try:
            p=preview(f,'g2',0,[('a',aa[0],None),('b',aa[1],None)]); self.assertEqual([x['id'] for x in p['axes']],['a','b']); self.assertNotEqual(p['axes'][0]['box'],p['axes'][1]['box'])
        finally: plt.close(f)

if __name__=='__main__': unittest.main()
