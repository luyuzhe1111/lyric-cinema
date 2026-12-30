"""Make three teaching comparisons, or rebuild editable offline desks from the supplied panel movie."""
import argparse
from itertools import islice
from pathlib import Path
import cv2
import numpy as np
from PIL import Image,ImageDraw

from night import luminance, matte, protect, ROOT, DEFAULT, MODES, History, rgb, encode, probe, desk, save
from night_cut import FPS, SIZE, AMBER, WHITE, AQUA, DARK, plan, verify, font

# name, description, source, start, source crop edges (right/bottom excluded), desk
CASES = [
    ('路口换灯','下方的绿灯，是真的还亮着吗？','2013',0,(990,215,1280,351),'index'),
    ('桥面光轨','看左下方的车灯怎样连成一条线。','13',300,(60,426,640,698),'bridge'),
    ('车身遮挡','车窗里出现的墙面，来自哪一帧？','2013',289,(410,386,990,658),'car')
]
NAMES = ['当前帧','码值均值','线性均值','逐点择亮']
SHAPE = (1248,800)
ORIGINS = [(32,130),(636,130),(32,468),(636,468)]


def panel_template(c,file):
    name,hint,k,_,_,_ = CASES[c]
    panel = Image.new('RGB',SHAPE,DARK)
    draw = ImageDraw.Draw(panel)
    draw.text((32,43),f'0{c+1}   /   {name}',font=font(file,34,640),fill=WHITE,anchor='lm')
    draw.text((309,43),hint,font=font(file,23),fill='#b2c6d3',anchor='lm')
    for i,(x,y) in enumerate(ORIGINS):
        draw.text((x,y-27),NAMES[i],font=font(file,24),fill=AQUA if i==0 else AMBER,anchor='lm')
    draw.text((32,770),f'Mixkit   {k}     /     同一区域逐帧计算，片段起点重置。',font=font(file,18),anchor='lm',fill='#b2c6d3')
    draw.text((1215,770),'原速对照     ·     无声',font=font(file,18),anchor='rm',fill='#b2c6d3')
    return panel


def make(takes,out,file):
    q=plan()
    verify(q,takes)
    out.mkdir(parents=True)
    def generate():
        for c,(_,_,k,start,(x,y,r,b),slug) in enumerate(CASES):
            panel=panel_template(c,file)
            modes=[History(dict(DEFAULT,mode=m)) for m in MODES]
            digits=font(file,24)
            for i,pic in enumerate(rgb(takes/(k+'.mp4'),SIZE,start,80,'ffmpeg')):
                patch=pic[y:b,x:r].copy()
                sheet=panel.copy()
                for engine,xy in zip(modes,ORIGINS):
                    engine.add(patch)
                    pane=Image.fromarray(engine.picture())
                    if c==0:
                        pane=pane.resize((580,272),Image.Resampling.NEAREST)
                    sheet.paste(pane,xy)
                d=ImageDraw.Draw(sheet)
                d.text((1215,43),f'F{start+i}    /    {min(i+1,12)} 帧窗口',font=digits,fill=AMBER,anchor='rm')
                if i==40:
                    sheet.save(out/('night-'+slug+'.jpg'),quality=94,subsampling=0)
                yield sheet.tobytes()
    path=out/'night-compare.mp4'
    encode(path,generate(),SHAPE,None,'ffmpeg',rgb=True,fps=FPS,count=240,crf=15)
    probe(path,'ffprobe',SHAPE,240,FPS)


def measure(takes,out):
    # Use the originals before cropping, scaling or re-encoding the panels.
    verify(plan(),takes)
    def collect(src,last,box):
        x,y,r,b=box
        samples=[a[y:b,x:r].copy() for a in rgb(takes/(src+'.mp4'),SIZE,last-11,12,'ffmpeg')]
        pictures={}
        for mode in MODES:
            engine=History(dict(DEFAULT,mode=mode))
            for a in samples:
                engine.add(a)
            pictures[mode]=engine.picture()
        return pictures
    lamps=collect('2013',40,(0,0,*SIZE))
    weight=matte(SIZE,[(1150,210,130,152)],8)
    lamps['keep']=protect(lamps['peak'],lamps['single'],weight)
    bridge=collect('13',340,(240,550,500,665))
    result={
        'signal_F40_G':{key:round(float(a[300:314,1207:1220,1].mean()),2) for key,a in lamps.items()},
        'bridge_F340_pixels_Y_ge_half':{key:int((luminance(a)>=.5).sum()) for key,a in bridge.items()}
    }
    save(out,result)
    print(result)


def example(out,video):
    probe(video,'ffprobe',SHAPE,240,FPS)
    out.mkdir(parents=True)
    seq=rgb(video,SHAPE,0,240,'ffmpeg')
    for name,_,k,start,_,slug in CASES:
        # Decode only the current-frame quadrant. Other quadrants are not used as inputs.
        crop=(im[130:402,32:612] for im in islice(seq,80))
        desk(out/(slug+'.html'),crop,FPS,start,580,f'{name}   ·   Mixkit {k} 对照片局部',DEFAULT)
    if next(seq,None) is not None:
        raise ValueError('Unexpected comparison length')
    save(out/'preset.json',DEFAULT)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='action',required=True)
    m=sub.add_parser('make')
    m.add_argument('takes',type=Path)
    m.add_argument('out',type=Path)
    m.add_argument('--font',type=Path,required=True)
    test=sub.add_parser('measure')
    test.add_argument('takes',type=Path)
    test.add_argument('out',type=Path)
    demo=sub.add_parser('example')
    demo.add_argument('out',type=Path)
    demo.add_argument('--video',type=Path,default=ROOT/'references/night-compare.mp4')
    a=p.parse_args()
    cv2.setNumThreads(2)
    if a.action=='make':
        make(a.takes,a.out,a.font)
    elif a.action=='measure':
        measure(a.takes,a.out)
    else:
        example(a.out,a.video)
