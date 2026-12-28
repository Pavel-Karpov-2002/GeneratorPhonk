import threading, webbrowser, traceback, os
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import unquote,urlsplit
from engine import *
import mimetypes
import retention

lock=threading.Lock()
progress_by_id={}
def sources():
    return sorted(p.name for p in ROOT.iterdir() if p.suffix.lower() in ('.wav','.mp3','.flac') and p.is_file() and not p.is_symlink())
def projects():
    rows=[]
    for p in OUT.glob('*/Project.json'):
        try:
            if (p.parent/'Master.wav').is_file():
                data=json.loads(p.read_text(encoding='utf8'))
                data['hasMp3']=(p.parent/'Master.mp3').is_file()
                rows.append((p.stat().st_mtime_ns,data))
        except (FileNotFoundError,json.JSONDecodeError):continue
    return [row for _,row in sorted(rows,key=lambda pair:pair[0],reverse=True)]

class Studio(BaseHTTPRequestHandler):
    def send(self,b,typ='application/json',code=200):
        if not isinstance(b,bytes): b=json.dumps(b).encode()
        self.send_response(code)
        self.send_header('Content-Type',typ)
        self.send_header('Content-Length',str(len(b)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        path=unquote(urlsplit(self.path).path)
        if path.startswith('/progress/'): return self.send(progress_by_id.get(path.split('/')[-1],{}))
        if path=='/list': return self.send(dict(files=sources(),projects=projects()))
        if path=='/': path='/studio.html'
        p=(ROOT/path[1:]).resolve()
        if p in [ROOT/'studio.html',ROOT/'SKIDVEIL'/'Banner.jpg',ROOT/'SKIDVEIL'/'Avatar.png'] or (p.parent==ROOT and p.name in sources()) or (p.parent.parent==OUT and p.suffix in ['.wav','.mp3','.json']):
            if p.is_file(): return self.send(p.read_bytes(),mimetypes.guess_type(p.name)[0] or 'application/octet-stream')
        self.send_error(404)
    def do_POST(self):
        if self.headers.get('Origin')!='http://127.0.0.1:'+str(self.server.server_port) or self.headers.get('Content-Type')!='application/json': return self.send_error(403)
        try:
            d=json.loads(self.rfile.read(min(8192,int(self.headers['Content-Length']))))
            if self.path=='/render':
                d.setdefault('engine','audiogen')
                if d['engine'] not in ('local','audiogen'): raise ValueError('Генератор')
                key=d.pop('progressId','')
                def update(label,percent):
                    progress_by_id[key]=dict(label=label,percent=percent)
                update('В очереди',0)
                try:
                    with lock:
                        result=render(d,update)
                        if OUT==retention.BASE/'Music/Exports':retention.automatic()
                finally: progress_by_id.pop(key,None)
            elif self.path=='/view':
                folder=next(v['folder'] for v in projects() if v['folder']==d['folder'])
                result=analyze(OUT/folder/'Master.wav')
            else: return self.send_error(404)
            self.send(result)
        except Exception as e:
            traceback.print_exc()
            self.send(dict(error=str(e)),code=400)
if __name__=='__main__':
    os.chdir(ROOT)
    server=ThreadingHTTPServer(('127.0.0.1',0),Studio)
    url=f'http://127.0.0.1:{server.server_port}'
    print(url,flush=True)
    if not os.getenv('STUDIO_TEST'): webbrowser.open(url)
    server.serve_forever()
