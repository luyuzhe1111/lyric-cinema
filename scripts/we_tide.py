"""Place two original sand marks against different swashes. All frames are zero-based."""
import argparse,csv,hashlib,json,subprocess as sp
from pathlib import Path
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d,distance_transform_edt
from scipy.interpolate import CubicSpline,PchipInterpolator
from scipy.io import wavfile
from scipy.signal import butter,sosfilt
from two_waves import W,H,N,FPS,SHA,COLOR,frames,probe,track,keep,relief

L,T,R,B=202,393,864,619
S=(R-L,B-T)
ROI=np.s_[T:B,L:R]
Y,X=np.indices(S[::-1],np.float32)
REF=Path(__file__).resolve().parents[1]/'references'



def measure(src,ff,thresholds):
    samples=[]
    shifts=[]
    for i,pic in enumerate(frames(src,0,N,W,H,ff)):
        img=pic[565:710,:520].copy()
        if i==0:
            ref=img
            pts=cv2.goodFeaturesToTrack(ref,65,.006,10,blockSize=5)
        shifts.append(track(ref,img,pts))
        samples.append(pic[T-16:B+16,L-16:R+16].copy())
    shifts=np.array(shifts)
    move=gaussian_filter1d(shifts[:,:2],1.5,axis=0,mode='nearest')
    move-=move[0].copy()
    if abs(move).max()>12:
        raise ValueError('Review drift before accumulating water')
    hits=[]
    for cut in thresholds:
        masks=[]
        for v,(dx,dy) in zip(samples,move.astype(np.float32)):
            g=cv2.remap(v,X+16+dx,Y+16+dy,cv2.INTER_LINEAR)
            y=cv2.GaussianBlur(g,(5,5),.85)
            a=cv2.morphologyEx((y>=cut).astype('uint8'),cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
            a=cv2.morphologyEx(a,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,7)))
            _,labels,stats,_=cv2.connectedComponentsWithStats(a,connectivity=8)
            ok=(stats[:,4]>=230)&(stats[:,0]+stats[:,2]>=S[0]-5)
            ok[0]=False
            masks.append(ok[labels].astype(np.uint8))
        m=np.array(masks)
        confirmed=m.copy()
        confirmed[1:-1]=(m[2:]+m[1:-1]+m[:-2])>=2
        hits.append(np.where(confirmed.any(axis=0),confirmed.argmax(axis=0),65535).astype(np.uint16))
    return np.stack(hits),np.column_stack((shifts,move))

def engrave(paths,origin,basis,seed,depth):
    size=496
    mask=np.zeros((size,size),np.uint8)
    for stroke in paths:
        pts=np.array(stroke,dtype=float)
        xy=(pts[:,:2]+12)*4
        t=np.r_[0,np.cumsum(np.linalg.norm(np.diff(xy,axis=0),axis=1))]
        sample=np.linspace(0,t[-1],round(t[-1]*2)+1)
        curve=CubicSpline(t,xy,bc_type='natural')(sample)
        radii=PchipInterpolator(t,pts[:,2]*4)(sample)
        for c,rad in zip(curve,radii):
            cv2.circle(mask,tuple(np.rint(c*16).astype(int)),round(rad*16),255,-1,cv2.LINE_AA,4)
    a=mask.astype(np.float32)/255
    g,_=relief(a,seed=seed,depth=depth,wet=dict(azimuth=294,elevation=25,view_elevation=35,
                                             roughness=.41,sheen=.4,ambient=.26))
    b=np.array(basis,dtype=float).T
    m=np.column_stack((b/4,np.array(origin)-[L,T]-b@[12,12]))
    def warp(v):
        blurred=cv2.GaussianBlur(v,(0,0),.84,sigmaY=1.52)
        return cv2.warpAffine(blurred,m,S,flags=cv2.INTER_LINEAR)
    delta=warp(g-1)
    delta[abs(delta)<.003]=0
    return warp(a),delta


def pair(config,depth=1.17):
    both=[engrave(config[k],origin,config['basis'],1931+j,depth) for j,(k,origin) in
          enumerate(zip('我们',config['origins'],strict=True))]
    return np.stack([a[0] for a in both]),np.stack([a[1] for a in both])


