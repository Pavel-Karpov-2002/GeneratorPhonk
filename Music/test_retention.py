"""Exercise disposal only inside a temporary project."""
import tempfile, os, json
from pathlib import Path
from retention import clean

with tempfile.TemporaryDirectory() as td:
    root=Path(td).resolve()
    out,raw,video,q=[root/p for p in ('Music/Exports','Music/AudioGen','Video/Exports','Control/Jobs')]
    for p in (out,raw,video,q):p.mkdir(parents=True)
    job=dict(id='deadbeef1234',settings={'publish':True},music=[],videos=[],status='Готово')
    checkpoint=q/'example.json'
    def save():
        checkpoint.write_text(json.dumps(job))
    for i in range(12):
        name=f'Track-Original-{i:08x}'
        folder=out/name
        folder.mkdir()
        (folder/'Master.wav').write_bytes(b'test')
        meta=folder/'Project.json'
        meta.write_text(json.dumps(dict(folder=name)))
        work=raw/name[-8:]
        work.mkdir()
        (work/'Full.wav').write_bytes(b'x')
        clip=video/f'deadbeef1234-{i:02}-16x9.mp4'
        clip.write_bytes(b'clip')
        cover=clip.with_suffix('.jpg')
        cover.write_bytes(b'cover')
        for f in (clip,cover,meta):os.utime(f,(100+i,100+i))
        job['music'].append(name)
        job['videos'].append(dict(file=clip.name,cover=cover.name,youtube='ok'))
        save()
        if i==9:assert clean(root,True)==({},0)
    extra=video/'personal.mp4'
    extra.write_bytes(b'private')
    job['status']='Музыка 12'
    save()
    assert clean(root,True)==({},0)
    job['status']='Готово'
    job['videos'][0]['youtube']=''
    save()
    assert clean(root,True)==({},0)
    job['videos'][0]['youtube']='ok'
    save()
    expected=clean(root)
    assert expected[0]==dict(track=2,master=2,audio=2,video=2,cover=2)
    assert clean(root,True)==expected
    assert clean(root,True)==({},0)
    assert extra.is_file() and len(list(out.iterdir()))==len(list(raw.iterdir()))==10
    assert not (out/job['music'][1]).exists() and (out/job['music'][2]).exists()
    assert len(list(video.glob('*.jpg')))==10
    print('Retention, pending uploads, active jobs, foreign files, repeat cleanup OK')
