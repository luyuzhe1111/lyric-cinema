"""Measure screen displacement of two or three textured patches in a single CFR shot."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw
from atrium import rgb, source
from wing import save
from clay import font, INK, TERRA, PAPER

COLORS = ['#ffbf63','#a8ded2','#f79d9d']


def track(movie, start, count, boxes, radius, ffmpeg, ffprobe):
    (w,h),fps,length = source(movie,ffprobe)
    if not 0<=start<=length-count or not 3<=count<=2400 or not 3<=radius<=300:
        raise ValueError('Check start, count (3–2400) and pixel search radius (3–300)')
    if not 2<=len(boxes)<=3:
        raise ValueError('Choose 2 or 3 boxes in the same frame')
    for x,y,tw,th in boxes:
        if min(x,y)<0 or min(tw,th)<16 or x+tw>w or y+th>h:
            raise ValueError('Choose a patch at least 16x16 inside the frame')
    prev = [box[:2] for box in boxes]
    refs, rows, pictures = [], [], {}
    for i,pic in enumerate(rgb(movie,(w,h),start,count,ffmpeg)):
        gray = cv2.cvtColor(pic,cv2.COLOR_RGB2GRAY)
        for k,(x0,y0,tw,th) in enumerate(boxes):
            x,y = prev[k]
            label = 'ABC'[k]
            if i==0:
                patch = gray[y:y+th,x:x+tw].copy()
                if patch.std()<7:
                    raise ValueError(label+': pick a more distinctive texture')
                refs.append(patch)
            l,t = max(0,x-radius),max(0,y-radius)
            roi = gray[t:y+th+radius,l:x+tw+radius]
            m = cv2.matchTemplate(roi,refs[k],cv2.TM_CCOEFF_NORMED)
            _,score,_,(u,v) = cv2.minMaxLoc(m)
            xx,yy = l+u,t+v
            if score<.76 or abs(x-xx)>=radius or abs(y-yy)>=radius:
                raise ValueError(f'Inspect patch {label} at F{start+i}, match {score:.3f}. '
                                 'Check occlusion, motion, scale and cuts.')
            prev[k] = xx,yy
            rows.append(dict(frame=start+i,id=label,x=xx,y=yy,dx=xx-x0,dy=yy-y0,score=round(score,5)))
        if i in (0,count//2,count-1):
            pictures[start+i] = (Image.fromarray(pic),list(prev))
    return rows,pictures,fps


def poster(pictures, boxes, data, file, path):
    w,h = next(iter(pictures.values()))[0].size
    if w<h:
        tw,th = 408,round(408*h/w)
    else:
        tw,th = 504,round(504*h/w)
    if th>1400:
        raise ValueError('View the CSV directly for extremely tall images')
    W = 3*(tw+22)+58
    page = Image.new('RGB',(W,th+684),INK)
    d = ImageDraw.Draw(page)
    d.text((40,58),'同一镜头里，哪一层走得远？',font=font(file,43),fill=PAPER,anchor='lm')
    d.text((W-40,62),'每帧回到首帧找同一块纹理',font=font(file,24),fill=TERRA,anchor='rm')
    for i,(n,(img,coords)) in enumerate(pictures.items()):
        l = 40+i*(tw+22)
        page.paste(img.resize((tw,th),Image.Resampling.LANCZOS),(l,126))
        for k,(x,y) in enumerate(coords):
            a,b = l+round(tw*x/w),126+round(th*y/h)
            r,s = round(tw*boxes[k][2]/w),round(th*boxes[k][3]/h)
            d.rectangle((a-1,b-1,a+r+1,b+s+1),outline=INK,width=4)
            d.rectangle((a,b,a+r,b+s),outline=COLORS[k],width=2)
            d.text((min(a+2,l+tw-23),max(137,b-16)),'ABC'[k],font=font(file,21,720),
                   fill=COLORS[k],stroke_width=2,stroke_fill=INK,anchor='lm')
        d.text((l,th+154),f'F{n}',font=font(file,25),fill=PAPER,anchor='lm')
    x0,x1 = 115,W-70
    y0,y1 = th+278,th+498
    lo,hi = min(r['dx'] for r in data),max(r['dx'] for r in data)
    if lo==hi:
        lo -= 1
        hi += 1
    f0,f1 = min(pictures),max(pictures)
    d.text((40,th+220),'相对第一帧的水平位移    /    原图像素，向右为正',font=font(file,26),fill=PAPER,anchor='lm')
    for j in range(5):
        y = y1-(y1-y0)*j/4
        d.line((x0,y,x1,y),fill='#5c5149')
        d.text((x0-15,y),f'{lo+(hi-lo)*j/4:.1f}',font=font(file,20),fill=PAPER,anchor='rm')
    for f in pictures:
        x = x0+(f-f0)*(x1-x0)/(f1-f0)
        d.text((x,y1+30),f'F{f}',font=font(file,20),fill=PAPER,anchor='mm')
    for k,box in enumerate(boxes):
        lab = 'ABC'[k]
        rr = [r for r in data if r['id']==lab]
        pts = [(x0+(x1-x0)*(r['frame']-f0)/(f1-f0), y1-(y1-y0)*(r['dx']-lo)/(hi-lo)) for r in rr]
        d.line(pts,fill=COLORS[k],width=4)
        ex,ey = pts[-1]
        d.ellipse((ex-6,ey-6,ex+6,ey+6),fill=COLORS[k])
        last = rr[-1]
        d.text((40+k*(tw+22),y1+91),f"{lab}    横移 {last['dx']:+d}    纵移 {last['dy']:+d}",font=font(file,26),fill=COLORS[k],anchor='lm')
    d.text((40,y1+146),'方框随纹理移动。匹配分数只能帮助排查丢失，无法据此换算机位距离。',font=font(file,22),fill='#c5b8aa',anchor='lm')
    page.save(path,quality=94,subsampling=0)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('video',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--start',required=True,type=int)
    p.add_argument('--count',required=True,type=int)
    p.add_argument('--box',type=int,nargs=4,action='append',required=True,metavar=('X','Y','W','H'))
    p.add_argument('--radius',type=int,default=28)
    p.add_argument('--font',type=Path,help='Chinese font for optional comparison sheet')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    a = p.parse_args()
    rows,pictures,fps = track(a.video,a.start,a.count,a.box,a.radius,a.ffmpeg,a.ffprobe)
    a.out.mkdir(parents=True)
    with (a.out/'tracks.csv').open('x',encoding='utf-8-sig',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    save(a.out/'info.json',dict(file=a.video.name,rate=str(fps),start=a.start,count=a.count,boxes=a.box,
         radius=a.radius,last=rows[-len(a.box):],minimum=min(r['score'] for r in rows)))
    if a.font:
        poster(pictures,a.box,rows,a.font,a.out/'move.jpg')
