"""Run without Blender, OAuth, or a Sound account. Uses real FFmpeg and Pillow."""
from pathlib import Path
from unittest.mock import patch,Mock
import tempfile,subprocess
import panel as m
from PIL import Image

with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    sess=Mock()
    sess.post.return_value.headers={'Location':'mock'}
    sess.put.return_value.json.return_value={'id':'demo'}
    sess.get.return_value.json.return_value={'items':[{'processingDetails':{'processingStatus':'succeeded'}}]}
    def render(cmd,log,progress):
        out=Path(cmd[cmd.index('--output')+1])
        size='320x180' if '16x9' in out.name else '180x320'
        n=int(out.name.split('-')[1])
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size='+size+':rate=10','-f','lavfi','-i',f'sine=frequency={220*n}','-t',str(10+n),'-c:v','libx264','-preset','ultrafast','-c:a','aac',out],check=True)
    d=m.validate(dict(mode='control',title='',bpm=160,style='Night Shift',grit=75,seed=510,length=30,scene='neon',publish=True,channel='test',count=3,limit=1,combine=True,aspect='both',delay=60,interval=180))
    j=dict(id='test',settings=d,music=[],videos=[])
    with patch.object(m,'auth',return_value=(sess,'test','Test')),patch.object(m.music,'render',return_value={'folder':'fake'}),patch.object(m,'Q',root),patch.object(m,'VIDEOS',root),patch.object(m,'render_clip',side_effect=render):
        m.run(j)
    assert j['status']=='Готово' and len(j['videos'])==2,j['status']
    assert len({t['title'] for t in j['tracks']})==3
    assert sess.put.call_count==2 and sess.post.call_count==4
    for v,shape in zip(j['videos'],[(1920,1080),(1080,1920)]):
        assert v['coverUploaded']
        assert Image.open(root/v['cover']).size==shape
        assert [x.split()[0] for x in v['chapters']]==['00:00','00:11','00:23']
        assert abs(m.production.seconds(root/v['file'])-36)<.2
        subprocess.run(['ffmpeg','-v','error','-xerror','-i',root/v['file'],'-f','null','-'],check=True)
    for call in sess.post.call_args_list[::2]:
        snippet=call.kwargs['json']['snippet']
        assert len(set(snippet['tags']))==snippet['description'].count('#')==15
        assert '00:23' in snippet['description']
    print('OK',j['videos'][0]['chapters'])
    # A missing second track must not leave a gap or change the following order.
    d=m.validate(dict(d,count=4))
    partial=dict(id='partial',settings=d,music=[],videos=[])
    def music(settings,progress,planned):
        if settings['seed']==511:raise ValueError('AudioGen · Ошибка транспорта Sound')
        return {'folder':'fake'}
    with patch.object(m,'auth',return_value=(sess,'test','Test')),patch.object(m.music,'render',side_effect=music),patch.object(m,'Q',root),patch.object(m,'VIDEOS',root),patch.object(m,'render_clip',side_effect=render):
        m.run(partial)
    assert partial['status'].startswith('Готово частично'),partial['status']
    assert partial['musicIndices']==[0,2,3] and len(partial['videos'])==2
    for v in partial['videos']:
        assert [x.split()[0] for x in v['chapters']]==['00:00','00:11','00:24']
        assert abs(m.production.seconds(root/v['file'])-38)<.2
    print('Partial compilation and chapter offsets OK')
