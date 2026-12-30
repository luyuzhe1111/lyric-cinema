"""Build an offline exposure sheet for the 60-frame contact study, and a silent 1/4-speed proof."""
import argparse
import base64
import csv
from fractions import Fraction
import json
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from paper_light import Stage, timing, pose, project
from wing import ROOT, encode, probe

START,STOP=114,174
STYLES=('single','double','triple','mixed')


def frames():
    cv2.setNumThreads(3)
    stage=Stage()
    times={k:list(timing(k))[START:STOP] for k in STYLES}
    data=[]
    for n in range(START,STOP):
        q=pose(n)
        a,b=(project(q[k],q['cam']) for k in ('nose','fly'))
        im=stage.draw(n)
        # Use a 1:1 pixel crop around nose and closed eye, before video compression.
        crop=im[150:510,307:947]
        ok,buf=cv2.imencode('.jpg',crop[:,:,::-1],[1,91])
        if not ok:
            raise ValueError('Could not encode contact study')
        data.append(dict(p=n,gap=round(float(np.linalg.norm(a-b)),3),
                         eye=q['closed'],src=base64.b64encode(buf).decode('ascii')))
    return dict(start=START,stop=STOP,times=times,poses=data)


def plates(d,font):
    cream='#f9ebcc'
    ink='#112c3e'
    orange='#ffb969'
    regular=ImageFont.truetype(str(font),22)
    big=ImageFont.truetype(str(font),32)
    small=ImageFont.truetype(str(font),18)
    pics=[Image.fromarray(cv2.imdecode(np.frombuffer(base64.b64decode(q['src']),np.uint8),
                                       cv2.IMREAD_COLOR)[:,:,::-1]) for q in d['poses']]
    for i,n in enumerate(range(START,STOP)):
        im=Image.new('RGB',(1360,564),ink)
        draw=ImageDraw.Draw(im)
        draw.text((28,14),'鼻尖上的半秒',font=big,fill=cream)
        draw.text((1330,25),f'四分之一速    /    原片 N{n:03d}    /    {n/24:.3f} 秒',font=regular,fill=orange,anchor='rt')
        for x,key,title in [(28,'triple','每张留三帧'),(692,'mixed','按动作换节奏')]:
            j=d['times'][key][i]
            q=d['poses'][j-START]
            draw.text((x,74),title,font=regular,fill=cream,anchor='lt')
            draw.text((x+640,75),f"姿势 P{j}    ·    间距 {q['gap']:.1f} px",font=regular,fill=orange,anchor='rt')
            im.paste(pics[j-START],(x,112))
            for k,p in enumerate(d['times'][key]):
                u=x+int(k*640/60)
                v=x+int((k+1)*640/60)
                color=orange if p==j else '#58838a' if p%2 else '#33636d'
                draw.rectangle((u,490,v-(2 if k<59 and p!=d['times'][key][k+1] else 1),509),fill=color)
            u=x+int((i+.5)*640/60)
            draw.line((u,481,u,514),fill=cream,width=3)
        label=('盯住虫腹和鼻尖的空隙' if n<128 else '左侧仍在等下一张，右侧已接触' if n==128
               else '同在鼻尖，注意眼睛何时睁开' if n<148 else '右侧已经睁眼' if n<150
               else '看翅膀从合拢到展开' if n<160 else '起飞后，跟着光点离开')
        draw.text((28,525),label,font=small,fill=cream)
        draw.text((1330,525),'亮格表示当前姿势占用的全部帧',font=small,fill=cream,anchor='rt')
        for _ in range(4):
            yield im.tobytes()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--font',type=Path,help='Simplified Chinese font to also render the slow motion video')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    a=p.parse_args()
    if a.font: ImageFont.truetype(str(a.font),22)
    a.out.mkdir(parents=True)
    d=frames()
    html=(ROOT/'assets/paper.html').read_text('utf8')
    if html.count('__STUDIO_DATA__')!=1:
        raise ValueError('Check template')
    (a.out/'index.html').write_text(html.replace('__STUDIO_DATA__',json.dumps(d,separators=(',',':'))),'utf8')
    with (a.out/'timing.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['n',*STYLES,*[s+'_gap' for s in STYLES]])
        for i,n in enumerate(range(START,STOP)):
            js=[d['times'][k][i] for k in STYLES]
            w.writerow([n,*js,*[d['poses'][j-START]['gap'] for j in js]])
    if a.font:
        dst=a.out/'compare.mp4'
        count=4*(STOP-START)
        encode(dst,plates(d,a.font),(1360,564),None,a.ffmpeg,rgb=True,crf=16,fps=Fraction(24),count=count)
        probe(dst,a.ffprobe,(1360,564),count,Fraction(24))


if __name__=='__main__':
    main()
