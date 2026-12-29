"""Make the registered wet window and three original ambience stems, using Mixkit 42037."""
import argparse,csv,hashlib,json,subprocess as sp
from pathlib import Path
import cv2
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter,sosfilt
from glint import encode,rgb,yuv,FPS,W,H
from cab_track import START,COUNT,pane,measure,estimate,frames
from tide_grade import probe

DIGEST='49032d2d254c39cf30418978f74f8929010ba73b83f7294c65627bd42725b6d1'
# x, y, radius, release, duration, vertical travel, drift
RUNS=[(489,146,8,44,151,275,63),(200,101,5,12,126,180,48),
      (711,232,6,103,146,180,33),(324,340,5,155,124,166,56),
      (601,106,4,185,125,120,42),(123,306,6,51,171,184,44),
      (389,99,4,55,132,136,29),(261,182,4,229,136,159,44)]
Y,X=np.indices((525,910),np.float32)
ROI=np.s_[:525,:910]
MAT=pane()[ROI].copy()
assert not MAT[-1].any() and not MAT[:,-1].any()


def bead(height,x,y,r,k,skew):
    box=np.s_[max(int(y-2*r-3),0):int(y+2*r+4),max(int(x-2*r-3),0):int(x+2*r+4)]
    dy=(Y[box]-y)/(r*k)
    dx=(X[box]-x)/r-skew*dy
    t=1-dy**2-(dx*(1-.10*dy))**2
    np.maximum(height[box],r*np.maximum(0,t)**.68,out=height[box])


def drops(seed):
    rng=np.random.default_rng(seed)
    height=np.zeros_like(X)
    for count,lo,hi in [(3400,.55,1.6),(990,1.6,3.3),(186,3.3,6.2),(17,6,9)]:
        for x,y in rng.uniform((6,35),(893,502),(count,2)):
            if MAT[int(y),int(x)]>0:
                bead(height,x,y,rng.uniform(lo,hi),rng.uniform(.75,1.48),rng.uniform(-.22,.4))
    return height


def streak(n,item):
    x,y,r,start,dur,dist,drift=item
    t=np.clip((n-start)/dur,0,1)
    q=(1-np.cos(t*np.pi))/2
    q+=.024*np.sin(10*np.pi*q)
    return x+drift*q+2.6*np.sin(17*q),y+dist*q


def water(still,n):
    h=still.copy()
    for item in RUNS:
        x,y=streak(n,item)
        r=item[2]
        if n>item[3]:
            path=np.array([streak(i,item) for i in range(item[3],n+1,2)]+[(x,y)])
            left=int(path[:,0].min())-12
            box=np.s_[int(item[1])-14:int(y)+15,left:int(path[:,0].max())+13]
            patch=h[box]
            trace=np.zeros_like(patch,dtype=np.uint8)
            pts=np.rint(16*(path-[left,int(item[1])-14])).astype(np.int32)
            cv2.polylines(trace,[pts],False,255,int(1.45*r),cv2.LINE_AA,4)
            film=cv2.GaussianBlur(trace,(0,0),1.6).astype(np.float32)/255
            patch*=1-.88*film
            patch+=.85*film*np.exp(np.minimum(Y[box]-y,0)/95)
        bead(h,x,y,r,1.34,.19)
    return cv2.GaussianBlur(h,(0,0),.78)


def dry(pic,offset,gain):
    dx,dy=offset
    a=cv2.warpAffine(rgb(pic),np.float32([[1,0,dx],[0,1,dy]]),(W,H),
                     flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REPLICATE)
    y=cv2.transform(a,np.float32([[.2126,.7152,.0722]]))
    # Keep a hint of cyan inside the cabin and amber street lights outside.
    l=y*gain
    tone=.021+.97*l/(1+.23*l*l)
    a=(a-y[:,:,None])*(.76*gain)+tone[:,:,None]
    a+=np.minimum(.78,1-tone)[:,:,None]*np.float32([-.013,.016,.05])
    return np.clip(a,0,1)


