from pathlib import Path
import tempfile,sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Music'))
import engine
from brazil import Groove,BANK
seeds=[124920,69997,124923,*range(1287,1300)]
for lane in (0,1,2,4):
    def signature(seed):
        g=Groove(seed)
        return tuple(tuple(g.bar(i)[lane]) for i in range(8))
    assert signature(124920)!=signature(69997)
    assert all(signature(i)!=signature(i+1) for i in range(1287,1300))
    print('lane',lane,len(set(map(signature,seeds))),'distinct')
assert len({Groove(i).name for i in range(6)})==len(BANK)
def audio(seed):
    with tempfile.TemporaryDirectory() as td:
        d=dict(bpm=110,length=15,seed=seed,style='Brazilian Funk',Drums=98,Cowbell=90,FX=70,grit=75)
        d['808']=100
        engine.synth(d,Path(td),lambda *args:None)
        return [engine.wavfile.read(Path(td)/f)[1] for f in ('Drums.wav','808.wav')]
a=audio(124920)
b=audio(69997)
c=audio(124920)
for x,y,z in zip(a,b,c):
    assert np.array_equal(x,z)
    def energy(x):return np.linalg.norm(x[:660000].astype(float).reshape(-1,600),axis=1)
    r=np.corrcoef(energy(x),energy(y))[0,1]
    print('envelope correlation',r)
    assert r<.9
