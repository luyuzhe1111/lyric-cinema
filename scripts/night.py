"""Offline traffic study. Compare sampled frames, two averages and brightest-pixel selection."""
import argparse
import base64
from collections import deque
import csv
from io import BytesIO
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from atrium import rgb, source
from wing import ROOT, encode, probe, save

MODES = ('single', 'code', 'light', 'peak')
DEFAULT = dict(mode='peak', window=12, step=1)
_u = np.arange(256, dtype=np.float64)/255
LINEAR = np.where(_u < .081, _u/4.5, ((_u+.099)/1.099)**(1/.45))


def forward(x):
    x = np.clip(x, 0, 1)
    y = np.where(x < .018, 4.5*x, 1.099*x**.45-.099)
    return np.floor(255*y+.5).astype(np.uint8)


def check(p):
    if not isinstance(p,dict) or set(p)!=set(DEFAULT) or p['mode'] not in MODES:
        raise ValueError('Export the three fields mode, window and step from the night desk')
    for k,top in [('window',16), ('step',8)]:
        if type(p[k]) is not int or not 1<=p[k]<=top:
            raise ValueError(f'{k} must be an integer in 1..{top}')
    return p


def luminance(frame):
    return (.2126*LINEAR[frame[:,:,0]] + .7152*LINEAR[frame[:,:,1]]
            + .0722*LINEAR[frame[:,:,2]])


class History:
    """Reset per shot. A peak is a whole triplet from one time, not channel-wise max."""
    def __init__(self, p):
        self.mode = check(p)['mode']
        self.items = deque(maxlen=1 if self.mode=='single' else p['window'])

    def add(self, frame):
        y = luminance(frame) if self.mode=='peak' else None
        self.items.append((frame,y))

    def picture(self):
        last,y = self.items[-1]
        if len(self.items)==1:
            return last
        if self.mode=='peak':
            best = y.copy()
            out = last.copy()
            for frame,score in reversed(self.items):
                take = score>best
                cv2.copyTo(frame,take.astype(np.uint8),out)
                np.maximum(best,score,out=best)
            return out
        if self.mode=='code':
            total = np.zeros(last.shape,dtype=np.uint16)
            for frame,_ in self.items:
                total += frame
            return ((total+len(self.items)//2)//len(self.items)).astype(np.uint8)
        total = np.zeros(last.shape,dtype=np.float64)
        for frame,_ in self.items:
            total += LINEAR[frame]
        return forward(total/len(self.items))


def matte(size, boxes, feather):
    w,h = size
    if not 0<=feather<=256:
        raise ValueError('Use 0..256 pixels of feather')
    if not boxes:
        return None
    a = np.zeros((h,w),dtype=np.uint8)
    for x,y,b,c in boxes:
        if b<=0 or c<=0 or x<0 or y<0 or x+b>w or y+c>h:
            raise ValueError('Keep rectangles must fit the image')
        a[y:y+c,x:x+b] = 1
    if feather:
        dist = cv2.distanceTransform(1-a,cv2.DIST_L2,5)
        t = np.clip(1-dist/feather,0,1)
        return (t*t*(3-2*t))[:,:,None]
    return a[:,:,None].astype(np.float32)


def protect(effect, frame, weight):
    if weight is None:
        return effect
    return np.rint(effect*(1-weight)+frame*weight).astype(np.uint8)


def process(stream, p, start=0, resets=(), weight=None):
    engine = History(p)
    cuts = set(resets)
    for i,pic in enumerate(stream):
        f = start+i
        if f in cuts:
            engine.items.clear()
        engine.add(pic)
        if i%p['step']==0:
            yield f+1-len(engine.items),f,protect(engine.picture(),pic,weight)


def desk(dest, stream, fps, start, width, title, settings):
    template = (ROOT/'assets/night.html').read_text('utf-8-sig')
    key = '__STUDIO_DATA__'
    if template.count(key)!=1:
        raise ValueError('Expected one data field in night.html')
    images = []
    for a in stream:
        h,w = a.shape[:2]
        scale = min(1,width/w,720/h)
        size = max(1,round(w*scale)),max(1,round(h*scale))
        img = Image.fromarray(a).resize(size,Image.Resampling.LANCZOS)
        b = BytesIO()
        img.save(b,'PNG',compress_level=2)
        images.append('data:image/png;base64,'+base64.b64encode(b.getvalue()).decode('ascii'))
    data = dict(title=title,fps=str(fps),start=start,width=size[0],height=size[1],
                images=images,preset=check(settings))
    payload = json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    with dest.open('x',encoding='utf8',newline='\n') as fp:
        fp.write(template.replace(key,payload))


def run(a):
    cv2.setNumThreads(2)
    size,rate,length = source(a.video,a.ffprobe)
    if a.start<0 or a.count<1 or a.start+a.count>length:
        raise ValueError('Choose a range wholly inside the source')
    p = check(json.loads(a.preset.read_text('utf-8-sig')) if a.preset else DEFAULT)
    stream = rgb(a.video,size,a.start,a.count,a.ffmpeg)
    if a.action=='desk':
        if not 16<=a.count<=120 or not 240<=a.width<=800:
            raise ValueError('Preview 16–120 frames, width 240–800')
        desk(a.out,stream,rate,a.start,a.width,a.title,p)
        return
    if any(not a.start<x<a.start+a.count for x in a.reset):
        raise ValueError('Each reset must mark the first frame of a new shot within this range')
    if any(d%2 for d in size):
        raise ValueError('Need even width and height for 4:2:0')
    weight = matte(size,a.keep,a.feather)
    a.out.mkdir(parents=True)
    count = (a.count+p['step']-1)//p['step']
    save(a.out/'recipe.json',dict(file=a.video.name,size=size,fps=str(rate),start=a.start,
         count=a.count,output_frames=count,settings=p,reset=a.reset,keep=a.keep,feather=a.feather))
    def pixels():
        with (a.out/'frames.csv').open('x',encoding='utf-8-sig',newline='') as fp:
            log = csv.writer(fp)
            log.writerow(['N','F_first','F_current','samples','span_ms'])
            for n,(first,last,pic) in enumerate(process(stream,p,a.start,a.reset,weight)):
                log.writerow([n,first,last,1+last-first,round(float((last-first)*1000/rate),4)])
                yield pic.tobytes()
    path = a.out/'silent.mp4'
    encode(path,pixels(),size,None,a.ffmpeg,rgb=True,crf=15,fps=rate,count=count)
    probe(path,a.ffprobe,size,count,rate)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='action',required=True)
    for job in ('desk','render'):
        c = sub.add_parser(job)
        c.add_argument('video',type=Path)
        c.add_argument('out',type=Path)
        c.add_argument('--start',type=int,default=0)
        c.add_argument('--count',type=int,default=96)
        c.add_argument('--preset',type=Path)
        c.add_argument('--ffmpeg',default='ffmpeg')
        c.add_argument('--ffprobe',default='ffprobe')
        if job=='desk':
            c.add_argument('--width',type=int,default=512)
            c.add_argument('--title',default='路口换灯')
        else:
            c.add_argument('--reset',type=int,nargs='+',default=[],help='Absolute first frame of each later shot')
            c.add_argument('--keep',type=int,nargs=4,action='append',default=[],metavar=('X','Y','W','H'))
            c.add_argument('--feather',type=int,default=8)
    run(cli.parse_args())
