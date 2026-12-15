import copy
import tempfile
import unittest
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
from figure_bundle import VERSION, digest, validate, load_series, seal, verify, render

class BundleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / 'data.csv'
        self.data.write_bytes(b't,G\n3,2.50\n1,4.00\n2,3.00\n')
        self.spec = dict(version=VERSION, figure_id='F1', canvas=dict(width_mm=82.55,height_mm=60), target=dict(journal='macromolecules',stage='manuscript',column='single',profile_version='0.1.0-draft'), sources={'s':dict(file='data.csv',sha256=digest(self.data),dataset_revision='D1-r1',kind='synthetic')}, panels=[dict(id='A',x=dict(label='Time',unit='s',scale='log'),y=dict(label='Modulus',unit='MPa',scale='linear'),series=[dict(source='s',x_column='t',y_column='G',x_unit='s',y_unit='MPa',label='Sample')])])
    def tearDown(self): self.tmp.cleanup()
    def bundle(self):
        render(self.root,self.spec,self.root/'figure.svg')
        return seal(self.root,self.spec,artifacts=['figure.svg'],runtime={'matplotlib':matplotlib.__version__})
    def test_roundtrip(self):
        original=self.data.read_bytes(); self.bundle(); self.assertEqual(verify(self.root),self.spec); self.assertEqual(self.data.read_bytes(),original)
        self.assertIn('<text', (self.root/'figure.svg').read_text())
    def test_order(self): self.assertEqual(load_series(self.root,self.spec)[0][1][0][1],(3.,1.,2.))
    def test_bad_units(self):
        self.spec['panels'][0]['series'][0]['y_unit']='Pa'
        with self.assertRaises(ValueError): validate(self.spec)
    def test_missing_source(self):
        self.spec['panels'][0]['series'][0]['source']='bad'
        with self.assertRaises(ValueError): validate(self.spec)
    def test_duplicate_panel(self):
        self.spec['panels'].append(copy.deepcopy(self.spec['panels'][0]))
        with self.assertRaises(ValueError): validate(self.spec)
    def test_changed_data(self):
        self.bundle(); self.data.write_bytes(b't,G\n1,0\n')
        with self.assertRaises(ValueError): verify(self.root)
    def test_missing_artifact(self):
        self.bundle(); (self.root/'figure.svg').unlink()
        with self.assertRaises(ValueError): verify(self.root)
    def test_extra_file(self):
        self.bundle(); (self.root/'extra').touch()
        with self.assertRaises(ValueError): verify(self.root)
    def test_path_escape(self):
        self.spec['sources']['s']['file']='../data.csv'
        with self.assertRaises(ValueError): validate(self.spec)
    def test_log_invalid(self):
        self.data.write_bytes(b't,G\n0,2\n'); self.spec['sources']['s']['sha256']=digest(self.data)
        with self.assertRaises(ValueError): load_series(self.root,self.spec)
    def test_style_revision(self):
        before=load_series(self.root,self.spec)[0][1]; self.spec['canvas']['width_mm']=177.8; self.spec['target']['column']='double'
        self.assertEqual(before,load_series(self.root,self.spec)[0][1]); render(self.root,self.spec,self.root/'wide.svg'); self.assertIn('504pt',(self.root/'wide.svg').read_text())

if __name__=='__main__': unittest.main()