def grade(pic,delta,hit,shifts,n):
    dx,dy=shifts[n,-2:].astype(np.float32)
    a=cv2.remap(delta*keep(hit,n),X-dx,Y-dy,cv2.INTER_LINEAR)
    out=np.empty_like(pic)
    lut=np.interp(np.arange(256),[0,16,48,88,144,188,222,235,255],
                                    [16,20,39,76,134,181,217,229,234]).round().astype(np.uint8)
    out[:H]=cv2.LUT(pic[:H],lut)
    u,v=pic[H:].reshape(2,H//2,W//2).astype(np.float32)-128
    l=cv2.resize(out[:H],(W//2,H//2),interpolation=cv2.INTER_AREA).astype(np.float32)
    shadow=np.clip((125-l)/85,0,1)
    high=np.clip((l-142)/72,0,1)
    u=128+.81*u+4+8*shadow+4*high
    v=128+.81*v-1-6*shadow-2*high
    out[H:]=np.rint(np.stack([u,v]).reshape(H//2,W)).clip(16,240)
    y=out[ROI]
    use=a!=0
    lin=(y[use].astype(np.float32)-16)/219
    lin=np.where(lin<.081,lin/4.5,((lin+.099)/1.099)**(1/.45))
    lin=np.clip(lin*(1+a[use]),0,1)
    y[use]=np.rint(16+219*np.where(lin<.018,lin*4.5,1.099*lin**.45-.099))
    return out

def reframe(pic,z,cx,cy):
    if z==1:
        return pic
    k=1/z
    left=cx-W*k/2
    top=cy-H*k/2
    if min(left,top,W-W*k-left,H-H*k-top)<-1e-6:
        raise ValueError('View outside source')
    out=np.empty_like(pic)
    for i,m in enumerate([pic[:H],*pic[H:].reshape(2,H//2,W//2)]):
        div=2 if i else 1
        mat=np.array([[k,0,left/div+.5*(k-1)/div],[0,k,top/div+.5*(k-1)]])
        dest=out[H:].reshape(2,H//2,W//2)[i-1] if i else out[:H]
        cv2.warpAffine(m,mat,dest.shape[::-1],dst=dest,flags=cv2.INTER_CUBIC|cv2.WARP_INVERSE_MAP)
        np.clip(dest,16,240 if i else 235,out=dest)
    return out


CUTS=(153,161,169)
PAIR_SHA='0a163197e5de3403c2e2067d4a5d1cb11d6c2d0662c3daf30736d926557410e6'


def safe(hits,i):
    return ((hits>=252)&(hits<=455) if i==0 else (hits>=12)&(hits<=131)).all(axis=0)


def support(g):
    return cv2.dilate((g!=0).astype(np.uint8),np.ones((5,5),np.uint8)).astype(bool)


def check_layout(hits,delta):
    margins=[]
    for i,g in enumerate(delta):
        where=support(g)
        if not where.any():
            raise ValueError('Empty mark')
        err=int(np.sum(~safe(hits,i)[where]))
        if err:
            raise ValueError(f'Mark {i+1} has {err} unsafe samples. Check position in the desk.')
        margins.append(round(float(distance_transform_edt(safe(hits,i))[where].min()),3))
    return margins


def history(hit,ink,delta):
    # A frame counts as clean only when the full gain support, including the filter, is gone.
    out=[]
    for k in range(2):
        a=ink[k].astype(float)
        reach=support(delta[k])
        v=cv2.GaussianBlur(a,(5,5),.94,borderType=cv2.BORDER_CONSTANT)
        weights=np.bincount(hit.ravel(),v.ravel(),minlength=N+1)[:N]
        remaining=np.clip(1-weights.cumsum()/a.sum(),0,1)
        clean=int(hit[reach].max())
        remaining[clean:]=0
        out.append(dict(enter=int(hit[reach].min()),touch=int(np.where(remaining<.9999)[0][0]),
                        half=int(np.where(remaining<=.5)[0][0]),clean=clean,left=remaining))
    return out


def prepare(hits,shifts,config,d):
    ink,delta=pair(config)
    margins=check_layout(hits,delta)
    report={'thresholds':{},'margin_px':margins,'origins':config['origins']}
    for value,h in zip(CUTS,hits):
        status=history(h,ink,delta)
        report['thresholds'][str(value)]=[{k:v for k,v in state.items() if k!='left'} for state in status]
        if value==161:
            timing=status
    d.mkdir(parents=True,exist_ok=False)
    (d/'events.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    (d/'strokes.json').write_text(json.dumps(config,ensure_ascii=False,indent=2),encoding='utf8')
    np.savez_compressed(d/'placement.npz',hits=hits,shifts=shifts,ink=ink,delta=delta)
    with (d/'audit.csv').open('x',encoding='utf8',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['F','wo_remaining','men_remaining','wo_relief','men_relief','dx','dy'])
        for n in range(N):
            survive=keep(hits[1],n)
            active=[int(np.count_nonzero(g*survive)) for g in delta]
            assert all((n>=t['clean'])==(c==0) for t,c in zip(timing,active))
            writer.writerow([n,*[round(t['left'][n],9) for t in timing],*active,*shifts[n,-2:]])
    return timing,delta.sum(axis=0)


def camera(f,memory):
    if memory and f>=252:
        return (1.,640.,360.)
    t=np.clip((f-222)/202,0,1) if not memory else 0
    e=t**3*(10-15*t+6*t*t)
    k=2.1**(1-e)
    a=(1-1/k)/(1-1/2.1)
    return k,640-105*a,360+100*a


def surf(d,markers,count,memory):
    rng=np.random.default_rng(19311056)
    x=np.arange(count*2002)/2002
    def band(lo,hi):
        z=sosfilt(butter(3,[lo,hi],fs=48000,btype='bandpass',output='sos'),rng.standard_normal(len(x)))
        return z/z.std()
    def arc(at,span):
        return np.exp(-.5*((x-at)/span)**2)
    a,b=arc(markers['men_half'],24),arc(markers['wo_half'],30)
    air=.31+.48*a+.55*b+.12*arc(count-43,27)
    air+=.19*arc(22,26) if memory else .16*arc(213,36)
    bass=(.044*band(62,270)+.021*band(180,620))*air
    wash=(.015*band(430,2240)+.007*band(1750,6300))*(.83*a+b)
    pan=.50+.20*a-.22*b
    foam=.14+.5*a+.73*b+.16*arc(count-58,47)
    stereo=np.column_stack([bass+.015*air*band(90,550) for _ in range(2)])
    highs=np.column_stack([wash*np.sqrt(2*k)+foam*(.022*band(510,2970)+.012*band(3100,8500))
                            *np.clip(1+.11*band(1,8),.5,1.5) for k in (1-pan,pan)])
    window=np.sin(np.minimum(1,np.minimum(x/8,(count-x)/27))*np.pi/2)**2
    mix=np.zeros_like(stereo,dtype=np.int32)
    for name,stem in [('swell',stereo),('foam',highs)]:
        part=np.rint(32767*window[:,None]*stem).astype(np.int32)
        if abs(part).max()>32767:
            raise ValueError('Stem overload')
        wavfile.write(d/(name+'.wav'),48000,part.astype(np.int16))
        mix+=part
    if abs(mix).max()>32767:
        raise ValueError('Overload')
    wavfile.write(d/'mix.wav',48000,mix.astype(np.int16))


def render(src,couple,d,ff,hit,shifts,timing,delta):
    memory=couple is not None
    d.mkdir()
    ids=([None]*72+list(range(132))+list(range(252,N))) if memory else list(range(N))
    cues={word+'_'+field:ids.index(item[field]) for word,item in zip(['wo','men'],timing)
          for field in ('touch','half','clean')}
    if not memory:
        cues.update(pull=222,full=424)
    plan=dict(width=W,height=H,frames=len(ids),fps=str(FPS),cuts=[72,204] if memory else [],
              impacts=[],cues=[],markers=sorted([dict(frame=f,name=k) for k,f in cues.items()],key=lambda m:m['frame']))
    (d/'timeline.json').write_text(json.dumps(plan,indent=2),encoding='utf8')
    with (d/'edit.csv').open('x',newline='',encoding='utf8') as f:
        table=csv.writer(f)
        table.writerow(['N','source','F','zoom','center_x','center_y','audio_sample'])
        for j,n in enumerate(ids):
            if n is None:
                table.writerow([j,1056,176+j,1,640,360,j*2002])
            else:
                table.writerow([j,1931,n,*np.round(camera(n,memory),7),j*2002])
    surf(d,cues,len(ids),memory)
    args=[ff,'-v','error','-nostdin','-n','-f','rawvideo','-pix_fmt','yuv420p',
          '-video_size','1280x720','-framerate',str(FPS),*COLOR,'-i','pipe:0','-i',str(d/'mix.wav'),
          '-map','0:v:0','-map','1:a:0','-c:v','libx264','-crf','15','-preset','fast','-threads','5',*COLOR,
          '-chroma_sample_location','left','-c:a','aac','-b:a','192k','-movie_timescale','48000',
          '-video_track_timescale','24000','-movflags','+faststart',str(d/('memory.mp4' if memory else 'alone.mp4'))]
    p=sp.Popen(args,stdin=sp.PIPE)
    try:
        if memory:
            for pic in frames(couple,176,248,W,H,ff):
                # Preserve the warmer backlight and ease the highlights into the beach.
                out=pic.copy()
                lut=np.interp(np.arange(256),[0,16,75,150,205,235,255],
                              [16,21,75,146,194,222,229]).round().astype('uint8')
                out[:H]=cv2.LUT(pic[:H],lut)
                out[H:]=np.rint(128+(pic[H:].astype(float)-128)*.78).clip(16,240)
                p.stdin.write(out.tobytes())
        for n,pic in enumerate(frames(src,0,N,W,H,ff)):
            if memory and 132<=n<252:
                continue
            work=grade(pic,delta,hit,shifts,n)
            p.stdin.write(reframe(work,*camera(n,memory)).tobytes())
    finally:
        p.stdin.close()
        if p.wait():
            raise RuntimeError('Encoding failed')


def load_layout(layout):
    config=json.loads((REF/'we-strokes.json').read_text(encoding='utf8'))
    if layout:
        a=json.loads(layout.read_text(encoding='utf-8-sig'))
        off=np.array(a['offsets'])
        if (a.get('scene')!='we-1931-v1' or off.shape!=(2,2) or off.dtype.kind not in 'iu' or
                np.any(off < [-80,-35]) or np.any(off > [60,35])):
            raise ValueError('Use a we-1931-v1 layout from the desk')
        config['origins']=(np.array(config['origins'])+off).tolist()
    return config


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('sea',type=Path)
    p.add_argument('dest',type=Path)
    p.add_argument('--couple',type=Path,help='Add the alternate opening from Mixkit 1056')
    p.add_argument('--layout',type=Path,help='Pair of integer offsets from the placement desk')
    p.add_argument('--measure-only',action='store_true')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    a=p.parse_args()
    config=load_layout(a.layout)
    if a.dest.exists():
        p.error('Select a new output directory')
    if hashlib.sha256(a.sea.read_bytes()).hexdigest()!=SHA or probe(a.sea,a.probe)!=(N,FPS,W,H):
        p.error('Expected 1931 HD Ready 480 frames')
    if a.couple and (hashlib.sha256(a.couple.read_bytes()).hexdigest()!=PAIR_SHA or
                     probe(a.couple,a.probe)!=(449,24,W,H)):
        p.error('Expected 1056 HD Ready 449 frames')
    hits,shifts=measure(a.sea,a.ffmpeg,CUTS)
    timing,delta=prepare(hits,shifts,config,a.dest)
    if not a.measure_only:
        render(a.sea,None,a.dest/'alone',a.ffmpeg,hits[1],shifts,timing,delta)
        if a.couple:
            render(a.sea,a.couple,a.dest/'memory',a.ffmpeg,hits[1],shifts,timing,delta)
