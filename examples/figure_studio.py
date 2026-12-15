"""Local synthetic Figure Studio vertical slice; not a production server."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'components' / 'graph-interaction'
sys.path.insert(0, str(BASE))
from figure_document import overlay_packet
from transactions import History
from analysis_selection import preview_selection


def sample():
    x = list(range(20, 101))
    return dict(id='dma-studio', revision=0, title='Synthetic DMA', axes={
        'x': dict(label='Temperature (°C)', scale='linear', limits=[20,100]),
        'y': dict(label='Storage modulus (MPa)', scale='log', limits=[1,2000]),
        'y2': dict(label='tan δ', scale='linear', limits=[0,1.2])}, series=[
        dict(id='modulus', axis='y', label='G′', color='#236b9b', linewidth=1.5, linestyle='-', x=x,
             y=[3+1000/(1+math.exp((t-58)/3)) for t in x], row_ids=list(range(len(x)))),
        dict(id='loss', axis='y2', label='tan δ', color='#b85c32', linewidth=1.5, linestyle='-', x=x,
             y=[.05+math.exp(-((t-60)/9)**2) for t in x], row_ids=list(range(len(x))))])


def render_state(doc):
    packet = overlay_packet(doc)
    packet.pop('image', None)  # direct packet PNG already present
    packet['presentation'] = dict(title=doc['title'], axes=doc['axes'], series=[
        {k:s[k] for k in ('id','axis','label','color','linewidth','linestyle')} for s in doc['series']])
    # Serialize before the transaction commits; malformed output cannot become state.
    return json.dumps(packet, allow_nan=False).encode('utf-8')


class Studio:
    def __init__(self):
        self.history = History(sample())
        self.packet = render_state(self.history.document())

    def edit(self, cmd):
        if not isinstance(cmd, dict):
            raise ValueError('Expected command object')
        kind = cmd.get('kind')
        operation = self.history.undo if kind == 'undo' else self.history.redo if kind == 'redo' else self.history.apply
        result = operation(cmd, render_state)
        if result is not None:
            self.packet = result
        return self.packet


class Handler(BaseHTTPRequestHandler):
    def reply(self, body, mime='application/json', status=200):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers(); self.wfile.write(body)

    def local(self):
        host = f'127.0.0.1:{self.server.server_port}'
        return self.headers.get('Host') == host and self.headers.get('Origin') in (None, 'http://'+host)

    def do_GET(self):
        if not self.local(): return self.reply(b'Forbidden', 'text/plain', 403)
        if self.path == '/packet': return self.reply(self.server.studio.packet)
        files = {'/':(ROOT/'examples'/'figure_studio.html','text/html'),
                 '/studio.mjs':(ROOT/'examples'/'figure_studio.mjs','text/javascript'),
                 '/overlay.mjs':(BASE/'overlay.mjs','text/javascript'),
                 '/range-tool.mjs':(BASE/'range-tool.mjs','text/javascript'),
                 '/geometry.mjs':(BASE/'geometry.mjs','text/javascript'),
                 '/curve-picking.mjs':(BASE/'curve-picking.mjs','text/javascript')}
        if self.path not in files: return self.reply(b'Not found','text/plain',404)
        p,mime=files[self.path]; self.reply(p.read_bytes(),mime+'; charset=utf-8')

    def do_POST(self):
        if not self.local(): return self.reply(b'Forbidden','text/plain',403)
        if self.path not in ('/edit','/selection'): return self.reply(b'Not found','text/plain',404)
        if self.headers.get_content_type() != 'application/json': return self.reply(b'Expected JSON','text/plain',415)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=8192: raise ValueError('Invalid request length')
            cmd=json.loads(self.rfile.read(n))
            if self.path == '/selection':
                self.reply(json.dumps(preview_selection(self.server.studio.history.document(),cmd),allow_nan=False).encode())
            else:
                self.reply(self.server.studio.edit(cmd))
        except (ValueError, KeyError, TypeError, OverflowError) as e:
            self.reply(json.dumps({'error':str(e)}).encode(),status=409)
        except Exception:
            self.reply(b'{"error":"Render failed; state not committed"}',status=500)


def make_server(port=0):
    http=HTTPServer(('127.0.0.1',port),Handler)
    http.studio=Studio()
    return http


if __name__=='__main__':
    with make_server(int(sys.argv[1]) if len(sys.argv)>1 else 8766) as server:
        print(f'http://127.0.0.1:{server.server_port}',flush=True)
        server.serve_forever()
