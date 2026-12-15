"""Local multi-graph and analysis demo; one serialized server, not production."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import json
import base64
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'components' / 'graph-interaction'


def samples():
    def axis(label, limits, scale='linear'):
        return dict(label=label, limits=limits, scale=scale)
    def series(id, x, y, axis='y', color='#236b9b'):
        return dict(id=id, label=id, axis=axis, color=color, linewidth=1.5,
                    linestyle='-', x=x, y=y, row_ids=list(range(len(x))))
    def doc(id, title, axes, series):
        return dict(id=id, revision=0, title=title, axes=axes, series=series)
    t=list(range(20,101)); wn=list(range(4000,499,-25)); time=[10**(i/20) for i in range(61)]
    v=[-1+i/25 for i in range(51)]+[1-i/25 for i in range(1,51)]
    return [doc('dma','Synthetic DMA',{'x':axis('Temperature (C)',[20,100]),'y':axis('G (MPa)',[1,2000],'log'),'y2':axis('tan delta',[0,1.2])},[series('modulus',t,[3+1000/(1+math.exp((x-58)/3)) for x in t]),series('loss',t,[.05+math.exp(-((x-60)/9)**2) for x in t],'y2','#b85c32')]),
            doc('ftir','Synthetic FTIR',{'x':axis('Wavenumber (cm^-1)',[4000,500]),'y':axis('Absorbance',[0,2])},[series('spectrum',wn,[.1+math.exp(-((x-1700)/100)**2) for x in wn])]),
            doc('relax','Synthetic relaxation',{'x':axis('Time (s)',[1,1000],'log'),'y':axis('Normalized modulus',[0,1.1])},[series('relaxation',time,[math.exp(-(x/100)**.6) for x in time])]),
            doc('cv','Synthetic CV',{'x':axis('Potential (V)',[-1,1]),'y':axis('Current (A)',[-2,2])},[series('sweep',v,[.5*x+(1 if i<=50 else -1)*.4 for i,x in enumerate(v)])])]


def build(registry_path):
    sys.path[:0]=[str(BASE), str(ROOT/'components'/'workbook'), str(ROOT/'components'/'electrochemistry')]
    from analysis_workspace import AnalysisWorkspace
    from template_registry import Registry
    registry=Registry(registry_path)
    w=AnalysisWorkspace(registry)
    for d in samples():w.add(d)
    return w,registry


class API:
    """Transport adapter; Workspace owns graph state, not the HTTP handler."""
    def __init__(self, workspace, registry, store=None):
        self.w,self.r=workspace,registry
        self.store=store;self.generation=0;self.saved_digest=None
        if store is not None:
            from project_store import digest, snapshot_project
            try:
                self.w,self.generation=store.restore(registry)
            except FileNotFoundError:
                if store.path.is_symlink():raise
            else:
                self.saved_digest=digest(snapshot_project(self.w))

    def checkpoint_status(self):
        if self.store is None:return {'enabled':False,'dirty':False,'generation':0}
        from project_store import digest, snapshot_project
        return {'enabled':True,'dirty':self.saved_digest!=digest(snapshot_project(self.w)),'generation':self.generation}

    def checkpoint(self,path,body):
        if path=='/checkpoint/status':return self.checkpoint_status()
        if self.store is None:raise ValueError('Checkpoint path not configured')
        if type(body.get('expected_generation')) is not int or body['expected_generation']!=self.generation:
            raise ValueError('Stale checkpoint generation')
        from project_store import digest, snapshot_project
        if path=='/checkpoint/save':
            record=self.store.save(self.w,expected_generation=self.generation)
            self.generation=record['generation'];self.saved_digest=digest(record['project'])
        elif path=='/checkpoint/restore':
            if body.get('confirm') is not True:raise ValueError('Explicit restore confirmation required')
            if any(g['open'] for g in self.w.list()):raise ValueError('Close all graphs before restoring')
            candidate,generation=self.store.restore(self.r)
            if generation!=self.generation:raise ValueError('Checkpoint generation changed; restart to inspect')
            self.w=candidate;self.saved_digest=digest(snapshot_project(candidate))
        else:raise KeyError('Unknown checkpoint endpoint')
        return self.checkpoint_status()

    def dispatch(self, path, body):
        if not isinstance(body,dict):raise ValueError('Expected JSON object')
        if path.startswith('/checkpoint/'):return self.checkpoint(path,body)
        if path=='/open':return self.w.open(body['graph_id'])
        if path=='/close':self.w.close(body);return {'closed':True}
        if path=='/preview':return self.w.preview(body,body['dpi'])
        if path=='/edit':return self.w.edit(body)
        if path=='/selection':return self.w.select(body)
        if path=='/import':
            raw=base64.b64decode(body['raw_base64'],validate=True)
            return self.w.import_plot(raw,**{k:v for k,v in body.items() if k!='raw_base64'})
        if path=='/workbook':return self.w.workbook(body)
        if path=='/fit':return self.w.fit(body['command'],body['reviewed'],run_id=body['run_id'],acknowledge_warnings=body.get('acknowledge_warnings',False))
        if path=='/peak-area':return self.w.measure_peak(body['command'],body['reviewed'],run_id=body['run_id'],baseline=body['baseline'],polarity=body['polarity'],mode=body['mode'],peak_row_id=body.get('peak_row_id'))
        if path=='/result':return self.w.result(body['run_id'])
        if path=='/pick':return self.w.pick(body['command'],body['pick'])
        if path=='/row':return self.w.row(body['command'],body['row_id'])
        if path=='/template/save':
            record,_=self.w.save_template(body,body['name'],body['expected_version'])
            return record
        if path=='/template/get':return self.r.get(body['name'],body['revision'])
        raise KeyError('Unknown endpoint')


class Handler(BaseHTTPRequestHandler):
    def reply(self,status,data,mime='application/json'):
        try:
            self.send_response(status);self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError):
            # Client disconnected; an edit may already be committed. Never retry.
            self.close_connection=True
    def send_json(self,value,status=200):
        self.reply(status,json.dumps(value,allow_nan=False).encode())
    def local(self):
        host=f'127.0.0.1:{self.server.server_port}'
        return self.headers.get('Host')==host and self.headers.get('Origin') in (None,'http://'+host)
    def do_GET(self):
        if not self.local():return self.reply(403,b'Forbidden','text/plain')
        api=self.server.api
        try:
            if self.path=='/graphs':return self.send_json(api.w.list())
            if self.path=='/templates':return self.send_json(api.r.list())
            files={'/':(ROOT/'examples'/'workspace_app.html','text/html'),
                   '/workspace-app.mjs':(ROOT/'examples'/'workspace-app.mjs','text/javascript'),
                   '/analysis-ui.mjs':(ROOT/'examples'/'analysis-ui.mjs','text/javascript')}
            for name in ('geometry','overlay','render-scheduler','workspace-views','range-tool','viewport','curve-picking'):
                files['/'+name+'.mjs']=(BASE/(name+'.mjs'),'text/javascript')
            if self.path not in files:return self.reply(404,b'Not found','text/plain')
            path,mime=files[self.path];self.reply(200,path.read_bytes(),mime+'; charset=utf-8')
        except (ValueError,KeyError,OSError) as exc:self.send_json({'error':str(exc)},409)
    def do_POST(self):
        if not self.local():return self.reply(403,b'Forbidden','text/plain')
        if self.path not in ('/open','/close','/preview','/edit','/selection','/template/save','/template/get','/import','/workbook','/fit','/peak-area','/result','/pick','/row','/checkpoint/status','/checkpoint/save','/checkpoint/restore'):return self.reply(404,b'Not found','text/plain')
        if self.headers.get_content_type()!='application/json':return self.reply(415,b'Expected JSON','text/plain')
        try:
            size=int(self.headers.get('Content-Length','0'))
            cap=2*1024*1024 if self.path in ('/import','/fit','/peak-area') else 65536
            if not 0<size<=cap:raise ValueError('Invalid request length')
            result=self.server.api.dispatch(self.path,json.loads(self.rfile.read(size)))
            self.send_json(result)
        except (ValueError,KeyError,TypeError,OverflowError) as exc:self.send_json({'error':str(exc)},409)
        except Exception:self.send_json({'error':'Operation failed; reload state before further edits'},500)


def make_server(api,port=0):
    server=HTTPServer(('127.0.0.1',port),Handler);server.api=api;return server


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8767)
    p.add_argument('--templates',type=Path,required=True,help='Local registry path outside public repo')
    p.add_argument('--checkpoint',type=Path,help='Private local workspace checkpoint path')
    args=p.parse_args();w,r=build(args.templates)
    store=None
    if args.checkpoint is not None:
        from project_store import ProjectStore
        if args.checkpoint.resolve()==args.templates.resolve():p.error('Checkpoint and template paths must differ')
        store=ProjectStore(args.checkpoint)
    with make_server(API(w,r,store),args.port) as http:
        print(f'http://127.0.0.1:{http.server_port}',flush=True);http.serve_forever()
