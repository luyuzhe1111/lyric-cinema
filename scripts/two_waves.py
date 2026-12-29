"""Two successive swashes on Mixkit 1931. Track sand before accumulating erosion."""
import argparse,csv,hashlib,json,subprocess as sp
from pathlib import Path
from fractions import Fraction
import numpy as np
import cv2
from scipy.ndimage import gaussian_filter1d
from scipy.interpolate import PchipInterpolator,CubicSpline
from scipy.signal import butter,sosfilt
from scipy.io import wavfile
from tide_grade import probe
from coast_cut import frames
from glint import COLOR
from sand import relief

W,H,N=1280,720,480
FPS=Fraction(24000,1001)
SHA='bb5cac155c92d1b28b4d2597c0251c36033f1f512a0ec0ad6c32edd0a5f3e277'
L,T,R,B=196,388,664,592
S=(R-L,B-T)
ROI=np.s_[T:B,L:R]
QUAD=np.float32([[296,404],[604,456],[564,560],[227,505]])
REF=Path(__file__).resolve().parents[1]/'references'
Y,X=np.indices((B-T,R-L),np.float32)


def marks(depth):
    # Project the lit sand and each individual stroke from the same local plane.
    src=np.float32([[500,385],[770,385],[770,540],[500,540]])
    mat=cv2.getPerspectiveTransform(2*(src-[470,355]).astype(np.float32),QUAD-np.float32([L,T]))
    layers=[]
    for stroke in json.loads((REF/'trace-strokes.json').read_text(encoding='utf8')):
        p=np.array(stroke['points'])
        pts=(p[:,:2]*[1280,720]-[470,355])*2
        if len(layers)==3:
            pts += np.array([[76,68],[56,50],[40,40],[36,36],[36,36],[36,36]])
        arc=np.r_[0,np.cumsum(np.linalg.norm(np.diff(pts,axis=0),axis=1))]
        t=np.linspace(0,arc[-1],round(arc[-1]*3)+1)
        path=CubicSpline(arc,pts,bc_type='natural')(t)
        thick=PchipInterpolator(arc,p[:,2]*2)(t)
        a=np.zeros((440,664),np.uint8)
        for center,radius in zip(path,thick):
            cv2.circle(a,tuple(np.rint(center*16).astype(int)),round(radius*16),255,-1,cv2.LINE_AA,4)
        layers.append(a.astype(np.float32)/255)
    def warp(a):
        return cv2.warpPerspective(cv2.GaussianBlur(a,(0,0),.96),mat,S,flags=cv2.INTER_LINEAR)
    g,_=relief(np.max(layers,axis=0),seed=1931,depth=depth,
               wet=dict(azimuth=294,elevation=25,view_elevation=35,roughness=.41,sheen=.38,ambient=.28))
    delta=warp(g-1)
    delta[abs(delta)<.003]=0
    return np.stack(list(map(warp,layers))),delta,mat


def track(ref,img,pts):
    opt=dict(winSize=(25,25),maxLevel=2,minEigThreshold=.00001)
    q,ok,err=cv2.calcOpticalFlowPyrLK(ref,img,pts,None,**opt)
    p,back,_=cv2.calcOpticalFlowPyrLK(img,ref,q,None,**opt)
    keep=(ok&back).ravel().astype(bool)&(err.ravel()<5)&(np.linalg.norm(p-pts,axis=2).ravel()<.65)
    shift=(q-pts).reshape(-1,2)[keep]
    if len(shift)<4:
        raise ValueError('Insufficient fixed sand landmarks')
    med=np.median(shift,axis=0)
    res=np.linalg.norm(shift-med,axis=1)
    if np.median(res)>.5:
        raise ValueError('Check parallax or contaminated tracking strip')
    return [*med,len(shift),np.median(res)]


def detect(src,ff,threshold):
    shifts=[]
    gray=[]
    for i,pic in enumerate(frames(src,0,N,W,H,ff)):
        img=pic[565:710,:520].copy()
        if i==0:
            ref=img
            pts=cv2.goodFeaturesToTrack(ref,65,.006,10,blockSize=5)
        shifts.append(track(ref,img,pts))
        gray.append(pic[T-16:B+16,L-16:R+16].copy())
    shifts=np.array(shifts)
    move=gaussian_filter1d(shifts[:,:2],1.5,axis=0,mode='nearest')
    move-=move[0].copy()
    if abs(move).max()>12:
        raise ValueError('Enlarge tracking border')
    masks=[]
    for v,(dx,dy) in zip(gray,move.astype(np.float32)):
        g=cv2.remap(v,X+16+dx,Y+16+dy,cv2.INTER_LINEAR)
        y=cv2.GaussianBlur(g,(5,5),.85)
        a=(y>=threshold).astype(np.uint8)
        a=cv2.morphologyEx(a,cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
        a=cv2.morphologyEx(a,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,7)))
        _,labels,stats,_=cv2.connectedComponentsWithStats(a,connectivity=8)
        good=(stats[:,4]>=230)&(stats[:,0]+stats[:,2]>=S[0]-5)
        good[0]=False
        masks.append(good[labels].astype(np.uint8))
    return np.array(masks),np.column_stack((shifts,move))


