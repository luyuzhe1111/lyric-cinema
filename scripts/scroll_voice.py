"""Place own narration, one mono PCM16 WAV per shot, without time stretching."""
import argparse
import json
import math
from pathlib import Path
import wave
import numpy as np
from scipy.signal import resample_poly

RATE=48000
STEP=1920


def build(p,folder,out):
    if p['fps']!=25:raise ValueError('Only 25 fps plans')
    total=sum(r['frames'] for r in p['shots'])
    a=np.zeros(total*STEP,dtype='<i2')
    n=0
    report=[]
    for i,r in enumerate(p['shots'],1):
        file=folder/f'{i}.wav'
        with wave.open(str(file),'rb') as w:
            channels,width,hz,count=w.getparams()[:4]
            if channels!=1 or width!=2 or not 8000<=hz<=192000:
                raise ValueError(f'{file.name}: supply mono PCM16 (8–192 kHz)')
            raw=np.frombuffer(w.readframes(count),dtype='<i2')
        if count!=len(raw):raise ValueError('Truncated WAV')
        active=np.flatnonzero(np.abs(raw.astype('i4'))>=25)
        if len(active)<50:raise ValueError('Empty cue '+file.name)
        start=max(0,int(active[0])-(hz*4//100))
        end=min(count,int(active[-1])+1+(hz*6//100))
        d=math.gcd(hz,RATE)
        x=resample_poly(raw[start:end].astype(float)/32768,RATE//d,hz//d)
        first=(n+5)*STEP
        stop=first+len(x)
        spare=(n+r['frames'])*STEP-stop
        if spare<2*STEP:raise ValueError(f'Shorten {file.name} or add {math.ceil(-spare/STEP)+2} frames')
        fade=min(384,len(x)//4)
        ramp=np.linspace(0,1,fade)
        x[:fade]*=ramp
        x[-fade:]*=ramp[::-1]
        gain=min(.12/np.sqrt(np.mean(x*x)),.78/np.max(np.abs(x)))
        a[first:stop]=np.rint(32767*x*gain).astype('<i2')
        report.append(dict(shot=i,text=r['text'],source_rate=hz,first=first,stop=stop,
                       end_gap_ms=round(spare/48,3),gain=round(gain,6)))
        n+=r['frames']
    out.mkdir(parents=True)
    with wave.open(str(out/'voice.wav'),'wb') as stream:
        stream.setparams((1,2,RATE,len(a),'NONE','not compressed'))
        stream.writeframes(a.tobytes())
    (out/'speech.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n','utf8')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a=p.parse_args()
    build(json.loads(a.plan.read_text('utf-8-sig')),a.folder,a.out)
