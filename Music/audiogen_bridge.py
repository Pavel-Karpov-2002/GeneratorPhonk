import random, shutil, subprocess, time, json, sys, threading
from pathlib import Path

STYLES={
 'Night Shift':'cinematic night drive drift phonk, Memphis sampler grit, a muted low-mid synth hook and wide shadowy pads',
 'Brazilian Funk':'Brazilian phonk, baile funk tamborzao, bouncing syncopated sub and dry hand percussion',
 'Melodic Phonk':'melodic atmospheric phonk, warm minor keys, washed-out guitar and wistful low strings',
 'Dark':'ominous industrial phonk, detuned low brass swells and gritty broken drums',
 'Classic':'old school Memphis phonk, dusty sampled chords and swung trap drums'}
def duration(n):
    n=int(n)
    if not 15<=n<=300: raise ValueError('Длина от 15 до 300 с')
    delta=n*15//100
    return n+random.SystemRandom().randint(-delta,delta)

def generate(d,folder,progress):
    cli=shutil.which('codex.exe') or shutil.which('codex')
    if not cli: raise ValueError('AudioGen требует установленный Codex CLI и вход в ChatGPT')
    rng=random.Random(int(d['seed']))
    n=d['length']
    parts=[n] if n<=180 else [90]*( (n-1)//90 )+[(n-1)%90+1]
    if len(parts)>1 and parts[-1]<30:
        parts[-2]-=30
        parts[-1]+=30
    key=rng.choice(['F','G','C','D','E','A','Bb'])
    shape=rng.choice(['bass first, then a delayed hook and a double-time finale','cold open on the hook, stripped breakdown, then a new counter riff','sparse atmospheric opening, explosive drop, half-time bridge, transformed reprise','stuttering drum pickup, call and response, sudden silence and a final heavy drop'])
    helpers=sorted((Path.home()/".codex/plugins/cache/openai-curated-remote/audiogen").glob("*/skills/generate-audio/scripts/save_track.py"),key=lambda p:p.stat().st_mtime)
    if not helpers:raise ValueError("Установите плагин AudioGen в Codex")
    helper=helpers[-1]
    clips=[]
    for i,seconds in enumerate(parts):
        action="Use generate_audio for" if not i else f"Use extend_audio with source_state {clips[-1].with_suffix('.dat')} to continue for"
        ending="Finish cleanly." if i==len(parts)-1 else "Continue the groove through the boundary, no ending yet."
        prompt=f"""Use the audiogen generate-audio skill and Sound only. Create an original instrumental track of exactly {n} seconds. Seed {int(d['seed'])}. {STYLES[d['style']]}, {int(d['bpm'])} BPM in {key} minor. Huge smooth sliding 808 with saturated harmonics, punchy kick, fat dry snare, soft tight hats. No bells, cowbells, chimes, bright treble, high leads or vocals. Compose evolving sections: {shape}. Change bass movement, melody and drum pocket.
This is part {i+1} of {len(parts)}. {action} exactly {seconds} new seconds. {ending}
The host saves both original files via a private nonterminal pipe from Sound events. Do not write files, run shell or Node, print links, expose IDs or use other tools besides Sound and skill reading. Never generate a replacement. Poll pending results per skill. Reply only DONE or FAILED."""
        clip=fetch(cli,helper,folder,prompt,progress,f'AudioGen · {n} с · часть {i+1}/{len(parts)}')
        clips.append(clip)
    if len(clips)==1:return clips[0]
    import wave
    joined=folder/'Full.wav'
    with wave.open(str(joined),'wb') as out:
        for i,clip in enumerate(clips):
            with wave.open(str(clip),'rb') as src:
                if not i:out.setparams(src.getparams())
                if out.getparams()[:3]!=src.getparams()[:3]:raise ValueError('Разный формат частей AudioGen')
                out.writeframes(src.readframes(src.getnframes()))
    return joined

def fetch(cli,helper,folder,prompt,progress,label):
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
    progress(label+' · запуск',None)
    links={}
    with subprocess.Popen([cli,'exec','--ephemeral','--json','--skip-git-repo-check','-s','read-only','-'],
            cwd=folder,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=flags) as proc:
        start=time.monotonic()
        timer=threading.Timer(1200,proc.kill)
        timer.start()
        try:
            proc.stdin.write(prompt.encode())
            proc.stdin.close()
            for raw in proc.stdout:
                event=json.loads(raw)
                item=event.get('item',{})
                if item.get('tool') not in ('sound.generate_audio','sound.get_audio_result','sound.extend_audio'):continue
                progress(label+f' · ожидание {int(time.monotonic()-start)} с',None)
                for link in (item.get('result') or {}).get('content',[]):
                    if link.get('type')=='resource_link':
                        links.setdefault(link['mimeType'],link)
        finally:
            timer.cancel()
    wav=links.get('audio/wav')
    if not wav:raise ValueError('Нет WAV от AudioGen. Проверьте историю Sound, авторизацию Codex и лимиты.')
    progress(label+' · сохранение',None)
    for link in links.values():
        r=subprocess.run([sys.executable,'-I',helper],cwd=folder,input=json.dumps(link).encode(),
                         capture_output=True,timeout=100,creationflags=flags)
        if r.returncode:raise ValueError('Не удалось сохранить результат AudioGen. Проверьте историю Sound.')
    path=folder/wav['name']
    if not path.with_suffix('.dat').exists():raise ValueError('WAV сохранён без файла продолжения AudioGen')
    return path
