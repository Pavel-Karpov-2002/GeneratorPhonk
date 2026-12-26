import random, shutil, subprocess, time, json, sys, threading, wave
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

def generate(d,folder,progress):
    cli=shutil.which('codex.exe') or shutil.which('codex')
    if not cli: raise ValueError('AudioGen требует установленный Codex CLI и вход в ChatGPT')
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
        action="Use Sound generate_audio"
        if i:
            state=clips[-1].with_suffix('.dat')
            action=f"Use only Sound extend_audio with source_state {state}. Continue the same music seamlessly, keeping tempo and key. Do not start a new recording"
        ending="Finish cleanly." if i==len(parts)-1 else "Continue the groove through the boundary, no ending yet."
        prompt=f"""Use the audiogen generate-audio skill. {action}. Request exactly one instrumental clip with seconds={seconds} (new audio only), seed={int(d['seed'])+i}.
Caption: {STYLES[d['style']]}, {int(d['bpm'])} BPM in {key} minor. Huge smooth sliding 808 with saturated harmonics, punchy kick, fat dry snare, soft tight hats. No bells, cowbells, chimes, bright treble, high leads or vocals. Overall composition: {shape}. Change bass movement, melody and drum pocket. {ending}
The host handles all other sections and saves the original WAV and matching state via a private nonterminal pipe from Sound events. Do not write files, run shell or Node, print links, expose IDs or use other tools besides Sound and skill reading. Never generate a replacement. Poll pending results per skill. Reply only DONE or a short failure code."""
        label=f'AudioGen · {n} с · часть {i+1}/{len(parts)} ({seconds} с)'
        def update(stage,_):
            progress(stage,int(78*sum(parts[:i])/n) or None)
        try:
            clip=fetch(cli,helper,folder,prompt,update,label)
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

def fetch(cli,helper,folder,prompt,progress,label):
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
    progress(label+' · запуск',None)
    links={}
    trace=Trace()
    with subprocess.Popen([cli,'exec','--ephemeral','--json','--skip-git-repo-check','-s','read-only','-'],
            cwd=folder,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=flags) as proc:
        start=time.monotonic()
        def timeout():
            trace.reason='Истекло время ожидания Codex'
            proc.kill()
        timer=threading.Timer(1200,timeout)
        timer.start()
        stopped=threading.Event()
        phase=['запуск']
        def heartbeat():
            while not stopped.wait(5):
                progress(label+f' · {phase[0]} · {int(time.monotonic()-start)} с',None)
        ticker=threading.Thread(target=heartbeat,daemon=True)
        ticker.start()
        try:
            proc.stdin.write(prompt.encode())
            proc.stdin.close()
            for raw in proc.stdout:
                try:event=json.loads(raw)
                except (ValueError,UnicodeError):continue
                stage=trace.observe(event,links)
                if stage:phase[0]=stage
                if stage:progress(label+f' · {stage} · {int(time.monotonic()-start)} с',None)
        finally:
            timer.cancel()
            stopped.set()
            ticker.join()
    wav=links.get('audio/wav')
    if not wav:raise ValueError(trace.failure(proc.returncode))
    progress(label+' · сохранение',None)
    for link in links.values():
        r=subprocess.run([sys.executable,'-I',helper],cwd=folder,input=json.dumps(link).encode(),
                         capture_output=True,timeout=100,creationflags=flags)
        if r.returncode:raise ValueError('Не удалось сохранить результат AudioGen. Проверьте историю Sound.')
    path=folder/wav['name']
    if not path.with_suffix('.dat').exists():raise ValueError('WAV сохранён без файла продолжения AudioGen')
    return path

class Trace:
    """Expose only fixed status strings. Never persist raw events or signed links."""
    def __init__(self):
        self.called=False
        self.reason=''
        self.failed=False

    def observe(self,event,links):
        item=event.get('item') or {}
        tool=(item.get('tool') or '').split('.')[-1].split('__')[-1]
        sound=tool in ('generate_audio','get_audio_result','extend_audio')
        if sound:
            self.called=True
            result=item.get('result') or {}
            for block in result.get('content',[]):
                if block.get('type')=='resource_link' and block.get('mimeType') in ('audio/wav','application/octet-stream'):
                    links.setdefault(block['mimeType'],block)
            self.failed |= item.get('status')=='failed' or bool(item.get('error'))
        if sound or event.get('type') in ('error','turn.failed') or item.get('type')=='agent_message':
            blocks=(item.get('result') or {}).get('content',[])
            evidence=json.dumps([event.get('message'),event.get('error'),item.get('error'),item.get('text'),
                                 [b.get('text') for b in blocks if b.get('type')=='text']],ensure_ascii=False).lower()
            for code,message in (
                ('resource_exhausted','Sound занят или достигнут лимит'),
                ('rate_limit','Достигнут лимит запросов'),
                ('usage limit','Исчерпан лимит Codex'),
                ('unauthorized','Ошибка авторизации'),
                ('authentication_failed','Ошибка авторизации'),
                ('duration_exceeded','Sound отклонил длительность'),
                ('moderation_blocked','Sound заблокировал фрагмент'),
                ('invalid_source_state','Sound не принял файл продолжения'),
                ('unconfirmed','Запуск не подтверждён Sound'),
                ('unknown tool','Инструмент Sound недоступен'),
                ('sandbox','Ошибка среды выполнения Codex'),
                ('pending','Sound ещё не подтвердил готовность')):
                if code in evidence:
                    self.reason=message
                    break
        if sound:return 'проверка результата' if tool=='get_audio_result' else 'запрос Sound'
        if event.get('type')=='turn.started':return 'Codex подключён'

    def failure(self,code):
        if self.reason:return self.reason
        if not self.called:
            return f'Codex завершился без вызова Sound (код {code})'
        if self.failed:return 'Ошибка вызова Sound'
        return 'Sound не вернул WAV. Статус записи не подтверждён'
