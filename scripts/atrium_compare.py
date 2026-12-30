"""Track the rose-window surround through 72 frames and show the cost of straightening it."""
import argparse
import csv
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from atrium import FPS, ROOT, encode, plan, probe, rgb, save, verify
from atrium_lines import geometry, warp

SIZE = (1280,720)
SCREEN = (1080,1920)
LENGTH = 72
INK, BRICK = '#103435','#b13c17'


def track(anchor, frames, points):
    gray = lambda im: cv2.cvtColor(im,cv2.COLOR_RGB2GRAY)
    ref = gray(anchor)
    start = np.asarray(points,dtype=np.float32)
    opts = dict(winSize=(35,35),maxLevel=3,
                criteria=(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_COUNT,35,.01))
    for im in frames:
        other = gray(im)
        dest,ok,_ = cv2.calcOpticalFlowPyrLK(ref,other,start,None,**opts)
        rev,back,_ = cv2.calcOpticalFlowPyrLK(other,ref,dest,None,**opts)
        fb = float(np.max(np.linalg.norm(rev-start,axis=1)))
        if not ok.all() or not back.all() or not np.isfinite(fb) or fb > 1:
            raise ValueError('Inspect tracking before using this shot')
        yield im,dest.astype(float),fb


def guide(draw,points,y):
    # Projected estimate in green, vertical reference in white.
    for j in (0,2):
        (x0,y0),(x1,y1) = np.round(points[j:j+2]*.75+[60,y]).astype(int).tolist()
        for v in range(y0,y1,12):
            draw.line((x0,v,x0,v+5),'#173d38',4)
            draw.line((x0,v,x0,v+5),'white',2)
        draw.line((x0,y0,x1,y1),INK,5)
        draw.line((x0,y0,x1,y1),'#6bffed',2)
        for x,v in ((x0,y0),(x1,y1)):
            draw.ellipse((x-4,v-4,x+4,v+4),'#6bffed',INK,1)


def panels(a):
    cfg = json.loads((ROOT/'references/atrium-lines.json').read_bytes())
    settings = [geometry(dict(cfg,strength=t)) for t in [0,55,100]]
    mats = [np.asarray(g['matrix']) for g in settings]
    src = a.media/'22707.mp4'
    anchor, = rgb(src,SIZE,84,1,a.ffmpeg)
    images = rgb(src,SIZE,48,LENGTH,a.ffmpeg)
    font = lambda size: ImageFont.truetype(str(a.font),size)
    template = Image.new('RGB',SCREEN,'#f6f3ea')
    ctx = ImageDraw.Draw(template)
    ctx.text((60,16),'拉直窗框，塔尖还在吗？',INK,font(43))
    ctx.text((1020,31),'门外的光    /    取景对照',BRICK,font(25),anchor='rt')
    ctx.line((60,81,1020,81),INK,2)
    for j,(label,g) in enumerate(zip(('原构图','校正 55%','校正 100%'),settings)):
        y = 92+598*j
        ctx.text((60,y),label,INK,font(29))
        ctx.text((1020,y),f"中心 {g['zoom']:.3f}×    保留 {g['area_percent']:.2f}%",BRICK,font(27),anchor='rt')
    ctx.text((60,1880),'绿线跟随窗框，白色虚线标出竖直方向。',INK,font(23))
    rows=[]
    for i,(im,points,error) in enumerate(track(anchor,images,cfg['points'])):
        page = template.copy()
        d = ImageDraw.Draw(page)
        d.text((1020,1880),f"Mixkit 22707    /    F{48+i:03d}",INK,font(23),anchor='rt')
        row = [48+i,round(error,5),*points.flatten().round(3)]
        for j,m in enumerate(mats):
            out = cv2.perspectiveTransform(points.reshape(1,4,2),m)[0]
            row.extend((out[1::2,0]-out[::2,0]).round(4))
            y = 141+598*j
            tile = cv2.resize(warp(im,m),(960,540),interpolation=cv2.INTER_AREA)
            page.paste(Image.fromarray(tile),(60,y))
            guide(d,out,y)
        rows.append(row)
        if i == 36:
            page.save(a.out/'compare.jpg',quality=94,subsampling=0)
        yield page.tobytes()
    with (a.out/'track.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['source_f','max_roundtrip_px','x1','y1','x2','y2','x3','y3','x4','y4',
                    'left0','right0','left55','right55','left100','right100'])
        w.writerows(rows)
    data=np.array(rows)
    save(a.out/'report.json',dict(frames=len(rows),max_roundtrip_px=data[:,1].max().item(),
         max_full_dx=np.abs(data[:,-2:]).max().item(),settings=settings))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('media',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--font',type=Path,required=True,help='Path to a font with Simplified Chinese')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    a=p.parse_args()
    verify(plan(),a.media,a.ffprobe)
    ImageFont.truetype(str(a.font),20)
    a.out.mkdir(parents=True)
    encode(a.out/'compare.mp4',panels(a),SCREEN,None,a.ffmpeg,rgb=True,fps=FPS,count=LENGTH)
    probe(a.out/'compare.mp4',a.ffprobe,SCREEN,LENGTH,FPS)


if __name__ == '__main__':
    main()
