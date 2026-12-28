import os, random, shutil, subprocess, json, sys, wave
from sound_client import request_clip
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

def split_duration(seconds):
    # Keep every reference + continuation within Sound's 180 second limit.
    count=1 if seconds<=180 else (seconds+89)//90
    size,extra=divmod(seconds,count)
    return [size+int(i<extra) for i in range(count)]

def find_codex():
    """Desktop and Start.bat do not necessarily inherit the same PATH."""
    explicit=os.environ.get('CODEX_EXE')
    if explicit and Path(explicit).is_file():return str(Path(explicit).resolve())
    cli=shutil.which('codex.exe') or shutil.which('codex')
    if cli or os.name!='nt':return cli
    shell=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    script=("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
            "Get-AppxPackage -Name OpenAI.Codex | Select-Object -ExpandProperty InstallLocation")
    try:
        proc=subprocess.run([str(shell),'-NoProfile','-NonInteractive','-Command',script],
                            capture_output=True,timeout=15,creationflags=subprocess.CREATE_NO_WINDOW)
        for directory in proc.stdout.decode('utf-8-sig',errors='replace').splitlines():
            candidate=Path(directory.strip())/'app/resources/codex.exe'
            if candidate.is_absolute() and candidate.is_file():return str(candidate)
    except (OSError,subprocess.TimeoutExpired):pass
    return None

def generate(d,folder,progress):
    cli=find_codex()
    if not cli:raise ValueError('Не найден Codex CLI. Укажите полный путь к codex.exe в CODEX_EXE. Запрос не отправлен.')
    rng=random.Random(int(d['seed']))
    n=d['length']
    parts=split_duration(n)
    key=rng.choice(['F','G','C','D','E','A','Bb'])
    shape=rng.choice(['bass first, then a delayed hook and a double-time finale','cold open on the hook, stripped breakdown, then a new counter riff','sparse atmospheric opening, explosive drop, half-time bridge, transformed reprise','stuttering drum pickup, call and response, sudden silence and a final heavy drop'])
    helpers=sorted((Path.home()/".codex/plugins/cache/openai-curated-remote/audiogen").glob("*/skills/generate-audio/scripts/save_track.py"),key=lambda p:p.stat().st_mtime)
    if not helpers:raise ValueError("Установите плагин AudioGen в Codex")
    helper=helpers[-1]
    clips=[]
    for i,seconds in enumerate(parts):
        if hasattr(progress,'check'):progress.check()
        tool='extend_audio' if i else 'generate_audio'
        ending="Finish cleanly." if i==len(parts)-1 else "Continue the groove through the boundary, no ending yet."
        direction="Continue the previous music seamlessly. Develop a contrasting breakdown and a fresh bass pattern." if i else "Open with a distinctive muted riff."
        if i and i==len(parts)-1:direction="Continue seamlessly, bring back the original hook with an intense new drum variation and a final drop."
        caption=f"Instrumental {STYLES[d['style']]}, {int(d['bpm'])} BPM in {key} minor. Huge smooth sliding 808 with saturated harmonics, punchy kick, fat dry snare, soft tight hats. No bells, cowbells, chimes, bright treble, high leads or vocals. Overall composition: {shape}. {direction} {ending}"
        if d.get('subMode')=='constant':
            caption+=' Keep a sustained deep 35-55 Hz sub bass line flowing from the very first beat through the intro, breaks, transitions and outro. Legato 808 slides, no bass dropouts or silent cuts.'
        args=dict(caption=dict(description=caption),seconds=seconds,seed=int(d['seed'])+i)
        if i:args['source_state']=str(clips[-1].with_suffix('.dat').resolve())
        label=f'AudioGen · {n} с · часть {i+1}/{len(parts)} ({seconds} с)'
        def update(stage,_):
            progress(stage,int(78*sum(parts[:i])/n) or None)
        try:
            clip=fetch(cli,helper,folder,tool,args,update,label)
            with wave.open(str(clip),'rb') as src:
                if abs(src.getnframes()/src.getframerate()-seconds)>.1:
                    raise ValueError('Длина WAV не соответствует запросу')
        except (wave.Error,EOFError) as exc:
            raise ValueError(f'{label} · повреждённый или неподдерживаемый WAV') from exc
        except ValueError as exc:
            raise ValueError(f'{label} · {exc}') from exc
        clips.append(clip)
        progress(label+' · готово',int(78*sum(parts[:i+1])/n))
    if len(clips)==1:return clips[0]
    joined=folder/'Full.wav'
    with wave.open(str(joined),'wb') as out:
        for i,clip in enumerate(clips):
            with wave.open(str(clip),'rb') as src:
                if not i:out.setparams(src.getparams())
                if out.getparams()[:3]!=src.getparams()[:3]:raise ValueError('Разный формат частей AudioGen')
                out.writeframes(src.readframes(src.getnframes()))
    return joined

def fetch(cli,helper,folder,tool,args,progress,label):
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
    progress(label+' · запуск',None)
    links=request_clip(cli,folder,tool,args,progress,label)
    wav=links.get('audio/wav')
    progress(label+' · сохранение',None)
    for link in links.values():
        r=subprocess.run([sys.executable,'-I',helper],cwd=folder,input=json.dumps(link).encode(),
                         capture_output=True,timeout=100,creationflags=flags)
        if r.returncode:raise ValueError('Не удалось сохранить результат AudioGen. Проверьте историю Sound.')
    if not wav:raise ValueError('Sound не вернул WAV')
    path=folder/wav['name']
    if not path.with_suffix('.dat').exists():raise ValueError('WAV сохранён без файла продолжения AudioGen')
    return path
