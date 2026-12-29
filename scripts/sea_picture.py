"""Two edits of the same sea and bedroom. Measure visible frame rails and replace the picture."""
import argparse,csv,json,hashlib,subprocess as sp
from pathlib import Path
import numpy as np
import cv2
from scipy.ndimage import gaussian_filter1d
from scipy.io import wavfile
from scipy.signal import butter,sosfilt
from glint import FPS,COLOR,W,H
from tide_grade import probe

SEA='c413a8c4ae00507be921a84c68c14fdd4cd91cf9a3876c6ea2b2d838095c7e00'
SURF='500401b854d4d24b509b36fb09f95e5271e7fa32f883c87da5d0a5a77cba6e07'
ROOM='1faac835a1f7a6dd90a802b3f06f2c66af13db748f2a38cfec2a26dbaa0564d0'
START=196
CUT=250
FINISH=306
TOTAL=456
BASE=96
STEP=2002
UNIT=np.float32([[0,0],[1,0],[1,1],[0,1]])
# Image opening, normalized to the outer wood frame.
OPEN=UNIT*[.84,.80]+[.08,.10]


def check(sea,wav,room,fp):
    for path,digest in [(sea,SEA),(wav,SURF),(room,ROOM)]:
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError(f'Unexpected source. Check the specific edition of {path.name}')
    if probe(sea,fp)!=(288,FPS,W,H) or probe(room,fp)!=(360,FPS,W,H):
        raise ValueError('Check picture size, time base and range')


def read(path,lo,hi,ff):
    vf=f'trim=start_frame={lo}:end_frame={hi},scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24'
    cmd=[ff,'-nostdin','-v','error','-i',str(path),'-map','0:v:0','-an','-vf',vf,
         '-fps_mode','passthrough','-f','rawvideo','pipe:1']
    with sp.Popen(cmd,stdout=sp.PIPE) as p:
        for n in range(lo,hi):
            b=p.stdout.read(W*H*3)
            if len(b)!=W*H*3:
                raise ValueError(f'Incomplete frame at {n}')
            yield np.frombuffer(b,np.uint8).reshape(H,W,3)
        if p.wait():
            raise RuntimeError('Could not decode')


def rail(values,start,offset):
    # Weighted centroid of dark trim. Suppress the blue print next to the mat.
    x=np.arange(values.shape[1])+start
    weights=np.maximum(0,54.-values)
    if start==210:
        left=np.argmax(weights>8,axis=1)
        weights[np.arange(values.shape[1])[None,:]>left[:,None]+13]=0
    if start==596:
        right=values.shape[1]-1-np.argmax(weights[:,::-1]>8,axis=1)
        weights[np.arange(values.shape[1])[None,:]<right[:,None]-6]=0
    totals=weights.sum(axis=1)
    ok=totals>40
    y=np.arange(len(totals))+offset
    z=weights@x/np.maximum(totals,1)
    for _ in range(3):
        if ok.sum()<len(ok)*.68:
            raise ValueError('Lost a picture rail')
        a,b=np.polyfit(y[ok],z[ok],1)
        err=np.abs(z-a*y-b)
        ok=(totals>40)&(err<1.75)
    return a,b,np.median(err[ok])


def measure(frame):
    g=cv2.cvtColor(frame[:210],cv2.COLOR_RGB2GRAY)
    l=rail(g[24:142,210:330],210,24)
    r=rail(g[45:153,596:656],596,45)
    b=rail(g[143:192,342:558].T,143,342)
    def cross(v):
        x=(v[1]+v[0]*b[1])/(1-v[0]*b[0])
        return np.array([x,b[0]*x+b[1]])
    left,right=cross(l),cross(r)
    width=right[0]-left[0]
    def rise(p,side,ratio):
        return p-width*ratio*np.array([side[0],1])
    quad=np.stack([rise(left,l,.655),rise(right,r,.574),right,left])
    center=quad.mean(axis=0)
    # Cover the old frame including the outside trim. Its upper edge leaves the original shot.
    quad=(quad-center)*[1.051,1.048]+center+[0,2]
    return np.r_[quad.ravel(),l[2],r[2],b[2]]


def track(room,ff):
    raw=np.stack([measure(i) for i in read(room,BASE,BASE+TOTAL-START,ff)])
    q=raw[:,:8].reshape(-1,4,2)
    sm=gaussian_filter1d(q,2.1,axis=0,mode='nearest')
    err=np.linalg.norm(q-sm,axis=2)
    if err.max()>3 or abs(np.diff(sm,axis=0)).max()>1.5:
        raise ValueError('Review the measured corner motion')
    return sm,raw,err


