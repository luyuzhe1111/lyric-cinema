"""Re-engrave and reframe Mixkit 1931 for phones, optionally cut to native portrait 1224."""
import argparse,csv,json,hashlib
from pathlib import Path
import subprocess as sp
import numpy as np
import cv2
from we_tide import (SHA,CUTS,FPS,W,H,N,L,T,R,B,COLOR,probe,frames,load_layout,measure,
                     prepare,grade,surf,support,keep,X,Y,pair)
from window_pan import sample

SIL='c393a4096133c6d6cf7238878eabb0a58f3c0be02ee8e0197e711a87a741540d'
FRAME=dict(width=W,height=H,target=[720,1280])
PROFILES={
    'standard':dict(origins=[[404,453],[564,481]],basis=[[1.28,.141],[-.25,.594]],left=346),
    'tall':dict(origins=[[419,462],[559,481]],basis=[[1.07,.128],[-.21,.567]],left=344)
}
GATES={'phone':[720,1280,48,160,96,240],'long':[1080,2400,43.2,240,129.6,480]}
STILLS=[0,20,48,65,81,103,125,131,132,160,190,203,204,230,260,275,295,310,325,343,375,383,426,479]


def layout(profile):
    cfg=load_layout(None)
    cfg.update({k:v for k,v in PROFILES[profile].items() if k!='left'})
    return cfg


def transform(box,device,mode='cover'):
    if not box:
        return None
    w,h,l,t,r,b=device
    if mode not in ('cover','contain') or min(w,h)<=0 or min(l,t,r,b)<0 or l+r>=w or t+b>=h:
        raise ValueError('Check phone dimensions and reserved margins')
    z=(max if mode=='cover' else min)(w/720,h/1280)
    x=(w-720*z)/2
    y=(h-1280*z)/2
    a,c,d,e=box
    return np.array([x+z*a-l,y+z*c-t,w-r-x-z*d,h-b-y-z*e])


def assess(boxes,device,mode='cover'):
    values=[(i,transform(b,device,mode)) for i,b in enumerate(boxes) if b]
    if not values:
        raise ValueError('No measured frames')
    ids=np.array([v[0] for v in values])
    margins=np.stack([v[1] for v in values])
    return dict(margins_px=margins.min(axis=0).round(3).tolist(),
                worst_frames=ids[margins.argmin(axis=0)].tolist(),
                blocked_frames=int((margins.min(axis=1)<0).sum()),checked=int(len(values)))


def bounds(delta,hit,shifts,f,left):
    # A conservative union of both surviving gains before 8-bit rounding. Include cubic footprint.
    dx,dy=shifts[f,-2:].astype('float32')
    active=(delta*keep(hit,f)!=0).astype('float32')
    region=cv2.remap(active,X-dx,Y-dy,cv2.INTER_LINEAR)
    x,y,w,h=cv2.boundingRect((region>0).astype('uint8'))
    if not w:
        return None
    x+=L-left
    y+=T
    z=1280/H
    # +/-2 source pixels covers the full support of the cubic interpolator.
    return [int(np.floor((x-2)*z)),int(np.floor((y-2)*z)),
            int(np.ceil((x+w+2)*z)),int(np.ceil((y+h+2)*z))]


def encode(d,name,ff):
    args=[ff,'-nostdin','-v','error','-n','-f','rawvideo','-pix_fmt','yuv420p','-s','720x1280',
          '-framerate',str(FPS),*COLOR,'-i','pipe:0','-i',str(d/'mix.wav'),'-map','0:v:0','-map','1:a:0',
          '-c:v','libx264','-crf','15','-preset','fast','-threads','5',*COLOR,'-chroma_sample_location','left',
          '-c:a','aac','-b:a','192k','-movie_timescale','48000','-video_track_timescale','24000',
          '-movflags','+faststart',str(d/(name+'.mp4'))]
    return sp.Popen(args,stdin=sp.PIPE)


def sunset(pic):
    # Keep an amber highlight but pull the direct sun down to the brightness of white surf.
    out=pic.copy()
    lut=np.interp(np.arange(256),[0,16,55,120,185,220,235,255],[16,22,55,113,166,200,220,230])
    out[:1280]=cv2.LUT(pic[:1280],lut.round().astype('uint8'))
    out[1280:]=np.rint(128+.66*(pic[1280:].astype(float)-128)).clip(16,240)
    return out


def arrangement(name):
    if name=='echo':
        return [('sand',f,344) for f in range(132)]+[('pair',f,None) for f in range(200,272)]+[
            ('sand',f,268) for f in range(252,432)]
    return [('sand',f,PROFILES[name]['left']) for f in range(N)]


