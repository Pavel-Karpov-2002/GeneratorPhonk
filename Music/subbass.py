"""Fill gaps in the sub register, leaving existing strong bass hits alone."""
import numpy as np
from scipy import signal
from scipy.io import wavfile

def sustain(x,sr,bpm):
    mono=x if x.ndim==1 else x.mean(axis=1)
    reduced=signal.resample_poly(mono,1,round(sr/500))
    rate=sr/round(sr/500)
    low=signal.sosfiltfilt(signal.butter(4,(31,69),fs=rate,btype='bandpass',output='sos'),reduced)
    hop=round(rate*.06)
    starts=np.arange(0,len(low),hop)
    frequencies=[]
    amplitudes=[]
    bins=np.fft.rfftfreq(1024,1/rate)
    band=(bins>=33)&(bins<=61)
    for k in starts:
        window=low[max(0,k-80):k+80]
        power=np.abs(np.fft.rfft(window*np.hanning(len(window)),1024))
        frequencies.append(bins[band][power[band].argmax()])
        amplitudes.append(np.sqrt(np.mean(window**2)))
    target=np.clip(np.percentile(amplitudes,85)*.65,.042,.105)
    valid=np.flatnonzero(np.array(amplitudes)>.55*target)
    freq=42.
    if len(valid):freq=frequencies[valid[0]]
    notes=[]
    for f,level in zip(frequencies,amplitudes):
        if level>.55*target:freq=440*2**(round(12*np.log2(f/440))/12)
        notes.append(freq)
    # Continuous phase, a soft pulse and short fades prevent clicks at joins.
    gain=np.clip(1-np.array(amplitudes)/target,0,1)*target*1.45
    axis=starts*sr/rate
    phase=0.
    for start in range(0,len(x),sr):
        pos=np.arange(start,min(start+sr,len(x)))
        angle=phase+np.cumsum(np.interp(pos,axis,notes))*(2*np.pi/sr)
        phase=angle[-1]%(2*np.pi)
        envelope=np.interp(pos,axis,gain)*(.92+.08*np.sin(pos*2*np.pi*bpm/(60*sr)))
        envelope*=np.minimum(1,np.minimum(pos,len(x)-1-pos)/(.045*sr))
        tone=(np.sin(angle)+.11*np.sin(2*angle))*envelope
        x[pos]+=tone if x.ndim==1 else tone[:,None]

def apply_file(path,output,bpm):
    sr,x=wavfile.read(path)
    if x.dtype.kind=='i':x=x.astype('f')/(2**(x.dtype.itemsize*8-1))
    sustain(x,sr,bpm)
    wavfile.write(output,sr,x.astype('f',copy=False))
    return output