def timing(masks,strokes,delta):
    # Two of three frames must agree before a pixel is permanently washed.
    confirmed=masks.copy()
    confirmed[1:-1]=(masks[2:]+masks[1:-1]+masks[:-2])>=2
    hit=np.where(confirmed.any(axis=0),confirmed.argmax(axis=0),65535).astype(np.uint16)
    summed=strokes.max(axis=0)
    z=np.stack([summed,*strokes]).astype(np.float64)
    area=z.sum(axis=(1,2))
    rows=[]
    for n,mask in enumerate(confirmed):
        left=keep(hit,n)
        counts=(z*left).sum(axis=(1,2))/area
        current=(z[0]*cv2.GaussianBlur((1-mask).astype(np.float32),(5,5),.94)).sum()/area[0]
        rows.append([n,counts[0],*counts[1:],int(np.count_nonzero(delta*left)),current])
    return hit,np.array(rows)


def keep(hit,n):
    return cv2.GaussianBlur((hit>n).astype(np.float32),(5,5),.94)


def save(d,strokes,delta,mat,hit,rows,shifts):
    np.savez_compressed(d/'sand.npz',layers=strokes,delta=delta,projection=mat,first=hit,tracking=shifts)
    if not cv2.imwrite(str(d/'first.png'),hit):
        raise OSError('Could not write 16-bit arrival data')
    for name,names,values in [('motion','N,dx,dy,points,median_error,smoothed_dx,smoothed_dy',np.column_stack((np.arange(N),shifts))),
                              ('erase','N,remaining,left,hook,center,right,relief_pixels,instantaneous',rows)]:
        with (d/(name+'.csv')).open('x',encoding='utf8',newline='') as f:
            w=csv.writer(f)
            w.writerow(names.split(','))
            w.writerows(np.round(values,9))


def analyze(src,d,ff,fp,depth,threshold):
    if hashlib.sha256(src.read_bytes()).hexdigest()!=SHA or probe(src,fp)!=(N,FPS,W,H):
        raise ValueError('Use the measured Mixkit 1931 HD Ready file')
    d.mkdir(exist_ok=False,parents=True)
    strokes,delta,mat=marks(depth)
    masks,shifts=detect(src,ff,threshold)
    hit,rows=timing(masks,strokes,delta)
    save(d,strokes,delta,mat,hit,rows,shifts)
    return hit,rows,shifts,delta




def events(rows):
    def first(mask):
        return int(np.flatnonzero(mask)[0])
    if (rows[0,1]!=1 or np.any(np.diff(rows[:,1])>1e-8) or
            rows[95,5]>.001 or min(rows[95,2:5])<.999 or rows[288,1]<.8 or rows[380,6]!=0):
        raise ValueError('Check the two wave passes and the plateau between them')
    return dict(touch=first(rows[:,5]<.9999),lost=first(rows[:,5]<.0001),
                again=first(rows[:,2:5].min(axis=1)<.9999),
                half=first(rows[:,1]<=.5),clear=first(rows[:,6]==0))


def sound(d,k,short):
    count=288 if short else N
    shift=192 if short else 0
    rng=np.random.default_rng(193171)
    x=np.arange(count*2002)/2002
    def band(lo,hi):
        a=sosfilt(butter(3,[lo,hi],fs=48000,btype='bandpass',output='sos'),rng.normal(size=len(x)))
        return a/a.std()
    # A continuous ambience for each edit. No splice in the waveform at the picture cut.
    def arc(center,radius):
        return np.exp(-.5*((x-center)/radius)**2)
    a=arc((k['touch']+k['lost'])/2,23)
    b=arc(k['half']-shift,31)
    swell=(.37+.34*a+.57*b+.13*arc(count-39,34))
    if not short:
        swell+=.20*arc(218,34)
    foam=.16+.50*a+.74*b+.23*arc(count-50,50)
    pan=.6-.37*np.clip((x-(k['again']-shift))/max(1,k['clear']-k['again']),0,1)
    wash=(.013*band(420,2250)+.008*band(1700,6800))*(a+b)
    low=(.045*band(64,295)+.026*band(215,680))*swell
    sea=np.column_stack([low+.013*band(115,500)*swell for _ in range(2)])
    spray=np.column_stack([foam*(.025*band(600,3050)+.014*band(3200,9000))*
                 np.clip(1+.12*band(.8,8),.55,1.4)+wash*np.sqrt(2*side) for side in (1-pan,pan)])
    window=np.sin(np.minimum(1,np.minimum(x/7,(count-x)/22))*np.pi/2)**2
    mix=np.zeros((len(x),2),np.int32)
    for name,stem in [('sea',sea),('spray',spray)]:
        pcm=np.rint(stem*window[:,None]*32767).astype(np.int32)
        if abs(pcm).max()>=32767:
            raise ValueError('Check stem peak')
        wavfile.write(d/(name+'.wav'),48000,pcm.astype(np.int16))
        mix+=pcm
    if abs(mix).max()>=32767:
        raise ValueError('Check mix peak')
    wavfile.write(d/'mix.wav',48000,mix.astype(np.int16))


