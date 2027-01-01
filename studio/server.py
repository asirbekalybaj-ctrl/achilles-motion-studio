"""Single-user loopback UI. Only process trusted local files."""
import json
import re
import shutil
import threading
import tempfile
import traceback
import uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from .__main__ import ROOT, convert, blender

THREE = ROOT/'node_modules'/'three'
MAX_BYTES = 1024**3
FILES = {'dance.glb':'model/gltf-binary', 'dance.blend':'application/octet-stream',
         'metrics.json':'application/json','verified.json':'application/json'}
STATIC = {'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),
          '/style.css':('style.css','text/css')}


def copy_part(src,dest,length):
    with dest.open('xb') as f:
        while length:
            buf = src.read(min(length,1024**2))
            if not buf:
                raise ValueError('Upload interrupted')
            f.write(buf)
            length -= len(buf)


def app(runs):
    runs = Path(runs).expanduser().resolve()
    runs.mkdir(exist_ok=True,parents=True)
    jobs = {}
    samples = {}
    busy = threading.Lock()

    def run(token,video,model,fps,smooth):
        def progress(message):
            jobs[token] = dict(state='running',message=message)
        try:
            stats = convert(video,model,runs/token/'output',fps=fps,smooth=smooth,progress=progress)
            jobs[token] = dict(state='done',stats=stats)
        except Exception as exc:
            traceback.print_exc()
            hint = str(exc) if isinstance(exc,ValueError) else 'Conversion failed. Check the terminal and rig names.'
            jobs[token] = dict(state='failed',message=hint)
        finally:
            busy.release()

    class Handler(BaseHTTPRequestHandler):
        def valid(self,post=False):
            host = '127.0.0.1:'+str(self.server.server_port)
            return self.headers.get('Host')==host and (not post or
                (self.headers.get('Origin')=='http://'+host and
                 self.headers.get('X-Studio')=='local' and
                 self.headers.get('Content-Type')=='application/octet-stream'))

        def headers_for(self,status,mime,size):
            self.send_response(status)
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(size))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Cross-Origin-Resource-Policy','same-origin')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Security-Policy',
                "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self'; "
                "media-src 'self' blob:; img-src 'self' data: blob:; connect-src 'self' blob: data:; "
                "frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
            self.end_headers()

        def respond(self,status,payload):
            raw = json.dumps(payload).encode()
            self.headers_for(status,'application/json',len(raw))
            self.wfile.write(raw)

        def file(self,path,mime):
            if not path.is_file():
                return self.send_error(404)
            self.headers_for(200,mime,path.stat().st_size)
            with path.open('rb') as f:
                shutil.copyfileobj(f,self.wfile)

        def do_GET(self):
            if not self.valid():
                return self.send_error(403)
            if self.path in samples:
                return self.file(*samples[self.path])
            if self.path=='/favicon.ico':
                return self.headers_for(204,'image/x-icon',0)
            if self.path=='/example.mp4':
                return self.file(ROOT/'demo'/'comparison.mp4','video/mp4')
            if self.path in STATIC:
                name,mime = STATIC[self.path]
                return self.file(ROOT/'web'/name,mime+'; charset=utf-8')
            if re.fullmatch(r'/three/(?:build|examples/jsm)/[a-zA-Z0-9._/-]+\.js',self.path):
                path = (THREE/self.path[7:]).resolve()
                if path.is_relative_to(THREE.resolve()) and '..' not in self.path:
                    return self.file(path,'text/javascript')
            m = re.fullmatch(r'/jobs/([0-9a-f]{32})(?:/([a-z.]+))?',self.path)
            if m and m[1] in jobs:
                state = jobs[m[1]]
                if not m[2]:
                    return self.respond(200,state)
                if state['state']=='done' and m[2] in FILES:
                    return self.file(runs/m[1]/'output'/m[2],FILES[m[2]])
            self.send_error(404)

        def do_POST(self):
            if self.path=='/samples' and self.valid(True):
                if not busy.acquire(blocking=False):
                    return self.respond(409,{'message':'A job is already running'})
                try:
                    if not samples:
                        from demo.dancer import make
                        folder = Path(tempfile.mkdtemp(dir=runs,prefix='pulse-'))
                        make(folder/'step.mp4')
                        blender('demo/rig.py',folder)
                        samples.update({'/step.mp4':(folder/'step.mp4','video/mp4'),
                                        '/pulse.glb':(folder/'pulse.glb','model/gltf-binary')})
                    return self.respond(200,{'message':'Example ready'})
                except Exception:
                    traceback.print_exc()
                    return self.respond(500,{'message':'Check Blender and FFmpeg in your terminal.'})
                finally:
                    busy.release()
            if self.path!='/jobs' or not self.valid(True):
                return self.send_error(403)
            try:
                size = int(self.headers.get('Content-Length','0'))
                cut = int(self.headers.get('X-Video-Bytes','0'))
                ext = self.headers.get('X-Rig','')
                fps = int(self.headers.get('X-Fps','30'))
                smooth = float(self.headers.get('X-Smooth','0.038'))
                if not (0<cut<size<=MAX_BYTES and ext in ('blend','glb','fbx')
                        and 1<=fps<=60 and 0<=smooth<=.2):
                    raise ValueError()
            except ValueError:
                return self.respond(400,{'message':'Invalid input or total size over 1 GiB'})
            if not busy.acquire(blocking=False):
                return self.respond(409,{'message':'A job is already running'})
            try:
                token = uuid.uuid4().hex
                folder = runs/token
                folder.mkdir(mode=0o700)
                video,model = folder/'source.mp4',folder/('rig.'+ext)
                self.connection.settimeout(120)
                copy_part(self.rfile,video,cut)
                copy_part(self.rfile,model,size-cut)
                jobs[token] = dict(state='running',message='Starting')
                threading.Thread(target=run,args=(token,video,model,fps,smooth)).start()
            except Exception:
                busy.release()
                return self.respond(400,{'message':'Upload failed'})
            self.respond(202,{'token':token})

    return Handler


def serve(port,runs):
    if not (THREE/'build/three.module.js').is_file():
        raise FileNotFoundError('Run npm ci --ignore-scripts first')
    with ThreadingHTTPServer(('127.0.0.1',port),app(runs)) as server:
        print(f'Open http://127.0.0.1:{server.server_port}  |  Files: {runs.resolve()}',flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
