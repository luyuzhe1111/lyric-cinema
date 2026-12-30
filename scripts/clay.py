"""Edit eight licensed craft shots. Inputs stay local and must match references/clay.json."""
import argparse
import csv
from fractions import Fraction
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from wing import ROOT, encode, probe, save
from atrium import rgb, source
from clay_sound import MARKS, STEP, synth

SIZE = (1280, 720)
FPS = Fraction(24000, 1001)
LABELS = {'1971': '案上', '1973': '轮心', '1975': '高筒', '1979': '窄颈'}
PAPER = '#f3e7d0'
TERRA = '#d88c63'
INK = '#221e1b'


def plan():
    q = json.loads((ROOT/'references/clay.json').read_bytes())
    assert tuple(q['size']) == SIZE and Fraction(q['fps']) == FPS
    n = 0
    for r in q['shots']:
        if not (r['n']==n and 0<=r['f']<=r['hero']<r['f']+r['count']<=r['full']):
            raise ValueError('Check edit at '+str(n))
        n += r['count']
    if n != 762 or q['card'] != 48 or q['frames'] != 810:
        raise ValueError('Timing changed. Rebuild the sound cues before rendering.')
    return q


def verify(q, folder, ffprobe):
    for r in q['shots']:
        p = folder/(r['src']+'.mp4')
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != r['sha256']:
            raise ValueError('Obtain matching licensed 720p file for '+r['page'])
        if source(p,ffprobe) != (SIZE,FPS,r['full']):
            raise ValueError('Recheck format and frame rate for '+r['src'])


def font(file, px, weight=550):
    f = ImageFont.truetype(str(file), px)
    try:
        axes = f.get_variation_axes()
        if len(axes)==1 and axes[0]['minimum']<=weight<=axes[0]['maximum']:
            f.set_variation_by_axes([weight])
    except OSError:
        pass
    return f


def card(file):
    # Match the final mouth of the vessel. All line work is original.
    rng = np.random.default_rng(138)
    y,x = np.mgrid[:720,:1280]
    light = np.exp(-((x-810)/460)**2-((y-330)/390)**2)
    bg = np.array([31,28,25]) + light[...,None]*[30,16,9] + rng.normal(0,1.6,(720,1280,1))
    bg = Image.fromarray(np.uint8(bg))
    ov = Image.new('RGBA',(2560,1440))
    d = ImageDraw.Draw(ov)
    t = np.linspace(.0, 2*np.pi, 1201)
    for i in range(32):
        r = 110+i*5.7
        a = 1.2*np.cos(3*t+i*.18)+1.8*np.sin(t*2+i/2)+.7*np.sin(7*t)
        xx = 812+(r+a)*np.cos(t)
        yy = 302+i*2.3+(.674*r+a)*np.sin(t)
        col = (250,221,176,237) if i in [0,5] else (225,145,101,154-i*3)
        d.line([(round(2*px),round(2*py)) for px,py in zip(xx,yy)], col, width=5 if i in [0,5] else 2)
    d.ellipse((1408,460,1840,746), fill=(21,20,18))
    d.text((201,402),'陶  艺     /     八  个  片  段',font=font(file,51),anchor='lm',fill=TERRA)
    for i,c in enumerate('手松开时'):
        d.text((191+i*213,613),c,font=font(file,189,610),anchor='lm',fill=PAPER)
    d.line((209,805,301,805),fill=TERRA,width=5)
    d.text((208,905),'实拍片段选辑     ·     声音为后期拟制',font=font(file,50),anchor='lm',fill=PAPER)
    d.text((208,1230),'Footage   /   Mixkit',font=font(file,40),anchor='lm',fill='#c3b4a2')
    bg.paste(ov.resize(SIZE,Image.Resampling.LANCZOS),(0,0),ov.getchannel('A').resize(SIZE,Image.Resampling.LANCZOS))
    return bg


def tag(file, src):
    patch = Image.new('RGBA',(430,200))
    y,x = np.mgrid[:200,:430]
    fog = np.exp(-((x-91)/195)**2-((y-139)/113)**2)
    a = np.array(patch)
    a[:,:,:3] = (25,19,16)
    a[:,:,3] = np.uint8(fog*184)
    patch = Image.fromarray(a)
    d = ImageDraw.Draw(patch)
    index = list(LABELS).index(src)+1
    d.text((65,111),'0'+str(index),font=font(file,25),fill='#ffe0bb',anchor='lm',stroke_width=1,stroke_fill=(47,24,15,180))
    d.line((115,96,115,130),fill='#f5c49b',width=2)
    d.text((135,110),LABELS[src],font=font(file,39,660),fill='#fff7e7',anchor='lm',stroke_width=1,stroke_fill=(47,24,15,165))
    return np.array(patch, dtype=np.float32)


def frames(q, folder, file, ffmpeg, clean):
    for r in q['shots']:
        k = r['src']
        panel = tag(file,k) if not clean and k in LABELS else None
        seq = rgb(folder/(k+'.mp4'), SIZE, r['f'], r['count'], ffmpeg)
        for i,im in enumerate(seq):
            if panel is not None and 0<i<55:
                w = min(1,i/7,(55-i)/10)*panel[:,:,3:]/255
                im = im.copy()
                im[-200:,:430] = np.rint(im[-200:,:430]*(1-w)+panel[:,:,:3]*w)
            yield im.tobytes()
    title = card(file)
    for i in range(q['card']):
        v = max(0, i-35)/12
        yield Image.blend(title,Image.new('RGB', SIZE, INK),.88*v*v).tobytes()


