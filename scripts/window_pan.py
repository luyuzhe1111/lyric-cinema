"""Full-height animated reframing. Interpolate in shot-local intervals and copy AAC."""
import argparse
import csv
import json
import math
import subprocess as sp
from fractions import Fraction
from pathlib import Path
import cv2
import numpy as np
from coast_cut import frames
from tide_grade import probe
from portrait import probe as streams
from check_mix import encoded_hash

def position(keys,n):
    if not keys[0][0]<=n<=keys[-1][0]:
        raise ValueError('Outside key range')
    for (start,x),(end,y) in zip(keys,keys[1:]):
        if n<=end:
            u=(n-start)/(end-start)
            return x+(y-x)*u**3*(10-15*u+6*u**2)
    return keys[-1][1]


def schedule(p):
    w,h,total=p['width'],p['height'],p['frames']
    tw,th=p['target']
    l,t,r,b=p['margins']
    if (any(type(k)!=int or k<=0 for k in (w,h,tw,th,total)) or any(k%2 for k in (w,h,tw,th))
        or tw*16!=th*9 or w*th<h*tw or Fraction(p['fps'])<=0 or
        any(type(x)!=int or x<0 for x in (l,t,r,b)) or l+r>=tw or t+b>=th):
        raise ValueError('Invalid dimensions, rate or margins')
    k=th/h
    width=tw/k
    shots=p['shots']
    starts=[s['first'] for s in shots]
    if not starts or starts[0]!=0 or any(type(x)!=int or x>=total for x in starts) or starts!=sorted(set(starts)):
        raise ValueError('Invalid cuts')
    rows=[]
    for i,(shot,end) in enumerate(zip(shots,starts[1:]+[total])):
        start=starts[i]
        keys=shot['keys']
        if (not keys or keys[0][0]!=start or keys[-1][0]!=end-1 or
            any(type(n)!=int or type(x) not in (int,float) or not 0<=x<=w-width for n,x in keys)
            or any(a[0]>=b1[0] for a,b1 in zip(keys,keys[1:]))):
            raise ValueError(f'Shot {i+1}: keys must cover first and final frames in order and stay inside the image')
        zones=shot.get('zones',[])
        for zone in zones:
            lo,hi=zone['span']
            a,y,c,z=zone['box']
            if (not isinstance(zone['label'],str) or not zone['label'].strip() or
                any(type(v)!=int for v in [lo,hi,a,y,c,z]) or
                not (start<=lo<hi<=end and 0<=a<c<=w and 0<=y<z<=h)):
                raise ValueError(f'Shot {i+1}: invalid zone')
        for n in range(start,end):
            left=position(keys,n)
            dx=0 if n==start else left-rows[-1]['left']
            keep=[]
            for zone in zones:
                lo,hi=zone['span']
                if lo<=n<hi:
                    a,y,c,z=zone['box']
                    box=[(a-left)*k,y*k,(c-left)*k,z*k]
                    gap=min(box[0]-l,box[1]-t,tw-r-box[2],th-b-box[3])
                    if gap<-.00001:
                        raise ValueError(f"N{n} {zone['label']} outside safe area by {-gap:.2f} output px")
                    keep.append(dict(label=zone['label'],box=box,gap=gap))
            rows.append(dict(n=n,shot=i+1,left=left,dx=dx,keep=keep))
    return rows


