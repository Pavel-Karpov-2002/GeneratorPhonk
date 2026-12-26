import time,sys,os,uuid,json,threading,subprocess,datetime as dt,webbrowser,traceback
from pathlib import Path
C=Path(__file__).resolve().parent
BASE=C.parent
V=BASE/'Video'
sys.path[:0]=[str(BASE/'Music'),str(C/'vendor')]
import studio as music
import production,release
from audiogen_bridge import duration
from urllib.parse import urlsplit,unquote
from http.server import ThreadingHTTPServer
Q=C/'Jobs'
Q.mkdir(exist_ok=True)
VIDEOS=V/'Exports'
VIDEOS.mkdir(exist_ok=True)
# On Windows a reader may temporarily deny FILE_SHARE_DELETE.
io_lock=threading.RLock()
pending={}
def save(p,d):
    payload=json.dumps(d,ensure_ascii=False,indent=2)
    tmp=p.with_suffix('.'+uuid.uuid4().hex+'.tmp')
    try:
        tmp.write_text(payload,encoding='utf8')
        for delay in (0,.02,.05,.1,.2,.4,.8):
            if delay: time.sleep(delay)
            try:
                with io_lock: tmp.replace(p)
                return
            except PermissionError:
                if delay==.8: raise
    finally:
        try: tmp.unlink(missing_ok=True)
        except OSError: pass

def read(p):
    with io_lock:
        return json.loads(p.read_text(encoding='utf-8-sig'))

def checkpoint(job):
    path=Q/(job['id']+'.json')
    try:
        save(path,job)
    except OSError as exc:
        # A progress write must not interrupt local audio or video generation.
        snapshot=json.loads(json.dumps(job))
        snapshot['warning']='Не удалось записать статус на диск. '+type(exc).__name__
        with io_lock: pending[path]=snapshot
        print('Job',job['id'],'checkpoint failed:',exc,file=sys.stderr,flush=True)
        if job['settings'].get('publish') and job['status'].startswith('Отправка'):
            raise RuntimeError('Не удалось сохранить состояние загрузки') from exc
    else:
        with io_lock: pending.pop(path,None)

CLIENTS={'local':C/'client_secret.json','conveyor':Path('D:/AI/MoviesConveyor/oauth/client_secret.json'),'personal':Path('D:/AI/MoviesConveyor/oauth/client_secret_personal.json')}
def auth(profile='local'):
    client=CLIENTS[profile]
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import AuthorizedSession,Request
    token=Path(os.environ['LOCALAPPDATA'])/'SKIDVEIL'/('youtube-'+profile+'.json')
    token.parent.mkdir(exist_ok=True)
    if token.exists():
        creds=Credentials.from_authorized_user_file(str(token))
        if not creds.valid: creds.refresh(Request())
    else:
        if not client.exists(): raise ValueError('Поместите Google OAuth Desktop client_secret.json в Control')
        flow=InstalledAppFlow.from_client_secrets_file(str(client),['https://www.googleapis.com/auth/youtube.upload','https://www.googleapis.com/auth/youtube.readonly'])
        creds=flow.run_local_server(port=0,timeout_seconds=300,authorization_prompt_message='')
    save(token,json.loads(creds.to_json()))
    session=AuthorizedSession(creds)
    r=session.get('https://www.googleapis.com/youtube/v3/channels',params=dict(part='snippet',mine='true'),timeout=30)
    r.raise_for_status()
    ch=r.json()['items'][0]
    return session,ch['id'],ch['snippet']['title']

class MeteredFile:
    def __init__(self,f,callback):
        self.f=f
        self.callback=callback
        self.len=os.fstat(f.fileno()).st_size
    def read(self,n=-1):
        block=self.f.read(n)
        self.callback(self.f.tell(),self.len)
        return block

def upload(session,path,title,when,d,callback):
    meta=dict(snippet=dict(title=title[:100],description=d['description'],categoryId=d.get('category','10'),tags=d['tags']),status=dict(privacyStatus='private',publishAt=when,containsSyntheticMedia=d.get('synthetic',True),selfDeclaredMadeForKids=d.get('kids',False)))
    r=session.post('https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status',json=meta,headers={'X-Upload-Content-Type':'video/mp4','X-Upload-Content-Length':str(path.stat().st_size)},timeout=40)
    if not r.ok: raise ValueError('YouTube HTTP '+str(r.status_code))
    with path.open('rb') as f:
        r=session.put(r.headers['Location'],data=MeteredFile(f,callback),headers={'Content-Type':'video/mp4'},timeout=1200)
    if not r.ok: raise ValueError('YouTube HTTP '+str(r.status_code))
    return r.json()['id']

