import time,sys,os,uuid,json,threading,subprocess,datetime as dt,webbrowser,traceback
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
C=Path(__file__).resolve().parent
BASE=C.parent
V=BASE/'Video'
sys.path[:0]=[str(BASE/'Music'),str(C/'vendor')]
import studio as music
import retention
import production,release
from planner import Planner,active,instant
from audiogen_bridge import duration
from sound_client import skippable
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
        if job['settings'].get('publish') and ('upload' in job.get('lanes',{}) or job['status'].startswith('Отправка')):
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

def display_jobs():
    rows=jobs()
    files={p.name for p in VIDEOS.glob('*.mp4')}
    audio={}
    for p in music.OUT.glob('*/Master.*'):
        if p.suffix in ('.wav','.mp3'):
            audio.setdefault(p.parent.name,[]).append(p.suffix[1:])
    for i,j in enumerate(rows):
        rows[i]=dict(j,localAudio={name:audio.get(name,[]) for name in j['music']},
                     videos=[dict(v,local=v['file'] in files) for v in j['videos']])
    return rows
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
    env=os.environ.copy()
    runtime=V/'.runtime'
    exe=runtime/'SKIDVEIL-Render.exe'
    if os.name=='nt' and sys.version_info[:2]==(3,12) and exe.exists() and (runtime/'home.txt').exists():
        home=(runtime/'home.txt').read_text(encoding='utf-8-sig').strip()
        if (Path(home)/'python312.dll').exists():
            cmd=[str(exe),*cmd[1:]]
            env.update(PYTHONHOME=home,PATH=home+os.pathsep+env['PATH'],
                       PYTHONPATH=os.pathsep.join(str(Path(x).resolve()) for x in sys.path if x.endswith('site-packages')))
    if hasattr(progress,'control'):env['PHONK_CONTROL']=str(progress.control)
    gpu='OpenGL'
    with subprocess.Popen(cmd,cwd=V,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=env) as proc:
        for raw in proc.stdout:
            log.write(raw)
            if raw.startswith(b'OpenGL '):gpu=raw.decode(errors='replace').strip().split('/')[0]
            if not raw.startswith(b'PHONK '): continue
            _,stage,a,b=raw.decode().split()
            a,b=int(a),int(b)
            start,span,label={'poses':(0,15,f'Blender · анимация {a} из {b}'),
                              'raster':(15,84,f'{gpu} · Кадр {a} из {b}'),
                              'frames':(0,85,'Кадр '+str(a)+' из '+str(b)),
                              'loop':(85,5,'Кодирование цикла'),
                              'movie':(85,14,'Сборка MP4')}[stage]
            progress(label,start+int(span*a/b))
        if proc.wait(): raise RuntimeError('Blender')

