"""Split one continuous aerial shot across the loop point of the Bird Exit films."""
import argparse,csv,json,hashlib,subprocess as sp
from pathlib import Path
import cv2
import numpy as np
from scipy.signal import butter,sosfilt
from scipy.io import wavfile
from coast_cut import frames
from glint import COLOR,FPS
from tide_grade import probe
from window_pan import sample

SHA='b25fc1cd9030fb71ad73143916e5139e6944ed2d5c8d30ff361fe39014001132'
FIRST,LENGTH,LEFT=487,72,284
STEP=2002
VIEW=dict(width=1280,height=720,target=[720,1280])
MODES={'sand':440,'bird':552}
LUT=np.interp(np.arange(256),[16,70,92,125,160,178,198,218,235],
              [18,44,67,98,126,150,194,215,229]).round().astype('uint8')

def grade(pic):
    out=np.empty_like(pic)
    y=cv2.LUT(pic[:720],LUT)
    out[:720]=y
    half=cv2.resize(y,(640,360),interpolation=cv2.INTER_AREA).astype('float32')
    sea=np.clip((129-half)/52,0,1)
    foam=np.clip((half-152)/41,0,1)
    u,v=pic[720:].reshape(2,360,640).astype('float32')-128
    a=128+.66*u+14*sea-3*foam
    b=128+.68*v-2*sea+2*foam
    out[720:]=np.rint(np.stack([a,b]).reshape(360,1280)).clip(16,240)
    return sample(out,VIEW,LEFT)

def order(length,opening):
    if length not in MODES.values() or not 12<=opening<=60:raise ValueError('Check loop length')
    split=FIRST+LENGTH-opening
    return ([('1953',j) for j in range(split,FIRST+LENGTH)] +
            [('master',j) for j in range(length)] +
            [('1953',j) for j in range(FIRST,split)])

def surround(main,opening):
    # Time zero is the aerial shot's cut IN, not the start of the MP4.
    n=len(main)
    pad=34*STEP
    size=2*pad+LENGTH*STEP
    rng=np.random.default_rng(19531931)
    def noise(lo,hi):
        v=sosfilt(butter(3,[lo,hi],fs=48000,btype='bandpass',output='sos'),rng.standard_normal(size))
        return v/v.std()
    t=np.arange(size)/STEP-34
    shared=.011*noise(90,390)+.0045*noise(350,1910)
    surf=np.column_stack([shared+.007*noise(260,1970)+.0045*noise(1650,8800) for _ in range(2)])
    surf*=(.81+.57*np.exp(-.5*((t-36)/21)**2)+.05*np.sin(.17*t))[:,None]
    # Pick a quiet six-sample crossing of the generated ambience. Leave the picture
    # and source mix untouched. The tiny end pads fall inside the outer fade.
    seam=pad+(LENGTH-opening)*STEP
    shift=min(range(-256,257),key=lambda k:abs(surf[seam+k-3:seam+k+3]).max())
    print('Ocean noise offset in samples:',shift,flush=True)
    surf=np.pad(surf,((256,256),(0,0)))[256+shift:256+shift+size]
    gain=np.sin(np.clip(np.minimum(t+34,LENGTH+34-t)/34,0,1)*np.pi/2)
    bed=np.zeros((n+STEP*LENGTH,2))
    weights=np.zeros(len(bed))
    indices=(np.arange(size)-pad+n)%len(bed)
    bed[indices]=surf*gain[:,None]
    weights[indices]=gain
    near=np.zeros_like(bed)
    near[:n]=main.astype(float)/32768*np.sqrt(np.clip(1-weights[:n]**2,0,1))[:,None]
    def place(x):
        a=np.roll(x,opening*STEP,axis=0)
        if abs(a).max()>=1:raise ValueError('Stem overload')
        return np.rint(a*32768).astype('int32')
    a,b=place(near),place(bed)
    if max(abs(a).max(),abs(b).max(),abs(a+b).max())>32767:raise ValueError('Check headroom')
    return {'shore':a,'ocean':b,'mix':a+b}

def make(master,mix,foam,length,opening,d,ff,fp):
    d.mkdir()
    rows=order(length,opening)
    cuts=[opening,opening+length]
    if length==552:cuts.insert(1,opening+445)
    spec=dict(width=720,height=1280,fps=str(FPS),frames=len(rows),cuts=cuts,cues=[],impacts=[])
    (d/'timeline.json').write_text(json.dumps(spec,indent=2),encoding='utf8')
    with (d/'edit.csv').open('x',newline='',encoding='utf8') as f:
        tab=csv.writer(f)
        tab.writerow(['N','source','F','start_sample','end_sample_exclusive'])
        for i,(src,j) in enumerate(rows):tab.writerow([i,src,j,i*STEP,(i+1)*STEP])
    tracks=surround(mix[:length*STEP],opening)
    for k,v in tracks.items():wavfile.write(d/(k+'.wav'),48000,v.astype('int16'))
    path=d/(d.name+'.mp4')
    args=[ff,'-nostdin','-v','error','-n','-f','rawvideo','-pix_fmt','yuv420p','-s','720x1280',
          '-framerate',str(FPS),*COLOR,'-i','pipe:0','-i',str(d/'mix.wav'),'-map','0:v:0','-map','1:a:0',
          '-c:v','libx264','-preset','fast','-threads','5','-crf','15','-force_key_frames',
          'expr:'+'+'.join('eq(n,'+str(n)+')' for n in cuts),*COLOR,'-chroma_sample_location','left',
          '-c:a','aac','-b:a','192k','-movie_timescale','48000','-video_track_timescale','24000',
          '-movflags','+faststart',str(path)]
    p=sp.Popen(args,stdin=sp.PIPE)
    try:
        source=frames(master,0,length,720,1280,ff)
        for kind,num in rows:
            picture=next(source) if kind=='master' else foam[num-FIRST]
            p.stdin.write(picture.tobytes())
        if next(source,None) is not None:raise ValueError('Unexpected picture')
    finally:
        p.stdin.close()
        if p.wait():raise RuntimeError('Encoding failed')
    if probe(path,fp)!=(len(rows),FPS,720,1280):raise ValueError('Check output format')
    print(d.name,len(rows),'frames, seam',rows[-1],rows[0],flush=True)

def run(a):
    if a.out.exists():raise ValueError('Use a new directory')
    if not 12<=a.opening<=60:raise ValueError('Use 12 to 60 opening frames')
    if hashlib.sha256(a.wave.read_bytes()).hexdigest()!=SHA or probe(a.wave,a.probe)!=(1221,FPS,1280,720):
        raise ValueError('Expected Mixkit 1953 HD Ready')
    if probe(a.master,a.probe)!=(552,FPS,720,1280):
        raise ValueError('Use the 552-frame Bird Exit master')
    hz,mix=wavfile.read(a.pcm)
    if hz!=48000 or mix.shape!=(552*STEP,2) or mix.dtype!=np.int16:
        raise ValueError('Expected original 48 kHz stereo 16-bit Bird Exit mix.wav')
    foam=[grade(p) for p in frames(a.wave,FIRST,FIRST+LENGTH,1280,720,a.ffmpeg)]
    a.out.mkdir(parents=True)
    for k,n in MODES.items():
        if a.version in ('both',k):make(a.master,mix,foam,n,a.opening,a.out/k,a.ffmpeg,a.probe)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('master',type=Path)
    p.add_argument('pcm',type=Path)
    p.add_argument('wave',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--version',choices=['both',*MODES],default='both')
    p.add_argument('--opening',type=int,default=32,help='Frames of aerial shot before the writing (12..60)')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    run(p.parse_args())
