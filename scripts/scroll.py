"""Reframe an sRGB artwork into an annotated portrait tour. No image synthesis or downloads."""
import argparse
import base64
import csv
from fractions import Fraction
from functools import lru_cache
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
import wave

import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageOps

from wing import ROOT, encode, probe, save
from atrium import rgb

ART=ROOT/'assets/scroll.jpg'
PLAN=ROOT/'references/scroll.json'
W,H,V=900,1600,1080
FPS=25
IVORY='#f3ebd8'
MUTED='#bdbeae'
GOLD='#edc889'
RED='#963e2f'
INK='#112827'


def image(file):
    with Image.open(file) as im:
        if im.mode!='RGB' or im.format not in ('JPEG','PNG','TIFF') or getattr(im,'n_frames',1)!=1:
            raise ValueError('Use one flattened RGB JPEG, PNG or TIFF already converted to sRGB')
        return ImageOps.exif_transpose(im).copy()


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def validate(src,p,file):
    if tuple(p['size'])!=src.size or sha(file)!=p['sha256']:
        raise ValueError('Image version mismatch. Re-mark on this file with init')
    if p['fps']!=FPS or not 1<=len(p['shots'])<=30:
        raise ValueError('Expected 1 to 30 shots at 25 fps')
    if not all(isinstance(p[k],str) and p[k].strip() and '\n' not in p[k] and len(p[k])<=92
               for k in ('title','credit','source')):
        raise ValueError('Use a short single-line title and credits')
    iw,ih=src.size
    if not 1.5<=iw/ih<=40:
        raise ValueError('Use a landscape image (1.5 to 40 times as wide as tall)')
    for i,r in enumerate(p['shots'],1):
        a,b,n=r['in_hold'],r['out_hold'],r['frames']
        if (any(type(t)!=int or t<0 for t in (a,b,n)) or not 25<=n<=750 or n-a-b<2):
            raise ValueError('Timing in shot '+str(i))
        if not all(isinstance(r[k],str) and r[k].strip() and '\n' not in r[k] and len(r[k])<=40
                   for k in ('label','text')):
            raise ValueError('Use one line of text per shot')
        for key in ('mark','start','end'):
            if not all(type(v) in (float,int) and math.isfinite(v) for v in r[key]):
                raise ValueError('Non-numeric position')
        u,v=r['mark']
        if not (0<=u<iw and 0<=v<ih):
            raise ValueError('Mark outside image')
        for k in ('start','end'):
            x,y,w=r[k]
            if not (w>=W and x-w*.5>=-1e-5 and x+w*.5<=iw+1e-5 and
                    y-.6*w>=-1e-5 and y+.6*w<=ih+1e-5):
                raise ValueError(f'Outside source or upsampled at shot {i} {k}')
            if abs(x-u)>.46*w or abs(y-v)>.55*w:
                raise ValueError(f'Mark too close to edge at shot {i} {k}')