def project(mat,points):
    return cv2.perspectiveTransform(np.float32(points)[None],mat)[0].astype(float)


def ease(t):
    u=np.clip(t,0,1)
    return float(u**3*(10-15*u+6*u*u))


def layout(quad,n,hard):
    u=1. if hard else ease((n-START)/(FINISH-START))
    plane=cv2.getPerspectiveTransform(UNIT,np.float32(quad))
    inner=project(plane,OPEN)
    center=inner.mean(axis=0)
    w=np.mean(inner[[1,2],0])-np.mean(inner[[0,3],0])
    # Interpolate the size logarithmically. Bring the room's perspective back gradually.
    scale=((W+.15)/w)**(1-u)
    pos=np.array([640,360])*(1-u)+u*center
    pos[1]+=74*(4*u*(1-u))**2
    flat=(UNIT-.5)*[w,w*9/16]
    corners=(flat*(1-u)+(inner-center)*u)*scale+pos
    mat=cv2.getPerspectiveTransform(np.float32(OPEN),np.float32(corners))
    room=mat@np.linalg.inv(plane)
    ver=project(np.linalg.inv(room),UNIT*[W,H])
    return mat,room,corners,ver,u


def frame_log(d,sm,raw,err):
    names=[a+c for a in ('tl','tr','br','bl') for c in ('x','y')]
    with (d/'tracking.csv').open('x',encoding='utf-8',newline='') as f:
        t=csv.writer(f)
        t.writerow(['N','room_F','wave_N','easing',*['wall_'+x for x in names],
                    *['screen_'+x for x in names],'left_resid','right_resid','bottom_resid',
                    'max_smoothing_change','min_room_x','min_room_y','max_room_x','max_room_y'])
        for j,q in enumerate(sm):
            _,_,corners,view,u=layout(q,j+START,False)
            t.writerow([j+START,j+BASE,min(j+START,287),*np.r_[u,q.ravel(),corners.ravel(),raw[j,8:],err[j].max(),
                         view.min(axis=0),view.max(axis=0)].round(5)])


def mat_texture():
    h,w=1000,1900
    x=np.arange(w)/w
    y=np.arange(h)[:,None]/h
    noise=np.random.default_rng(674).normal(size=(h,w))
    edge=np.minimum(np.minimum(x,1-x)*w,np.minimum(y,1-y)*h)
    matte=120+11*x-17*y+noise*1.7
    color=np.stack([matte+5,matte+2,matte-7],axis=2)
    rim=20+2*x+2*y+noise*1.4+np.sin(edge*.61)*2
    rim+=(edge<3)*13+((edge>24)&(edge<28))*10
    wood=np.stack([rim+1,rim+3,rim+6],axis=2)
    color=np.where((edge<31)[:,:,None],wood,color)
    inner=np.minimum((np.minimum(x,1-x)-.08)*w,(np.minimum(y,1-y)-.10)*h)
    color-=np.exp(-np.maximum(0,edge-31)/12)[:,:,None]*(edge>=31)[:,:,None]*22
    color-=np.exp(-abs(inner)/4)[:,:,None]*15
    color+=((inner>3)&(inner<6))[:,:,None]*7
    return color.clip(0,255).astype(np.uint8)


def room_grade(a):
    # Retain cool window light and amber bedside lights. Avoid a second contrast pass on the sea.
    base=np.arange(256,dtype=np.float32)
    lut=np.interp(base,[0,26,70,135,196,236,255],[5,20,52,109,165,208,236])
    c=np.stack([lut*1.02,lut*.99+2,lut*.96+5],axis=1).round().clip(0,255).astype(np.uint8)
    return cv2.LUT(a,c.reshape(256,1,3))
def extension(frame):
    # Only a small strip above the source is visible during the virtual camera move.
    # Preserve the jamb on the right. Continue the wall rather than repeating frame trim.
    band=frame[:5].astype(np.float32).mean(axis=0)
    left=band[192:211].mean(axis=0)
    right=band[660:680].mean(axis=0)
    u=np.linspace(0,1,460)[:,None]
    band[204:664]=(1-u)*left+u*right
    band=cv2.GaussianBlur(band[None],(9,1),2.1)
    stripe=np.linspace(.94,1.,116,dtype=np.float32)[:,None,None]*band
    return np.vstack([np.rint(stripe).astype(np.uint8),frame])


