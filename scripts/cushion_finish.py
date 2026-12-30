"""Finish the four-camera short, verify projected centres and save teaching plates."""
import argparse
import csv
from fractions import Fraction
import json
from functools import lru_cache
import math
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import cushion_path as path
from cushion_sound import make
from wing import encode, probe, save
from atrium import rgb

W,H=1280,720
GOLD='#ffca55'
WHITE='#f5f6ef'
MINT='#83e1d5'
INK='#0a1823'
CHAPTERS=['出杆','碰球','碰库','入袋']
KEYS=[120,168,264,496]
CUTS=[234,346]


@lru_cache(None)
def font(file,size):
    return ImageFont.truetype(str(file),size)


def src(folder,n):
    img=Image.open(folder/'frames'/f'{n:04}.png').convert('RGB')
    if img.size!=(W,H):raise ValueError('Use --percent 100 for final renders')
    return img


def load(folder):
    data=json.loads((folder/'camera.json').read_bytes())
    for row,ref in zip(data,path.schedule(),strict=True):
        for k in ('cam','f','div','n','white','gold'):
            if k in ('white','gold'):
                if math.dist(row[k],ref[k])>1e-7:raise ValueError('Wrong position')
            elif row[k]!=ref[k]:raise ValueError('Wrong timeline')
    return data


def label(d,x,y,s,size=21,col=WHITE,anchor='lm'):
    d.text((x,y),s,font=font(opts.font,size),fill=col,anchor=anchor)


def line(d,a,b,c,w):
    d.line((tuple(a),tuple(b)),fill=c,width=w)


def frame(n):
    row=rows[n]
    im=src(opts.master,n)
    f,k=row['f'],row['cam']
    d=ImageDraw.Draw(im,'RGBA')
    if n<150:
        # Only show the trail traversed so far. Stop short of the balls and preserve the pocket.
        for tag,lo,hi,color in [('w',30,42,(240,250,254,174)),('g',42,124,(255,218,114,223))]:
            if n<=lo:continue
            end=min(n,hi)
            for j in range(lo,end):
                a=rows[j][tag]
                b=rows[j+1][tag]
                if n<=hi and math.dist(a,rows[n][tag])<20:continue
                line(d,a,b,color,3)
        if 66<=n<150:
            x,y=rows[66]['g']
            d.ellipse((x-6,y-6,x+6,y+6),fill=GOLD)
        if 127<=n:
            x,y=rows[124]['g']
            d.ellipse((x-17,y-17,x+17,y+17),outline=GOLD,width=3)
    else:
        for j in range(112):
            line(d,(0,j),(W,j),(1,10,17,round(138*(1-j/112)**2)),1)
            line(d,(0,H-1-j),(W,H-1-j),(1,10,17,round(140*(1-j/112)**2)),1)
    # A compact broadcast key and action rail placed clear of the play field.
    d.rounded_rectangle((43,23,109,60),5,fill=GOLD if k!='A' else MINT)
    label(d,76,41,'原速' if k=='A' else '回放',22,INK,'mm')
    label(d,126,41,dict(A='一库入袋',B='贴台看碰球',C='看球路转折',D='跟到袋口')[k],26)
    label(d,1237,41,k+'  /  '+{1:'1×',2:'0.5×',4:'0.25×'}[row['div']],24,WHITE,'rm')
    d.rounded_rectangle((382,652,898,701),24,fill=(4,19,31,218))
    for i,(v,title) in enumerate(zip(KEYS,CHAPTERS)):
        x=414+126*i
        active=f>=v
        col=GOLD if active else '#aac2cc'
        if i:
            line(d,(x-51,677),(x-17,677),(170,198,209,145),2)
        d.ellipse((x-6,671,x+6,683),fill=col if active else None,outline=col,width=2)
        label(d,x+15,676,title,20,col)
    return im


def frames():
    for n in range(480):yield frame(n).tobytes()


