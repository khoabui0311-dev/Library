import tempfile
import unittest
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image
from journal_preflight import preflight

class TestPreflight(unittest.TestCase):
    def setUp(self):
        self.fig, self.ax = plt.subplots(figsize=(3.25, 2))
        self.ax.plot([0,1],[1,0],linewidth=1)
        self.ax.set_xlabel('Time (s)',fontsize=8)
    def tearDown(self):
        plt.close(self.fig)
    def runcheck(self, **kw):
        args=dict(journal='macromolecules',column='single',stage='manuscript',caption_lines=2)
        args.update(kw)
        return {r['rule']:r['status'] for r in preflight(self.fig, **args)}
    def test_correct_width(self):
        r=self.runcheck(); self.assertEqual(r['column_width'],'PASS'); self.assertEqual(r['checklist_width'],'PASS'); self.assertEqual(r['manual_review'],'UNKNOWN')
    def test_general_vs_checklist(self):
        self.fig.set_size_inches(3.3,2); r=self.runcheck(); self.assertEqual(r['column_width'],'PASS'); self.assertEqual(r['checklist_width'],'FAIL'); self.assertEqual(self.runcheck(journal='acs-ami')['column_width'],'PASS')
    def test_wrong_column(self):
        self.assertEqual(self.runcheck(column='double')['column_width'],'FAIL')
    def test_unknown_profile_and_stage(self):
        for kw in [dict(journal='science'),dict(stage='production'),dict(column='triple')]: self.assertEqual(self.runcheck(**kw)['profile'],'UNKNOWN')
    def test_text_and_line(self):
        self.ax.xaxis.label.set_fontsize(3); self.ax.lines[0].set_linewidth(.2); r=self.runcheck(); self.assertEqual(r['live_text_size'],'FAIL'); self.assertEqual(r['live_line_width'],'FAIL')
    def test_caption(self):
        self.assertEqual(self.runcheck(caption_lines=None)['depth_with_caption'],'UNKNOWN'); self.assertEqual(self.runcheck(caption_lines=50)['depth_with_caption'],'FAIL')
    def test_real_png(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'plot.png'; self.fig.savefig(p,dpi=300); r=self.runcheck(raster=p,artwork='color'); self.assertEqual(r['effective_dpi'],'PASS'); self.assertEqual(r['raster_physical_size'],'PASS'); self.assertEqual(self.runcheck(raster=p,artwork='bw-line')['effective_dpi'],'FAIL')
    def test_wrong_height(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'bad.tiff'; Image.new('RGB',(975,300)).save(p,dpi=(300,300)); r=self.runcheck(raster=p,artwork='color'); self.assertEqual(r['effective_dpi'],'FAIL'); self.assertEqual(r['raster_physical_size'],'FAIL')
    def test_data_preserved(self):
        line=self.ax.lines[0]; before=line.get_xydata().copy(); self.runcheck(); self.assertTrue((before==line.get_xydata()).all())

if __name__=='__main__': unittest.main()
