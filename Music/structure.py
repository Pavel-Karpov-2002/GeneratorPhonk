"""Seeded musical form. BPM counts quarter notes, or dotted quarters for 6/8."""
from random import Random
from math import ceil
from types import SimpleNamespace
# metre, pulses per bar, order of sections and relative duration
FORMS={
    'rush':('4/4',4,[('drive',4),('break',1),('half',2),('sync',3)]),
    'waltz':('3/4',3,[('air',2),('triple',3),('build',1),('drive',4),('break',1)]),
    'roll':('6/8',2,[('triplet',3),('air',2),('triplet',5),('break',2),('sync',3)]),
    'slow':('4/4',4,[('half',3),('air',1),('build',2),('drive',3)]),
    'wave':('4/4',4,[('air',2),('build',1),('sync',3),('break',2),('half',2),('drive',2)]),
    'broken':('4/4',4,[('sync',2),('drive',2),('break',1),('sync',4),('half',1)])}

def plan(d):
    seed=d['seed']
    name=d.get('form','auto')
    if name=='auto':
        # Every group of six successive seeds gets six distinct song forms.
        name=list(FORMS)[(5*seed+3)%6]
    meter,pulses,sections=FORMS[name]
    rng=Random(seed+97211)
    seconds=60*pulses/d['bpm']
    count=ceil(d['length']/seconds)
    bars=[]
    cycle=0
    while len(bars)<count:
        if cycle:
            sections=sections.copy()
            rng.shuffle(sections)
            if sections[0][0]==bars[-1].kind: sections.reverse()
        remaining=count-len(bars)
        size=min(remaining,rng.randint(12,21))
        if remaining-size<=3:size=remaining
        total=sum(w for _,w in sections)
        end=len(bars)+size
        for index,(kind,weight) in enumerate(sections):
            left=end-len(bars)
            if left<=0:break
            length=left if index==len(sections)-1 else max(1,min(left,round(weight*size/total)+rng.choice([-1,0,0,1]) if size>8 else round(weight*size/total)))
            if size>=len(sections): length=max(1,min(length,left-len(sections)+index+1))
            chord=rng.sample([0,-2,-4,-5,3,5],rng.choice([2,3,4,5]))
            hold=rng.choice([1,1,2])
            section=cycle*len(sections)+index
            for local in range(length):
                bars.append(SimpleNamespace(kind=kind,section=section,start=local==0,last=local==length-1,
                    local=local,root=chord[(local//hold)%len(chord)],pos=len(bars)*seconds))
        cycle+=1
    return SimpleNamespace(name=name,meter=meter,pulses=pulses,seconds=seconds,bars=bars)
