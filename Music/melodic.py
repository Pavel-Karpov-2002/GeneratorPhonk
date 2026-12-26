"""Original 75 BPM melodic phonk. No external samples."""
import numpy as np
from scipy import signal

def arrange(d,tracks,sr,progress):
    drums,bass,lead,air=tracks
    rng=np.random.default_rng(d['seed'])
    step=15/d['bpm']
    bars=int(np.ceil(d['length']/(16*step)))
    key=int(rng.choice([38,39,40,41,42,43]))
    def hz(n):return 440*2**((key+n-69)/12)
    def clock(length):return np.arange(int(sr*length))/sr
    def wave(x):return np.sin(2*np.pi*x)
    def put(track,start,x,amp):
        i=round(start*sr)
        if i<len(track):track[i:i+len(x)]+=amp*x[:len(track)-i]
    def env(t,attack,release):
        return np.minimum(1,t/attack)*np.minimum(1,(t[-1]-t)/release)
    scale=np.array([0,2,3,5,7,8,10,12,14,15])
    notes=rng.choice([2,4,5,6,7,8,9],6)
    notes[-1]=rng.choice([0,2,4])
    roots=rng.choice([[0,-4,-5,-2],[0,3,-2,-5],[0,-5,-4,-2],[0,0,-2,-4]])
    groove=rng.permutation([[0,6,9,14],[0,3,7,10],[0,5,8,13],[0,7,11,14]])
    t=clock(.5)
    noise=rng.normal(size=len(t))
    kick=np.tanh(2.4*wave(50*t+4.4*(1-np.exp(-43*t)))*np.exp(-13*t))
    snap=signal.sosfilt(signal.butter(2,[900,8400],fs=sr,btype='bandpass',output='sos'),noise)
    clap=.56*snap*sum(np.exp(-47*np.abs(t-i)) for i in [0,.013,.024])+.32*wave(187*t)*np.exp(-32*t)
    hat=np.diff(noise,prepend=0)*np.exp(-81*t)*.095
    from structure import plan
    song=plan(d)
    grids={
        'drive':([0,4,8,12],[4,12],[0,3,6,9,12,14],[0,6,8,14]),
        'triple':([0,5,8],[4,9],[0,4,7,10],[0,7]),
        'triplet':([0,3,5],[3],[0,2,3,5],[0,3]),
        'half':([0,7,11],[8],[1,7,12],[0,10]),
        'sync':([0,3,6,10,13],[5,11,15],[0,3,5,8,11,14],[0,5,10,13]),
        'build':([0,8],[4,12,14],[0,2,6,10,14],[0,8]),
        'break':([],[],[3,9],[]),
        'air':([],[],[0,6,10],[0])}
    triplets=song.meter=='6/8'
    slots=song.pulses*(3 if triplets else 4)
    tick=song.seconds/slots
    variant=int(rng.integers(0,4))
    for bar,b in enumerate(song.bars):
        pos=b.pos
        progress('Melodic Phonk • '+song.meter+' • '+b.kind,int(35*bar/len(song.bars)))
        kicks,snares,mel,subs=grids[b.kind]
        native={'triple':12,'triplet':6}.get(b.kind,16)
        def rescale(seq):return sorted({min(slots-1,round(k*slots/native)) for k in seq})
        kicks,snares,mel,subs=map(rescale,(kicks,snares,mel,subs))
        if b.local%2 and kicks:
            kicks=sorted(set(kicks+[int(rng.integers(1,slots))]))
        if b.local%3==1:mel=sorted({(k+1)%slots for k in mel})
        root=b.root
        if b.kind in ('air','break','half') or (bar+variant)%3==0:
            t=clock(song.seconds*1.14)
            pad=sum(wave(hz(root+12+n)*t+.019*wave(4.2*t)) for n in (0,3,7))
            put(air,pos,pad*env(t,.22,.35),.069)
        for j,k in enumerate(mel):
            note=scale[notes[(j+b.local+2*b.section)%6]]
            f=hz(12+note+root)
            while f>265:f*=.5
            t=clock(tick*min(8,1.35*((mel+[slots])[j+1]-k)))
            phase=f*t+.018*wave(3.6*t)
            colour=(variant+b.section)%4
            x=wave(phase)+(.12+.065*colour)*wave(phase*2)
            if colour==0:x=.71*wave(phase*.5)+.42*x
            if colour==1:x=np.tanh(x*1.45)
            if colour==2:x*=.72+.28*wave(4*t)
            x*=np.exp(-(1.3+colour)*t)*env(t,.025 if b.kind!='air' else .075,.08)
            put(lead,pos+k*tick,x,.245)
            put(air,pos+(k+2.5)*tick,x,.061)
        if b.last and b.kind in ('build','break','air'):
            t=clock(song.seconds*.42)
            swell=signal.sosfilt(signal.butter(2,1800,fs=sr,output='sos'),rng.normal(size=len(t)))
            put(air,pos+song.seconds*.58,swell*(t/t[-1])**3,.16)
        for k in snares:
            put(drums,pos+k*tick,clap,.74)
            put(drums,pos+(k+.14)*tick,clap,.19)
        if kicks:
            for k in range(slots):
                if k%2 and rng.random()<.54:continue
                put(drums,pos+k*tick,hat,.68 if k%2==0 else .35)
            if b.last:
                for k in [slots-2,slots-1.5,slots-1,slots-.5]:put(drums,pos+k*tick,hat,.63)
        for k in kicks:put(drums,pos+k*tick,kick,.98)
        for k,stop in zip(subs,subs[1:]+[slots]):
            t=clock((stop-k)*tick*(.86 if b.kind=='sync' else .99))
            f=hz(root+(int(rng.choice([-5,3,7])) if k and b.last else 0))
            while f>68:f*=.5
            while f<34:f*=2
            phase=f*t+.36*(1-np.exp(-43*t))
            if k>slots/2:phase+=.12*f*t*t/t[-1]*(-1)**bar
            sub=wave(phase)+.17*wave(2*phase)+.12*wave(3*phase)
            put(bass,pos+k*tick,sub*env(t,.035,.026)*np.exp(-.4*t),.96 if kicks else .52)
        if b.kind in ('sync','half','triplet'):
            for k in mel[1::2]:
                t=clock(tick*1.5)
                phase=hz(root+12)*t*(1-.09*t)
                voice=sum(wave(n*phase)*np.exp(-((n-3)/1.4)**2) for n in range(1,6))
                put(air,pos+(k+.5)*tick,np.tanh(voice)*env(t,.02,.08),.09)
