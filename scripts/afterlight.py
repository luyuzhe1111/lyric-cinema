"""Recut four locally licensed vertical ballet shots. No network, source audio or music."""
import argparse
import csv
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import subprocess
import wave

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.signal import butter, sosfilt

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'references/afterlight.json'
W,H,FPS = 720,1280,24
SR = 48000
cv2.setNumThreads(3)


def plan():
    return json.loads(PLAN.read_text('utf8'))


def probe(path, count, ffprobe):
    data = json.loads(subprocess.check_output([
        ffprobe,'-v','error','-select_streams','v:0','-show_entries',
        'stream=width,height,sample_aspect_ratio,time_base:packet=pts','-of','json',str(path)]))
    s = data['streams'][0]
    pts = sorted(int(r['pts']) for r in data['packets'])
    if (s['width'],s['height'],s.get('sample_aspect_ratio')) != (W,H,'1:1') or len(pts)!=count:
        raise ValueError(f'{path} needs {count} frames, 720x1280 and square pixels')
    tick = Fraction(s['time_base'])*FPS
    if any(p*tick!=n for n,p in enumerate(pts)):
        raise ValueError(f'{path} needs zero-based 24 fps timestamps')


def sources(folder, q, ffprobe):
    for k,s in q['sources'].items():
        p = folder/(k+'.mp4')
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest()!=s['sha256']:
            raise ValueError(f'Check {p}, expected the verified 720 copy from '+s['page'])
        probe(p,s['full_frames'],ffprobe)


def smooth(t):
    t = min(1,max(0,t))
    return t*t*(3-2*t)


def window(move,n,version):
    if version=='A' or n>move['end']:
        return 0.,0.,1.
    t = smooth((n-move['begin'])/(move['end']-move['begin']))
    z = 1+(move['scale']-1)*t
    x,y = move['x']*t,move['y']*t
    if (not np.isfinite([x,y,z]).all() or z<1 or min(x,y)<0 or
            x+W/z>W+.0001 or y+H/z>H+.0001):
        raise ValueError(f'Crop leaves the image at N{n}')
    return x,y,z


def transform(im,window):
    x,y,z = window
    if z==1:
        return im
    matrix = np.array([[z,0,(.5-x)*z-.5],[0,z,(.5-y)*z-.5]])
    return cv2.warpAffine(im,matrix,(im.shape[1],im.shape[0]),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)


def palette(curve):
    g = np.interp(np.arange(256),*zip(*curve))
    # Cool shadows and a warm paper white. Apply the same tone to every shot.
    keys = [0,16,48,104,182,250,255]
    colors = [[6,4,4],[21,15,16],[54,46,46],[109,103,105],
              [180,181,186],[234,245,252],[239,250,255]]
    return np.rint(np.stack([np.interp(g,keys,c) for c in zip(*colors)],axis=1)).astype('uint8')


def title(font):
    im = Image.new('RGBA',(W,H))
    draw = ImageDraw.Draw(im)
    ink = '#fbecdb'
    gold = '#e4a785'
    def text(x,y,msg,sz,c):
        f=ImageFont.truetype(str(font),sz)
        if draw.textlength(msg,font=f)>540:
            raise ValueError('Title too wide')
        draw.text((x,y),msg,font=f,fill=c,anchor='mm')
    text(269,951,'回',109,ink)
    text(451,951,'光',109,ink)
    draw.line((334,956,386,929),gold,1)
    draw.ellipse((357,939,363,945),gold)
    text(360,1062,'A F T E R L I G H T',24,ink)
    return im


def compose(im,n,layer,fade):
    a,b=fade
    if n<=a:
        return im
    block=layer[812:1140]
    alpha=block[:,:,3:4].astype('float32')*(smooth((n-a)/(b-a))/255)
    roi=im[812:1140]
    roi[:]=np.rint(roi*(1-alpha)+block[:,:,2::-1]*alpha).astype('uint8')
    return im