def capacity(d):
    """Conservative admission check for a second renderer on this workstation."""
    if not d.get('parallel',True) or d.get('quality','fast')!='fast':return False
    import shutil
    try:
        import psutil
        if (psutil.cpu_count() or 1)<4 or psutil.virtual_memory().available<4*1024**3:return False
        if shutil.disk_usage(VIDEOS).free<5*1024**3 or psutil.cpu_percent(.25)>80:return False
        stats=subprocess.check_output(['nvidia-smi','--query-gpu=utilization.gpu,utilization.encoder,memory.free',
            '--format=csv,noheader,nounits'],timeout=3,stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        gpu,encoder,free=map(int,stats.splitlines()[0].split(b','))
        return gpu<80 and encoder<75 and free>=1500
    except (ImportError,OSError,ValueError,IndexError,subprocess.SubprocessError):return False

controls={}
class Cancelled(Exception):pass

class Gate:
    def __init__(self,j):
        self.j=j
        self.lock=threading.RLock()
        self.path=Q/(j['id']+'.control')
        self.ready=threading.Event()
        self.ready.set()
        self.cancelled=False

    def change(self,action):
        with self.lock:
            if not active(self.j) or self.cancelled:raise ValueError('Серия завершена')
            if action not in ('pause','resume','cancel'):raise ValueError('Команда')
            if action=='resume':
                self.path.unlink(missing_ok=True)
            else:
                self.path.write_text(action,encoding='ascii')
            self.j['control']=action
            self.cancelled=action=='cancel'
            if action=='pause':self.ready.clear()
            else:self.ready.set()
            checkpoint(self.j)

    def check(self):
        self.ready.wait()
        if self.cancelled:raise Cancelled()

def resume_tail(j):
    # Only for a known failed audio slot with a fully published prefix.
    d=j['settings']
    n=len(j['music'])
    if not (j['status'].startswith('Ошибка • AudioGen') and skippable(j['status'])
            and d.get('publish') and not d.get('combine') and d['aspect'] in ('16:9','9:16')
            and not d.get('limit') and len(j['tracks'])==len(j['durations'])==d['count']
            and n+1<d['count'] and len(j['videos'])==n and not j.get('skipped')
            and all(v.get('youtube') and v.get('publishAt') and v['order']==i for i,v in enumerate(j['videos']))):
        raise ValueError('Нельзя автоматически продолжить серию')
    j['skipped']=[dict(index=n,title=j['tracks'][n]['title'],error=j['status'])]
    j['workerPid']=os.getpid()
    j['musicIndices']=list(range(n))
    j['status']='В очереди'
    checkpoint(j)
    threading.Thread(target=run,args=(j,n+1),daemon=True).start()

def run(j,first=0):
    from concurrent.futures import wait,FIRST_COMPLETED
    d=j['settings']
    aspects=['16:9','9:16'] if d['aspect']=='both' else [] if d['aspect']=='off' else [d['aspect']]
    videos=min(d.get('limit') or 60,d['count']*len(aspects))
    combined=d.get('combine',False)
    outputs=len(aspects) if combined else videos
    total=(d['count'] if d['mode']=='control' else 0)+videos+outputs*(2 if combined else 1)+(2*outputs+1 if d.get('publish') else 0)
    parts={aspect:{} for aspect in aspects}
    if not first:j.update(tracks=[],musicIndices=[])
    j['lanes']={}
    used={d['title']}
    done=first*5  # resumed prefix: audio, render, cover, upload, thumbnail
    gate=controls.setdefault(j["id"],Gate(j))
    lock=gate.lock
    in_flight=set()
    uploads=[]
    failed=threading.Event()
    last={}
    next_release=None

    def report(key,title,label,percent=None,complete=False):
        nonlocal done
        with lock:
            now=time.monotonic()
            if not complete and percent not in (0,None,100) and now-last.get(key,0)<.25:return
            last[key]=now
            if complete:
                done+=1
                j['lanes'].pop(key,None)
                last.pop(key,None)
            else:
                j['lanes'][key]=dict(title=title,label=label,percent=percent)
            fraction=sum(row['percent'] or 0 for row in j['lanes'].values())
            j['status']=' • '.join(x['title'] for x in j['lanes'].values()) or 'Обработка'
            j['progress']=dict(label=label,percent=percent,step=min(done+1,total),total=total,
                               overall=min(99,int((done*100+fraction)/total)))
            checkpoint(j)

    def send_one(v):
        nonlocal next_release
        if failed.is_set():return
        gate.check()
        try:
            title='YouTube · '+v['title']+' · '+v['aspect']
            report('upload',title,'Создание сессии YouTube')
            now=dt.datetime.now(dt.timezone.utc)
            when=now+dt.timedelta(minutes=d['delay'])
            if d.get('startAt'):when=max(when,instant(d['startAt']))
            if next_release:when=max(when,next_release)
            next_release=when+dt.timedelta(minutes=d['interval'])
            def sent(n,size):
                report('upload',title,f'Отправлено {n/1048576:.1f} из {size/1048576:.1f} МБ' if n<size else 'Подтверждение YouTube',min(99,int(100*n/size)))
            with lock:
                v['publishAt']=when.isoformat(timespec='seconds').replace('+00:00','Z')
                checkpoint(j)
            gate.check()
            video_id=upload(session,VIDEOS/v['file'],v['title'],v['publishAt'],d|v,sent)
            with lock:
                v['youtube']=video_id
                report('upload',title,'Принято YouTube',100,True)
            report('upload',title,'Загрузка обложки')
            try:
                production.thumbnail(session,v,VIDEOS/v['cover'],lambda a,b:report('upload',title,a,b))
                with lock:v['coverUploaded']=True
            except Exception:
                with lock:
                    v['coverUploaded']=False
                    j['warning']='Видео загружено. Проверьте обложку в YouTube Studio.'
            report('upload',title,'Обложка YouTube',100,True)
        except Exception:
            failed.set()
            raise

    def finish(path,aspect,name,tracks,order):
        gate.check()
        key=path.name
        report(key,'Обложка '+aspect,'Выбор кадра и оформление')
        v=release.metadata(d,name,tracks,aspect)
        v.update(file=path.name,order=order,cover=production.cover(path,name,release.STYLES[d['style']][0],aspect,len(tracks)))
        with lock:
            j['videos'].append(v)
            j['videos'].sort(key=lambda row:row['order'])
            report(key,'','Обложка готова',100,True)
            if d.get('publish'):uploads.append(sender.submit(send_one,v))

    def render_one(i,track,aspect,src,order):
        num=str(i+1).zfill(2)
        title='Blender '+num+' • '+aspect
        path=VIDEOS/(j['id']+'-'+num+'-'+aspect.replace(':','x')+'.mp4')
        def progress(label,value):report(path.name,title,label,value)
        gate.check()
        progress.control=gate.path
        progress('Подготовка сцены',None)
        cmd=[sys.executable,str(V/'render.py'),'--audio',str(src),'--output',str(path),'--style',d['scene'],
             '--aspect',aspect,'--quality',d.get('quality','fast'),'--bpm',str(d['bpm'])]
        with (Q/(path.stem+'.log')).open('ab') as log:
            render_clip(cmd,log,progress)
        if not path.stat().st_size:raise ValueError('Пустой ролик')
        report(path.name,title,'Клип готов',100,True)
        if not combined:return finish(path,aspect,track['title'],[track],order)
        item=(path,dict(track,seconds=production.seconds(path)))
        with lock:
            parts[aspect][i]=item

    def assemble(aspect):
        items=[parts[aspect][k] for k in sorted(parts[aspect])]
        if not items:return
        gate.check()
        mix=VIDEOS/(j['id']+'-mix-'+aspect.replace(':','x')+'.mp4')
        def joining(label,value):report(mix.name,'Сборник '+aspect,label,value)
        joining('Сборка всех треков',None)
        production.join([part for part,_ in items],mix,joining)
        report(mix.name,'','Сборка завершена',100,True)
        finish(mix,aspect,d['title'],[t for _,t in items],aspects.index(aspect))

    def drain(all_tasks=False):
        while in_flight:
            gate.check()
            for task in tuple(in_flight):
                if task.done():
                    in_flight.remove(task)
                    task.result()
            if not in_flight:break
            if not all_tasks and len(in_flight)<2 and capacity(d):break
            wait(in_flight,timeout=5,return_when=FIRST_COMPLETED)
        if failed.is_set():
            for task in uploads:task.result()

    try:
        if d['mode']=='control' and 'durations' not in j:
            j['durations']=[duration(d['length']) for _ in range(d['count'])]
        j['status']='В очереди'
        checkpoint(j)
        with music.lock, ThreadPoolExecutor(max_workers=1,thread_name_prefix='youtube') as sender, ThreadPoolExecutor(max_workers=2,thread_name_prefix='render') as pool:
            gate.check()
            if d.get('publish'):
                report('auth','YouTube','Проверка канала')
                session,cid,name=auth(d.get('profile','local'))
                if cid!=d['channel']:raise ValueError('Канал не совпадает. Авторизован '+name+' '+cid)
                report('auth','YouTube','Канал проверен',100,True)
                if j.get('scheduledFor') or first:
                    for previous in jobs():
                        if previous['settings'].get('channel')!=d['channel']:continue
                        for clip in previous['videos']:
                            if clip.get('youtube') and clip.get('publishAt'):
                                limit=instant(clip['publishAt'])+dt.timedelta(minutes=d['interval'])
                                next_release=max(next_release or limit,limit)
            for i in range(len(j['tracks']),d['count']):
                num=str(i+1).zfill(2)
                title=d['title']
                if d['count']>1 and d['mode']=='control':
                    while title in used:title=release.title(uuid.uuid4().hex)
                    used.add(title)
                elif d['count']>1:title+=' '+num
                if not combined and d['mode']=='control' and d['count']>1 and d.get('manualTitle'):
                    title=(d['title'][:24]+' '+num+' • '+title)[:55]
                j['tracks'].append(dict(title=title,description=release.describe(title,d)))
            for i,track in enumerate(j['tracks'][first:],first):
                gate.check()
                for task in tuple(in_flight):
                    if task.done():task.result()
                if failed.is_set():
                    for task in uploads:task.result()
                if d['mode']=='control':
                    name='Музыка '+str(i+1).zfill(2)
                    def progress(label,value):report('music',name,label,value)
                    progress('Подготовка',None)
                    settings=dict(title=track['title'],source='',style=d['style'],bpm=d['bpm'],length=d['length'],
                                  grit=d['grit'],target=-12,seed=d['seed']+i,Drums=98,Cowbell=90,FX=70,
                                  speed='Original',engine=d['engine'],subMode=d.get('subMode','normal'),form=d.get('form','auto'))
                    settings['808']=d.get('bass',100)
                    if d['style']=='Brazilian Funk':settings['rhythm']=d.get('rhythm','auto')
                    progress.check=gate.check
                    try:
                        item=music.render(settings,progress,planned=j['durations'][i])
                    except ValueError as exc:
                        # Independent tracks may proceed. Never resubmit the uncertain clip.
                        if not skippable(str(exc)) or d['count']==1:raise
                        with lock:
                            j.setdefault('skipped',[]).append(dict(index=i,title=track['title'],error=str(exc)))
                            missing=max(0,min(len(aspects),videos-i*len(aspects)))
                            done+=missing*(1 if combined else 4 if d.get('publish') else 2)
                            report('music',name,'Ошибка Sound · трек пропущен',100,True)
                        continue
                    src=music.OUT/item['folder']/'Master.wav'
                    with lock:
                        j['music'].append(item['folder'])
                        j['musicIndices'].append(i)
                        report('music',name,'Трек готов',100,True)
                else:src=inputs()[d['input']]
                if src.suffix.lower()!='.wav':
                    tmp=Q/(j['id']+'-'+str(i)+'-source.wav')
                    music.ff('-y','-i',src,'-vn',tmp)
                    src=tmp
                for index,aspect in enumerate(aspects):
                    gate.check()
                    order=i*len(aspects)+index
                    if order>=videos:break
                    drain()
                    in_flight.add(pool.submit(render_one,i,track,aspect,src,order))
                if not d.get('parallel',True):drain(True)
            drain(True)
            if combined:
                for aspect in aspects:
                    in_flight.add(pool.submit(assemble,aspect))
                drain(True)
            for task in uploads:task.result()
        gate.check()
        if j.get('skipped') and not j['music']:
            raise ValueError(j['skipped'][-1]['error'])
        j['status']='Готово' if not j.get('skipped') else 'Готово частично · пропущено '+str(len(j['skipped']))
        j['progress']=dict(label=j['status'],percent=100,step=total,total=total,overall=100)
        checkpoint(j)
    except Exception as e:
        j['lanes']={}
        j['status']='Отменено' if gate.cancelled else 'Ошибка • '+(str(e) if isinstance(e,ValueError) else type(e).__name__+' • проверьте журнал задания')
        checkpoint(j)
        if not gate.cancelled and not d.get('publish'):traceback.print_exc()
    finally:
        controls.pop(j['id'],None)
        gate.path.unlink(missing_ok=True)
        if Q==C/'Jobs' and not controls and not pending:
            with music.lock,io_lock:
                retention.automatic()

def enqueue(d,jid=None,slot=None):
    j=dict(id=jid or uuid.uuid4().hex[:12],settings=d,music=[],videos=[],status='В очереди')
    j['workerPid']=os.getpid()
    if slot:j['scheduledFor']=slot
    if d['mode']=='control':j['durations']=[duration(d['length']) for _ in range(d['count'])]
    save(Q/(j['id']+'.json'),j)
    controls[j['id']]=Gate(j)
    threading.Thread(target=run,args=(j,),daemon=True).start()
    return j['id']

class Handler(music.Studio):
    def do_GET(self):
        path=unquote(urlsplit(self.path).path)
        if path=='/preferences':return self.send(planner.state())
        if path=='/ping': return self.send({'app':'skidveil'})
        if path=='/state': return self.send(dict(jobs=display_jobs(),inputs=list(inputs()),tempos={'Exports/'+p['folder']:round(p['settings']['bpm']*music.SPEED[p['settings']['speed']]) for p in music.projects() if not p['settings']['source']},ready=(V/'render.py').exists(),files=[p.name for p in V.glob('*.mp4')]))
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
        if self.path not in ['/queue','/channel','/preferences','/automation','/job-control']: return super().do_POST()
        if self.headers.get('Origin')!=URL or self.headers.get('Content-Type')!='application/json': return self.send_error(403)
        try:
            if self.path=='/job-control':
                data=json.loads(self.rfile.read(min(1024,int(self.headers['Content-Length']))))
                gate=controls.get(data['id'])
                if not gate:raise ValueError('Серия уже завершена или запущена в другой версии')
                gate.change(data['action'])
                return self.send({'ok':True})
            if self.path in ('/preferences','/automation'):
                data=json.loads(self.rfile.read(min(16384,int(self.headers['Content-Length']))))
                if self.path=='/preferences':
                    planner.remember(data)
                    return self.send({'ok':True})
                return self.send({'plan':planner.configure(data)})
            if self.path=='/channel':
                profile=json.loads(self.rfile.read(min(8192,int(self.headers['Content-Length']))))['profile']
                try:
                    _,cid,name=auth(profile)
                    planner.remember(dict(profile=profile,channel=cid),name)
                    return self.send(dict(channel=cid,name=name))
                except Exception as e:
                    return self.send(dict(error='Не удалось подключить канал. Проверьте профиль OAuth и вход в Google. '+type(e).__name__),code=400)
            d=validate(json.loads(self.rfile.read(min(8192,int(self.headers['Content-Length'])))))
            with planner.lock:
                if d.get('publish'):planner.remember(d)
                self.send({'id':enqueue(d)})
        except Exception as e: self.send({'error':str(e)},code=400)
URL='http://127.0.0.1:51876'
if __name__=='__main__':
    from urllib.request import urlopen
    page=URL+(sys.argv[1] if len(sys.argv)>1 else '/control')
    class LocalServer(ThreadingHTTPServer):
        allow_reuse_address=False
    try: server=LocalServer(('127.0.0.1',51876),Handler)
    except OSError:
        if json.load(urlopen(URL+'/ping',timeout=2)).get('app')=='skidveil': webbrowser.open(page)
        else: raise
    else:
        planner=Planner(Path(os.environ['LOCALAPPDATA'])/'SKIDVEIL',read,save,jobs,validate,enqueue,CLIENTS)
        recover=os.getenv('PHONK_RECOVER_ID')
        for j in jobs():
            if (recover==j['id'] and not j['music'] and not j['videos']
                    and j['settings'].get('engine')=='audiogen'
                    and j['status'].startswith(('Ошибка • AudioGen требует установленный Codex CLI',
                                                'Ошибка • Не найден Codex CLI.'))):
                j['workerPid']=os.getpid()
                j['status']='В очереди'
                checkpoint(j)
                threading.Thread(target=run,args=(j,),daemon=True).start()
                continue
            if active(j):
                j['status']='Прервано • проверьте результаты перед повтором'
                save(Q/(j['id']+'.json'),j)
        tail=os.getenv('PHONK_CONTINUE_TAIL')
        if tail:
            source=next(t for t in jobs() if t['id']==tail)
            resume_tail(source)
        threading.Thread(target=planner.loop,daemon=True,name='clip-scheduler').start()
        print(page,flush=True)
        if not os.getenv('STUDIO_TEST'): webbrowser.open(page)
        server.serve_forever()

