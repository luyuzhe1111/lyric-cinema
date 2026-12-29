"""Assemble eight user-supplied mono PCM16 voice clips by their cue frame numbers."""
from pathlib import Path
import argparse
import json
import math
import subprocess as sp

from scipy.io import wavfile
from scipy.signal import resample_poly
import numpy as np

from lunar import ROOT, FPS, COUNT


def stamp(n):
    t=round(n*1000/FPS)
    return f'{t//3600000:02}:{t//60000%60:02}:{t//1000%60:02},{t%1000:03}'


def build(base,clips,ff):
    lines=json.loads((ROOT/'references/lunar-lines.json').read_text('utf8'))
    track=np.zeros(48000*COUNT//FPS)
    subs=[]
    report=[]
    for i,(n,words) in enumerate(lines):
        end=lines[i+1][0] if i+1<len(lines) else COUNT
        sr,x=wavfile.read(clips/(str(n)+'.wav'))
        if x.ndim!=1 or x.dtype!=np.int16 or not len(x):
            raise ValueError(f'Use mono 16-bit PCM in {n}.wav')
        idx=np.flatnonzero(np.abs(x.astype(float))>30)
        if not len(idx):
            raise ValueError(f'Silent file {n}.wav')
        start=max(0,idx[0]-round(.04*sr))
        stop=min(len(x),idx[-1]+round(.035*sr))
        d=math.gcd(sr,48000)
        y=resample_poly(x[start:stop].astype(float)/32768,48000//d,sr//d)
        a=n*48000//FPS
        limit=end*48000//FPS-a
        if len(y)>limit:
            raise ValueError(f'{n}.wav exceeds {(end-n)/FPS:.3f} seconds. Rephrase or rerecord the line.')
        fade=min(480,len(y)//4)
        if fade:
            y[:fade]*=np.linspace(0,1,fade)
            y[-fade:]*=np.linspace(1,0,fade)
        y*=min(.12/np.sqrt(np.mean(y*y)),.76/np.max(np.abs(y)))
        track[a:a+len(y)]=y
        report.append(dict(frame=n,first_sample=a,stop_sample=a+len(y),spare_ms=round((limit-len(y))/48,2)))
        subs.append(f'{i+1}\n{stamp(n)} --> {stamp(end)}\n{words}\n')
    for name in ['voice.wav','zh.srt','voice.json','moon-zh.mp4']:
        if (base/name).exists():
            raise FileExistsError(base/name)
    wavfile.write(base/'voice.wav',48000,np.rint(track*32767).astype('<i2'))
    (base/'zh.srt').write_text('\n'.join(subs),'utf-8-sig')
    (base/'voice.json').write_text(json.dumps(report,indent=2),'utf8')
    sp.run([ff,'-nostdin','-n','-v','error','-i',str(base/'lunar.mp4'),'-i',str(base/'voice.wav'),
            '-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','144k',
            '-movie_timescale','48000','-movflags','+faststart',str(base/'moon-zh.mp4')],check=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path)
    p.add_argument('clips',type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    a=p.parse_args()
    build(a.base,a.clips,a.ffmpeg)
