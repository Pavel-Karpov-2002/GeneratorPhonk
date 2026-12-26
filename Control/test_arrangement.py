"""Offline regression checks for arrangements and video timelines."""
from pathlib import Path
import tempfile,sys,subprocess
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Music'))
import engine

def test_music():
    for style in ('Night Shift','Classic','Dark','Brazilian Funk'):
        with tempfile.TemporaryDirectory() as td:
            params=dict(bpm=110 if style=='Brazilian Funk' else 160,style=style,seed=711,length=60,Drums=98,Cowbell=95,FX=80,grit=70)
            params['808']=100
            engine.synth(params,Path(td),lambda *a:None)
            sr,melody=engine.wavfile.read(Path(td)/'Melody.wav')
            # Compare melodic contours on each sixteenth, independently of drums and bass.
            bars=int(60*params['bpm']/240)
            offsets=np.rint(np.arange(bars*16+1)*sr*15/params['bpm']).astype(int)
            contour=np.array([np.linalg.norm(melody[a:b].astype(float)) for a,b in zip(offsets,offsets[1:])]).reshape(bars,16)
            phrases=contour[:bars//4*4].reshape(-1,64)
            assert np.isfinite(phrases).all()
            assert len(np.unique(phrases.round(-3),axis=0))>=5
            print(style,len(phrases),'phrases OK',flush=True)

def test_video(file):
    pixels=subprocess.check_output(['ffmpeg','-v','error','-i',file,'-vf','fps=5,scale=96:54,format=gray','-f','rawvideo','-'])
    frames=np.frombuffer(pixels,dtype=np.uint8).reshape(-1,54*96).astype(float)
    jumps=np.mean(np.abs(np.diff(frames,axis=0)),axis=1)
    print(file,len(frames),'samples, largest changes at',np.round((1+np.argsort(jumps)[-6:])/5,1))
    assert np.mean(np.abs(frames[10:]-frames[:-10]))>6
if __name__=='__main__':
    if len(sys.argv)>1:
        for path in sys.argv[1:]:test_video(path)
    else:test_music()
