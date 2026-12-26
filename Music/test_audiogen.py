"""Offline regression for multi-part Sound requests and response diagnostics."""
import re,tempfile,wave
from pathlib import Path
from unittest.mock import patch
import audiogen_bridge as bridge

def run():
    for n in range(13,346):
        parts=bridge.split_duration(n)
        assert sum(parts)==n and max(parts)<=180
        assert all(a+b<=180 for a,b in zip(parts,parts[1:]))
    for n in [201,205,184,195,206]:
        with tempfile.TemporaryDirectory() as td:
            prompts=[]
            def fake(cli,helper,folder,prompt,progress,label):
                assert f'{n} seconds' not in prompt
                i=len(prompts)
                assert ('extend_audio' if i else 'generate_audio') in prompt
                if i:assert str(folder/f'{i-1}.dat') in prompt
                prompts.append(prompt)
                duration=int(re.search(r'seconds=(\d+)',prompt)[1])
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
    trace=bridge.Trace()
    assert 'без вызова' in trace.failure(0)
    trace.observe({'item':{'tool':'sound.generate_audio','error':'resource_exhausted'}},{})
    assert 'лимит' in trace.failure(0)
    links={}
    trace.observe({'item':{'tool':'sound.get_audio_result','result':{'content':[{'type':'resource_link','mimeType':'audio/wav'}]}}},links)
    assert 'audio/wav' in links

if __name__=='__main__':run()