def init(file,src,dest):
    w,h=src.size
    if h<V or w<W:
        raise ValueError(f'{w}x{h} source too small for a native 900x1080 crop')
    size=min(5*h//6,w,1800)
    n=max(1,min(6,math.floor(w/size)))
    records=[]
    for j in range(n):
        x=round(w-(.5+j)*w/n,3)
        y=h/2
        records.append(dict(label='局部',text='请为此镜填写一句解说。',mark=[x,y],
                    start=[x,y,size],end=[x,y,max(900,round(.75*size))],frames=100,in_hold=10,out_hold=15))
    p=dict(title='长卷导览',credit='请填写作者和画名',source='请填写来源与编号',
           size=[w,h],sha256=sha(file),fps=FPS,shots=records)
    validate(src,p,file)
    save(dest,p)


def camera(r,j):
    t=min(1,max(0,(j-r['in_hold'])/(r['frames']-r['out_hold']-1-r['in_hold'])))
    t=t*t*(3-2*t)
    a,b=r['start'],r['end']
    # Log interpolation of field width. A geometric mean cannot exceed the arithmetic mean.
    return (a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t,
            a[2]*(b[2]/a[2])**t)


def project(box,xy):
    x,y,w=box
    return W*.5+(xy[0]-x)*W/w,V*.5+(xy[1]-y)*W/w


def rows(p):
    n=0
    for i,r in enumerate(p['shots']):
        for j in range(r['frames']):
            box=camera(r,j)
            x,y=project(box,r['mark'])
            if not 0<=x<W or not 0<=y<V:
                raise ValueError('Check mark in motion')
            yield n,i,j,box,x,y
            n+=1


def measure(p,out):
    seq=list(rows(p))
    a,b=seq[0][3][0],seq[-1][3][0]
    iw,ih=p['size']
    width=min(1540,ih/1.2,iw)
    a,b=(max(width/2,min(iw-width/2,x)) for x in (a,b))
    baseline=[(a+(b-a)*i/(len(seq)-1),ih/2,width) for i in range(len(seq))]
    def inside(pos):
        return .2*W<=pos[0]<=.8*W and .2*V<=pos[1]<=.8*V
    result=[]
    for i,r in enumerate(p['shots']):
        group=[z for z in seq if z[1]==i]
        direct=sum(inside(z[-2:]) for z in group)
        fixed=sum(inside(project(box,r['mark'])) for box in baseline)
        jumps=[math.dist(z[-2:],y[-2:]) for z,y in zip(group,group[1:])]
        result.append(dict(shot=i+1,label=r['label'],first=group[0][0],last=group[-1][0],
            inside_frames=direct,baseline_frames=fixed,max_mark_step_px=round(max(jumps),3),
            at_cut_px=round(math.dist(seq[group[0][0]-1][-2:],group[0][-2:]),3) if i else None))
    with (out/'frames.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['N','shot','local_N','source_cx','source_cy','source_width','mark_x','mark_y','linear_cx'])
        for n,i,j,box,x,y in seq:
            w.writerow([n,i+1,j,*[round(v,4) for v in (*box,x,y,baseline[n][0])]])
    save(out/'metrics.json',dict(width=width,start=a,end=b,shots=result))
    save(out/'timeline.json',dict(width=W,height=H,frames=len(seq),fps=FPS,
         cuts=[v['first'] for v in result[1:]],impacts=[],
         cues=[dict(first=v['first']+1,last=v['last']+1) for v in result]))
    return result


@lru_cache(None)
def font(file,size):
    f=ImageFont.truetype(str(file),size)
    try:
        axes=f.get_variation_axes()
        if len(axes)==1 and axes[0]['minimum']<=550<=axes[0]['maximum']:
            f.set_variation_by_axes([550])
    except OSError:
        pass
    return f


def label(d,xy,text,file,size,limit,col=IVORY,anchor='lm'):
    while size>=18:
        f=font(file,size)
        if d.textlength(text,font=f)<=limit:
            d.text(xy,text,font=f,fill=col,anchor=anchor)
            return
        size-=1
    raise ValueError('Shorten text: '+text)


def crop(src,box):
    x,y,w=box
    # Pixel centres for a continuous crop, sampled at 2x and integrated over each output pixel.
    scale=w/(2*W)
    M=np.array([[scale,0,x-w/2+(scale-1)/2],[0,scale,y-.6*w+(scale-1)/2]])
    # Local ROI keeps OpenCV dimensions and coordinates within its remap limits.
    x0=max(0,math.floor(x-w/2)-4)
    y0=max(0,math.floor(y-.6*w)-4)
    M[0,2]-=x0
    M[1,2]-=y0
    tile=src[y0:math.ceil(y+.6*w)+4,x0:math.ceil(x+w/2)+4]
    big=cv2.warpAffine(tile,M,(W*2,V*2),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,
                       borderMode=cv2.BORDER_REPLICATE)
    return Image.fromarray(cv2.resize(big,(W,V),interpolation=cv2.INTER_AREA))


class Tour:
    def __init__(self,art,p,file,hint=True):
        self.plan,self.file,self.hint=p,file,hint
        self.src=np.asarray(art)
        self.thumb=ImageOps.contain(art,(790,130),Image.Resampling.LANCZOS)
        self.tx=(W-self.thumb.width)//2
        self.ty=1398-self.thumb.height//2
        self.pages=[self.panel(i) for i in range(len(p['shots']))]

    def panel(self,i):
        p=self.plan
        r=p['shots'][i]
        out=Image.new('RGB',(W,H),INK)
        d=ImageDraw.Draw(out)
        d.rectangle((0,V,899,V+3),fill='#ae8356')
        d.rounded_rectangle((55,1137,114,1197),radius=4,fill=RED,outline='#c8845b',width=1)
        label(d,(85,1165),f'{i+1:02d}',self.file,29,55,anchor='mm')
        label(d,(135,1164),r['label'],self.file,43,215,GOLD)
        label(d,(845,1167),p['credit'],self.file,28,474,MUTED,'rm')
        label(d,(55,1262),r['text'],self.file,44,790)
        out.paste(self.thumb,(self.tx,self.ty))
        d.line((55,1492,845,1492),fill='#52605a',width=1)
        label(d,(55,1533),p['title'],self.file,27,205,GOLD)
        label(d,(845,1533),p['source'],self.file,22,575,MUTED,'rm')
        return out

    def picture(self,state):
        n,i,j,box,px,py=state
        im=self.pages[i].copy()
        im.paste(crop(self.src,box),(0,0))
        draw=ImageDraw.Draw(im,'RGBA')
        if self.hint:
            alpha=min(1.,max(0,(j-12)/9),max(0,(59-j)/10))
            if alpha>0:
                rad=49+round(9*(1-alpha))
                x,y=round(px),round(py)
                bounds=(x-rad,y-rad,x+rad,y+rad)
                if 0<bounds[0] and 0<bounds[1] and bounds[2]<W and bounds[3]<V:
                    for a in (25,115,205,295):
                        draw.arc(bounds,a,a+40,fill=(52,38,26,int(135*alpha)),width=5)
                        draw.arc(bounds,a,a+40,fill=(255,239,167,int(252*alpha)),width=3)
        tx,ty=self.tx,self.ty
        x,y,w=box
        sx,sy=self.thumb.width/self.src.shape[1],self.thumb.height/self.src.shape[0]
        left,right=round(tx+(x-w/2)*sx),round(tx+(x+w/2)*sx)
        top,bottom=round(ty+(y-.6*w)*sy),round(ty+(y+.6*w)*sy)
        if left>tx:draw.rectangle((tx,ty,left-1,ty+self.thumb.height-1),fill=(5,18,18,70))
        if right<tx+self.thumb.width:draw.rectangle((right,ty,tx+self.thumb.width-1,ty+self.thumb.height-1),fill=(5,18,18,70))
        draw.rectangle((left-2,top-2,right+2,bottom+2),outline=INK,width=6)
        draw.rectangle((left,top,right,bottom),outline='#ffda82',width=3)
        return im


def chart(tour,out):
    p=tour.plan
    k=len(p['shots'])
    page=Image.new('RGB',(1440,182+math.ceil(k/3)*656),INK)
    d=ImageDraw.Draw(page)
    label(d,(40,59),p['title'],tour.file,53,540,GOLD)
    label(d,(1400,63),p['credit'],tour.file,32,765,IVORY,'rm')
    for state in rows(p):
        n,i,j,box,x,y=state
        if j!=min(p['shots'][i]['frames']//2,35):continue
        col,row=i%3,i//3
        l,t=40+459*col,131+656*row
        piece=tour.picture(state).crop((0,0,W,V)).resize((438,526),Image.Resampling.LANCZOS)
        page.paste(piece,(l,t))
        label(d,(l,t+565),f'{i+1:02d}   '+p['shots'][i]['label'],tour.file,29,302,GOLD)
        label(d,(l+438,t+565),'N'+str(n),tour.file,23,120,MUTED,'rm')
        label(d,(l,t+612),p['shots'][i]['text'],tour.file,23,438)
    label(d,(40,page.height-39),p['source'],tour.file,21,1350,MUTED)
    page.save(out/'scroll.jpg',quality=94,subsampling=0)


def srt(p,out):
    def stamp(n):
        s=n*40
        return f'{s//3600000:02}:{s//60000%60:02}:{s//1000%60:02},{s%1000:03}'
    n=0
    with (out/'zh.srt').open('x',encoding='utf-8-sig',newline='\n') as f:
        for i,r in enumerate(p['shots'],1):
            f.write(f"{i}\n{stamp(n)} --> {stamp(n+r['frames'])}\n{r['text']}\n\n")
            n+=r['frames']


def render(args,src,p):
    cv2.setNumThreads(3)
    count=sum(r['frames'] for r in p['shots'])
    tour=Tour(src,p,args.font,not args.clean)
    if args.wav:
        with wave.open(str(args.wav),'rb') as w:
            ch,sz,hz,length=w.getparams()[:4]
            if args.wav.suffix.lower()!='.wav' or ch not in (1,2) or (sz,hz,length)!=(2,48000,1920*count):
                raise ValueError('Use matching-length 48 kHz 16-bit mono or stereo WAV')
    dest=args.out
    dest.mkdir(parents=True)
    save(dest/'plan.json',p)
    measure(p,dest)
    srt(p,dest)
    chart(tour,dest)
    if args.sheet:return
    movie=dest/'film.mp4'
    seq=(tour.picture(r).tobytes() for r in rows(p))
    encode(movie,seq,(W,H),args.wav,args.ffmpeg,rgb=True,crf=16,fps=Fraction(FPS),count=count)
    probe(movie,args.ffprobe,(W,H),count,Fraction(FPS))
    worst=0.
    checkpoints=set()
    n=0
    for r in p['shots']:
        checkpoints.update([n,n+min(35,r['frames']-1),n+r['frames']//2,n+r['frames']-1])
        n+=r['frames']
    for state,decoded in zip(rows(p),rgb(movie,(W,H),0,count,args.ffmpeg),strict=True):
        if state[0] in checkpoints:
            err=float(cv2.absdiff(np.asarray(tour.picture(state)),decoded).mean())
            worst=max(worst,err)
            if err>7:raise ValueError('Check RGB at '+str(state[0]))
    save(dest/'verified.json',dict(count=count,samples=sorted(checkpoints),worst_rgb_mae=round(worst,4)))


def desk(src,p,file):
    template=(ROOT/'assets/scroll.html').read_text('utf-8-sig')
    if template.count('__STUDIO_DATA__')!=1:raise ValueError('Expected one embedded data tag')
    src.thumbnail((8000,3000),Image.Resampling.LANCZOS)
    data=BytesIO()
    src.save(data,'JPEG',quality=91,subsampling=0)
    q=json.dumps(dict(plan=p,image=base64.b64encode(data.getvalue()).decode()),
                 ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    with file.open('x',encoding='utf8') as f:
        f.write(template.replace('__STUDIO_DATA__',q))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='job',required=True)
    for action in ('init','desk','render'):
        c=sub.add_parser(action)
        c.add_argument('out',type=Path)
        c.add_argument('--image',type=Path,default=ART)
        if action!='init':c.add_argument('--plan',type=Path,default=PLAN)
        if action=='render':
            c.add_argument('--font',type=Path,required=True)
            c.add_argument('--clean',action='store_true',help='Omit the short focus cue on the art')
            c.add_argument('--sheet',action='store_true',help='Save statistics, chart and SRT only')
            c.add_argument('--wav',type=Path)
            c.add_argument('--ffmpeg',default='ffmpeg')
            c.add_argument('--ffprobe',default='ffprobe')
    a=parser.parse_args()
    source=image(a.image)
    if a.job=='init':
        init(a.image,source,a.out)
    else:
        plan=json.loads(a.plan.read_text('utf-8-sig'))
        validate(source,plan,a.image)
        if a.job=='desk':desk(source,plan,a.out)
        else:render(a,source,plan)
