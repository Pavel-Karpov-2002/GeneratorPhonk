"""Offline concurrency, scheduling and preference checks. No external accounts."""
from pathlib import Path
from unittest.mock import patch
import tempfile,threading,time
import panel as p
from planner import Planner,instant

def config(**kwargs):
    return dict(mode='control',title='',bpm=160,style='Night Shift',grit=75,seed=510,length=30,scene='neon',publish=True,channel='test',count=3,aspect='16:9',delay=60,interval=180,profile='local',parallel=True,quality='fast',subMode='constant')|kwargs

def plan(root):
    jobs=[]
    def enqueue(d,job,slot):
        jobs.append(dict(id=job,status='В очереди',settings=d))
    def create():return Planner(root,p.read,p.save,lambda:jobs,p.validate,enqueue,p.CLIENTS)
    planner=create()
    when='2027-01-03T08:30:00Z'
    planner.remember(config(startAt=when))
    planner.remember(dict(profile='personal',channel='another'))
    assert create().state()['profiles']['local']['startAt']==when
    assert create().state()['profiles']['local']['channel']=='test'
    planner.configure(dict(action='start',settings=config(publish=False),first=when,every=2,unit='hours'))
    planner.tick(instant('2027-01-03T08:29:00Z'))
    assert not jobs
    create().tick(instant(when))
    create().tick(instant(when))
    assert len(jobs)==1 and not jobs[0]['settings']['publish']
    planner.tick(instant('2027-01-03T15:40:00Z'))
    assert len(jobs)==1
    jobs[0]['status']='Готово'
    planner.tick(instant('2027-01-03T15:40:00Z'))
    assert len(jobs)==2 and planner.state()['plan']['next']=='2027-01-03T16:30:00+00:00'
    planner.configure(dict(action='pause'))
    jobs[-1]['status']='Готово'
    create().tick(instant('2027-01-04T15:40:00Z'))
    assert len(jobs)==2

def pipeline(root):
    first=threading.Event()
    second=threading.Event()
    sent=threading.Event()
    counts=[0,0]
    peak=[0,0]
    def music(d,progress,planned):
        assert d['subMode']=='constant'
        if d['seed']==511:assert first.wait(5)
        return dict(folder=str(d['seed']))
    def render(cmd,log,progress):
        out=Path(cmd[cmd.index('--output')+1])
        counts[0]+=1
        peak[0]=max(counts[0],peak[0])
        if '-01-' in out.name:
            first.set()
            assert second.wait(5)
        if '-02-' in out.name:
            second.set()
            assert sent.wait(5)
        out.write_bytes(b'clip')
        counts[0]-=1
    def upload(*args):
        counts[1]+=1
        peak[1]=max(counts[1],peak[1])
        sent.set()
        time.sleep(.08)
        counts[1]-=1
        return 'mock'
    j=dict(id='pipeline',settings=p.validate(config()),music=[],videos=[])
    with patch.object(p,'capacity',return_value=True),patch.object(p,'auth',return_value=(None,'test','Test')),patch.object(p.music,'render',side_effect=music),patch.object(p,'render_clip',side_effect=render),patch.object(p.production,'cover',return_value='mock'),patch.object(p.production,'thumbnail'),patch.object(p,'upload',side_effect=upload):
        p.run(j)
    assert j['status']=='Готово' and len(j['videos'])==3 and peak==[2,1],(j['status'],peak)
    assert [v['order'] for v in j['videos']]==[0,1,2]
    print('Parallel renderers / uploaders',peak)

def partial(root, error='код -32603'):
    j=dict(id='partial',settings=p.validate(config(count=4)),music=[],videos=[])
    attempted=[]
    def music(d,progress,planned):
        attempted.append(d['seed'])
        if d['seed']==511:raise ValueError(error)
        return dict(folder=str(d['seed']))
    def render(cmd,log,progress):
        Path(cmd[cmd.index('--output')+1]).write_bytes(b'clip')
    with patch.object(p,'capacity',return_value=False),patch.object(p,'auth',return_value=(None,'test','Test')),patch.object(p.music,'render',side_effect=music),patch.object(p,'render_clip',side_effect=render),patch.object(p.production,'cover',return_value='mock'),patch.object(p.production,'thumbnail'),patch.object(p,'upload',return_value='mock') as upload:
        p.run(j)
    assert attempted==[510,511,512,513] and upload.call_count==3
    assert j['musicIndices']==[0,2,3] and j['skipped'][0]['index']==1
    assert [v['order'] for v in j['videos']]==[0,2,3]
    assert j['status'].startswith('Готово частично') and j['progress']['overall']==100
    try:p.resume_tail(j)
    except ValueError:pass
    else:raise AssertionError('Refused to reuse a completed partial batch')

def stop(root):
    job=dict(id='cancel-test',settings=p.validate(config(publish=False)),music=[],videos=[],status='В очереди')
    gate=p.controls[job['id']]=p.Gate(job)
    gate.change('pause')
    started=threading.Event()
    release=threading.Event()
    def music(*args,**kwargs):
        started.set()
        release.wait(5)
        return dict(folder='mock')
    with patch.object(p.music,'render',side_effect=music),patch.object(p,'render_clip') as render:
        worker=threading.Thread(target=p.run,args=(job,))
        worker.start()
        assert not started.wait(.15)
        gate.change('resume')
        assert started.wait(3)
        gate.change('cancel')
        release.set()
        worker.join(timeout=5)
        assert not worker.is_alive() and not render.called and job['status']=='Отменено'
with tempfile.TemporaryDirectory() as td,patch.object(p,'Q',Path(td)),patch.object(p,'VIDEOS',Path(td)):
    plan(Path(td))
    pipeline(Path(td))
    stop(Path(td))
    partial(Path(td))
    partial(Path(td),'AudioGen · часть 1/3 · Sound заблокировал фрагмент')
    partial(Path(td),'AudioGen · Внутренняя ошибка вызова Sound. Результат не подтверждён')
    partial(Path(td),'AudioGen · Ошибка транспорта Sound')
    assert not p.skippable('Ошибка авторизации (код -32603)')
    assert not p.skippable('Достигнут лимит запросов (код -32603)')
    print('Scheduler, preferences, pause, resume, cancellation OK')
