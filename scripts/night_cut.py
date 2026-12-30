"""Rebuild a 25.025-second city montage using four local, version-matched licensed clips."""
import argparse
import csv
from fractions import Fraction
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from night import ROOT, process, matte, rgb, source, encode, probe, save

FPS = Fraction(24000,1001)
SIZE = (1280,720)
AMBER = '#ffc67c'
WHITE = '#f5f3e9'
AQUA = '#74d7d1'
DARK = '#0a1422'


def plan():
    q = json.loads((ROOT/'references/night.json').read_bytes())
    n = 0
    for s in q['shots']:
        p = s['preset']
        last = s['f']+(s['count']-1)*p['step']
        if not (s['n']==n and s['count']>0 and 0<=s['f']<=s['hero']<=last<q['sources'][s['src']]['frames']):
            raise ValueError(f'Check shot at {n}')
        if (s['hero']-s['f'])%p['step']:
            raise ValueError('Choose a sampled frame for the sheet')
        n += s['count']
    if (n,q['credits'],q['frames'],Fraction(q['fps']),tuple(q['size']))!=(544,56,600,FPS,SIZE):
        raise ValueError('Rebuild the card and sound cues for the new edit')
    return q


def verify(q, folder):
    for k,t in q['sources'].items():
        p = folder/(k+'.mp4')
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=t['sha256']:
            raise ValueError('Check the licensed 720p version at '+t['page'])
        if source(p,'ffprobe')!=(SIZE,FPS,t['frames']):
            raise ValueError('Check rate and raster for '+k)


def font(file,px,weight=560):
    f = ImageFont.truetype(str(file),px)
    try:
        axes = f.get_variation_axes()
        if len(axes)==1 and axes[0]['minimum']<=weight<=axes[0]['maximum']:
            f.set_variation_by_axes([weight])
    except OSError:
        pass
    return f


def cards(file):
    """Small animated intersection, designed specifically for the end credit."""
    rng = np.random.default_rng(606)
    y,x = np.mgrid[:720,:1280]
    sky = np.array([7,14,25])+np.exp(-((x-991)/492)**2-((y-263)/337)**2)[...,None]*[6,22,33]
    sky += rng.normal(0,1.12,(720,1280,1))
    sky = Image.fromarray(np.uint8(sky))
    base = Image.new('RGBA',(2560,1440))
    d = ImageDraw.Draw(base)
    d.text((182,355),'城市夜行     /     光轨习作',font=font(file,54),fill=AMBER,anchor='lm')
    for i,c in enumerate('借一盏红灯'):
        d.text((170+i*226,601),c,anchor='lm',font=font(file,194,640),fill=WHITE)
    d.line((188,785,330,785),fill=AMBER,width=5)
    d.text((185,888),'多地实拍选辑    ·    过桥镜头四倍速叠帧',fill='#c3d4d7',font=font(file,48),anchor='lm')
    d.text((185,1222),'画面   Mixkit      /      声音   后期拟制',fill='#a2b6be',font=font(file,41),anchor='lm')
    t = np.linspace(0,1,801)
    for index in range(2):
        u = t if index==0 else 1-t
        X = 884+214*np.sin(4.7*u-1.35) if index==0 else 1340-550*u
        Y = 765-850*u if index==0 else 696-730*u+84*np.sin(u*5.4)
        for off in (-36,-15,15,36):
            d.line([(int(2*a+2*off),int(2*b)) for a,b in zip(X,Y)],fill=(73,104,121,163),width=3)
    for px,py,r,col in [(1872,425,11,AMBER),(1437,943,9,AQUA),(2281,1094,8,AMBER)]:
        d.ellipse((px-r,py-r,px+r,py+r),fill=col)
    sky = Image.alpha_composite(sky.convert('RGBA'),base.resize(SIZE,Image.Resampling.LANCZOS)).convert('RGB')
    for j in range(56):
        glow = np.zeros((720,1280,3),np.uint8)
        for i in range(10):
            v = (j/60+i*.179)%1
            c = (255,149,65) if i%2==0 else (108,223,220)
            for z in range(22):
                a = (v-.154+z*.007, v-.147+z*.007)
                if a[0]<0:continue
                pts=[]
                for u in a:
                    if i%2==0:
                        xx,yy = 884+214*np.sin(4.7*u-1.35)+(25 if i%4 else -25),765-850*u
                    else:
                        xx,yy = 1340-550*u+(25 if i%4==1 else -25),696-730*u+84*np.sin(u*5.4)
                    pts.append((round(xx),round(yy)))
                cv2.line(glow,*pts,tuple(round(k*((z+1)/22)**1.3) for k in c),2,cv2.LINE_AA)
        halo = cv2.GaussianBlur(glow,(25,25),5)
        im = cv2.add(np.asarray(sky),cv2.addWeighted(glow,1,halo,1.8,0))
        yield im


