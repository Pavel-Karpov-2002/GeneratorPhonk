import json, re, subprocess, uuid
from pathlib import Path
import numpy as np
from scipy import signal
from scipy.io import wavfile

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'Exports'
OUT.mkdir(exist_ok=True)
SR=44100
SPEED={'Original':1,'Slowed':.85,'Super Slowed':.72,'Sped Up':1.16}
def ff(*args):
    p=subprocess.run(['ffmpeg','-nostdin','-hide_banner',*map(str,args)],capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if p.returncode: raise ValueError('FFmpeg не смог обработать аудио. Проверьте файл и место на диске.')
    return p

def synth(d,folder,progress):
    rng=np.random.default_rng(d['seed'])
    style=d.get('style','Classic')
    brazil=style=='Brazilian Funk'
    night=style=='Night Shift'
    step=15/d['bpm']
    n=SR*d['length']
    tracks=np.zeros((4,n),np.float32)
    if style=='Melodic Phonk':
        from melodic import arrange
        arrange(d,tracks,SR,progress)
        return mix_stems(d,tracks,folder,progress)
    drums,bass,melody,fx=tracks
    grit=d['grit']/100
    def add(track,start,sound,vol=1):
        i=round(start*SR)
        if i<n: track[i:i+len(sound)]+=sound[:n-i]*vol
    def time(s): return np.arange(round(SR*s))/SR
    def tone(cycles): return np.sin(2*np.pi*cycles)
    t=time(.38)
    kick=np.tanh(1.7*tone(51*t+6*(1-np.exp(-36*t)))*np.exp(-13*t))
    noise=rng.normal(size=len(t))
    clap=(signal.sosfilt(signal.butter(2,1100,'high',fs=SR,output='sos'),noise)*.44+.42*tone(191*t))*np.exp(-20*t)
    hat=np.diff(noise,prepend=0)*np.exp(-85*t)*.116
    def low(note):
        hz=freq(note+12)
        while hz>285:hz*=.5
        return hz
    def warm(hz,span,weight=.25):
        u=time(span)
        phase=hz*u+.018*tone(3.2*u)
        sound=.7*tone(phase)+.28*tone(phase*.994)+weight*tone(phase*2)
        return sound*np.minimum(1,u/.035)*np.minimum(1,(span-u)/.085)*np.exp(-2.6*u)
    key=rng.choice([36,38,40,41,43])
    freq=lambda note:440*2**((key+note-69)/12)
    scale=[0,3,5,7,10,12,15,14]
    motif=rng.choice(scale,8)
    motif[0]=12
    pattern=rng.choice([[0,3,6,8,11,14],[0,2,5,7,10,12],[0,3,5,8,10,13]])
    if night:
        pattern=[0,3,5,8,11,14]
        motif=np.array([12,7,10,7,3,5,3,0])+rng.choice([0,3,5])
        motif[[1,4]]=rng.choice([3,5,7,10],2)
        key=41
    if style=='Dark':
        motif=rng.choice([0,1,3,5,7,8],8)
        pattern=[0,3,6,9,12,15]
    from structure import plan
    song=plan(d)
    bars=len(song.bars)
    step=song.seconds/16
    # Phrase bank: tonic / answer / break / rebuilt hook / turnaround.
    patterns=[pattern,[0,2,6,9,10,13],[0,3,4,7,10,12],[0,1,4,6,9,14],[0,4,5,8,12,15]]
    # Generate a distinct melodic and rhythmic vocabulary for each seed.
    scale=np.array([0,2,3,5,7,8,10,12,14,15] if style!='Dark' else [0,1,3,5,7,8,10,12,13,15])
    key=int(rng.integers(36,44))
    degrees=[int(rng.integers(2,8))]
    for j in range(7):
        degrees.append(int(np.clip(degrees[-1]+rng.choice([-3,-2,-1,1,2,3]),0,len(scale)-1)))
    original=scale[degrees]
    hooks=[original,np.roll(original,2),scale[rng.integers(1,10,8)],original[::-1],scale[9-np.array(degrees)]]
    rng.shuffle(patterns)
    progressions=rng.permutation([[0,-2,-4,-5],[0,3,-2,-4],[-5,-4,0,-2],[0,-5,3,-2],[0,0,-5,-2],[0,3,-5,-4]])
    groove=int(rng.integers(4))
    swing=float(rng.uniform(.02,.16))
    timbre=float(rng.uniform(.32,.49))
    def subnote(note,span,slide=0):
        u=time(span)
        hz=freq(note)
        while hz>71: hz*=.5
        while hz<36: hz*=2
        # The pitch transient sits above the sustained fundamental.
        phase=hz*u+.3*(1-np.exp(-43*u))+slide*hz*.14*np.maximum(u-.64*span,0)**2/span
        sub=tone(phase)
        upper=.23*tone(2*phase)+.16*tone(3*phase)+.07*tone(4*phase)
        env=np.minimum(1,(span-u)*52)*(1-np.exp(-37*u))*np.exp(-.55*u)
        return (.88*sub+.38*np.tanh((1+grit*3)*upper))*env
    def reed(hz,seconds,bright):
        u=time(seconds)
        phase=hz*u+.016*tone(5*u)
        x=sum((tone(phase*k)+.52*tone(phase*k*1.006))*(timbre if bright else timbre*.78)**(k-1)/k**.48 for k in range(1,5))
        return np.tanh(x)*np.minimum(1,u*32)*np.minimum(1,(seconds-u)*27)*np.exp(-1.35*u)
    def vowel(hz,seconds,high):
        u=time(seconds)
        phase=hz*(u+.0016*(1-np.exp(-65*u)))
        peaks=(310,570) if high else (230,440)
        x=sum(tone(phase*k)*sum(np.exp(-((hz*k-f)/130)**2) for f in peaks) for k in range(1,6))
        return np.tanh(x)*np.minimum(1,u*32)*np.minimum(1,(seconds-u)*28)*np.exp(-2*u)
    intro=min(int(rng.integers(1,4)),max(1,bars//6))
    changes=int(rng.integers(1,5))
    if brazil:
        from brazil import Groove
        beat=Groove(d['seed'],d.get('rhythm','auto'))
        kick,clap,hat,drum,rim=beat.kit(SR)
        intro=min(beat.intro,bars//5)
        swing=beat.swing
    for bar in range(bars):
        progress('Синтез • такт '+str(bar+1)+' из '+str(bars),int(35*bar/bars))
        b=song.bars[bar]
        pos=b.pos
        part=b.local
        section=b.section
        brk=b.kind in ('air','break','build')
        drop=not brk
        if brazil:
            kicks,claps,hats,percussion,subs,stabs=beat.bar(bar)
            if b.kind=='half':
                kicks,claps,subs=[0,7,10],[8],[0,9]
                hats=hats[::2]
            elif b.kind=='drive':
                kicks,claps=[0,4,8,12],[4,12]
            elif b.kind=='triple':
                kicks,claps,subs=[0,8],[16/3,32/3],[0,32/3]
            elif b.kind=='triplet':
                kicks,claps,subs=[0,16/3,40/3],[8],[0,8]
                hats=[k*16/6 for k in range(6)]
            elif brk:
                kicks,claps,hats,percussion=[],[],[],[]
                if b.kind=='build': hats=[0,4,8,10,12,13,14,15]
        phrase=(section+section//5+changes*(section//3))%5
        motif=hooks[phrase]
        pattern=patterns[(phrase+int(bar%4==3))%5]
        root=b.root
        if b.kind in ('half','air'): pattern=pattern[::2]
        if b.kind=='break':pattern=[]
        if b.kind=='triplet':pattern=[0,16/3,8,40/3]
        if b.kind=='triple':pattern=[0,16/3,32/3]
        if not drop and not brazil:
            add(bass,pos,subnote(root,step*10),.57 if brk else .75)
            if bar%2==0:add(bass,pos+12*step,subnote(root-2,step*4,1),.47)
        if section%4==3 and b.kind in ("sync","drive"):
            pattern=sorted([0]+list(rng.choice(range(2,16),5,replace=False)))
        if section%5==4: motif=np.roll(motif,bar%4)
        if bar%4==3: motif=np.roll(motif,1)
        transition=b.start
        if brazil and transition:
            transition=False
            effect=(section+beat.shift+groove)%4
            if effect==0 and pos>0:
                u=time(4*step)
                add(fx,pos-4*step,rng.normal(size=len(u))*(u/u[-1])**3,.067)
            elif effect==1:
                add(fx,pos,drum,.26)
            elif effect==2:
                u=time(5*step)
                add(fx,pos,tone(140*u+18*(1-np.exp(-19*u)))*np.exp(-7*u),.18)
            elif pos>0:
                for j in range(5):add(drums,pos-(5-j)*step/2,drum,.08+.06*j)
        if transition:
            s=min(pos,step*8)
            u=time(s)
            if len(u): add(fx,pos-s,signal.lfilter([.15],[1,-.85],rng.normal(size=len(u)))*(u/s)**3,.42)
            u=time(1.7)
            add(fx,pos,rng.normal(size=len(u))*np.exp(-4*u),.068)
        if brazil:
            # Offbeat accordion-like triads and a pitched synthetic call/response.
            chord=(0,3 if root in (0,-5) else 4,7)
            rhythm=[(k,min(end-k,beat.shift+1)) for k,end in zip(stabs,stabs[1:]+[16])]
            if b.kind=='air': rhythm=[(0,15)]
            if b.kind=='break':rhythm=[]
            if b.kind=='half':rhythm=[(0,7),(10,4)]
            if b.kind=='triplet':rhythm=[(0,5),(8,5)]
            for k,duration in rhythm:
                if beat.name in ('half','breaks') and section%2==0:
                    if k%2:continue
                    notes=[reed(low(root+pitch),step*duration*.92,False) for pitch in chord]
                elif beat.name in ('drive','mandela'):
                    u=time(step*duration)
                    notes=[warm(low(root+pitch),step*duration,.13) for pitch in chord]
                else:
                    notes=[reed(low(root+pitch),step*duration*.93,drop) for pitch in chord]
                add(melody,pos+(k+swing*(k%2))*step,sum(notes),.10 if drop else .115)
            for j,k in enumerate(pattern):
                if (section+groove)%4==2 and j%2:continue
                high=(bar//2+groove)%2
                lead=vowel(low(motif[j]+root),step*(1.55 if j%2 else 2.5),high)
                voice=(section+groove)%4
                if voice==1:lead=reed(low(motif[j]+root),step*1.65,True)
                if voice==2:lead=warm(low(motif[j]+root),step*2.7,.12)
                if voice==3:lead=warm(low(motif[j]+root)*.5,step*3.1,.38)
                add(melody,pos+k*step,lead,.25 if drop else .18)
                add(fx,pos+(k+3)*step,lead,.045)

        if drop and section%3==1:
            for j,k in enumerate([2,6,9,13]):
                add(fx,pos+k*step,reed(low(root+motif[5-j]),step*2,False),.105)
        if not brazil:
            for j,k in enumerate(pattern):
                if not drop and not night and j%2: continue
                pitch=motif[j]+root
                if bar%4==3 and j>=4: pitch=motif[j+2]+root
                hz=low(pitch)
                if style=='Dark': sound=warm(hz*.75,step*3.7,.36)
                elif night: sound=warm(hz,step*2.8,.16)
                else: sound=reed(hz,step*2.6,False)
                add(melody,pos+k*step,sound,.25 if j%2 else .32)
                add(fx,pos+(k+3)*step,sound,.041)
        if brazil:
            def at(k):
                return pos+step*(k+(swing if int(k)%2 else 0))
            if drop or b.kind=='build':
                for k in kicks:
                    if drop or k==0:add(drums,at(k),kick,.94 if drop else .64)
                for k in claps:add(drums,at(k),clap,.78 if drop else .42)
                for k in hats:add(drums,at(k),hat,rng.uniform(.38,.93))
            for idx,k in enumerate(percussion):
                add(drums,at(k),drum if (idx+bar)%3 else rim,.44 if drop else .24)
            if not drop:subs=[0] if b.kind!='break' else []
            for k,end in zip(subs,subs[1:]+[16]):
                note=root+(int(rng.choice([-5,3,7])) if k>=10 else 0)
                length=(at(end)-at(k))*(beat.gate if k else .97)
                add(bass,at(k),subnote(note,length,(-1)**bar if k>=10 else 0),.96 if drop else .68)
            continue
        if drop or b.kind=='build':
            for k in range(0,16,2):
                add(drums,pos+k*step,hat,rng.uniform(.36,.86))
                if rng.random()<.24+grit*.22: add(drums,pos+(k+1)*step,hat,.38)
            backbeat={'half':[8],'triplet':[8],'triple':[16/3,32/3],'sync':[5,12]}.get(b.kind,[4,12])
            for k in backbeat: add(drums,pos+k*step,clap,.75)
            if bar%4==3:
                for k in [13,14,15,15.5]:add(drums,pos+k*step,hat,.68)
        if drop:
            hits=[0,6,8,11,14] if bar%2 else [0,3,7,10]
            if part%8==7: hits=[0,6,9,10,12]
            if night and part%8!=7: hits=[0,4,8,12] if bar%2==0 else [0,4,7,10,12,15]
            if section%3==1: hits=[0,5,8,10,14]
            hits={'half':[0,7,10],'triplet':[0,16/3,40/3],'triple':[0,8],'drive':[0,4,8,12]}.get(b.kind,hits)
            if b.last and b.kind=='sync':hits=[0,3,6,8,10]
            for k,end in zip(hits,hits[1:]+[16]):
                add(drums,pos+k*step,kick,.91)
                u=time((end-k)*step)
                bass_note=root+(int(rng.choice([-5,3,7])) if k>=10 and bar%2 else 0)
                add(bass,pos+k*step,subnote(bass_note,(end-k)*step,(-1)**bar if k>=10 else 0),.96)
    return mix_stems(d,tracks,folder,progress)

def mix_stems(d,tracks,folder,progress):
    drums,bass,melody,fx=tracks
    n=len(bass)
    step=15/d['bpm']
    style=d.get('style','Classic')
    grit=d['grit']/100
    # Control harsh harmonics before saturation without filtering the 808.
    for stem,cutoff in ((melody,820),(fx,1550),(drums,7200)):
        stem[:]=signal.sosfilt(signal.butter(4,cutoff,fs=SR,output='sos'),stem)
    fade=np.linspace(1,0,SR*2)
    tracks[:,-len(fade):]*=fade
    if d.get('subMode')=='constant':
        from subbass import sustain
        sustain(bass,SR,d['bpm'])
    mix=np.zeros(n,np.float32)
    for x,name in zip(tracks,['Drums','808','Cowbell','FX']):
        progress('Сведение • '+('Мелодия' if name=='Cowbell' else name),35+['Drums','808','Cowbell','FX'].index(name)*2)
        wavfile.write(folder/('Melody.wav' if name=='Cowbell' else name+'.wav'),SR,(np.clip(x,-1,1)*32767).astype('int16'))
        if name!='808':mix+=x*d[name]/100
    mix=np.tanh(mix*(.85+grit*.75))*.72+bass*(d['808']/100)*1.13
    if np.max(abs(mix))<.001: raise ValueError('Поднимите громкость хотя бы одной партии.')
    path=folder/'Mix.wav'
    if style!='Classic':
        side=melody*(d['Cowbell']/100)*.18+fx*(d['FX']/100)*.32
        delay=int(step*3*SR)
        side[delay:]=side[:-delay].copy()
        side[:delay]=0
        side[-len(fade):]*=fade
        mix=np.column_stack((mix+side,mix-side))
    wavfile.write(path,SR,np.tanh(mix*.98).astype('float32'))
    return path

def analyze(path):
    x=np.frombuffer(ff('-v','error','-i',path,'-t',420,'-ac',1,'-ar',8000,'-f','f32le','-').stdout,dtype='<f4')
    if len(x)<16000 or np.max(abs(x))<.0001: raise ValueError('Нужно не менее двух секунд слышимого аудио.')
    wave=np.max(abs(x[:len(x)//600*600].reshape(600,-1)),axis=1)
    frames=np.lib.stride_tricks.sliding_window_view(x[:8000*45],512)[::40]
    spectrum=np.abs(np.fft.rfft(frames*np.hanning(512)))
    onset=np.maximum(0,np.diff(np.log1p(10*spectrum),axis=0)).sum(axis=1)
    onset-=onset.mean()
    ac=signal.correlate(onset,onset,method='fft')[len(onset)-1:]
    beat=63+np.argmax(ac[63:121])
    return dict(seconds=round(len(x)/8000,2),wave=np.round(wave/wave.max(),3).tolist(),tempo=round(12000/beat))

def render(d,progress=lambda *args:None,*,planned=None):
    from audiogen_bridge import duration, generate, STYLES
    d=d.copy()
    online=not d['source'] and d.get('engine')=='audiogen'
    if online and d['style'] not in STYLES: raise ValueError('Стиль AudioGen')
    for k,lo,hi in [('seed',0,999999),('bpm',60,190),('length',15,300),('grit',0,100),('target',-18,-9)]+[(s,0,140) for s in ['Drums','808','Cowbell','FX']]:
        if not lo<=int(d[k])<=hi: raise ValueError('Проверьте поле '+k)
        d[k]=int(d[k])
    if not d['source']:
        d['requestedLength']=d['length']
        d['length']=duration(d['length']) if planned is None else planned
    else: d['engine']='import'
    import release
    if not d.get('title','').strip():
        d['title']=release.title(uuid.uuid4().hex)
    title=re.sub(r'[^\w -]','',d['title'])[:45].strip() or 'Phonk'
    speed=SPEED[d['speed']]
    folder=OUT/(title+'-'+d['speed']+'-'+uuid.uuid4().hex[:8])
    folder.mkdir()
    if d['source']:
        src=ROOT/d['source']
        if src.resolve().parent!=ROOT or src.suffix.lower() not in ['.mp3','.wav','.flac']: raise ValueError('Выберите исходник из папки Music.')
    elif online:
        work=ROOT/'AudioGen'/folder.name.rsplit('-',1)[-1]
        work.mkdir(parents=True)
        src=generate(d,work,progress)
        if abs(analyze(src)['seconds']-d['length'])>.5:
            raise ValueError('Длина WAV отличается от задания. Исходник сохранён в Music/AudioGen.')
        if d.get('subMode')=='constant':
            from subbass import apply_file
            progress('Постоянный саб-бас',79)
            src=apply_file(src,work/'BassMix.wav',d['bpm'])
    else: src=synth(d,folder,progress)
    dest=folder/'Master.wav'
    chain=f'aresample=44100,asetrate={round(44100*speed)},aresample=44100,highpass=f=25,acompressor=threshold=0.28:ratio=2:attack=18:release=110'
    norm=f'loudnorm=I={d["target"]}:TP=-1.5:LRA=9:print_format=json'
    def run(filters,*out):
        log=ff('-i',src,'-vn','-af',filters,'-ar',44100,*out).stderr.decode(errors='replace')
        return json.loads(log[log.rfind('{'):log.rfind('}')+1])
    base=0 if d['source'] else 80 if online else 45
    def step(label,value):
        progress(label,base+int(value*(100-base)/100))
    step('Анализ громкости',1)
    m=run(chain+','+norm,'-f','null','-')
    if not np.isfinite(float(m['input_i'])): raise ValueError('Недостаточная громкость исходника.')
    opts=':linear=true:measured_I={input_i}:measured_LRA={input_lra}:measured_TP={input_tp}:measured_thresh={input_thresh}:offset={target_offset}'.format(**m)
    step('Мастеринг и запись WAV',36)
    result=run(chain+','+norm+opts,'-c:a','pcm_s24le',dest)
    step('Кодирование MP3',77)
    ff('-i',dest,'-codec:a','libmp3lame','-q:a',1,folder/'Master.mp3')
    step('Анализ BPM и формы волны',92)
    info=analyze(dest)
    if not d['source']: info['tempo']=round(d['bpm']*speed)
    data=dict(description=release.describe(d["title"],d),settings=d,melodyFile='Melody.wav',folder=folder.name,lufs=result['output_i'],peak=result['output_tp'])
    if not d['source'] and not online:
        from structure import plan
        song=plan(d)
        data['arrangement']=dict(form=song.name,meter=song.meter,sections=[dict(at=round(b.pos,3),kind=b.kind) for b in song.bars if b.start])
    (folder/'Project.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    progress('Готово',100)
    return data|info