def inputs():
    return {**{'Music/'+s:music.ROOT/s for s in music.sources()},**{'Exports/'+p['folder']:music.OUT/p['folder']/'Master.wav' for p in music.projects()}}
def jobs():
    with io_lock:
        return [pending.get(p) or read(p) for p in sorted(Q.glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True)]
def validate(d):
    d.setdefault('engine','audiogen')
    if d['engine'] not in ('local','audiogen'): raise ValueError('Генератор')
    from structure import FORMS
    if d.get('form','auto') not in ('auto',*FORMS): raise ValueError('Форма композиции')
    from brazil import BANK
    if d.get('rhythm','auto') not in ('auto',*BANK): raise ValueError('Ритм')
    d['bass']=int(d.get('bass',100))
    if not 0<=d['bass']<=140: raise ValueError('Бас 808')
    if d.get('quality','fast') not in ('fast','full','preview'): raise ValueError('Качество')
    if d['mode'] not in ['video','control']: raise ValueError('Режим')
    if d['style'] not in ['Brazilian Funk','Night Shift','Dark','Classic','Melodic Phonk'] or d['scene'] not in ['neon','ice','sunset','japan','pursuit']: raise ValueError('Стиль')
    if d['aspect'] not in ['16:9','9:16','both','off']: raise ValueError('Формат')
    for k,lo,hi in [('count',1,30),('length',15,300),('bpm',60,190),('delay',10,525600),('interval',1,525600),('seed',0,999960),('grit',0,100)]:
        d[k]=int(d[k])
        if not lo<=d[k]<=hi: raise ValueError(k)
    if d['mode']=='video' and (d['input'] not in inputs() or d['aspect']=='off' or d.get('publish')): raise ValueError('Выберите аудио и формат')
    d['limit']=int(d.get('limit') or 0)
    if not 0<=d['limit']<=60: raise ValueError('Число роликов')
    if d.get('publish') and (d['aspect']=='off' or not d.get('channel')): raise ValueError('Укажите ID канала и формат')
    if d.get('startAt'): dt.datetime.fromisoformat(d['startAt'].replace('Z','+00:00'))
    if d.get('category','10') not in ('10','24','2'): raise ValueError('Категория')
    d['title']=str(d['title']).strip()[:60]
    d['combine']=d.get('combine') is True and d['mode']=='control' and d['count']>1 and d['aspect']!='off'
    if d['combine']: d['limit']=0
    d['manualTitle']=bool(d['title'])
    if not d['title']: d['title']=release.title(uuid.uuid4().hex)
    return d

def render_clip(cmd,log,progress):
    with subprocess.Popen(cmd,cwd=V,stdout=subprocess.PIPE,stderr=subprocess.STDOUT) as proc:
        for raw in proc.stdout:
            log.write(raw)
            if not raw.startswith(b'PHONK '): continue
            _,stage,a,b=raw.decode().split()
            a,b=int(a),int(b)
            start,span,label={'poses':(0,15,f'Blender · анимация {a} из {b}'),
                              'raster':(15,84,f'OpenGL · Кадр {a} из {b}'),
                              'frames':(0,85,'Кадр '+str(a)+' из '+str(b)),
                              'loop':(85,5,'Кодирование цикла'),
                              'movie':(85,14,'Сборка MP4')}[stage]
            progress(label,start+int(span*a/b))
        if proc.wait(): raise RuntimeError('Blender')

