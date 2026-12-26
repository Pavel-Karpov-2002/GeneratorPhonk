"""Brazilian funk grooves. Positions are sixteenths, relative to one bar."""
import random
import numpy as np

# Kick, clap, hat, drum response, bass, chord accents, swing.
BANK={
 'tambor': ((0,6,10),(3,11,14),(2,6,9,13),(1,4,7,9,12,15),(0,6,9,14),(0,3,7,11),.12),
 'mandela': ((0,3,5,11,13),(4,12),(1,3,6,8,11,14,15),(2,7,10,14),(0,5,11),(2,5,10,13),.04),
 'half': ((0,7,10),(8,),(0,2,4,6,9,11,13,15),(3,12),(0,9),(0,7,12),.19),
 'drive': ((0,4,8,12),(2,6,10,14),(2,6,10,14),(3,5,11,13),(0,3,7,11,15),(2,6,10,14),.02),
 'swing': ((0,5,8,14),(3,9,12),(0,3,6,9,12,15),(2,7,10,13),(0,5,10,13),(0,5,9,14),.27),
 'breaks': ((0,2,7,9,12,15),(5,13),(0,1,4,7,10,12,14),(3,6,8,11),(0,2,7,12),(1,4,8,11,15),.08)
}

class Groove:
    def __init__(self,seed,choice='auto'):
        self.name=tuple(BANK)[seed%len(BANK)] if choice=='auto' else choice
        if self.name not in BANK: raise ValueError('Неизвестный ритм')
        self.seed=seed
        rng=random.Random(seed+8107)
        *voices,swing=BANK[self.name]
        self.swing=swing*rng.uniform(.8,1.15)
        self.voices=[]
        for base in voices:
            # Give each composition its own pickups and rests, keeping its anchors.
            notes=set(base)
            if len(notes)>2: notes.remove(rng.choice(base[1:]))
            notes.add(rng.choice(sorted(set(range(1,16))-set(base))))
            self.voices.append(notes)
        self.gate=rng.uniform(.55,.99)
        self.shift=rng.choice([1,2,3])
        self.tone=rng.uniform(.86,1.15)
        self.intro=rng.choice([0,1,1,2])
        self.pause=rng.choice([3,4,5,6])

    def bar(self,part):
        section=max(0,part//4)
        section_rng=random.Random(self.seed*10007+section)
        rng=random.Random(self.seed*100003+part)
        lanes=[]
        for lane,base in enumerate(self.voices):
            notes=base.copy()
            if section:
                free=sorted(set(range(1,16))-notes)
                if len(notes)>2: notes.remove(section_rng.choice(sorted(notes)[1:]))
                notes.add(section_rng.choice(free))
            if part%2 and lane in (0,3,4):
                notes.add(rng.choice([5,7,11,13,15]))
            if part%4==3:
                notes={x for x in notes if x<12}
                if lane==0: notes.add(rng.choice([12,14]))
                if lane==1: notes.update(rng.choice([(12,15),(13,14),(14,)]))
                if lane==2: notes.update(rng.choice([(12,13,14,15),(13,13.5,15),(14,14.5,15,15.5)]))
            lanes.append(sorted(notes))
        return lanes

    def kit(self,sr):
        r=random.Random(self.seed+777)
        t=np.arange(int(.45*sr))/sr
        tone=lambda x: np.sin(2*np.pi*x)
        noise=np.random.default_rng(self.seed+803).normal(size=len(t))
        bright=np.diff(noise,prepend=0)
        kick=np.tanh(2.2*tone(52*self.tone*t+5.7*(1-np.exp(-43*t)))*np.exp(-r.uniform(11,19)*t))
        pitch=r.uniform(158,262)
        clap=.24*bright*np.exp(-r.uniform(21,38)*t)+.38*tone(pitch*t)*np.exp(-24*t)
        for delay in (.008,.016):
            clap+=.13*noise*np.exp(-80*abs(t-delay))
        hat=.095*bright*np.exp(-r.uniform(46,125)*t)
        drum=tone(r.uniform(115,210)*t+1.25*(1-np.exp(-67*t)))*np.exp(-19*t)
        rim=(.56*tone(138*self.tone*t)+.095*noise)*np.exp(-39*t)
        return kick,clap,hat,drum,rim
