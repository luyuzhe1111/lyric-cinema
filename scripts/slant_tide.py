"""A prewritten mark erased from right to left by real foam, followed by a pullback."""
import argparse,csv,json,math,subprocess as sp
from pathlib import Path
import cv2
import numpy as np
from scipy.interpolate import CubicSpline,PchipInterpolator
from scipy.signal import butter,sosfilt
from scipy.io import wavfile
from foam_line import (W,H,START,COUNT,FPS,TOP,BOTTOM,RIGHT,ROI,FIRST,LAST,verify,
                       scan,export,alpha,frames,probe)
from sand import relief
from glint import COLOR

SS=2
SIZE=(RIGHT,BOTTOM-TOP)
REF=Path(__file__).resolve().parents[1]/'references'
CHECK=[0,24,30,32,34,36,38,40,42,44,46,48,50,52,54,56,60,78,122,164,202,239,257,287]


def stamp():
    # Original four strokes in a crop of the 720x1280 source. Positive Y points down.
    layers=[]
    for stroke in json.loads((REF/'trace-strokes.json').read_text(encoding='utf8')):
        p=np.array(stroke['points'])
        points=np.column_stack(((p[:,0]*1280-633)*.68,(p[:,1]*720-464)*.88))
        angle=math.radians(-5)
        co,si=math.cos(angle),math.sin(angle)
        pts=points@np.array([[co,si],[-si,co]])+[141,1006-TOP]
        length=np.r_[0,np.cumsum(np.linalg.norm(np.diff(pts,axis=0),axis=1))]
        t=np.linspace(0,length[-1],int(length[-1]*6)+1)
        path=CubicSpline(length,pts,bc_type='natural')(t)
        radius=PchipInterpolator(length,p[:,2]*.68)(t)
        a=np.zeros((SIZE[1]*SS,SIZE[0]*SS),np.uint8)
        for center,thickness in zip(path,radius):
            cv2.circle(a,tuple(np.rint((center*SS-.5)*16).astype(int)),
                       max(4,round(thickness*SS*16)),255,-1,cv2.LINE_AA,4)
        layers.append(cv2.GaussianBlur(a,(3,3),.56))
    return np.stack(layers)


def glyph(custom,d,depth):
    layers=stamp()
    if custom:
        a=cv2.imread(str(custom),cv2.IMREAD_UNCHANGED)
        if a is not None and a.ndim==3:
            if (a.shape[2] not in (3,4) or (a.shape[2]==4 and not np.all(a[:,:,3]==255))
                or not np.array_equal(a[:,:,0],a[:,:,1]) or not np.array_equal(a[:,:,1],a[:,:,2])):
                raise ValueError('Use a fully opaque grayscale mark')
            a=a[:,:,0]
        if a is None or a.dtype!=np.uint8 or a.shape!=layers.shape[1:]:
            raise ValueError('Use a 520 x 700 8-bit grayscale PNG. White strokes on black.')
        layers=a[None]
    a=layers.max(axis=0)
    x,y,w,h=cv2.boundingRect((a>96).astype(np.uint8))
    if w<12 or h<12 or x<60 or x+w>480 or y<240 or y+h>550:
        raise ValueError('Keep all strokes inside x=[60,480), y=[240,550)')
    gain,z=relief(a.astype(np.float32)/255,seed=51505,depth=depth,
        wet=dict(azimuth=222,elevation=26,roughness=.34,sheen=.45,ambient=.32,view_elevation=84))
    gain=cv2.resize(gain,SIZE,interpolation=cv2.INTER_AREA)
    gain[np.abs(gain-1)<.002]=1
    if not cv2.imwrite(str(d/'mark.png'),a) or not cv2.imwrite(str(d/'gain.png'),np.rint(gain*65535/4).astype(np.uint16)):
        raise OSError('Cannot save mark or gain')
    small=np.stack([cv2.resize(q,SIZE,interpolation=cv2.INTER_AREA) for q in layers]).astype(float)/255
    if np.any(small.sum(axis=(1,2))==0):
        raise ValueError('Empty mark')
    return gain,small


def camera(n,mode):
    t=np.clip((n-69)/168,0,1) if mode=='wide' else 0.
    t=float(t**3*(10-15*t+6*t*t))
    zoom=(720/324)**(1-t)
    return zoom,(H-H/zoom)*.91