def run(j):
    d=j['settings']
    aspects=['16:9','9:16'] if d['aspect']=='both' else [] if d['aspect']=='off' else [d['aspect']]
    videos=min(d.get('limit') or 60,d['count']*len(aspects))
    combined=d.get('combine',False)
    outputs=len(aspects) if combined else videos
    total=(d['count'] if d['mode']=='control' else 0)+videos+outputs*(2 if combined else 1)+(2*outputs+1 if d.get('publish') else 0)
    parts={aspect:[] for aspect in aspects}
    j['tracks']=[]
    used={d['title']}
    def finish(path,aspect,name,tracks):
        nonlocal done
        begin('Обложка '+aspect,'Выбор кадра и оформление')
        v=release.metadata(d,name,tracks,aspect)
        v['file']=path.name
        v['cover']=production.cover(path,name,release.STYLES[d['style']][0],aspect,len(tracks))
        j['videos'].append(v)
        done+=1
        mark('Обложка готова')
    done=0
    last=0
    def progress(label,value):
        nonlocal last
        now=time.monotonic()
        if value not in (0,100,None) and now-last<.15: return
        last=now
        j['progress']=dict(label=label,percent=value,step=done+1,total=total,
                           overall=min(99,int((done*100+(value or 0))/total)))
        mark(j['status'])
    def begin(status,label):
        j['status']=status
        progress(label,None)
    def mark(status):
        j['status']=status
        checkpoint(j)
    try:
        if d['mode']=='control' and 'durations' not in j:
            j['durations']=[duration(d['length']) for _ in range(d['count'])]
        mark('В очереди')
        with music.lock:
            if d.get('publish'):
                begin('YouTube','Проверка канала')
                session,cid,name=auth(d.get('profile','local'))
                if cid!=d['channel']: raise ValueError('Канал не совпадает. Авторизован '+name+' '+cid)
                done+=1
            for i in range(d['count']):
                num=str(i+1).zfill(2)
                title=d['title']
                if d['count']>1 and d['mode']=='control':
                    while title in used:title=release.title(uuid.uuid4().hex)
                    used.add(title)
                elif d['count']>1:title+=' '+num
                if d.get('combine') is False and d['mode']=='control' and d['count']>1 and d.get('manualTitle'):
                    title=(d['title'][:24]+' '+num+' • '+title)[:55]
                track=dict(title=title,description=release.describe(title,d))
                j['tracks'].append(track)
                if d['mode']=='control':
                    begin('Музыка '+num,'Подготовка')
                    settings=dict(title=title,source='',style=d['style'],bpm=d['bpm'],length=d['length'],grit=d['grit'],target=-12,seed=d['seed']+i,Drums=98,Cowbell=90,FX=70,speed='Original')
                    settings['808']=d.get('bass',100)
                    settings['form']=d.get('form','auto')
                    if d['style']=='Brazilian Funk':settings['rhythm']=d.get('rhythm','auto')
                    settings['engine']=d['engine']
                    item=music.render(settings,progress,planned=j['durations'][i])
                    done+=1
                    src=music.OUT/item['folder']/'Master.wav'
                    j['music'].append(item['folder'])
                else: src=inputs()[d['input']]
                if src.suffix.lower()!='.wav':
                    begin('Аудио','Конвертация WAV')
                    tmp=Q/(j['id']+'-source.wav')
                    music.ff('-y','-i',src,'-vn',tmp)
                    src=tmp
                for aspect in aspects:
                    if not combined and d.get('limit') and len(j['videos'])>=d['limit']: break
                    begin('Blender '+num+' • '+aspect,'Подготовка сцены')
                    path=VIDEOS/(j['id']+'-'+num+'-'+aspect.replace(':','x')+'.mp4')
                    if not (V/'render.py').exists(): raise ValueError('Модуль Video/render.py ещё не готов')
                    with (Q/(j['id']+'.log')).open('ab') as log:
                        render_clip([sys.executable,str(V/'render.py'),'--audio',str(src),'--output',str(path),'--style',d['scene'],'--aspect',aspect,'--quality',d.get('quality','fast'),'--bpm',str(d['bpm'])],log,progress)
                    if not path.stat().st_size: raise ValueError('Пустой ролик')
                    done+=1
                    if combined:
                        parts[aspect].append((path,dict(track,seconds=production.seconds(path))))
                    else:finish(path,aspect,title,[track])
            if combined:
                for aspect,items in parts.items():
                    begin('Сборник '+aspect,'Сборка всех треков')
                    path=VIDEOS/(j['id']+'-mix-'+aspect.replace(':','x')+'.mp4')
                    production.join([part for part,_ in items],path,progress)
                    done+=1
                    finish(path,aspect,d['title'],[t for _,t in items])
            if d.get('publish'):
                start=dt.datetime.now(dt.timezone.utc)+dt.timedelta(minutes=d['delay'])
                if d.get('startAt'):
                    start=max(start,dt.datetime.fromisoformat(d['startAt'].replace('Z','+00:00')).astimezone(dt.timezone.utc))
                for i,v in enumerate(j['videos']):
                    when=max(start+dt.timedelta(minutes=i*d['interval']),dt.datetime.now(dt.timezone.utc)+dt.timedelta(minutes=5))
                    v['publishAt']=when.isoformat(timespec='seconds').replace('+00:00','Z')
                    begin('Отправка '+v['title'],'Создание сессии YouTube')
                    def sent(n,size):
                        progress(f'Отправлено {n/1048576:.1f} из {size/1048576:.1f} МБ' if n<size else 'Подтверждение YouTube',min(99,int(100*n/size)))
                    v['youtube']=upload(session,VIDEOS/v['file'],v['title'],v['publishAt'],d|v,sent)
                    done+=1
                    mark('Принято YouTube')
                    begin('Обложка YouTube','Загрузка JPEG')
                    try:
                        production.thumbnail(session,v,VIDEOS/v['cover'],progress)
                        v['coverUploaded']=True
                    except Exception:
                        v['coverUploaded']=False
                        j['warning']='Видео загружено. Проверьте обложку в YouTube Studio.'
                    done+=1
            j['progress']=dict(label='Готово',percent=100,step=total,total=total,overall=100)
            mark('Готово')
    except Exception as e:
        mark('Ошибка • '+(str(e) if isinstance(e,ValueError) else type(e).__name__+' • проверьте журнал задания'))
        if not d.get('publish'): traceback.print_exc()