def light(pic,delta,hit,shifts,n):
    # Move the surviving groove from the reference plane to the shot.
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


def camera(n,short):
    t=float(n>=288) if short else min(1,max(0,(n-108)/168))
    e=t**3*(10-15*t+6*t*t)
    return (1280/704)**(1-e)


def zoom(pic,z):
    if z==1:
        return pic
    out=np.empty_like(pic)
    a=1/z
    for i,m in enumerate([pic[:H],*pic[H:].reshape(2,H//2,W//2)]):
        div=2 if i else 1
        # Keep the mark near the same point in the frame in either shot size.
        mat=np.array([[a,0,(1-a)*(424-.5)/div],[0,a,(1-a)*(484/div-.5)]])
        part=out[H:].reshape(2,H//2,W//2)[i-1] if i else out[:H]
        cv2.warpAffine(m,mat,part.shape[::-1],dst=part,flags=cv2.INTER_CUBIC|cv2.WARP_INVERSE_MAP)
        np.clip(part,16,240 if i else 235,out=part)
    return out


def render(src,d,ff,data,k,short):
    d.mkdir()
    hit,rows,shifts,delta=data
    sound(d,k,short)
    indices=[i for i in range(N) if not short or i<96 or i>=288]
    cues=[dict(frame=indices.index(i),name=name) for name,i in k.items()]
    if not short:
        cues.extend([dict(frame=108,name='pullback'),dict(frame=276,name='full')])
    plan=dict(width=W,height=H,frames=len(indices),fps=str(FPS),cuts=[96] if short else [],
              impacts=[],cues=[],markers=sorted(cues,key=lambda a:a['frame']))
    (d/'timeline.json').write_text(json.dumps(plan,indent=2),encoding='utf8')
    with (d/'edit.csv').open('x',newline='',encoding='utf8') as f:
        w=csv.writer(f)
        w.writerow(['N','F','B','zoom','remaining','audio_sample'])
        for j,i in enumerate(indices):
            w.writerow([j,i,j+1,round(camera(i,short),8),round(rows[i,1],9),j*2002])
    args=[ff,'-v','error','-nostdin','-n','-f','rawvideo','-pix_fmt','yuv420p',
          '-video_size','1280x720','-framerate',str(FPS),*COLOR,'-i','pipe:0','-i',str(d/'mix.wav'),
          '-map','0:v:0','-map','1:a:0','-c:v','libx264','-crf','15','-preset','fast',*COLOR,
          '-chroma_sample_location','left','-c:a','aac','-b:a','192k','-movie_timescale','48000',
          '-video_track_timescale','24000','-movflags','+faststart',str(d/'beach.mp4')]
    p=sp.Popen(args,stdin=sp.PIPE)
    try:
        for i,pic in enumerate(frames(src,0,N,W,H,ff)):
            if short and 96<=i<288:
                continue
            work=light(pic,delta,hit,shifts,i)
            p.stdin.write(zoom(work,camera(i,short)).tobytes())
    finally:
        p.stdin.close()
        result=p.wait()
    if result:
        raise ValueError('Encoding failed')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('dest',type=Path)
    p.add_argument('--threshold',type=int,default=161,choices=range(153,170))
    p.add_argument('--depth',type=float,default=1.18)
    p.add_argument('--mode',choices=['long','short','both','measure'],default='both')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    a=p.parse_args()
    if not .5<=a.depth<=1.5:
        p.error('Use depth from 0.5 to 1.5')
    data=analyze(a.source,a.dest,a.ffmpeg,a.probe,a.depth,a.threshold)
    k=events(data[1])
    print(k,flush=True)
    report=dict(events=k,threshold=a.threshold,depth=a.depth,roi=[L,T,R,B],quad=QUAD.tolist(),
                source_sha256=SHA,opencv=cv2.__version__)
    (a.dest/'measure.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    for mode in ['long','short']:
        if a.mode in [mode,'both']:
            render(a.source,a.dest/mode,a.ffmpeg,data,k,mode=='short')


if __name__=='__main__':
    main()