def photo(sea,shape,weight):
    # Soft-print contrast curve. Preserve the original photograph until the border appears.
    a=np.arange(256,dtype=np.float32)
    table=np.stack([15+a*.61,22+a*.62,28+a*.65],axis=-1)
    lut=np.rint((1-weight)*a[:,None]+weight*table).astype(np.uint8)
    frame=cv2.LUT(sea,lut.reshape(256,1,3))
    sigma=max(.01,.39*(W/max(shape,1)-1))
    if sigma>.12:
        frame=cv2.GaussianBlur(frame,(0,0),sigma)
    return frame


def compose(sea,bed,quad,n,hard,texture):
    if n<=START or hard and n<CUT:
        return sea
    plane,room,corners,view,u=layout(quad,n,hard)
    if view[:,1].min()<-114:
        raise ValueError('Extend room top')
    plate=room_grade(bed)
    if u<1:
        room=room@np.array([[1,0,0],[0,1,-116],[0,0,1.]])
        plate=cv2.warpPerspective(extension(plate),room,(W,H),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)
    # Sample all four borders in the same plane, including the contact shadow below the wood.
    outer=project(plane,UNIT)
    x0,y0=np.maximum(np.floor(outer.min(axis=0)).astype(int)-40,0)
    x1,y1=np.minimum(np.ceil(outer.max(axis=0)).astype(int)+60,[W,H])
    y,x=np.indices((y1-y0,x1-x0),np.float32)
    x+=x0
    y+=y0
    px,py,pz=np.linalg.inv(plane).astype(np.float32)
    den=pz[0]*x+pz[1]*y+pz[2]
    a=(px[0]*x+px[1]*y+px[2])/den
    b=(py[0]*x+py[1]*y+py[2])/den
    width=np.float32(np.linalg.norm(outer[0]-outer[1]))
    height=np.float32(np.linalg.norm(outer[1]-outer[2]))
    def box(s,t,mx=0,my=0):
        return np.minimum((np.minimum(s,1-s)-mx)*width,(np.minimum(t,1-t)-my)*height)
    trim=box(a,b)
    edge=box(a,b,.08,.10)
    mat=cv2.remap(texture,a*texture.shape[1]-.5,b*texture.shape[0]-.5,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    mat=cv2.GaussianBlur(mat,(3,3),max(.32,min(.62,220/width)))
    face=photo(sea,width*.84,ease(min(1,u*1.55)))
    print_rgb=cv2.remap(face,(a-.08)/.84*(face.shape[1]-1),(b-.1)/.8*(face.shape[0]-1),
                        cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    insert=np.clip(.5+edge*.75,0,1)[:,:,None]
    frame=mat*(1-insert)+print_rgb*insert
    # A reflected strip fixed in the room, sliding slightly relative to the paper.
    glass=.36+.00055*(n-START)
    stripe=np.clip(1.55-abs(a-glass)*45,0,1)*np.clip(b*5,0,1)
    frame+=((4*stripe+5*np.clip(a-.53,0,1))*u)[:,:,None]*np.float32([.8,1.25,1.9])
    region=plate[y0:y1,x0:x1]
    cover=np.clip(.5+trim*.81,0,1)[:,:,None]
    shadow=np.exp(np.clip(box(a+.005,b-.025)/(.019*height),-14.,0.))
    result=frame*cover+region*(1-cover)*(1-.22*shadow[:,:,None])
    region[:]=np.rint(result).clip(0,255).astype(np.uint8)
    return plate

def mix(wav,d):
    rate,x=wavfile.read(wav)
    if rate!=48000 or x.shape!=(288*STEP,2) or x.dtype!=np.int16:
        raise ValueError('Check the short edit mix')
    t=np.arange(STEP*TOTAL,dtype=np.float64)/STEP
    rng=np.random.default_rng(31111931)
    def band(low,high):
        y=sosfilt(butter(3,[low,high],fs=rate,output='sos',btype='bandpass'),rng.standard_normal(len(t)))
        return y/y.std()
    def ramp(a,b):
        u=np.clip((t-a)/(b-a),0,1)
        return u*u*(3-2*u)
    # Fixed sound for both visual versions. Draw the direct surf back behind the wall.
    original=np.zeros((len(t),2))
    original[:len(x)]=x/32768.
    filtered=sosfilt(butter(2,900,fs=rate,output='sos'),original,axis=0)
    distance=ramp(214,270)[:,None]
    sea=(original*(1-distance)+filtered*distance*.65)*(1-.55*ramp(245,288)[:,None])
    sea[288*STEP:]=0
    # Very low diffuse wind and room noise, plus light fluctuations at the window.
    bed=band(58,167)*.0045+band(183,510)*.0017
    away=band(240,670)*(.0021+.002*np.exp(-.5*((t-319)/27)**2))
    air=np.stack([bed+band(85,450)*.002+band(500,2200)*.0007+away*k for k in [.47,1]],axis=1)
    air*=((.65+.35*ramp(238,279))*ramp(220,248)*(1-ramp(426,TOTAL)))[:,None]
    pcm=np.zeros_like(original,dtype=np.int32)
    for key,stem in [('surf',sea),('room',air)]:
        v=np.rint(stem*32768).astype(np.int32)
        if np.abs(v).max()>32767:
            raise ValueError('Stem overload')
        wavfile.write(d/(key+'.wav'),rate,v.astype(np.int16))
        pcm+=v
    if np.abs(pcm).max()>32767:
        raise ValueError('Overload')
    wavfile.write(d/'mix.wav',rate,pcm.astype(np.int16))


def writer(d,mode,ff):
    cmd=[ff,'-nostdin','-v','error','-n','-f','rawvideo','-pix_fmt','rgb24','-s','1280x720',
         '-r',str(FPS),'-i','pipe:0','-i',str(d/'mix.wav'),'-map','0:v:0','-map','1:a:0',
         '-vf','scale=in_range=pc:out_color_matrix=bt709:out_range=tv,format=yuv420p',
         *COLOR,'-c:v','libx264','-preset','fast','-crf','15','-threads','5',
         '-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709',
         '-c:a','aac','-b:a','192k','-movie_timescale','48000','-video_track_timescale','24000',
         '-movflags','+faststart',str(d/(mode+'.mp4'))]
    return sp.Popen(cmd,stdin=sp.PIPE)


def timeline(d,mode):
    keys={58:'touch',84:'dot gone',96:'wide shore',145:'half',172:'sand clear',
          220:'room sound fade in',250:'room cut' if mode=='cut' else 'frame visible',
          287:'last surf image',288:'still print',426:'room sound fade out'}
    if mode=='pull':
        keys.update({START:'start pull',FINISH:'full room'})
    p=dict(width=W,height=H,frames=TOTAL,fps=str(FPS),cuts=[96,CUT] if mode=='cut' else [96],
           cues=[],impacts=[],markers=[dict(frame=i,name=q) for i,q in sorted(keys.items())])
    (d/(mode+'.json')).write_text(json.dumps(p,indent=2),encoding='utf8')


def make(sea,wav,room,d,ff,fp,mode):
    check(sea,wav,room,fp)
    d.mkdir(parents=True,exist_ok=False)
    sm,raw,err=track(room,ff)
    frame_log(d,sm,raw,err)
    report=dict(median_smoothing_px=float(np.median(err)),max_smoothing_px=float(err.max()),
                median_line_resid_px=np.median(raw[:,8:],axis=0).tolist(),opencv=cv2.__version__,
                start=START,finish=FINISH,cut=CUT,base=BASE,hold=287,frames=TOTAL)
    (d/'measurement.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    if mode=='track':
        return
    mix(wav,d)
    texture=mat_texture()
    targets=['pull','cut'] if mode=='both' else [mode]
    outputs={key:writer(d,key,ff) for key in targets}
    beach=read(sea,0,288,ff)
    hotel=read(room,BASE,BASE+TOTAL-START,ff)
    try:
        for n in range(TOTAL):
            if n<288:
                wave=next(beach)
            if n>=START:
                bed=next(hotel)
            if n<=START:
                a=b=wave
            elif n>=FINISH:
                a=b=compose(wave,bed,sm[n-START],n,True,texture)
            else:
                a=compose(wave,bed,sm[n-START],n,False,texture) if 'pull' in outputs else None
                b=compose(wave,bed,sm[n-START],n,True,texture) if 'cut' in outputs else None
            for key,pipe in outputs.items():
                pipe.stdin.write((a if key=='pull' else b).tobytes())
        for gen in (beach,hotel):
            if next(gen,None) is not None:
                raise ValueError('Check duration')
    finally:
        for pipe in outputs.values():
            pipe.stdin.close()
        results=[p.wait() for p in outputs.values()]
    if any(results):
        raise RuntimeError('Encode failed')
    for key in targets:
        timeline(d,key)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sea',type=Path)
    parser.add_argument('mix',type=Path)
    parser.add_argument('room',type=Path)
    parser.add_argument('dest',type=Path)
    parser.add_argument('--mode',choices=['pull','cut','both','track'],default='both')
    parser.add_argument('--ffmpeg',default='ffmpeg')
    parser.add_argument('--probe',default='ffprobe')
    a=parser.parse_args()
    make(a.sea,a.mix,a.room,a.dest,a.ffmpeg,a.probe,a.mode)
