"""Match a 480-frame double-pad studio film to the flight at Mixkit 1906."""
import argparse,base64,csv,hashlib,json,subprocess as sp
from pathlib import Path
import cv2
import numpy as np
from scipy.interpolate import CubicSpline
from scipy.io import wavfile
from scipy.signal import butter,sosfilt
from studio_check import check
from glint import FPS,COLOR
from tide_grade import probe
from coast_cut import frames
from window_pan import sample

SHA='87ab4997e4b5a6a9e1a7c3b643d80fb35d30c6e4f93df4cd14b810af8e202a63'
FIRST,STOP,CUT,SIZE=589,807,445,107
N=CUT+SIZE
STEP=2002
VIEW=dict(width=1280,height=720,target=[720,1280])
PRESETS={'stay':31,'release':58,'follow':91}

def select(images):
    change=np.array([1.]+[float((cv2.absdiff(x[:720],y[:720])>15).mean()) for x,y in zip(images,images[1:])])
    chosen=np.flatnonzero(change>.012)
    if len(chosen)!=SIZE or any(not np.array_equal(chosen,np.flatnonzero(change>x)) for x in [.010,.014]):
        raise ValueError('Review temporal sampling for this decode')
    return chosen,change

def box(pic,threshold):
    # Exclude the horizon, retain disconnected dark wingtips and feet.
    a=(pic[200:650]<threshold).astype('uint8')
    stats=cv2.connectedComponentsWithStats(a,connectivity=8)[2][1:]
    stats=stats[stats[:,4]>=24]
    if not len(stats):return None
    x,y,w,h,_=stats.T
    return [int(x.min()),int(y.min()+200),int((x+w).max()),int((y+h).max()+200)]

def camera(stop):
    if type(stop)!=int or not 31<=stop<=91:
        raise ValueError('Choose an integer stop in 31..91')
    # Interpolate on the distinct picture index, not the irregular file timestamps.
    knots=[38,49,59,69,78,84]
    guide=CubicSpline(knots,[230,260,398,616,812,875],bc_type='clamped')
    x=guide(np.arange(SIZE).clip(38,84))
    u=np.clip((np.arange(SIZE-1)+.5-stop+7)/14,0,1)
    velocity=np.diff(x)*(.5+.5*np.cos(np.pi*u))
    result=(230+np.r_[0,np.cumsum(velocity)]).round(5)
    if np.any(np.diff(result)<0) or result.max()>875:
        raise ValueError('Camera would reverse or expose the frame edge')
    return result

def evaluate(boxes,stop):
    x=camera(stop)
    stage=[]
    for left,b in zip(x,boxes,strict=True):
        if b is None or b[0]>=left+405 or b[2]<=left:stage.append(0)
        elif b[0]<left or b[2]>=1280 or b[2]>left+405:stage.append(1)
        else:stage.append(2)
    if stage[0]!=2 or stage[-1]!=0:raise ValueError('Check head or tail of bird track')
    return dict(stop=stop,x=x.tolist(),stage=stage,edge=stage.index(1),
                empty=1+max(i for i,v in enumerate(stage) if v),
                returns=[i for i in range(1,SIZE) if stage[i]>stage[i-1]],
                peak=round(float(np.diff(x).max()*16/9),4))

def grade(pic):
    out=np.empty_like(pic)
    lut=np.interp(np.arange(256),[0,16,45,80,112,150,184,216,235,255],
                  [16,19,41,78,117,161,196,219,231,235]).round().astype('uint8')
    out[:720]=cv2.LUT(pic[:720],lut)
    l=cv2.resize(out[:720],(640,360),interpolation=cv2.INTER_AREA).astype('float32')
    high=np.clip((l-90)/95,0,1)
    u,v=pic[720:].reshape(2,360,640).astype('float32')-128
    uv=np.stack([128+.71*u+2-9*high,128+.66*v+1+6*high])
    out[720:]=np.rint(uv.reshape(360,1280)).clip(16,240)
    return out

def head(src,ff):
    # Convert tagged full-range sRGB output from the browser into limited Rec.709.
    vf='trim=end_frame='+str(CUT)+',zscale=rin=full:min=709:tin=iec61966-2-1:pin=709:r=limited:m=709:t=709:p=709,format=yuv420p'
    cmd=[ff,'-v','error','-nostdin','-i',str(src),'-map','0:v:0','-an','-vf',vf,
         '-fps_mode','passthrough','-f','rawvideo','pipe:1']
    with sp.Popen(cmd,stdout=sp.PIPE) as p:
        for i in range(CUT):
            b=p.stdout.read(720*1920)
            if len(b)!=720*1920:raise RuntimeError('Incomplete beach frame')
            yield np.frombuffer(b,np.uint8).reshape(1920,720)
        if p.wait():raise RuntimeError('Check zscale and source tags')

