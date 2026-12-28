"""Offline regression for multi-part Sound requests and response diagnostics."""
import tempfile,wave
import sound_client
from unittest.mock import Mock
import json
from pathlib import Path
from unittest.mock import patch
import audiogen_bridge as bridge

def run():
    with tempfile.TemporaryDirectory() as td, patch.dict(bridge.os.environ, CODEX_EXE=''), \
            patch.object(bridge.shutil,'which',return_value=None), \
            patch.object(bridge.subprocess,'run') as lookup:
        package=Path(td).resolve()/'OpenAI.Codex example'
        cli=package/'app/resources/codex.exe'
        cli.parent.mkdir(parents=True)
        cli.touch()
        bridge.os.environ['CODEX_EXE']=str(cli)
        assert bridge.find_codex()==str(cli)
        lookup.assert_not_called()
        if bridge.os.name=='nt':
            bridge.os.environ['CODEX_EXE']=''
            lookup.return_value.stdout=f'{package}\r\n'.encode()
            assert bridge.find_codex()==str(cli)
            cli.unlink()
            assert bridge.find_codex() is None
    for n in range(13,346):
        parts=bridge.split_duration(n)
        assert sum(parts)==n and max(parts)<=180
        assert all(a+b<=180 for a,b in zip(parts,parts[1:]))
    for n in [192,201,205,184,195,206]:
        with tempfile.TemporaryDirectory() as td:
            prompts=[]
            def fake(cli,helper,folder,tool,args,progress,label):
                i=len(prompts)
                assert tool==('extend_audio' if i else 'generate_audio')
                if i:assert str((folder/f'{i-1}.dat').resolve())==args['source_state']
                else:assert 'source_state' not in args
                prompts.append(args)
                duration=args['seconds']
                clip=folder/f'{i}.wav'
                clip.with_suffix('.dat').touch()
                with wave.open(str(clip),'wb') as w:
                    w.setparams((1,2,8000,0,'NONE','not compressed'))
                    w.writeframes(bytes([i,0])*duration*8000)
                return clip
            with patch.object(bridge,'fetch',fake),patch.object(bridge.shutil,'which',return_value='codex'),patch.object(Path,'glob',return_value=[Path(__file__)]):
                src=bridge.generate(dict(length=n,seed=646542,style='Night Shift',bpm=160),Path(td),lambda *_:None)
            with wave.open(str(src),'rb') as w:
                assert w.getnframes()==n*8000
                for i,duration in enumerate(bridge.split_duration(n)):
                    assert w.readframes(duration*8000)==bytes([i,0])*duration*8000
            print(n,bridge.split_duration(n),'OK')
    with tempfile.TemporaryDirectory() as td:
        folder=Path(td)
        host=sound_client.Continuation('codex',folder)
        host.proc=Mock()
        host.proc.stdout=[json.dumps({'item':{'tool':'sound.extend_audio','status':'completed','result':{
            'content':[dict(type='resource_link',mimeType=m) for m in ['audio/wav','application/octet-stream']]}}})]
        args=dict(seed=42,seconds=64,source_state=str(folder/'clip.dat'))
        assert len(host.extend(args))==2
        assert json.loads(host.proc.stdin.write.call_args.args[0].splitlines()[-1])==args
        client=Mock()
        pending={'content':[{'type':'text','text':'pending wait 5 seconds audiogen_test'}]}
        ready={'content':[{'type':'resource_link','mimeType':m} for m in ['audio/wav','application/octet-stream']]}
        client.call.side_effect=[pending,ready]
        with patch.object(sound_client.time,'sleep') as sleep:
            result=sound_client.receive(client,'generate_audio',dict(seed=42),folder,lambda *_:None)
            assert len(result)==2 and client.call.call_count==2
            sleep.assert_called_once_with(5)
            client.call.assert_called_with('get_audio_result',task_id='audiogen_test')
        client.reset_mock()
        client.call.side_effect=[dict(isError=True,content=[dict(type='text',text='resource_exhausted')])]
        try:sound_client.receive(client,'generate_audio',dict(seed=43),folder,lambda *_:None)
        except ValueError as exc:assert 'лимит' in str(exc)
        else:raise AssertionError('Expected Sound error')
        assert client.call.call_count==1
        client.reset_mock()
        client.call.side_effect=[dict(content=[dict(type='text',text='Sound blocked this clip.\nTask ID: audiogen_test')])]
        try:sound_client.receive(client,'generate_audio',dict(seed=44),folder,lambda *_:None)
        except ValueError as exc:assert str(exc)==sound_client.BLOCKED
        else:raise AssertionError('Expected blocked clip')
        assert client.call.call_count==1

if __name__=='__main__':run()