def cut_plate():
    raw=load(opts.without)
    page=Image.new('RGB',(1560,1280),INK)
    d=ImageDraw.Draw(page)
    label(d,38,58,'换机位时，球心跳了多远？',42)
    label(d,1520,58,'投影坐标   /   1280 × 720',23,MINT,'rm')
    sheet=Image.new('RGB',(1280,1440))
    table=[]
    for i,n in enumerate(CUTS):
        x=38+754*i
        label(d,x,134,f"{rows[n-1]['cam']} → {rows[n]['cam']}     N{n-1} / N{n}",28,GOLD)
        for j,(data,folder,col,caption) in enumerate([(raw,opts.without,GOLD,'调整前'),(rows,opts.master,MINT,'调整后')]):
            y=190+j*498
            p,q=(data[h]['g'] for h in (n-1,n))
            dist=math.dist(p,q)
            for h in [n-1,n]:
                if math.dist(data[h]['g'],rows[h]['before' if not j else 'g'])>.05:
                    raise ValueError('Check --unmatched renders')
            table.append(dict(cut=n,trim=bool(j),last=p,first=q,separation_px=round(dist,4)))
            for a,h in enumerate([n-1,n]):
                u=y+a*206
                item=src(folder,h).resize((360,203),Image.Resampling.LANCZOS)
                page.paste(item,(x,u))
                sheet.paste(src(folder,h).resize((640,360),Image.Resampling.LANCZOS),(a*640,(2*i+j)*360))
                cx=x+data[h]['g'][0]*360/W
                cy=u+data[h]['g'][1]*203/H
                d.ellipse((cx-25,cy-25,cx+25,cy+25),outline=col,width=2)
                label(d,x+388,u+64,f'N{h}    /    F{data[h]["f"]}',23)
                label(d,x+388,u+116,'(%.1f, %.1f)'%tuple(data[h]['g']),24,col)
            label(d,x,y+447,f'{caption}      {dist:.2f} px',27,col)
    label(d,38,1226,'同一球路、同一切点。坐标在完整画面内从左上角量起。两帧相隔 1/120 秒，差值也包含球的运动。',22)
    page.save(opts.out/'cushion-cuts.jpg',quality=94,subsampling=0)
    save(opts.out/'cuts.json',table)
    sheet.save(opts.out/'cushion-strip.jpg',quality=94,subsampling=0)


def chart():
    page=Image.new('RGB',(1510,1990),INK)
    d=ImageDraw.Draw(page)
    label(d,40,56,'一库入袋',43)
    label(d,1470,56,'同一杆   /   四个时刻   /   三维模拟',25,MINT,'rm')
    for i,(a,b) in enumerate([(30,150),(42,198),(66,294),(124,436)]):
        y=112+i*462
        for j,n in enumerate((a,b)):
            x=40+j*726
            page.paste(frame(n).resize((704,396),Image.Resampling.LANCZOS),(x,y))
            label(d,x,y+425,f"{CHAPTERS[i]}     F{rows[n]['f']}    /    N{n}    /    {rows[n]['cam']} 机位",22,MINT if j==0 else GOLD)
    page.save(opts.out/'cushion.jpg',quality=94,subsampling=0)


def check(file):
    stream=rgb(file,(W,H),0,480,opts.ffmpeg)
    worst=0.
    # Validate rendered and compressed pictures rather than trusting the Blender timeline alone.
    cuts={}
    with (opts.out/'frames.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['N','F','angle','speed_divisor','white_x','white_y','gold_x','gold_y','mean_abs_rgb'])
        for n,r in enumerate(rows):
            image=next(stream)
            mae=float(cv2.absdiff(image,np.asarray(frame(n))).mean())
            if mae>7:raise ValueError('Picture mismatch '+str(n))
            worst=max(worst,mae)
            w.writerow([n,r['f'],r['cam'],r['div'],*r['w'],*r['g'],round(mae,4)])
            if n in (233,234,345,346):
                # Screen evidence only. Mask out the HUD, select the biggest amber patch.
                hsv=cv2.cvtColor(image[110:633],cv2.COLOR_RGB2HSV)
                mask=cv2.inRange(hsv,(7,64,105),(36,255,255))
                contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
                (x,y),radius=cv2.minEnclosingCircle(max(contours,key=cv2.contourArea))
                pt=(round(x,2),round(y+110,2))
                if not 28<radius<94 or math.dist(pt,r['g'])>10:
                    raise ValueError(f'Inspect ball at {n} {pt} vs {r["g"]} {radius}')
                cuts[n]=pt
        if next(stream,None) is not None:raise ValueError('Extra frame')
    save(opts.out/'verified.json',dict(max_frame_mae=round(worst,4),estimated_centres=cuts,
         estimated_distance_px=[round(math.dist(cuts[h-1],cuts[h]),3) for h in CUTS]))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('master','without','out'):p.add_argument(key,type=Path)
    p.add_argument('--font',type=Path,required=True,help='Chinese TrueType or TTC file')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    opts=p.parse_args()
    font(opts.font,24)
    cv2.setNumThreads(2)
    rows=load(opts.master)
    opts.out.mkdir(parents=True)
    cut_plate()
    chart()
    events=make(opts.out/'sound')
    movie=opts.out/'film.mp4'
    encode(movie,frames(),(W,H),opts.out/'sound/mix.wav',opts.ffmpeg,rgb=True,crf=15,fps=Fraction(30),count=480)
    probe(movie,opts.ffprobe,(W,H),480,Fraction(30))
    cuts=[150,234,346]
    save(opts.out/'timeline.json',dict(width=W,height=H,fps=30,frames=480,cuts=cuts,
         cues=[dict(first=x+1,last=y) for x,y in zip([0]+cuts,cuts+[480])],
         impacts=[dict(resolve_offset=e[2],blender_frame=e[2]+1) for e in events if not e[4]]))
    check(movie)
