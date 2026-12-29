"""Build a two-pad portrait studio for one continuous wave on the 1925 coast."""
import argparse,csv,hashlib,json,subprocess as sp
from pathlib import Path
import cv2
import numpy as np
from scipy.io import wavfile
from wait_studio import ASSETS,REF,W,H,FPS,b64,probe,frames,load_layout,preset
from tide import water
from two_waves import track
from surf import generate

LEFT=438
TOP=368
RIGHT=806
X=475
BOTTOM=554
START=52
N=288
LAYOUTS={
    'phone':dict(origins=[[517,493],[634,395]],basis=[[.98,.10],[-.19,.535]]),
    'right':dict(origins=[[510,493],[653,395]],basis=[[1.14,.12],[-.19,.535]]),
    'even':dict(origins=[[503,430],[652,436]],basis=[[1.16,-.04],[.038,.75]]),
    'left':dict(origins=[[510,377],[660,468]],basis=[[1.14,-.12],[.19,.585]])
}
def background(pic):
    l=(pic[:H,LEFT:LEFT+405].astype('float32')-16)/219
    u,v=[(cv2.resize(k.astype('float32'),(W,H))[:,LEFT:LEFT+405]-128)/224
         for k in pic[H:].reshape(2,H//2,W//2)]
    # Roll off bright sunset sparkles, keep a little warmth on the sand.
    l=np.interp(l,[0,.12,.30,.55,.84,1],[.022,.097,.28,.555,.83,.958])
    u=.82*u+.013
    v=.84*v-.009
    rgb=np.stack([l+1.8556*u,l-.187324*u-.468124*v,l+1.5748*v],axis=2)
    ok,jpg=cv2.imencode('.jpg',np.rint(rgb.clip(0,1)*255).astype('uint8'),[cv2.IMWRITE_JPEG_QUALITY,95])
    if not ok:raise ValueError('Frame encoding failed')
    return b64(jpg)

def verify_layouts(arr):
    for k,opt in LAYOUTS.items():
        for org in opt['origins']:
            corners=np.array([[-5,-5],[105,-5],[105,105],[-5,105]])@np.array(opt['basis']).T+org
            if (corners.min(0)<[X+2,TOP+2]).any() or (corners.max(0)>[RIGHT-3,BOTTOM-3]).any():
                raise ValueError('Move writing pad inside measured water strip: '+k)
    if arr.min()<16 or arr.max()>=144 or (np.diff(arr.astype('int32'),axis=2)<0).any():
        raise ValueError('Check water arrival bounds')

def build(src,d,ff,fp):
    cfg=json.loads((REF/'tide.json').read_text(encoding='utf8'))
    if hashlib.sha256(src.read_bytes()).hexdigest()!=cfg['sha256'] or probe(src,fp)!=(720,FPS,W,H):
        raise ValueError('Use Mixkit 1925 HD Ready 1280x720')
    times=sorted(map(int,cfg['keys']))
    vals=np.array([cfg['keys'][str(k)] for k in times])
    arr=np.full((BOTTOM-TOP,RIGHT-X,3),65535,'<u2')
    stats=[];pictures=[]
    for n,pic in enumerate(frames(src,START,START+N,W,H,ff)):
        strip=pic[605:698,405:875].copy()
        if not n:
            ref=strip
            pts=cv2.goodFeaturesToTrack(ref,90,.006,9,blockSize=5)
        stats.append(track(ref,strip,pts))
        if n<=143:
            mask=water(cv2.cvtColor(pic,cv2.COLOR_YUV2BGR_I420),n+START,cfg,times,vals)
            for j,threshold in enumerate([32,128,224]):
                layer=arr[:,:,j]
                layer[(layer==65535)&(mask[TOP:BOTTOM,X:RIGHT]>=threshold)]=n
        pictures.append(background(pic))
    verify_layouts(arr)
    if np.abs(np.array(stats)[:,:2]).max()>.25:raise ValueError('Remeasure fixed sand region')
    d.mkdir(parents=True,exist_ok=False)
    with (d/'frames.csv').open('x',encoding='utf8',newline='') as f:
        tab=csv.writer(f)
        tab.writerow(['N','F','start_sample','end_sample_exclusive','dx','dy','landmarks','median_error'])
        for n,(dx,dy,count,e) in enumerate(stats):
            tab.writerow([n,n+START,2002*n,2002*(n+1),round(float(dx),6),round(float(dy),6),count,round(float(e),6)])
    (d/'timeline.json').write_text(json.dumps(dict(frames=N,fps=str(FPS),width=720,height=1280,cuts=[],impacts=[],cues=[]),indent=2),encoding='utf8')
    np.savez_compressed(d/'arrival.npz',first=arr[:,:,0],middle=arr[:,:,1],last=arr[:,:,2],xy=[X,TOP])
    hz,mix=generate()
    wavfile.write(d/'mix.wav',hz,mix)
    audio=d/'surf.m4a'
    sp.run([ff,'-v','error','-n','-nostdin','-i',str(d/'mix.wav'),'-map_metadata','-1','-c:a','aac','-b:a','192k','-movie_timescale','48000','-f','mp4',str(audio)],check=True)
    a=json.loads(sp.check_output([fp,'-v','error','-show_streams','-of','json',str(audio)]))['streams'][0]
    if int(a['duration_ts'])!=N*2002 or a['time_base']!='1/48000':raise ValueError('Unexpected AAC duration')
    wait=json.loads((REF/'wait-strokes.json').read_text(encoding='utf8'))
    return dict(images=pictures,layouts=LAYOUTS,crop=[X,TOP,RIGHT,BOTTOM],left=LEFT,hit=b64(arr.tobytes()),
                presets=[preset(wait,'等你'),preset(load_layout(None),'我们')],audio=b64(audio.read_bytes()))

def assemble(data):
    page=(ASSETS/'one-swell.html').read_text(encoding='utf8')
    old=(ASSETS/'sand-studio.html').read_text(encoding='utf8')
    mux=old[old.index('// A single video chunk'):old.index("$('cancel').onclick")]
    key="const a=Uint8Array.from(atob(DATA.audio),c=>c.charCodeAt(0));"
    if mux.count(key)!=1:raise ValueError("Check the embedded AAC muxer")
    mux=mux.replace(key,"const a=soundFile||Uint8Array.from(atob(DATA.audio),c=>c.charCodeAt(0));")
    common=(ASSETS/'wait-studio.html').read_text(encoding='utf8')
    for tag,lo,hi in [('__BRUSH__','function pad(j)','function engrave('),
                      ('__PEN__',"$('radius').oninput","function validate(d)")]:
        if page.count(tag)!=1:raise ValueError('Incomplete handwriting template')
        page=page.replace(tag,common[common.index(lo):common.index(hi)])
    if page.count('__MUX__')!=1 or page.count('__STUDIO_DATA__')!=1:raise ValueError('Template mismatch')
    return page.replace('__MUX__',mux).replace('__STUDIO_DATA__',json.dumps(data,separators=(',',':')))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('src',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--write-on',action='store_true',help='Start with live right-pad handwriting and a tall-screen layout')
    p.add_argument('--foley',action='store_true',help='Enable live per-stroke sand foley with PCM downloads')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    a=p.parse_args()
    data=build(a.src,a.out,a.ffmpeg,a.probe)
    data['writeOn']=a.write_on or a.foley
    if a.foley:
        hz,pcm=wavfile.read(a.out/'mix.wav')
        if hz!=48000 or pcm.shape!=(N*2002,2):raise ValueError('Missing stereo bed')
        data['surf']=b64(pcm.astype('<i2').tobytes())
    (a.out/'wave.html').write_text(assemble(data),encoding='utf8')