def sound(src,d,ff):
    a=sp.check_output([ff,'-v','error','-nostdin','-i',str(src),'-map','0:a:0','-ar','48000',
                       '-ac','2','-f','f32le','pipe:1'])
    original=np.frombuffer(a,'<f4').reshape(-1,2)
    if len(original)<480*STEP:raise ValueError('Short surf bed')
    n=N*STEP
    x=np.arange(n)/STEP
    u=np.clip((x-(CUT-15))/39,0,1)
    dry=np.zeros((n,2))
    dry[:480*STEP]=original[:480*STEP]
    dry*=np.cos(np.pi*u/2)[:,None]
    dry[u==1]=0
    rng=np.random.default_rng(1906)
    def band(lo,hi):
        z=sosfilt(butter(3,[lo,hi],fs=48000,btype='bandpass',output='sos'),rng.standard_normal(n))
        return z/z.std()
    bed=.014*band(84,368)+.005*band(430,1570)
    sea=np.column_stack([bed+.009*band(360,2420)+.004*band(2000,7300) for _ in range(2)])
    wave=.81+.46*np.exp(-.5*((x-CUT-46)/22)**2)
    mask=np.sin(np.pi*u/2)*wave*np.sin(np.pi/2*np.clip((n-1-np.arange(n))/(STEP*25),0,1))**2
    tail=sea*mask[:,None]
    mix=np.zeros_like(dry,dtype=np.int32)
    for name,part in [('near',dry),('far',tail)]:
        pcm=np.rint(part*32767).astype('int32')
        if np.max(abs(pcm))>32767:raise ValueError('Stem clips')
        mix+=pcm
        wavfile.write(d/(name+'.wav'),48000,pcm.astype('int16'))
    if np.max(abs(mix))>32767:raise ValueError('Mix clips')
    wavfile.write(d/'mix.wav',48000,mix.astype('int16'))

def desk(d,samples,keys,boxes,options):
    previews=[]
    for pic in samples:
        # Small framing reference only. Use the original planes for the actual movie.
        y=(pic[:720].astype('float32')-16)/219
        u,v=[(cv2.resize(a,(1280,720)).astype('float32')-128)/224 for a in pic[720:].reshape(2,360,640)]
        bgr=np.stack([y+1.8556*u,y-.187324*u-.468124*v,y+1.5748*v],axis=2)
        thumb=cv2.resize(bgr,(640,360),interpolation=cv2.INTER_AREA)
        ok,buf=cv2.imencode('.jpg',np.rint(thumb.clip(0,1)*255).astype('uint8'),[cv2.IMWRITE_JPEG_QUALITY,88])
        if not ok:raise RuntimeError('Preview failure')
        previews.append(base64.b64encode(buf).decode('ascii'))
    data=dict(pics=previews,frames=keys,boxes=boxes,moves=options,cut=CUT)
    template=(Path(__file__).resolve().parents[1]/'assets/bird-exit.html').read_text(encoding='utf8')
    (d/'desk.html').write_text(template.replace('__STUDIO_DATA__',json.dumps(data,separators=(',',':'))),encoding='utf8')

def write_edit(d,name,plan,keys,boxes):
    path=d/name
    path.mkdir()
    points=[CUT+plan[k] for k in ('edge','empty')]
    timeline=dict(width=720,height=1280,fps=str(FPS),frames=N,cuts=[CUT],cues=[],
                  impacts=[dict(resolve_offset=n,blender_frame=n+1) for n in points])
    (path/'timeline.json').write_text(json.dumps(timeline,indent=2),encoding='utf8')
    (path/'move.json').write_text(json.dumps(plan,indent=2),encoding='utf8')
    with (path/'edit.csv').open('x',newline='',encoding='utf8') as f:
        writer=csv.writer(f)
        writer.writerow(['N','source','F','i','crop_left','state','x0','y0','x1','y1'])
        for n in range(CUT):writer.writerow([n,'studio',n]+['']*7)
        for i,num in enumerate(keys):
            writer.writerow([CUT+i,'1906',num,i,plan['x'][i],plan['stage'][i],*(boxes[i] or ['']*4)])