def sample(pic,p,left):
    w,h=p['width'],p['height']
    tw,th=p['target']
    k=h/th
    out=np.empty((th*3//2,tw),np.uint8)
    # Y centers have integer coordinates. Left-sited chroma centers sit at (2i,2j+.5).
    for j,plane in enumerate([pic[:h],*pic[h:].reshape(2,h//2,w//2)]):
        dest=out[:th] if not j else out[th:].reshape(2,th//2,tw//2)[j-1]
        offset=(left+.5*(k-1))/(2 if j else 1)
        matrix=np.array([[k,0,offset],[0,k,.5*(k-1)]],dtype=np.float64)
        cv2.warpAffine(plane,matrix,dest.shape[::-1],dst=dest,
                       flags=cv2.WARP_INVERSE_MAP|cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)
    np.clip(out[:th],16,235,out=out[:th])
    np.clip(out[th:],16,240,out=out[th:])
    return out


def render(p,rows,a):
    w,h=p['width'],p['height']
    tw,th=p['target']
    fps=Fraction(p['fps'])
    st=streams(a.probe,a.input)
    video=next((s for s in st if s['codec_type']=='video'),None)
    audio=next((s for s in st if s['codec_type']=='audio'),None)
    if not video or not audio or not all(k in audio for k in ('start_time','duration')):
        raise ValueError('Need a video and a timed audio track')
    if (probe(a.input,a.probe)!=(len(rows),fps,w,h) or audio['codec_name']!='aac' or
        video.get('chroma_location')!='left' or video.get('sample_aspect_ratio','N/A') not in ['1:1','N/A']
        or abs(float(audio['start_time']))>1e-5 or abs(float(audio['duration'])-len(rows)/fps)>.001):
        raise ValueError('Check source geometry, timing, left chroma, AAC and plan')
    d=a.output
    d.mkdir(parents=True,exist_ok=False)
    dest=d/'mobile.mp4'
    color=['-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709']
    cmd=[a.ffmpeg,'-v','error','-nostdin','-n','-f','rawvideo','-pix_fmt','yuv420p',
         '-s',f'{tw}x{th}','-framerate',str(fps),*color,'-i','pipe:0','-i',str(a.input),
         '-map','0:v:0','-map','1:a:0','-c:v','libx264','-crf','15','-preset','fast',*color,
         '-chroma_sample_location','left','-c:a','copy','-video_track_timescale',str(fps.numerator),
         '-movie_timescale','48000','-movflags','+faststart',str(dest)]
    with sp.Popen(cmd,stdin=sp.PIPE) as encoder:
        try:
            for pic,row in zip(frames(a.input,0,len(rows),w,h,a.ffmpeg),rows,strict=True):
                encoder.stdin.write(sample(pic,p,row['left']).tobytes())
        finally:
            encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError('Encoding failed')
    if probe(dest,a.probe)!=(len(rows),fps,tw,th):
        raise ValueError('Check output timestamps')
    if encoded_hash(dest)!=encoded_hash(a.input):
        raise ValueError('AAC changed')
    with (d/'path.csv').open('x',encoding='utf-8-sig',newline='') as fp:
        log=csv.writer(fp)
        log.writerow(['N','shot','left','source_dx','screen_dx','zones','minimum_gap_px'])
        for v in rows:
            log.writerow([v['n'],v['shot'],round(v['left'],6),round(v['dx'],6),round(-v['dx']*th/h,6),
                          ' / '.join(i['label'] for i in v['keep']),
                          round(min(i['gap'] for i in v['keep']),4) if v['keep'] else ''])
    tl=dict(width=tw,height=th,frames=len(rows),fps=str(fps),cues=[],impacts=[],
            cuts=[s['first'] for s in p['shots'][1:]])
    for name,obj in [('timeline',tl),('plan',p)]:
        (d/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('input',type=Path,nargs='?')
    parser.add_argument('output',type=Path,nargs='?')
    parser.add_argument('--ffmpeg',default='ffmpeg')
    parser.add_argument('--probe',default='ffprobe')
    a=parser.parse_args()
    p=json.loads(a.plan.read_text(encoding='utf-8-sig'))
    rows=schedule(p)
    print('frames',len(rows),'peak displacement (source px/frame)',max(abs(v['dx']) for v in rows))
    if a.input is not None and a.output is not None:
        render(p,rows,a)
    elif a.input is not None or a.output is not None:
        parser.error('Provide input and new output folder together')
