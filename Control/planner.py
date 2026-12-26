"""Persistent studio settings and one recurring production schedule."""
import datetime as dt
import threading
import uuid

UTC=dt.timezone.utc
FIELDS=('channel','startAt','delay','interval','category','description','tags','kids','synthetic')
UNITS={'minutes':1,'hours':60,'days':1440}

def instant(value):
    t=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
    if not t.tzinfo:raise ValueError('Укажите дату с часовым поясом')
    return t.astimezone(UTC)

def active(job):
    return not job['status'].startswith(('Готово','Прервано','Отменено','Ошибка'))

def fields(data):
    return {k:data[k] for k in FIELDS if k in data}

class Planner:
    def __init__(self,root,read,save,jobs,validate,enqueue,profiles):
        self.lock=threading.RLock()
        self.path=root/'studio-settings.json'
        self.path.parent.mkdir(exist_ok=True,parents=True)
        self.read,self.save,self.jobs=read,save,jobs
        self.validate,self.enqueue,self.profiles=validate,enqueue,profiles
        self.error=''
        if not self.path.exists():
            cfg=dict(profile='local',profiles={},plan=None)
            for job in jobs():
                d=job['settings']
                profile=d.get('profile','local')
                if profile not in profiles or not d.get('channel') or profile in cfg['profiles']:continue
                if not cfg['profiles']:cfg['profile']=profile
                cfg['profiles'][profile]=fields(d)
            self.save(self.path,cfg)

    def state(self):
        with self.lock:
            return dict(self.read(self.path),error=self.error)

    def remember(self,d,name=None):
        with self.lock:
            profile=d['profile']
            if profile not in self.profiles:raise ValueError('Профиль YouTube')
            cfg=self.read(self.path)
            prefs=cfg['profiles'].setdefault(profile,{})
            if d.get('channel',prefs.get('channel'))!=prefs.get('channel'):prefs.pop('name',None)
            prefs.update(fields(d))
            if name:prefs['name']=name
            cfg['profile']=profile
            self.save(self.path,cfg)

    def configure(self,data):
        with self.lock:
            cfg=self.read(self.path)
            if data.get('action')=='pause':
                if cfg.get('plan'):cfg['plan']['enabled']=False
            elif data.get('action')=='start':
                d=data['settings'].copy()
                if d.get('mode')!='control' or d.get('aspect')=='off':raise ValueError('Выберите формат видео')
                if d.get('profile') not in self.profiles:raise ValueError('Профиль YouTube')
                d['publish']=d.get('publish') is True
                self.validate(d.copy())
                first=instant(data['first'])
                every=int(data['every'])
                unit=data['unit']
                if unit not in UNITS or not 1<=every*UNITS[unit]<=525600:raise ValueError('Интервал от минуты до года')
                first+dt.timedelta(minutes=every*UNITS[unit])
                cfg['plan']=dict(id=uuid.uuid4().hex,enabled=True,first=first.isoformat(),every=every,
                                 unit=unit,next=first.isoformat(),settings=d)
            else:raise ValueError('Действие расписания')
            self.save(self.path,cfg)
            self.error=''
            return cfg['plan']

    def tick(self,now):
        with self.lock:
            cfg=self.read(self.path)
            plan=cfg.get('plan')
            if not plan or not plan['enabled']:return
            due=instant(plan['next'])
            if now<due:return
            jobs=self.jobs()
            if any(active(job) for job in jobs):return
            step=dt.timedelta(minutes=plan['every']*UNITS[plan['unit']])
            # Coalesce missed starts without shifting the original cadence.
            slot=due+step*((now-due)//step)
            jid=uuid.uuid5(uuid.UUID(plan['id']),slot.isoformat()).hex[:12]
            if not any(j['id']==jid for j in jobs):
                d=plan['settings'].copy()
                d['seed']=uuid.uuid4().int%999960
                self.enqueue(self.validate(d),jid,slot.isoformat())
            plan.update(last=now.isoformat(),lastJob=jid,next=(slot+step).isoformat())
            self.save(self.path,cfg)

    def loop(self):
        while True:
            try:
                self.tick(dt.datetime.now(UTC))
                self.error=''
            except Exception as exc:
                self.error='Ошибка планировщика · '+type(exc).__name__
            threading.Event().wait(15)