def meta(q, out, size=SIZE):
    rows = q['shots']
    shots = [dict(n=r['n'], count=r['count'], src=r['src'], name=r['name'], f=r['f']) for r in rows]
    shots.append(dict(n=762,count=48,src='card',name='片尾',f=0))
    cues = [dict(first=r['n']+1,last=r['n']+r['count']) for r in shots]
    save(out/'timeline.json',dict(width=size[0],height=size[1],fps=str(FPS),
         frames=q['frames'],shots=shots,cuts=[r['n'] for r in shots[1:]],cues=cues,
         impacts=[dict(resolve_offset=n,blender_frame=n+1,name=text) for n,text in MARKS]))
    with (out/'frames.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        w = csv.writer(stream)
        w.writerow(['N','source','F','name','seconds','first_sample','cue'])
        for r in shots:
            for i in range(r['count']):
                n = r['n']+i
                w.writerow([n,r['src'],r['f']+i,r['name'],float(n/FPS),n*STEP,dict(MARKS).get(n,'')])


def chart(q, folder, file, out, ffmpeg):
    board = Image.new('RGB',(1472,1920),INK)
    d = ImageDraw.Draw(board)
    d.text((54,74),'手松开时',font=font(file,55,650),fill=PAPER,anchor='lm')
    d.text((1418,79),'陶艺手记    /    八次观察',font=font(file,32),fill=TERRA,anchor='rm')
    for i,r in enumerate(q['shots']):
        x,y = 54+(i%2)*692,150+(i//2)*426
        data, = rgb(folder/(r['src']+'.mp4'), SIZE, r['hero'], 1, ffmpeg)
        im = Image.fromarray(data).resize((672,378),Image.Resampling.LANCZOS)
        board.paste(im,(x,y))
        n = r['n']+r['hero']-r['f']
        d.text((x,y+400),f"{i+1:02d}    {r['name']}",font=font(file,24),fill=PAPER,anchor='lm')
        d.text((x+672,y+400),f"{r['src']}   F{r['hero']}    /    N{n}",font=font(file,20),fill=TERRA,anchor='rm')
    d.text((55,1880),'Mixkit     /     F 为素材帧     ·     N 为成片帧     ·     各片段独立选取',font=font(file,21),fill='#cabba5',anchor='lm')
    board.save(out/'clay.jpg', quality=93, subsampling=0)


def contacts(path, out, file, ffmpeg):
    """Read the export, not the input thumbnails. Windows are fixed across each row."""
    groups = [
        ('泥团落案','看泥团下缘和桌面之间的空隙', (333,70,625,500), [60,61,62,70]),
        ('器口露出','把注意力从手背移到内沿', (314,146,700,534), [362,364,366,371]),
        ('工具离开','刀先退，余泥还会转一小段', (346,280,545,428), [550,553,556,560]),
        ('指尖退出','刀与手指离开，并不同帧', (480,26,600,480), [738,741,744,746])
    ]
    sel = {i for _,_,_,frames in groups for i in frames}
    shots = {n:f for n,f in enumerate(rgb(path,SIZE,0,762,ffmpeg)) if n in sel}
    page = Image.new('RGB',(1560,1700),INK)
    d = ImageDraw.Draw(page)
    d.text((44,68),'手离开了，动作才看得清',font=font(file,47),fill=PAPER,anchor='lm')
    d.text((1512,72),'四次停顿     /     成片局部',font=font(file,28),fill=TERRA,anchor='rm')
    for j,(title,hint,(x,y,w,h),frames) in enumerate(groups):
        top = 128+j*377
        d.text((44,top+17),f'0{j+1}   {title}',font=font(file,30),fill=TERRA,anchor='lm')
        d.text((1512,top+17),hint,font=font(file,24),fill=PAPER,anchor='rm')
        for i,n in enumerate(frames):
            piece = Image.fromarray(shots[n][y:y+h,x:x+w])
            piece.thumbnail((354,276),Image.Resampling.LANCZOS)
            left = 44+i*372
            page.paste(piece,(left+(354-piece.width)//2,top+53+(276-piece.height)//2))
            d.text((left+177,top+347),f'N{n}',font=font(file,22),fill=PAPER,anchor='mm')
    d.text((44,1663),'Mixkit     /     帧号从 0 开始，同一行的裁框固定，帧距有变化。',font=font(file,22),fill='#cabba5',anchor='lm')
    page.save(out/'clay-cuts.jpg',quality=93,subsampling=0)


def render(a):
    q = plan()
    verify(q,a.takes,a.ffprobe)
    a.out.mkdir(parents=True)
    meta(q,a.out)
    chart(q,a.takes,a.font,a.out,a.ffmpeg)
    if a.sheet:
        return
    synth(a.out/'sound')
    path = a.out/'film.mp4'
    encode(path, frames(q,a.takes,a.font,a.ffmpeg,a.clean), SIZE, a.out/'sound/mix.wav',
           a.ffmpeg, rgb=True, crf=15, fps=FPS, count=q['frames'])
    probe(path,a.ffprobe,SIZE,q['frames'],FPS)
    contacts(path,a.out,a.font,a.ffmpeg)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('takes', type=Path)
    cli.add_argument('out', type=Path)
    cli.add_argument('--font',type=Path,required=True)
    cli.add_argument('--ffmpeg',default='ffmpeg')
    cli.add_argument('--ffprobe',default='ffprobe')
    cli.add_argument('--sheet', action='store_true', help='Only build a contact sheet and timeline')
    cli.add_argument('--clean', action='store_true', help='Hide the four brief section labels')
    render(cli.parse_args())
