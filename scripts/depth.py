"""Build a 23-second underwater study from the specified licensed 720p clips. No downloads."""
import argparse
import csv
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import wave

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from depth_color import ROOT, validate, frames, source, cube, rgb, encode, probe, save

SIZE=(1280,720)
FPS=Fraction(30)
COUNT=690


def plan(folder,ffprobe):
    meta=json.loads((ROOT/'references/depth.json').read_bytes())
    if (meta['width'],meta['height'],meta['fps'],meta['frames'])!=(*SIZE,FPS,COUNT):
        raise ValueError('Check the matching depth.json')
    n=0
    for s in meta['shots']:
        if not s['id'].isdigit():
            raise ValueError('Expected numeric Mixkit IDs')
        path=folder/(s['id']+'.mp4')
        if hashlib.sha256(path.read_bytes()).hexdigest()!=s['sha256']:
            raise ValueError('Different version. Review license, timing and grade for '+s['id'])
        if source(path,ffprobe)!=(SIZE,FPS,s['full']):
            raise ValueError('Check source format')
        if not (s['n']==n and 0<=s['f']<=s['key']<s['f']+s['count']<=s['full']):
            raise ValueError('Invalid timing at '+str(n))
        validate(s['grade'])
        n+=s['count']
    if n!=COUNT:
        raise ValueError('Wrong length')
    return meta['shots']


def original(a,s):
    return rgb(a.media/(s['id']+'.mp4'),SIZE,s['f'],s['count'],a.ffmpeg)


def render(a,shots):
    for s in shots:
        key=s['id']
        with frames(a.media/(key+'.mp4'),s['grade'],a.ffmpeg,SIZE,s['f'],s['count']) as seq:
            for im in seq:
                yield im.tobytes()


def chart(a,shots,plates,stats):
    w,h=1656,2304
    page=Image.new('RGB',(w,h),'#082536')
    d=ImageDraw.Draw(page)
    def label(x,y,text,n=22,c='#e6f4ed',right=False):
        d.text((x,y),text,fill=c,font=ImageFont.truetype(str(a.font),n),anchor='rt' if right else 'lt')
    label(36,31,'光从哪边来',44)
    label(w-36,45,'水下摄影　 /　 同帧三种处理　 /　 Mixkit',24,'#91ded5',True)
    for i,title in enumerate(['原片解码','按整镜均值平衡三通道','逐镜调色']):
        label(36+i*534,103,title,25,'#ffc387' if i==1 else '#91ded5')
    for i,(s,row,g) in enumerate(zip(shots,plates,stats)):
        y=154+i*348
        for col,frame in enumerate(row):
            page.paste(Image.fromarray(frame),(36+col*534,y))
        label(36,y+303,f"{i+1:02d}    {s['title']}    /    {s['id']}   F{s['key']}",21)
        label(570,y+303,f"整镜超范围样点   {g['out_pct']:.2f}%",21,'#ffc387')
        label(1104,y+303,'五项参数   '+'   '.join(f"{x:+d}" for x in s['grade'].values()),21,'#91ded5')
    label(36,2254,'中列是刻意设置的对照。右列依次为暖色、绿色、明度、对比和饱和。',21)
    page.save(a.out/'depth.jpg',quality=94,subsampling=0)


def check(a,shots):
    results=[]
    plates=[]
    path=a.out/'film.mp4'
    probe(path,a.ffprobe,SIZE,COUNT,FPS)
    movie=rgb(path,SIZE,0,COUNT,a.ffmpeg)
    with (a.out/'frames.csv').open('x',encoding='utf-8-sig',newline='') as fp:
        w=csv.writer(fp)
        w.writerow(['N','id','F','input_R_below4_pct','gray_over255_pct','MAE_RGB','output_mean_R','output_mean_G','output_mean_B'])
        for s in shots:
            key=s['id']
            samples=redlow=outside=0
            sums=np.zeros(3,float)
            worst=0.
            with frames(a.media/(key+'.mp4'),s['grade'],a.ffmpeg,SIZE,s['f'],s['count']) as seq:
                pairs=zip(original(a,s),seq,strict=True)
                for i,(before,after) in enumerate(pairs):
                    image=next(movie)
                    # An identical 8 px sampling grid in every input frame, anchored at (0,0).
                    x=before[::8,::8,:].reshape(-1,3)
                    sums+=x.sum(0)
                    scaled=x*s['gray']
                    nr=int((x[:,0]<4).sum())
                    no=int((scaled.max(1)>255).sum())
                    redlow+=nr
                    outside+=no
                    samples+=len(x)
                    mae=float(cv2.absdiff(image,after).mean())
                    worst=max(mae,worst)
                    w.writerow([s['n']+i,key,s['f']+i,round(nr*100/len(x),4),
                                round(no*100/len(x),4),round(mae,4),*image[::8,::8].mean((0,1)).round(3)])
                    if s['f']+i==s['key']:
                        naive=np.clip(np.rint(before*s['gray']),0,255).astype('uint8')
                        plates.append([cv2.resize(z,(512,288),interpolation=cv2.INTER_AREA)
                                       for z in (before,naive,after)])
            means=sums/samples
            gray=np.clip(means.mean()/np.maximum(means,1),.33,3).round(6)
            if not np.allclose(gray,s['gray'],rtol=0,atol=.000001) or worst>7:
                raise ValueError('Recheck grade or video at '+key)
            results.append(dict(id=key,samples=samples,source_mean=means.round(3).tolist(),
                red_low_pct=round(100*redlow/samples,4),out_pct=round(100*outside/samples,4),
                worst_frame_mae=round(worst,4)))
    if next(movie,None) is not None:
        raise ValueError('Unexpected extra output')
    save(a.out/'samples.json',results)
    if a.font:
        chart(a,shots,plates,results)
    print(json.dumps(results,indent=2))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('media',type=Path,help='Directory of the six authorized clips named ID.mp4')
    p.add_argument('out',type=Path,help='New folder')
    p.add_argument('--sound',type=Path,help='Optional 23-second stereo PCM WAV')
    p.add_argument('--font',type=Path,help='Pass a Chinese font file to produce a contact sheet')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    a=p.parse_args()
    cv2.setNumThreads(2)
    shots=plan(a.media,a.ffprobe)
    if a.sound:
        with wave.open(str(a.sound),'rb') as file:
            if a.sound.suffix.lower()!='.wav' or file.getparams()[:4]!=(2,2,48000,1104000):
                p.error('Expected 23 s, 48 kHz, stereo, 16-bit .wav')
    if a.font:
        ImageFont.truetype(str(a.font),24)
    a.out.mkdir(parents=True)
    (a.out/'grades').mkdir()
    for s in shots:
        dst=a.out/'grades'/s['id']
        save(dst.with_suffix('.json'),s['grade'])
        cube(dst.with_suffix('.cube'),s['grade'])
    encode(a.out/'film.mp4',render(a,shots),SIZE,a.sound,a.ffmpeg,rgb=True,crf=15,fps=FPS,count=COUNT)
    save(a.out/'timeline.json',dict(width=1280,height=720,fps=30,frames=COUNT,
        cuts=[s['n'] for s in shots[1:]],
        cues=[dict(first=s['n']+1,last=s['n']+s['count']) for s in shots],
        impacts=[dict(resolve_offset=n,blender_frame=n+1) for n in [44,84,386,431]]))
    check(a,shots)


if __name__=='__main__':
    main()
