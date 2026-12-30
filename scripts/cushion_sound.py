"""Design the stereo room, roll and spot effects for the 16 s program. No recordings."""
import argparse
from pathlib import Path
import csv
import wave
import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve
from cushion_path import schedule, TIP,HIT,RAIL,FALL

RATE=48000
STEP=RATE//30
COUNT=480*STEP


def band(x,lo,hi):
    return sosfilt(butter(3,(lo,hi),btype='bandpass',fs=RATE,output='sos'),x,axis=0)


def write(file,a):
    pcm=np.rint(a*32767).astype('<i2')
    with wave.open(str(file),'wb') as w:
        w.setparams((2,2,RATE,COUNT,'NONE','not compressed'))
        w.writeframes(pcm.tobytes())
    return pcm.astype('i4')


def make(folder):
    folder.mkdir(parents=True,exist_ok=False)
    rng=np.random.default_rng(284)
    rows=list(schedule())
    n=np.arange(COUNT)/STEP
    room=band(rng.normal(size=(COUNT,2)),74,450)*.028
    room+=band(rng.normal(size=(COUNT,2)),380,1700)*.004
    roll=band(rng.normal(size=COUNT),145,630)*.021
    roll+=band(rng.normal(size=COUNT),740,1960)*.005
    # Speed in the fictional hall, independent of replay screen direction.
    x=np.interp(n,np.arange(480),[r['white' if r['f']<HIT else 'gold'][0] for r in rows])
    amp=np.interp(n,[0,30,31,41,42,65,69,124,126,149,150,151,198,294,298,436,440,480],
                  [0,0,1.2,.96,1.3,1.13,.81,.49,0,0,0,.84,1.35,1.07,.65,.38,0,0])
    roll=roll[:,None]*amp[:,None]*np.sqrt(np.stack((1-.33*x,1+.33*x),axis=1))
    impacts=np.zeros_like(room)
    events=[]
    specs={
        TIP:('cue',.76,[630,1834,2761],.012,.27),
        HIT:('balls',1.,[1765,2887,4612],.008,.35),
        RAIL:('cushion',.57,[171,342,643],.028,.14),
        FALL:('lip',.29,[234,563,1410],.018,.38),
    }
    def click(row,name,freq,decay,noise,gain,lag=0):
        slow=row['cam']!='A'
        x=row['white' if row['f']==TIP else 'gold'][0]
        loc=row['n']*STEP+round(lag*RATE)
        t=np.arange(14000)/RATE
        q=.78 if slow else 1.
        env=np.exp(-t*q/decay)*(1-np.exp(-t/.00015))
        s=sum(np.sin(2*np.pi*f*q*t+rng.uniform(0,6.28))/(1+i*.54) for i,f in enumerate(freq))
        s=env*s+noise*band(rng.normal(size=len(t)),540,9800)*np.exp(-t*q/.0035)
        s*=gain*(.86 if slow else 1.)/np.max(np.abs(s))
        impacts[loc:loc+len(t)]+=s[:,None]*np.sqrt([1-.30*x,1+.30*x])
        events.append([row['cam'],row['f'],row['n'],name,round(lag*1000),loc])
    for row in rows:
        if row['f'] in specs:
            name,gain,freq,d,noise=specs[row['f']]
            click(row,name,freq,d,noise,gain)
            if row['f']==FALL:
                # A designed sound tail, not a second contact inferred from the picture.
                click(row,'pocket', [120,269,551],.038,.26,.57,.082)
                click(row,'return', [161,342,814],.027,.43,.24,.161)
    for ch in range(2):
        t=np.arange(28000)/RATE
        ir=band(rng.normal(size=len(t)),115,4200)*np.exp(-t/.102)
        ir[:720]=0
        ir*=.197/np.linalg.norm(ir)
        for ms,g in [(13+ch*2,.085),(28-ch*3,.064),(49+ch*6,.039)]:
            ir[round(ms*48)]+=g
        impacts[:,ch]+=fftconvolve(impacts[:,ch],ir)[:COUNT]
    fade=np.interp(n,[0,7,457,479.98],[0.,1.,1.,0.])[:,None]
    # Shape the short peaks before setting the common gain. Keep a little more resonance on speakers.
    tracks={'room':room*1.22,'roll':roll*1.22,'hits':np.tanh(impacts*2.2)/2.2}
    gain=.67/np.max(np.abs(sum(tracks.values())))
    combined=np.zeros((COUNT,2),np.int32)
    for name,z in tracks.items():
        combined+=write(folder/(name+'.wav'),z*fade*gain)
    mix=write(folder/'mix.wav',sum(tracks.values())*gain*fade)
    if np.max(np.abs(combined-mix))>2:
        raise ValueError('Check stem balance')
    with (folder/'events.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['camera','F','N','event','offset_ms','sample'])
        w.writerows(events)
    return events


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    for item in make(parser.parse_args().folder):print(item)
