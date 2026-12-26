import panel as m
from unittest.mock import Mock,patch
from pathlib import Path
import tempfile
with tempfile.TemporaryDirectory() as td:
    path=Path(td)
    sess=Mock()
    sess.post.return_value.headers={'Location':'mock'}
    sess.put.return_value.json.return_value={'id':'demo'}
    reads=[]
    def receive(url,data,**kwargs):
        while data.read(2): reads.append(data.f.tell())
        return sess.put.return_value
    sess.put.side_effect=receive
    def fake(cmd,**kw):
        Path(cmd[cmd.index('--output')+1]).write_bytes(b'test')
    d=dict(mode='control',title='Midnight Run',bpm=160,style='Night Shift',grit=75,seed=510,length=30,scene='neon')
    d.update(publish=True,channel='test',count=2,limit=3,aspect='both',delay=60,interval=180,category='10',tags='phonk, synth',description='Test {title}')
    j=dict(id='test',settings=m.validate(d),music=[],videos=[])
    with patch.object(m.production,'cover',return_value='mock.jpg'),patch.object(m.production,'thumbnail'),patch.object(m,'duration',side_effect=[26,34]),patch.object(m,'auth',return_value=(sess,'test','Test')),patch.object(m.music,'render',return_value={'folder':'fake'}) as render,patch.object(m,'Q',path),patch.object(m,'VIDEOS',path),patch.object(m,'render_clip',side_effect=lambda cmd,log,progress: fake(cmd)):
        m.run(j)
    assert j['status']=='Готово' and len(j['music'])==2 and len(j['videos'])==3,j
    assert j['durations']==[26,34]
    assert [call.kwargs['planned'] for call in render.call_args_list]==[26,34]
    assert all(call.args[0]['engine']=='audiogen' for call in render.call_args_list)
    stats=[r.kwargs['json']['status'] for r in sess.post.call_args_list]
    assert all(v['privacyStatus']=='private' for v in stats)
    times=[m.dt.datetime.fromisoformat(v['publishAt']) for v in stats]
    assert times[1]-times[0]==m.dt.timedelta(minutes=180)
    assert times[0]>m.dt.datetime.now(m.dt.timezone.utc)+m.dt.timedelta(minutes=59)
    assert j['progress']['overall']==100 and reads==[2,4]*3
    assert sess.post.call_args.kwargs['json']['snippet']['tags'][:2]==['phonk','synth']
    assert sess.post.call_args.kwargs['json']['snippet']['description'].startswith('Test ')
    print('OK',times)
