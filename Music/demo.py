from engine import *
d=dict(title='Night Shift',source='NightShift.wav',seed=712,bpm=160,length=120,grit=65,target=-12,Drums=95,Cowbell=90,FX=70)
d['808']=100
for v in SPEED:
    a=render(d|dict(speed=v))
    print(v,a['lufs'],a['peak'],a['seconds'],flush=True)
a=render(d|dict(title='Redline',source='',speed='Original'))
print(a['folder'],a['lufs'],a['peak'],flush=True)