def caption(file):
    im = Image.new('RGBA',(424,106))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((42,32,380,92),radius=6,fill=(9,20,31,218))
    d.line((62,50,62,74),fill=AMBER,width=4)
    d.text((78,61),'桥上车流    /    4 倍速    ·    择亮',font=font(file,22),anchor='lm',fill=WHITE)
    return np.asarray(im).astype(np.float32)


def pictures(folder,q,file):
    label = caption(file)
    for s in q['shots']:
        p = s['preset']
        seq = rgb(folder/(s['src']+'.mp4'),SIZE,s['f'],1+(s['count']-1)*p['step'],'ffmpeg')
        weight = matte(SIZE,s['keep'],24)
        for i,(_,_,im) in enumerate(process(seq,p,s['f'],weight=weight)):
            if s['src']=='13' and i<78:
                a = label[:,:,3:]/255*min(1,(i+1)/6,(78-i)/9)
                im = im.copy()
                im[:106,:424] = np.rint((1-a)*im[:106,:424]+a*label[:,:,:3])
            yield im
    yield from cards(file)


def schedule(q,out):
    cuts=[s['n'] for s in q['shots'][1:]]+[544]
    edges=[0]+cuts+[600]
    marks = [36,39,110,187,288,407,441,481,521]
    save(out/'timeline.json',dict(fps=str(FPS),frames=600,width=1280,height=720,cuts=cuts,
          impacts=[dict(resolve_offset=n,blender_frame=n+1) for n in marks],
          cues=[dict(first=a+1,last=b) for a,b in zip(edges,edges[1:])]))
    with (out/'frames.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w = csv.writer(f)
        w.writerow(['N','id','F_first','F_current','mode','first_sample'])
        for s in q['shots']:
            p=s['preset']
            for j in range(s['count']):
                cur=s['f']+p['step']*j
                n=s['n']+j
                w.writerow([n,s['src'],max(s['f'],cur-p['window']+1),cur,p['mode'],n*2002])
        for n in range(544,600):
            w.writerow([n,'credit',n-544,n-544,'graphic',n*2002])


def chart(q,video,file,out):
    labels=['换灯前后','在桥上留下车灯','回到实际播放速度','接近来车','再次经过路口','片尾线图']
    marks=[s['n']+(s['hero']-s['f'])//s['preset']['step'] for s in q['shots']]+[571]
    page=Image.new('RGB',(1440,1510),DARK)
    d=ImageDraw.Draw(page)
    d.text((43,75),'借一盏红灯',fill=WHITE,font=font(file,55,640),anchor='lm')
    d.text((1394,82),'五个镜头与片尾    /    多地选辑',fill=AMBER,font=font(file,27),anchor='rm')
    for n,pic in enumerate(rgb(video,SIZE,0,600,'ffmpeg')):
        if n not in marks:continue
        i=marks.index(n)
        x,y=43+i%2*692,147+i//2*441
        page.paste(Image.fromarray(pic).resize((660,371),Image.Resampling.LANCZOS),(x,y))
        d.text((x,y+401),f'{i+1:02d}    '+labels[i],font=font(file,26),fill=WHITE,anchor='lm')
        d.text((x+660,y+401),'N'+str(n),font=font(file,23),fill=AQUA,anchor='rm')
    d.text((43,1473),'Mixkit     /     取自实际输出，N 从零开始。',font=font(file,20),fill='#aabcc8',anchor='lm')
    page.save(out/'night.jpg',quality=93,subsampling=0)


def render(folder,out,file):
    from night_sound import build
    cv2.setNumThreads(3)
    q = plan()
    verify(q,folder)
    out.mkdir(parents=True)
    schedule(q,out)
    build(out/'sound')
    movie = out/'film.mp4'
    encode(movie,(pic.tobytes() for pic in pictures(folder,q,file)),SIZE,out/'sound/mix.wav',
           'ffmpeg',rgb=True,crf=15,fps=FPS,count=600)
    probe(movie,'ffprobe',SIZE,600,FPS)
    chart(q,movie,file,out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('takes',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--font',type=Path,required=True)
    args = p.parse_args()
    render(args.takes,args.out,args.font)
