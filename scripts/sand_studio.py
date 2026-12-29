"""Build an offline, single-file WebCodecs handwriting editor for the measured 51505 sequence."""
import argparse,base64,json,math,subprocess as sp
from fractions import Fraction
from pathlib import Path
import cv2
import numpy as np
from scipy.io import wavfile
from scipy.interpolate import CubicSpline,PchipInterpolator
from slant_tide import (W,H,START,COUNT,FIRST,LAST,FPS,REF,verify,scan,stamp,analyze,sound,frames,
                        grade,camera)
PAD=24
TOTAL=COUNT+PAD
STEP=2002
ASSETS=REF.parent/'assets'


def heart():
    result=[]
    for s in json.loads((REF/'trace-strokes.json').read_text(encoding='utf8')):
        p=np.asarray(s['points'])
        pts=np.column_stack(((p[:,0]*1280-633)*.68,(p[:,1]*720-464)*.88))
        a=math.radians(-5)
        pts=2*(pts@np.array([[math.cos(a),math.sin(a)],[-math.sin(a),math.cos(a)]])+[141,206])
        arc=np.r_[0,np.cumsum(np.linalg.norm(np.diff(pts,axis=0),axis=1))]
        t=np.linspace(0,arc[-1],int(np.ceil(arc[-1]/2))+1)
        path=CubicSpline(arc,pts,bc_type='natural')(t)
        size=PchipInterpolator(arc,p[:,2]*2.72)(t)
        result.append(np.column_stack([path,np.maximum(size,2)]).round(2).tolist())
    return result


def crop(pic,n):
    z,y=camera(n,'wide')
    width=round(W/z)
    height=round(H/z)
    g=grade(pic)
    def take(a,div):
        lo=max(0,int(y/div)-2)
        hi=min(H//div,int((y+H/z)/div)+3)
        s=W/width/z
        u=H/height/z
        m=np.array([[s,0,(s-1)*.5],[0,u,y+.5*(u-div)]])/div
        m[1,2]-=lo
        return cv2.warpAffine(a[lo:hi],m,(width,height),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,
                              borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
    l=(take(g[:H],1)-16)/219
    u,v=[(take(c,2)-128)/224 for c in g[H:].reshape(2,H//2,W//2)]
    out=np.stack([l+1.8556*u,l-.187324*u-.468124*v,l+1.5748*v],axis=2)
    return np.rint(out.clip(0,1)*255).astype(np.uint8)


def between(a,b):
    ga,gb=[cv2.cvtColor(x,cv2.COLOR_BGR2GRAY) for x in (a,b)]
    y,x=np.indices(ga.shape,dtype=np.float32)
    def pull(src,one,two):
        flow=cv2.calcOpticalFlowFarneback(one,two,None,.5,3,17,3,5,1.2,0)
        return cv2.remap(src,x-.5*flow[:,:,0],y-.5*flow[:,:,1],cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_REPLICATE)
    return cv2.addWeighted(pull(a,ga,gb),.5,pull(b,gb,ga),.5,0)


def b64(data):
    return base64.b64encode(data).decode('ascii')


def pictures(src,ff):
    last=None
    for n,pic in enumerate(frames(src,START,START+COUNT,W,H,ff)):
        a=crop(pic,n)
        for image in ([between(last,a),a] if 1<=n<=PAD else [a]):
            ok,v=cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,90])
            if not ok:
                raise IOError('Frame encoding failed')
            yield b64(v)
        last=a


def soundtrack(d,reach,ff,fp):
    masks=stamp()
    small=np.stack([cv2.resize(m,(260,350),interpolation=cv2.INTER_AREA) for m in masks])/255.
    rows=analyze(reach,np.ones((350,260),np.float32),small)
    sound(d,rows)
    _,a=wavfile.read(d/'mix.wav')
    # Crossfade a quiet wash from the same procedural recording under the original onset.
    fade=8*STEP
    head=a[189*STEP:(189+PAD+8)*STEP].astype(float)*.75
    head[:4*STEP]*=np.sin(np.linspace(0,np.pi/2,4*STEP))[:,None]**2
    head[-fade:]*=np.cos(np.linspace(0,np.pi/2,fade))[:,None]**2
    pcm=np.pad(a.astype(float),((PAD*STEP,0),(0,0)))
    pcm[:len(head)]+=head
    if np.max(abs(pcm))>32767:
        raise ValueError('Check PCM headroom')
    wavfile.write(d/'studio.wav',48000,np.rint(pcm).astype(np.int16))
    audio=d/'surf.mp4'
    sp.run([ff,'-nostdin','-v','error','-n','-i',str(d/'studio.wav'),'-c:a','aac','-b:a','192k',
            '-movie_timescale','48000','-map_metadata','-1','-f','mp4',str(audio)],check=True)
    stream=json.loads(sp.check_output([fp,'-v','error','-show_streams','-of','json',str(audio)]))['streams'][0]
    if int(stream['duration_ts'])!=TOTAL*STEP or stream['time_base']!='1/48000':
        raise ValueError('Check audio duration')
    return b64(audio.read_bytes())


def data(src,d,ff,fp,pause=0):
    verify(src,fp)
    d.mkdir(parents=True,exist_ok=False)
    _,reach=scan(src,ff)
    audio=soundtrack(d,reach,ff,fp)
    lines=[]
    for n in range(94):
        k=(n/2 if n<48 else n-PAD)+START-FIRST
        if k<0:
            lines.append([800]*260)
        else:
            i=int(k)
            lines.append(((1-k+i)*reach[i]+(k-i)*reach[i+1]).round(3).tolist())
    pics=list(pictures(src,ff))
    if len(pics)!=TOTAL:
        raise ValueError('Check image count')
    bundle=dict(audio=audio,pics=pics,lines=lines,heart=heart())
    (d/'timeline.json').write_text(json.dumps(dict(width=W,height=H,frames=TOTAL,fps=str(FPS),
            cuts=[],cues=[],impacts=[],markers=[dict(frame=i,name=t) for i,t in
            [(0,'start'),(34+pause,'last stroke'),(40+pause,'written'),(48,'normal speed'),
             (56,'contact'),(79,'clear'),(93,'pullback'),(261,'full frame')]]),indent=2),encoding='utf8')
    (d/'prepared.json').write_text(json.dumps(bundle,separators=(',',':')),encoding='ascii')


def assemble(d,dest,pause=0):
    # The large blob contains only JSON numbers and base64 data built here.
    pack=(d/'prepared.json').read_text(encoding='ascii')
    if '<' in pack or len(json.loads(pack)['pics'])!=TOTAL:
        raise ValueError('Unexpected input for local editor')
    template=(ASSETS/'sand-studio.html').read_text(encoding='utf8')
    if template.count('__STUDIO_DATA__')!=1:
        raise ValueError('Check editor template')
    if not isinstance(pause,int) or not 0<=pause<=10:
        raise ValueError('Pause must be 0..10 frames')
    template=template.replace('id="gap" value="0"',f'id="gap" value="{pause}"')
    with dest.open('x',encoding='utf8',newline='') as f:
        f.write(template.replace('__STUDIO_DATA__',pack))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('dest',type=Path)
    parser.add_argument('--ffmpeg',default='ffmpeg')
    parser.add_argument('--probe',default='ffprobe')
    parser.add_argument('--pause',type=int,choices=range(11),default=0,help='Extra frames before the last stroke')
    a=parser.parse_args()
    data(a.source,a.dest,a.ffmpeg,a.probe,a.pause)
    assemble(a.dest,a.dest/'studio.html',a.pause)