def make(src,extra,name,d,ff,hits,shifts,timing,delta):
    rows=arrangement(name)
    dates={f:i for i,(role,f,_) in enumerate(rows) if role=='sand'}
    cues={word+'_'+k:dates[v[k]] for word,v in zip(['wo','men'],timing) for k in ('touch','half','clean')}
    cuts=[132,204] if name=='echo' else []
    plan=dict(width=720,height=1280,fps=str(FPS),frames=len(rows),cuts=cuts,cues=[],impacts=[],
              markers=sorted([dict(frame=j,name=k) for k,j in cues.items()],key=lambda v:v['frame']))
    d.mkdir()
    (d/'timeline.json').write_text(json.dumps(plan,indent=2),encoding='utf8')
    surf(d,cues,len(rows),False)
    hit=hits[1]
    boxes=[bounds(delta,hit,shifts,f,left) if role=='sand' else None for role,f,left in rows]
    checks={k:assess(boxes,v) for k,v in GATES.items()}
    (d/'gates.json').write_text(json.dumps(dict(devices=GATES,tests=checks),indent=2),encoding='utf8')
    print(name,checks,flush=True)
    if checks['phone']['blocked_frames'] or (name!='standard' and checks['long']['blocked_frames']):
        raise ValueError('A sand mark reaches the reserved area')
    with (d/'edit.csv').open('x',newline='',encoding='utf8') as file:
        w=csv.writer(file)
        w.writerow('N,source,F,left,x0,y0,x1,y1,audio_sample'.split(','))
        for i,(role,f,left) in enumerate(rows):
            w.writerow([i,1931 if role=='sand' else 1224,f,left,*(boxes[i] or ['']*4),i*2002])
    proc=encode(d,name,ff)
    samples={}
    clean_count=0
    sent=0
    try:
        for f,pic in enumerate(frames(src,0,N,W,H,ff)):
            if f not in dates:
                continue
            i=dates[f]
            if name=='echo' and i==204:
                for insert in frames(extra,200,272,720,1280,ff):
                    proc.stdin.write(sunset(insert).tobytes())
                    sent+=1
            assert sent==i
            left=rows[i][2]
            work=grade(pic,delta,hit,shifts,f)
            view=sample(work,FRAME,left)
            if i in STILLS or not boxes[i]:
                plain=sample(grade(pic,np.zeros_like(delta),hit,shifts,f),FRAME,left)
                diff=view[:1280].astype(np.int16)-plain[:1280]
                if not boxes[i]:
                    if np.any(diff):
                        raise ValueError(f'Residual relief at {i}')
                    clean_count+=1
                elif i in STILLS:
                    x,y,u,v=boxes[i]
                    yy,xx=np.where(diff!=0)
                    if len(xx) and (min(xx)<x or min(yy)<y or max(xx)>=u or max(yy)>=v):
                        raise ValueError(f'Support too small at {i}')
                    samples[str(i)]=np.stack([plain[y:v,x:u],view[y:v,x:u]])
            proc.stdin.write(view.tobytes())
            sent+=1
    finally:
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError('Encode failed')
    assert sent==len(rows)
    print('Verified clean frames:',clean_count,flush=True)
    np.savez_compressed(d/'luma.npz',**samples)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('sea',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--couple',type=Path,help='Add native vertical memory cut using 1224')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    p.add_argument('--only-check',action='store_true')
    a=p.parse_args()
    if a.out.exists():
        p.error('Use a new folder')
    if hashlib.sha256(a.sea.read_bytes()).hexdigest()!=SHA or probe(a.sea,a.probe)!=(N,FPS,W,H):
        p.error('Expected 1931 HD Ready 480 frames')
    if a.couple and (hashlib.sha256(a.couple.read_bytes()).hexdigest()!=SIL or
                     probe(a.couple,a.probe)!=(459,FPS,720,1280)):
        p.error('Expected 1224 HD Ready 459 frames')
    hits,shifts=measure(a.sea,a.ffmpeg,CUTS)
    for name in ('standard','tall'):
        cfg=layout(name)
        timing,delta=prepare(hits,shifts,cfg,a.out/(name+'-analysis'))
        if a.only_check:
            continue
        make(a.sea,None,name,a.out/name,a.ffmpeg,hits,shifts,timing,delta)
        if name=='tall' and a.couple:
            make(a.sea,a.couple,'echo',a.out/'echo',a.ffmpeg,hits,shifts,timing,delta)


if __name__=='__main__':
    main()