class Handler(music.Studio):
    def do_GET(self):
        path=unquote(urlsplit(self.path).path)
        if path=='/ping': return self.send({'app':'skidveil'})
        if path=='/state': return self.send(dict(jobs=jobs(),inputs=list(inputs()),tempos={'Exports/'+p['folder']:round(p['settings']['bpm']*music.SPEED[p['settings']['speed']]) for p in music.projects() if not p['settings']['source']},ready=(V/'render.py').exists(),files=[p.name for p in V.glob('*.mp4')]))
        if path in ['/control','/video']: return self.send(((C if path=='/control' else V)/'index.html').read_bytes(),'text/html; charset=utf-8')
        if path=='/ui.js': return self.send((C/'ui.js').read_bytes(),'text/javascript; charset=utf-8')
        if path.startswith('/clips/'):
            p=(V/path[7:]).resolve()
            if p.parent==VIDEOS and p.suffix=='.jpg' and p.is_file():return self.send(p.read_bytes(),'image/jpeg')
            if p.parent not in (V,VIDEOS) or p.suffix!='.mp4' or not p.is_file(): return self.send_error(404)
            size=p.stat().st_size
            rng=self.headers.get('Range','')
            start,end=0,size-1
            if rng:
                import re
                match=re.fullmatch(r'bytes=(\d+)-(\d*)',rng)
                if not match: return self.send_error(416)
                start=int(match[1])
                end=min(end,int(match[2] or end))
                if start>end:return self.send_error(416)
            self.send_response(206 if rng else 200)
            self.send_header('Accept-Ranges','bytes')
            if rng:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
            self.send_header('Content-Type','video/mp4')
            self.send_header('Content-Length',str(end-start+1))
            self.end_headers()
            try:
                with p.open('rb') as stream:
                    stream.seek(start)
                    while start<=end:
                        chunk=stream.read(min(262144,end-start+1))
                        if not chunk:break
                        self.wfile.write(chunk)
                        start+=len(chunk)
            except ConnectionError: pass
            return
        return super().do_GET()
    def do_POST(self):
        if self.path not in ['/queue','/channel']: return super().do_POST()
        if self.headers.get('Origin')!=URL or self.headers.get('Content-Type')!='application/json': return self.send_error(403)
        try:
            if self.path=='/channel':
                profile=json.loads(self.rfile.read(min(8192,int(self.headers['Content-Length']))))['profile']
                try:
                    _,cid,name=auth(profile)
                    return self.send(dict(channel=cid,name=name))
                except Exception as e:
                    return self.send(dict(error='Не удалось подключить канал. Проверьте профиль OAuth и вход в Google. '+type(e).__name__),code=400)
            d=validate(json.loads(self.rfile.read(min(8192,int(self.headers['Content-Length'])))))
            j=dict(id=uuid.uuid4().hex[:12],settings=d,music=[],videos=[],status='В очереди')
            if d['mode']=='control':
                j['durations']=[duration(d['length']) for _ in range(d['count'])]
            save(Q/(j['id']+'.json'),j)
            threading.Thread(target=run,args=(j,),daemon=True).start()
            self.send({'id':j['id']})
        except Exception as e: self.send({'error':str(e)},code=400)
URL='http://127.0.0.1:51875'
if __name__=='__main__':
    from urllib.request import urlopen
    page=URL+(sys.argv[1] if len(sys.argv)>1 else '/control')
    class LocalServer(ThreadingHTTPServer):
        allow_reuse_address=False
    try: server=LocalServer(('127.0.0.1',51875),Handler)
    except OSError:
        if json.load(urlopen(URL+'/ping',timeout=2)).get('app')=='skidveil': webbrowser.open(page)
        else: raise
    else:
        recover=os.getenv('PHONK_RECOVER_ID')
        for j in jobs():
            if (recover==j['id'] and not j['settings'].get('publish') and not j['music']
                    and not j['videos'] and j['status']=='Музыка 01'):
                threading.Thread(target=run,args=(j,),daemon=True).start()
                continue
            if j['status']!='Готово' and not j['status'].startswith(('Ошибка','Прервано')):
                j['status']='Прервано • проверьте результаты перед повтором'
                save(Q/(j['id']+'.json'),j)
        print(page,flush=True)
        if not os.getenv('STUDIO_TEST'): webbrowser.open(page)
        server.serve_forever()