def wet(a,h):
    p=a[ROI]
    dx=cv2.Sobel(h,-1,1,0,scale=.125)
    dy=cv2.Sobel(h,-1,0,1,scale=.125)
    near=cv2.remap(p,X+dx*25,Y+dy*25,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
    soft=cv2.GaussianBlur(p,(0,0),2.2)
    rim=np.clip(dx*.38-dy,0,1)**3
    mask=np.clip(h*1.7,0,1)
    lit=.09+.46*soft
    spec=cv2.GaussianBlur(rim,(3,3),.54)[:,:,None]*lit
    lens=near*(.92-.26*np.minimum(1,dx**2+dy**2))[:,:,None]+spec
    surface=soft*.82+p*.18
    out=a.copy()
    out[ROI]=p+(surface+(lens-surface)*mask[:,:,None]-p)*MAT[:,:,None]
    return np.clip(out,0,1)


def finish(a):
    return cv2.resize(a[27:693,48:1232],(W,H),interpolation=cv2.INTER_CUBIC).clip(0,1)


def snap(path,a):
    if not cv2.imwrite(str(path),np.rint(a[:,:,::-1]*255).astype(np.uint8)):
        raise IOError(path)


def render(src,d,ff,data,seed,quick):
    raw,xy,gain=data
    still=drops(seed)
    mask=pane()
    border=cv2.morphologyEx((mask>.01).astype(np.uint8),cv2.MORPH_GRADIENT,np.ones((3,3),np.uint8))
    checks={0,7,10,45,48,62,101,107,169,180,191,242,287,*np.argmax(abs(xy),axis=0),*np.where(raw[:,3]<.12)[0]}
    with (d/'effect.csv').open('x',encoding='utf8',newline='') as f:
        log=csv.writer(f)
        log.writerow(['N','Y_before','Y_after','control_x','control_y','residual_dx','residual_dy','outside_max'])
        for n,pic in enumerate(frames(src,START,START+COUNT,W,H,ff)):
            if quick and n not in checks:
                continue
            a=dry(pic,xy[n],gain[n])
            b=wet(a,water(still,n))
            error=cv2.norm(a,b,cv2.NORM_INF,mask=(mask==0).astype(np.uint8))
            if error!=0:
                raise ValueError(f'Outside pane at {n}')
            result=finish(b)
            probe_y=yuv(b)[:H]
            log.writerow([n,round(float(raw[n,4]),3),round(float(probe_y[150:445,45:748].mean()),3),
                          *np.round(streak(n,RUNS[0]),3),*estimate(probe_y)[:2],error])
            if n in checks:
                check=a.copy()
                check[border>0]=[.18,1,.69]
                snap(d/f'mask{n}.png',finish(check))
                snap(d/f'wet{n}.png',result)
            yield yuv(result)


def ambience(d):
    hz=48000
    t=np.arange(COUNT*2002)/hz
    rng=np.random.default_rng(316)
    def noise(lo,hi):
        v=sosfilt(butter(3,[lo,hi],btype='bandpass',fs=hz,output='sos'),rng.normal(size=len(t)))
        return v/v.std()
    def pan(v,p):
        return v[:,None]*np.stack([np.sqrt(1-p),np.sqrt(p)],axis=-1)
    road=pan(.032*noise(54,157)+.012*noise(185,430),.5)
    rain=np.column_stack([noise(800,4350),noise(800,4350)])*[.007,.0048]
    rain+=pan(.007*noise(290,1540),.27)
    for _ in range(365):
        i=rng.integers(len(t)-2100)
        u=t[:2100]
        pulse=rng.uniform(.017,.065)*np.exp(-u*130)*np.sin(u*rng.uniform(3700,15500))
        rain[i:i+2100]+=pan(pulse,rng.uniform(.05,.73))
    passing=np.zeros_like(road)
    for i,v,width in [(48,.024,.38),(107,.040,.54),(180,.022,.42)]:
        q=(t-i*1001/24000)/width
        passing+=pan((noise(115,510)+.33*noise(670,1870))*v*np.exp(-q*q),.46+.34*np.tanh(q*1.4))
    fade=np.sin(np.clip(np.minimum(t/.22,(t[-1]-t)/.68),0,1)*np.pi/2)**2
    mix=np.zeros(road.shape,np.int32)
    for name,track in [('road',road),('rain',rain),('pass',passing)]:
        pcm=np.rint(track*fade[:,None]*32767).astype(np.int32)
        assert abs(pcm).max()<32767
        wavfile.write(d/(name+'.wav'),hz,pcm.astype(np.int16))
        mix+=pcm
    assert abs(mix).max()<32767
    wavfile.write(d/'mix.wav',hz,mix.astype(np.int16))


def mux(d,video,name,ff):
    sp.run([ff,'-nostdin','-v','error','-n','-i',str(video),'-i',str(d/'mix.wav'),
            '-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k',
            '-movie_timescale','48000','-movflags','+faststart',str(d/name)],check=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('src',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    p.add_argument('--seed',type=int,default=731)
    p.add_argument('--test',action='store_true')
    a=p.parse_args()
    if hashlib.sha256(a.src.read_bytes()).hexdigest()!=DIGEST:
        raise ValueError('Expected the exact HD Ready file of 42037. Recalibrate for other sources.')
    d=a.output
    data=measure(a.src,d,a.ffmpeg,a.probe)
    images=render(a.src,d,a.ffmpeg,data,a.seed,a.test)
    if a.test:
        for _ in images:
            pass
        return
    encode(d/'picture.mp4',a.ffmpeg,images)
    ambience(d)
    mux(d,d/'picture.mp4','night.mp4',a.ffmpeg)
    assert probe(d/'night.mp4',a.probe)==(COUNT,FPS,W,H)
    marks=[(0,'后排空座'),(44,'水滴下滑'),(48,'白灯'),(101,'蓝光'),(107,'红车'),(180,'车灯掠过'),(195,'停住')]
    tl=dict(width=W,height=H,frames=COUNT,fps=str(FPS),cuts=[],cues=[],impacts=[],
            markers=[dict(frame=i,name=v) for i,v in marks],seed=a.seed)
    (d/'timeline.json').write_text(json.dumps(tl,ensure_ascii=False,indent=2),encoding='utf8')


if __name__=='__main__':
    main()