def foley(path,q):
    rng=np.random.default_rng(197)
    size=q['frames']*SR//FPS
    def noise(length,lo,hi):
        y=sosfilt(butter(3,[lo,hi],fs=SR,btype='bandpass',output='sos'),rng.standard_normal(length))
        return y/y.std()
    t=np.arange(size)/SR
    mix=noise(size,67,302)*.013 + noise(size,310,4000)*.0025
    # Room, cloth and floor. The swishes follow movement, not the two sides of the edit.
    for n,duration,gain,lo,hi in [
        (23,.28,.024,330,1980),(59,.35,.014,190,1050),(98,.41,.017,260,1680),
        (131,.69,.024,90,610),(147,.38,.013,720,4080),(176,.5,.027,156,780),
        (203,.84,.017,160,1930),(259,.7,.02,130,730),(305,.29,.025,305,2400),
        (318,.18,.032,720,3700),(344,.29,.019,215,1500),(378,.39,.016,340,1660),
        (396,.18,.011,580,1900)]:
        start=max(0,int((n/FPS-3*duration)*SR))
        stop=min(size,int((n/FPS+3*duration)*SR))
        u=(t[start:stop]-n/FPS)/duration
        mix[start:stop]+=noise(stop-start,lo,hi)*np.exp(-.5*u*u)*gain
    for n,gain in zip(q['impact_frames'],[1.,.78,.63]):
        length=SR//3
        u=np.arange(length)/SR
        hit=noise(length,72,235)*np.exp(-u/.062)*.163
        hit+=noise(length,810,4300)*np.exp(-u/.012)*.095
        hit*=np.clip(u/.0013,0,1)
        start=n*SR//FPS
        mix[start:start+length]+=hit*gain
        mix[start+2020:start+length+2020]+=hit*.12*gain
    mix*=np.clip(np.minimum(t/.14,(size/SR-t)/.71),0,1)
    mix*=.73/np.abs(mix).max()
    with wave.open(str(path),'wb') as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes(np.rint(mix*32767).astype('<i2').tobytes())


def shot_frames(p,shot,curve):
    lut=palette(curve)
    cap=cv2.VideoCapture(str(p))
    try:
        for _ in range(shot['f']):
            if not cap.grab():
                raise ValueError('Cannot reach in point')
        for _ in range(shot['count']):
            ok,im=cap.read()
            if not ok or im.shape[:2]!=(H,W):
                raise ValueError('Source ended early or was rotated')
            gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
            yield cv2.merge([cv2.LUT(gray,c) for c in lut.T])
    finally:
        cap.release()


def movie(a,q,version,layer):
    out=a.out
    video=out/(version+'.mp4')
    cmd=[a.ffmpeg,'-nostdin','-v','error','-n','-f','rawvideo','-s','720x1280',
         '-pix_fmt','bgr24','-r','24','-i','pipe:0','-i',str(out/'floor.wav'),
         '-map','0:v:0','-map','1:a:0','-vf',
         'scale=in_range=pc:out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1,'
         'setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709',
         '-c:v','libx264','-threads','6','-preset','fast','-crf','15','-g','48',
         '-c:a','aac','-b:a','144k','-movflags','+faststart',str(video)]
    count=0
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc, \
         (out/(version+'.csv')).open('x',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f)
        w.writerow(['N','source','F','crop_left','crop_top','scale'])
        try:
            for s in q['shots']:
                if count!=s['n']:
                    raise ValueError('Timeline discontinuity')
                k=s['src']
                for i,im in enumerate(shot_frames(a.folder/(k+'.mp4'),s,q['sources'][k]['curve'])):
                    win=window(q['move'],count,version)
                    im=compose(transform(im,win),count,layer,q['title_fade'])
                    w.writerow([count,k,s['f']+i,*[round(v,7) for v in win]])
                    proc.stdin.write(memoryview(im))
                    count+=1
        finally:
            proc.stdin.close()
        if proc.wait() or count!=q['frames']:
            raise ValueError('Incomplete export')
    probe(video,count,a.ffprobe)


def run(a):
    q=plan()
    sources(a.folder,q,a.ffprobe)
    if a.scale is not None:
        q['move'].update(scale=a.scale,x=a.x,y=a.y)
    for n in range(q['frames']):
        window(q['move'],n,'B')
    layer=title(a.font)
    a.out.mkdir(parents=True,exist_ok=False)
    layer.save(a.out/'title.png')
    foley(a.out/'floor.wav',q)
    for version in 'AB':
        movie(a,q,version,np.asarray(layer))
    q['cuts']=[s['n'] for s in q['shots'][1:]]
    q['cues']=[dict(first=s['n']+1,last=s['n']+s['count']) for s in q['shots']]
    q['impacts']=[dict(name='floor',resolve_offset=n,blender_frame=n+1) for n in q['impact_frames']]
    (a.out/'timeline.json').write_text(json.dumps(q,ensure_ascii=False,indent=2)+'\n','utf8')
    print('A original framing, B moving crop. Same shots and Foley.',a.out)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--font',default='C:/Windows/Fonts/NotoSerifSC-VF.ttf',type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    for arg in ['scale','x','y']:
        p.add_argument('--'+arg,type=float)
    args=p.parse_args()
    if sum(v is None for v in [args.scale,args.x,args.y]) not in (0,3):
        p.error('Give --scale --x --y together')
    run(args)
