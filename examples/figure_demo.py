"""Local-only demo server for the Figure Studio P0 bridge. Not a production app."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import importlib.util
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'components' / 'graph-interaction'
sys.path.insert(0,str(BASE))
spec = importlib.util.spec_from_file_location('bridge', BASE / 'figure_document.py')
bridge = importlib.util.module_from_spec(spec); spec.loader.exec_module(bridge)

def sample():
    x = [20+i for i in range(81)]
    return dict(id='dma-demo', revision=0, title='Synthetic DMA', axes={
        'x':dict(label='Temperature (°C)',scale='linear',limits=[20,100]),
        'y':dict(label="Storage modulus (MPa)",scale='log',limits=[1,2000]),
        'y2':dict(label='tan δ',scale='linear',limits=[0,1.2])},series=[
        dict(id='modulus',axis='y',label="G′",color='#236b9b',x=x,y=[3+1000/(1+math.exp((t-58)/3)) for t in x],row_ids=list(range(len(x)))),
        dict(id='loss',axis='y2',label='tan δ',color='#b85c32',x=x,y=[.05+math.exp(-((t-60)/9)**2) for t in x],row_ids=list(range(len(x))))])

class Handler(BaseHTTPRequestHandler):
    doc = sample()
    def reply(self, body, mime='application/json', status=200):
        self.send_response(status); self.send_header('Content-Type',mime); self.end_headers(); self.wfile.write(body)
    def packet(self):
        return json.dumps(bridge.render(type(self).doc), allow_nan=False).encode()
    def do_GET(self):
        if self.path=='/packet': self.reply(self.packet())
        elif self.path=='/': self.reply((ROOT/'examples'/'figure_demo.html').read_bytes(),'text/html; charset=utf-8')
        elif self.path in ('/geometry.mjs','/curve-picking.mjs'):
            self.reply((BASE/self.path[1:]).read_bytes(),'text/javascript; charset=utf-8')
        else: self.reply(b'Not found','text/plain',404)
    def do_POST(self):
        if self.path!='/edit': return self.reply(b'Not found','text/plain',404)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=8192: raise ValueError('Invalid request length')
            cmd=json.loads(self.rfile.read(n))
            candidate=bridge.edit(type(self).doc,cmd)
            packet=json.dumps(bridge.render(candidate),allow_nan=False).encode()
            type(self).doc=candidate
            self.reply(packet)
        except (ValueError, KeyError, TypeError) as e:
            self.reply(json.dumps({'error':str(e)}).encode(),status=409)

if __name__=='__main__':
    HTTPServer(('127.0.0.1',int(sys.argv[1]) if len(sys.argv)>1 else 8765),Handler).serve_forever()
