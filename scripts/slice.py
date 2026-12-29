"""Cook a six-shot edit and rotate it by whole frames with sample-aligned stereo stems."""
import argparse
import csv
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import subprocess
import wave

import numpy as np
from scipy.signal import butter, sosfilt

ROOT=Path(__file__).resolve().parents[1]
W,H=1280,720
FPS=Fraction(24000,1001)
RATE=48000
SPF=int(RATE/FPS)
LENGTH=432
SIZE=W*H*3//2
LAYERS=('room','hands','oven')


def load():
    q=json.loads((ROOT/'references/slice.json').read_text('utf8'))
    if (q['frames'],Fraction(q['fps']),q['width'],q['height'])!=(LENGTH,FPS,W,H):
        raise ValueError('Use the matching slice.json')
    n=0
    for s in q['shots']:
        if s['base']!=n or s['n']!=n or not 0<=s['f']<s['f']+s['count']<=s['full_frames']:
            raise ValueError('Check source ranges')
        n+=s['count']
    if n!=LENGTH or q['serve']!=q['shots'][-1]['n']:
        raise ValueError('Check duration')
    return q


def save(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n','utf8')


def probe(path,n,ffprobe):
    info=json.loads(subprocess.check_output([ffprobe,'-v','error','-select_streams','v:0',
        '-show_entries','stream=width,height,pix_fmt,color_range,color_space,sample_aspect_ratio,time_base:packet=pts',
        '-of','json',str(path)]))
    s=info['streams'][0]
    fields=('width','height','pix_fmt','color_range','color_space','sample_aspect_ratio')
    if tuple(s.get(k) for k in fields)!=(W,H,'yuv420p','tv','bt709','1:1'):
        raise ValueError(f'Check video format of {path}')
    pts=sorted(int(p['pts']) for p in info['packets'])
    if len(pts)!=n or any(p*Fraction(s['time_base'])*FPS!=i for i,p in enumerate(pts)):
        raise ValueError(f'Check frame count and exact timestamps of {path}')


def order(q,start):
    if type(start)!=int or (start!=0 and not q['serve']<=start<LENGTH):
        raise ValueError('Choose process start or an existing serving frame')
    result=[]
    for i in range(LENGTH):
        b=(i+start)%LENGTH
        s=next(r for r in q['shots'] if r['base']<=b<r['base']+r['count'])
        f=s['f']+b-s['base']
        if result and result[-1]['base']+result[-1]['count']==b and result[-1]['src']==s['src']:
            result[-1]['count']+=1
        else:
            result.append(dict(n=i,base=b,count=1,name=s['name'],src=s['src'],f=f))
    marks=[dict(name=h['name'],resolve_offset=(h['n']-start)%LENGTH,
                blender_frame=1+(h['n']-start)%LENGTH) for h in q['sounds']]
    return dict(title=q['title'],fps=q['fps'],width=W,height=H,frames=LENGTH,start=start,shots=result,
                cuts=[s['n'] for s in result[1:]],cues=[dict(first=s['n']+1,last=s['n']+s['count']) for s in result],
                impacts=sorted(marks,key=lambda a:a['resolve_offset']))


def foley():
    """Original nonmusical kitchen textures. Synthesize once, then split at exact sample indices."""
    rng=np.random.default_rng(42487)
    size=LENGTH*SPF
    def band(n,lo,hi):
        sos=butter(3,[lo,hi],fs=RATE,btype='bandpass',output='sos')
        x=sosfilt(sos,rng.standard_normal(n))
        return x/x.std()
    def loop(lo,hi):
        # Crossfade an extra quarter second of ambience into the beginning.
        extra=RATE//4
        x=band(size+extra,lo,hi)
        t=np.arange(extra)*np.pi/(2*extra)
        x[:extra]=np.cos(t)*x[size:]+np.sin(t)*x[:extra]
        return x[:size]
    room=np.column_stack([loop(80,410)*.009+loop(570,4300)*.003 for _ in range(2)])
    room+=loop(43,134)[:,None]*.009
    hands=np.zeros_like(room)
    oven=np.zeros_like(room)
    def put(track,n,arr,pan=0):
        start=round(n*SPF)
        if not 0<=start<=size-len(arr):
            raise ValueError('Foley outside master')
        gains=np.sqrt([1-pan,1+pan])
        track[start:start+len(arr)]+=arr[:,None]*gains
    def pulse(track,n,length,lo,hi,amp,pan=0,attack=.001):
        t=np.arange(round(length*RATE))/RATE
        shape=np.minimum(t/attack,1)*np.exp(-5*t/length)
        put(track,n,band(len(t),lo,hi)*shape*amp,pan)
    def drag(track,n,frames,lo,hi,amp,pan=0):
        t=np.arange(round(frames*SPF))/(frames*SPF)
        shape=np.sin(np.pi*t)**1.3
        shape*=np.clip(1+.20*band(len(t),6,34),.28,1.7)
        put(track,n,band(len(t),lo,hi)*shape*amp,pan)
    # Sauce drop, second drip, spoon and cheese.
    for n,gain in [(24,1),(36,.62),(44,.33)]:
        pulse(hands,n,.16,110,385,.156*gain,.04)
        pulse(hands,n+.18,.092,380,1330,.083*gain,.09)
    for n,d,p in [(41,15,.24),(55,23,-.2),(68,20,-.38),(79,20,-.14)]:
        drag(hands,n,d,170,620,.028,p)
        drag(hands,n+1,d-2,700,3700,.018,p)
    drag(hands,97,43,1380,8400,.012,-.14)
    for n in rng.uniform(103,138,135):
        pulse(hands,n,.019,1500,9400,rng.uniform(.012,.045),rng.uniform(-.52,.42))
    pulse(hands,144,.23,90,320,.137,-.08)
    drag(hands,141,20,225,1890,.032,.04)
    for n in [171,178,195]:
        pulse(hands,n,.148,140,620,.060,-.03)
        pulse(hands,n,.036,930,3500,.035,-.13)
    # Oven arrives ahead of the visible cut. Each collision has a short high edge and a low body.
    drag(oven,187,157,65,265,.032,.18)
    drag(oven,205,105,340,880,.009,.05)
    for n,gain in [(216,.88),(228,.80),(239,.74),(284,1),(301,.32)]:
        pulse(oven,n,.22,80,270,.132*gain,.22)
        pulse(oven,n,.16,1060,4980,.092*gain,.19)
        pulse(oven,n+.86,.105,320,1520,.043*gain,.19)
    drag(oven,214,11,170,1260,.036,.32)
    drag(oven,224,33,590,5660,.043,-.15)
    drag(oven,270,30,410,2870,.041,-.19)
    for n in rng.uniform(241,317,61):
        pulse(oven,n,.027,1650,8200,rng.uniform(.009,.038),rng.uniform(-.47,.21))
    # Fingertips, crust and plate. Avoid a click at the default opening F48.
    drag(hands,353,15,840,4900,.014,.4)
    pulse(hands,363,.18,150,510,.087,.36)
    drag(hands,373,28,380,1750,.026,.18)
    for n in [380.6,382.5,385,386.2,389.1,391]:
        pulse(hands,n,.043,1010,7960,.054 if n!=385 else .133,.28)
    drag(hands,388,28,510,4290,.017,.44)
    for layer in [hands,oven]:
        for ms,amount in [(23,.135),(51,.085),(87,.037)]:
            d=round(RATE*ms/1000)
            layer[d:]+=amount*layer[:-d,::-1]
    factor=.74*32767/max(np.abs(a).max() for a in (room,hands,oven,room+hands+oven))
    return {k:np.rint(a*factor).astype('<i2') for k,a in zip(LAYERS,[room,hands,oven])}


def audio_in(folder):
    stems={}
    for k in LAYERS:
        with wave.open(str(folder/('A-'+k+'.wav')),'rb') as f:
            if f.getparams()[:4]!=(2,2,RATE,LENGTH*SPF):
                raise ValueError('Wrong audio stem')
            stems[k]=np.frombuffer(f.readframes(LENGTH*SPF),dtype='<i2').reshape(-1,2)
    return stems


def write_audio(out,v,start,stems):
    mix=np.zeros_like(stems['room'],dtype=np.int32)
    def write(name,a):
        with wave.open(str(out/name),'wb') as f:
            f.setnchannels(2)
            f.setsampwidth(2)
            f.setframerate(RATE)
            f.writeframes(a.astype('<i2').tobytes())
    for k in LAYERS:
        shifted=np.roll(stems[k],-start*SPF,axis=0)
        mix+=shifted
        write(v+'-'+k+'.wav',shifted)
    if np.abs(mix).max()>32767:
        raise ValueError('Stem sum clips')
    write(v+'.wav',mix)


def frames(ffmpeg,path,first,count):
    # Trim in display order. Decode from file start for frame accuracy.
    cmd=[ffmpeg,'-v','error','-nostdin','-i',str(path),'-an','-map','0:v:0',
         '-vf',f'trim=start_frame={first}:end_frame={first+count}','-pix_fmt','yuv420p',
         '-fps_mode','passthrough','-f','rawvideo','pipe:1']
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        try:
            for _ in range(count):
                raw=proc.stdout.read(SIZE)
                if len(raw)!=SIZE:
                    raise ValueError('Short decode in '+str(path))
                yield raw
            if proc.stdout.read(1):
                raise ValueError('Extra frame data')
        finally:
            proc.stdout.close()
        if proc.wait():
            raise ValueError('Decode failed')


def graded(q,path,seg,ffmpeg):
    s=next(item for item in q['shots'] if item['src']==seg['src'])
    yy=np.rint(np.interp(np.arange(256),q['luma_input'],s['luma'])).astype('uint8').tobytes()
    cc=np.rint(np.clip(128+(np.arange(256)-128)*s['chroma'],16,240)).astype('uint8').tobytes()
    for raw in frames(ffmpeg,path,seg['f'],seg['count']):
        yield raw[:W*H].translate(yy)+raw[W*H:].translate(cc)


def encode(out,v,seq,ffmpeg):
    cmd=[ffmpeg,'-v','error','-nostdin','-n','-f','rawvideo','-pix_fmt','yuv420p','-s','1280x720',
         '-r',str(FPS),'-i','pipe:0','-i',str(out/(v+'.wav')),'-map','0:v:0','-map','1:a:0',
         '-vf','setsar=1,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709',
         '-c:v','libx264','-crf','15','-g','48','-threads','6','-preset','fast','-c:a','aac','-b:a','224k',
         '-movflags','+faststart',str(out/(v+'.mp4'))]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        try:
            n=0
            for raw in seq:
                proc.stdin.write(raw)
                n+=1
        finally:
            proc.stdin.close()
        if proc.wait() or n!=LENGTH:
            raise ValueError('Check export')


def render(q,a,v,start,stems,from_master=False):
    t=order(q,start)
    save(a.out/(v+'.json'),t)
    write_audio(a.out,v,start,stems)
    with (a.out/(v+'.csv')).open('x',encoding='utf-8-sig',newline='') as f:
        csvout=csv.writer(f)
        csvout.writerow(['N','base_A','source','F','first_audio_sample','last_audio_sample','shot'])
        for s in t['shots']:
            for i in range(s['count']):
                n=s['n']+i
                csvout.writerow([n,s['base']+i,s['src'],s['f']+i,n*SPF,(n+1)*SPF-1,s['name']])
    def seq():
        if from_master:
            for i,j in ((start,LENGTH),(0,start)):
                if i<j:
                    yield from frames(a.ffmpeg,a.folder/'A.mp4',i,j-i)
        else:
            for seg in t['shots']:
                yield from graded(q,a.folder/(seg['src']+'.mp4'),seg,a.ffmpeg)
    encode(a.out,v,seq(),a.ffmpeg)
    probe(a.out/(v+'.mp4'),LENGTH,a.ffprobe)
    print(v,'start',start,'cuts',t['cuts'],flush=True)


def run(a):
    q=load()
    for s in q['shots']:
        path=a.folder/(s['src']+'.mp4')
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest()!=s['sha256']:
            raise ValueError('Check the verified 720 version at '+s['page'])
        probe(path,s['full_frames'],a.ffprobe)
    a.out.mkdir(parents=True,exist_ok=False)
    stems=foley()
    render(q,a,'A',0,stems)
    render(q,a,'B',q['serve']+q['defaultF'],stems)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    run(p.parse_args())
