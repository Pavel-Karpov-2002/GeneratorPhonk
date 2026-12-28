"""Local generated media only. Run without --apply to preview."""
from pathlib import Path
from collections import Counter
import json, re, sys, traceback

BASE = Path(__file__).resolve().parents[1]
KEEP = 10
PROJECT = re.compile(r'.+-(?:Original|Slowed|Super Slowed|Sped Up)-([a-f0-9]{8})')
TRACK_FILES = {'Project.json','Master.mp3','Master.wav','808.wav','Drums.wav',
               'FX.wav','Cowbell.wav','Melody.wav','Mix.wav'}
SOUND = re.compile(r'(?:Full|BassMix)\.wav|music-\d+s-[a-f0-9]+\.(?:wav|dat)|receipt-\d+\.txt')

def plain(p):
    return not p.is_symlink() and not getattr(p,'is_junction',lambda:False)() and p.resolve()==p

def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def plan(base):
    base=base.resolve()
    out,raw,video,queue=[base/p for p in ('Music/Exports','Music/AudioGen','Video/Exports','Control/Jobs')]
    if not all(plain(p) for p in (out,raw,video,queue)):
        raise ValueError('Unsafe media path')
    jobs=[read(f) for f in queue.glob('*.json')]
    protected=set()
    videos=set()
    covers=set()
    parts=set()
    for j in jobs:
        if not j['status'].startswith(('Готово','Ошибка','Отменено','Прервано')):
            return []
        d=j['settings']
        if (j['status'].startswith(('Ошибка','Прервано')) or
            d.get('publish') and (not j['videos'] or any(not v.get('youtube') for v in j['videos']))):
            protected.update(j['music'])
            protected.add(d.get('input','').removeprefix('Exports/'))
            continue
        if not re.fullmatch('[a-f0-9]{12}',j['id']):continue
        for v in j['videos']:
            name=v['file']
            if not re.fullmatch(j['id']+r'-(?:\d{2}|mix)-(?:16x9|9x16)\.mp4',name):continue
            clip=video/name
            if clip.is_file() and plain(clip) and clip.stat().st_size:
                videos.add(clip)
            cover=clip.with_suffix('.jpg')
            if v.get('cover')==cover.name and cover.is_file() and plain(cover):covers.add(cover)
            if d.get('combine') and '-mix-' in name and clip in videos:
                parts.update(f for f in video.glob(j['id']+'-[0-9][0-9]-'+name.split('-')[-1])
                             if plain(f) and f.is_file())
    def old(paths):
        return sorted(paths,key=lambda p:(p.stat().st_mtime_ns,p.name),reverse=True)[KEEP:]
    result=[]
    expired=set(old(videos))
    for f in expired|parts:
        result.append(('video' if f in expired else 'part',f))
    old_covers=set(old(covers))
    for f in covers:
        mp4=f.with_suffix('.mp4')
        if mp4 in expired or (not mp4.exists() and f in old_covers):
            result.append(('cover',f))
    projects=[]
    dirs=list(out.iterdir())
    suffixes=Counter(p.name[-8:] for p in dirs)
    for folder in dirs:
        if not PROJECT.fullmatch(folder.name) or not plain(folder):continue
        meta=folder/'Project.json'
        master=folder/'Master.wav'
        if not all(f.is_file() and plain(f) and f.stat().st_size for f in (meta,master)):continue
        if read(meta).get('folder')==folder.name:projects.append(meta)
    for meta in old(projects):
        folder=meta.parent
        if folder.name in protected:continue
        files=list(folder.iterdir())
        if not all(plain(f) and f.is_file() and f.name in TRACK_FILES for f in files):continue
        key=folder.name[-8:]
        work=raw/key
        if suffixes[key]==1 and plain(work) and work.is_dir():
            for f in work.iterdir():
                if SOUND.fullmatch(f.name) and plain(f) and f.is_file():result.append(('audio',f))
        for f in sorted(files,key=lambda f:f.name=='Project.json'):
            result.append(('track' if f==meta else 'master',f))
    return result

def clean(base=BASE,apply=False):
    items=plan(base)
    totals=Counter()
    size=0
    for kind,f in items:
        try:
            if not plain(f):continue
            n=f.stat().st_size
            if apply:f.unlink()
            totals[kind]+=1
            size+=n
        except OSError as e:
            print('Retention:',f.name,type(e).__name__,file=sys.stderr)
    if apply:
        for folder in {p.parent for k,p in items if k in ('track','audio')}:
            try:folder.rmdir()
            except OSError:pass
    return dict(totals),size

def automatic():
    try:
        counts,size=clean(apply=True)
        if counts:print('Retention:',counts,size,flush=True)
    except Exception:
        traceback.print_exc()

if __name__=='__main__':
    print(clean(apply=sys.argv[1:]==['--apply']))