def move(pic,n,mode):
    zoom,top=camera(n,mode)
    if zoom==1:
        return pic
    out=np.empty_like(pic)
    k=1/zoom
    for j,v in enumerate([pic[:H],*pic[H:].reshape(2,H//2,W//2)]):
        dest=out[:H] if not j else out[H:].reshape(2,H//2,W//2)[j-1]
        m=np.array([[k,0,.5*(k-1)/(2 if j else 1)],[0,k,.5*(k-1)+top/(2 if j else 1)]])
        cv2.warpAffine(v,m,dest.shape[::-1],dst=dest,flags=cv2.INTER_CUBIC|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REPLICATE)
    np.clip(out[:H],16,235,out=out[:H])
    np.clip(out[H:],16,240,out=out[H:])
    return out


def grade(pic):
    # SDR curve, common to both cuts. Reduce the blue cast of hard white spray.
    out=np.empty_like(pic)
    codes=np.arange(256)
    lut=np.interp(codes,[0,16,80,128,150,176,200,216,235,255],[16,19,60,95,116,150,183,201,225,230])
    out[:H]=np.rint(lut[pic[:H]])
    u,v=pic[H:].reshape(2,H//2,W//2).astype(np.float32)-128
    y=cv2.resize(pic[:H],(W//2,H//2),interpolation=cv2.INTER_AREA).astype(np.float32)
    spray=np.clip((y-176)/54,0,1)
    sand=np.clip((v+6)/7,0,1)*np.clip((4-u)/5,0,1)
    water=np.clip((-v-4)/14,0,1)
    u=128+(u*.82-5*sand+6*water)*(1-.64*spray)
    v=128+(v*.88+5*sand-1.5*water)*(1-.64*spray)
    out[H:]=np.rint(np.stack([u,v]).reshape(H//2,W)).clip(16,240)
    return out


def carve(pic,gain,erase):
    # Scale linearized luma, retain the color of the photographed sand.
    amount=1+(gain-1)*(1-erase)
    where=amount!=1
    y=pic[ROI]
    v=(y[where].astype(np.float32)-16)/219
    lin=np.where(v<.081,v/4.5,((v+.099)/1.099)**(1/.45))
    lin=np.clip(lin*amount[where],0,1)
    y[where]=np.rint(16+219*np.where(lin<.018,4.5*lin,1.099*lin**.45-.099))
    return int(where.sum())


def analyze(reach,gain,layers):
    rows=[]
    prev=np.zeros_like(gain)
    mask=gain!=1
    for n in range(COUNT):
        f=n+START
        erase=alpha(reach[min(f,LAST)-FIRST]) if f>=FIRST else np.zeros_like(gain)
        if np.any(erase<prev):
            raise ValueError('Erasure went backwards')
        visible=1-erase
        weights=layers*visible
        flat=alpha(np.full(RIGHT,np.median(reach[min(f,LAST)-FIRST]))) if f>=FIRST else erase
        covered=np.max(layers,axis=0)
        fraction=float((covered*visible).sum()/covered.sum())
        mismatch=float((covered*abs(flat-erase)).sum()/covered.sum())
        row=[n,f,fraction,int((mask&(visible>0)).sum()),mismatch]
        row.extend((weights.sum(axis=(1,2))/layers.sum(axis=(1,2))).tolist())
        rows.append(row)
        prev=erase
    rows=np.array(rows)
    if rows[0,2]!=1 or rows[69,3]!=0 or np.any(np.diff(rows[:,2])>1e-9):
        raise ValueError('Check first frame, monotonic erasure and start of pullback')
    return rows


def sound(d,rows):
    # Directional spray follows the diminishing mark, not a music cue.
    rate=48000
    t=np.arange(COUNT*2002)/rate
    q=t*24000/1001
    rng=np.random.default_rng(2803)
    def band(a,b):
        z=sosfilt(butter(3,[a,b],btype='bandpass',fs=rate,output='sos'),rng.standard_normal(len(t)))
        return z/z.std()
    def shape(levels):
        return PchipInterpolator([0,21,39,57,81,121,164,209,242,269,288],levels)(q)
    grow=shape([.44,.55,.83,1,.82,.60,.44,.32,.25,.32,.39])
    foam=shape([.18,.38,.86,1,.76,.49,.32,.24,.15,.19,.32])
    under=band(65,300)*.051*grow+band(210,770)*.024*grow
    base=np.stack([under+.014*band(150,640) for _ in range(2)],axis=1)
    first=int(np.nonzero(rows[:,2]<.98)[0][0])
    end=int(np.nonzero(rows[:,2]<.02)[0][0])
    x=np.clip((q-first)/max(1,end-first),0,1)
    pan=.46+.25*np.cos(x*np.pi)
    rush=np.exp(-((q-(first+end)/2)/13)**2)
    sizzle=band(350,2400)*.022*rush
    wash=[]
    for side in (1-pan,pan):
        detail=.027*band(690,3500)+.012*band(3500,8200)
        wash.append(foam*detail*np.maximum(.44,1+.13*band(1,7))+np.sqrt(side)*sizzle)
    fade=np.sin(np.minimum(np.minimum(q/6,(288-q)/22),1)*np.pi/2)**2
    mix=np.zeros((len(t),2),np.int32)
    for name,data in [('swell',base),('foam',np.stack(wash,axis=1))]:
        pcm=np.rint(32767*data*fade[:,None]).astype(np.int32)
        if np.abs(pcm).max()>=32767:
            raise ValueError('Stem peak')
        mix+=pcm
        wavfile.write(d/(name+'.wav'),rate,pcm.astype(np.int16))
    if np.abs(mix).max()>=32767:
        raise ValueError('Mix peak')
    wavfile.write(d/'mix.wav',rate,mix.astype(np.int16))


def make(a):
    verify(a.src,a.probe)
    d=a.dest
    d.mkdir(parents=True,exist_ok=False)
    gain,layers=glyph(a.mark,d,a.depth)
    now,reach=scan(a.src,a.ffmpeg,a.threshold)
    export(d,now,reach)
    rows=analyze(reach,gain,layers)
    head=['N','F','remaining','relief_pixels','flat_disagreement']+['part_'+str(i+1) for i in range(len(layers))]
    with (d/'erosion.csv').open('x',encoding='utf8',newline='') as fp:
        log=csv.writer(fp)
        log.writerow(head+['zoom','source_top'])
        for row in rows:
            log.writerow([int(row[0]),int(row[1]),*np.round(row[2:],9),*np.round(camera(int(row[0]),a.mode),6)])
    marks=[]
    for label,idx in [('first',rows[:,2]<1),('half',rows[:,2]<=.5),('clear',rows[:,2]==0),('clean',rows[:,3]==0)]:
        marks.append(dict(frame=int(np.nonzero(idx)[0][0]),name=label))
    if a.mode=='wide':
        marks.extend([dict(frame=69,name='pullback'),dict(frame=237,name='hold')])
    tl=dict(width=W,height=H,frames=COUNT,fps=str(FPS),cuts=[],cues=[],impacts=[],markers=marks,
            threshold=a.threshold,depth=a.depth,mode=a.mode)
    (d/'timeline.json').write_text(json.dumps(tl,indent=2),encoding='utf8')
    print(marks,flush=True)
    if a.test:
        write=None
    else:
        sound(d,rows)
        args=[a.ffmpeg,'-nostdin','-v','error','-n','-f','rawvideo','-pix_fmt','yuv420p',
              '-video_size','720x1280','-framerate',str(FPS),*COLOR,'-i','pipe:0','-i',str(d/'mix.wav'),
              '-map','0:v:0','-map','1:a:0','-c:v','libx264','-crf','15','-preset','fast',*COLOR,
              '-chroma_sample_location','left','-c:a','aac','-b:a','192k','-movie_timescale','48000',
              '-video_track_timescale','24000','-movflags','+faststart',str(d/'tide.mp4')]
        write=sp.Popen(args,stdin=sp.PIPE)
    try:
        for n,pic in enumerate(frames(a.src,START,START+COUNT,W,H,a.ffmpeg)):
            if not write and n not in CHECK:
                continue
            plate=grade(pic)
            f=n+START
            er=alpha(reach[min(f,LAST)-FIRST]) if f>=FIRST else np.zeros_like(gain)
            count=carve(plate,gain,er)
            if n>=marks[3]['frame'] and count:
                raise RuntimeError('Residual relief')
            final=move(plate,n,a.mode)
            if n in CHECK:
                if not cv2.imwrite(str(d/f'peek{n:03}.png'),final[:H]):
                    raise IOError('No preview')
            if write:
                write.stdin.write(final.tobytes())
    finally:
        if write:
            write.stdin.close()
            status=write.wait()
    if write and (status or probe(d/'tide.mp4',a.probe)!=(COUNT,FPS,W,H)):
        raise ValueError('Check encoder, frame count and PTS')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('src',type=Path)
    parser.add_argument('dest',type=Path)
    parser.add_argument('--ffmpeg',default='ffmpeg')
    parser.add_argument('--probe',default='ffprobe')
    parser.add_argument('--depth',type=float,default=.98)
    parser.add_argument('--mark',type=Path)
    parser.add_argument('--threshold',type=int,default=199)
    parser.add_argument('--mode',choices=['wide','hold'],default='wide')
    parser.add_argument('--test',action='store_true',help='Output maps and luma snapshots, no video or sound')
    args=parser.parse_args()
    if not .4<=args.depth<=1.5 or not 189<=args.threshold<=209:
        parser.error('Depth .4..1.5 and threshold 189..209')
    make(args)