def encode(d,name,ff):
    return sp.Popen([ff,'-nostdin','-v','error','-n','-f','rawvideo','-pix_fmt','yuv420p',
        '-s','720x1280','-framerate',str(FPS),*COLOR,'-i','pipe:0','-i',str(d/'mix.wav'),
        '-map','0:v:0','-map','1:a:0','-c:v','libx264','-preset','fast','-crf','16','-threads','4',
        '-force_key_frames',f'expr:eq(n,{CUT})',*COLOR,'-chroma_sample_location','left',
        '-c:a','aac','-b:a','192k','-movie_timescale','48000','-video_track_timescale','24000',
        '-movflags','+faststart',str(d/name/(name+'.mp4'))],stdin=sp.PIPE)

def run(a):
    if a.out.exists():raise ValueError('Use a new output directory')
    if hashlib.sha256(a.bird.read_bytes()).hexdigest()!=SHA or probe(a.bird,a.probe)!=(807,FPS*5/2,1280,720):
        raise ValueError('Expected Mixkit 1906 HD Ready 807 frames')
    tags=check(a.studio,a.probe,a.ffmpeg,480)['color']
    if (tags['color_range'],tags['color_space'],tags['color_transfer'])!=('pc','bt709','iec61966-2-1'):
        raise ValueError('Requires a full-range sRGB double-pad export with a BT.709 matrix')
    modes=PRESETS
    if a.move:
        cfg=json.loads(a.move.read_text(encoding='utf-8-sig'))
        if cfg.get('scene')!='bird-1906-v1':raise ValueError('Use a saved desk selection')
        camera(cfg['stop'])
        modes={'custom':cfg['stop']}
    pictures=list(frames(a.bird,FIRST,STOP,1280,720,a.ffmpeg))
    chosen,change=select(pictures)
    keys=(chosen+FIRST).tolist()
    sets={k:[box(pictures[i],k) for i in chosen] for k in (57,60,63)}
    boxes=sets[60]
    options=[evaluate(boxes,i) for i in range(31,92)]
    samples=[grade(pictures[i]) for i in chosen]
    d=a.out
    d.mkdir(parents=True)
    with (d/'cadence.csv').open('x',newline='',encoding='utf8') as f:
        writer=csv.writer(f);writer.writerow(['F','change_fraction','i'])
        for i,value in enumerate(change):
            n=FIRST+i
            writer.writerow([n,round(value,8) if i else '',keys.index(n) if n in keys else ''])
    desk(d,samples,keys,boxes,options)
    for name,t in modes.items():
        plan=options[t-31]
        plan['thresholds']={}
        for k,b in sets.items():
            checkplan=evaluate(b,t)
            plan['thresholds'][k]=[checkplan['edge'],checkplan['empty'],checkplan['returns']]
        print(name,plan['thresholds'],plan['peak'],flush=True)
        write_edit(d,name,plan,keys,boxes)
    if a.desk_only:return
    sound(a.studio,d,a.ffmpeg)
    processes={}
    try:
        for name in modes:processes[name]=encode(d,name,a.ffmpeg)
        for pic in head(a.studio,a.ffmpeg):
            buf=pic.tobytes()
            for p in processes.values():p.stdin.write(buf)
        for i,pic in enumerate(samples):
            for name,t in modes.items():
                processes[name].stdin.write(sample(pic,VIEW,options[t-31]['x'][i]).tobytes())
    finally:
        for p in processes.values():
            try:p.stdin.close()
            except BrokenPipeError:pass
        results=[p.wait() for p in processes.values()]
        if any(results):raise RuntimeError('Movie encode failed')
    hashes=set()
    for name in modes:
        movie=d/name/(name+'.mp4')
        if probe(movie,a.probe)!=(N,FPS,720,1280):raise ValueError('Check film length and tags')
        raw=sp.check_output([a.ffmpeg,'-v','error','-i',str(movie),'-map','0:a:0','-c:a','copy','-f','hash','-hash','sha256','-'])
        hashes.add(raw)
    if len(hashes)!=1:raise ValueError('Audio changed between views')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('studio',type=Path,help='wait.mp4 or a 480-frame double-pad WebCodecs export')
    p.add_argument('bird',type=Path,help='1906 HD Ready')
    p.add_argument('out',type=Path)
    p.add_argument('--move',type=Path,help='Render a saved camera selection')
    p.add_argument('--desk-only',action='store_true')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    run(p.parse_args())
