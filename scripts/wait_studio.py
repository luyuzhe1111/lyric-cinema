"""Build a portable two-pad handwriting studio using the measured 1931 beach."""
import argparse,base64,json,hashlib,subprocess as sp
from pathlib import Path
import cv2
import numpy as np
from we_tide import (REF, W,H,N,FPS,SHA,probe,frames,grade,measure,CUTS,load_layout,surf,L,T,B,R,safe)
from scipy.interpolate import CubicSpline,PchipInterpolator

ASSETS=REF.parent/'assets'
ORIGINS=[[412,461],[575,485]]
BASIS=np.array([[.99,-.19],[.119,.53]])
LEFT=344
CROP=(370,435,700,578)
def b64(b):
    return base64.b64encode(b).decode('ascii')

def preset(data,keys):
    def line(stroke):
        a=np.array(stroke,float)
        t=np.r_[0,np.linalg.norm(np.diff(a[:,:2],axis=0),axis=1).cumsum()]
        u=np.linspace(0,t[-1],int(np.ceil(t[-1]))+1)
        xy=CubicSpline(t,a[:,:2],bc_type='natural')(u)
        rad=PchipInterpolator(t,a[:,2])(u)
        return np.column_stack((np.clip(xy,3,97),rad)).round(3).tolist()
    return [[line(v) for v in data[k]] for k in keys]

def coverage(hits):
    report=[]
    for i,org in enumerate(ORIGINS):
        verts=np.array([[-6,-6],[106,-6],[106,106],[-6,106]])@BASIS.T+org
        region=cv2.fillConvexPoly(np.zeros((B-T,R-L),'uint8'),np.rint(verts-[L,T]).astype('int32'),1)
        mask=cv2.dilate(region,np.ones((5,5),'uint8'))>0
        if not safe(hits,i)[mask].all():
            raise ValueError('Unsafe handwriting area')
        report.append([[int(h[mask].min()),int(h[mask].max())] for h in hits])
    return report

def field(pic):
    # Rec.709 limited-range planes to BGR. Keep the 405-pixel portrait aperture.
    y=(pic[:H,LEFT:LEFT+405].astype('float32')-16)/219
    v,u=[(cv2.resize(a.astype('float32'),(W,H))[:,LEFT:LEFT+405]-128)/224
         for a in pic[H:].reshape(2,H//2,W//2)[::-1]]
    rgb=np.stack([y+1.8556*u,y-.187324*u-.468124*v,y+1.5748*v],axis=2)
    ok,b=cv2.imencode('.jpg',np.rint(rgb.clip(0,1)*255).astype('uint8'),[cv2.IMWRITE_JPEG_QUALITY,93])
    if not ok:
        raise IOError('JPEG encode failed')
    return b64(b)

def build(src,d,ff,fp):
    if hashlib.sha256(src.read_bytes()).hexdigest()!=SHA or probe(src,fp)!=(N,FPS,W,H):
        raise ValueError('Use the measured HD Ready 1931 take')
    d.mkdir(parents=True,exist_ok=False)
    hits,shifts=measure(src,ff,CUTS)
    ranges=coverage(hits)
    print('Confirmed safe timing:',ranges,flush=True)
    (d/'ranges.json').write_text(json.dumps(dict(thresholds=CUTS,left=ranges[0],right=ranges[1])),encoding='utf8')
    surf(d,dict(men_half=67,wo_half=324),N,False)
    audio=d/'surf.mp4'
    sp.run([ff,'-nostdin','-v','error','-n','-i',str(d/'mix.wav'),'-c:a','aac','-b:a','192k',
            '-movie_timescale','48000','-map_metadata','-1','-f','mp4',str(audio)],check=True)
    a=json.loads(sp.check_output([fp,'-v','error','-show_streams','-of','json',str(audio)]))['streams'][0]
    if int(a['duration_ts'])!=N*2002 or a['time_base']!='1/48000':
        raise ValueError('Unexpected audio duration')
    x,y,x1,y1=CROP
    arr=hits[1,y-T:y1-T,x-L:x1-L].astype('<u2')
    blank=np.zeros_like(hits[1],dtype='float32')
    pics=[field(grade(f,blank,hits[1],shifts,n)) for n,f in enumerate(frames(src,0,N,W,H,ff))]
    if len(pics)!=N:
        raise ValueError('Incomplete background')
    wait=json.loads((REF/'wait-strokes.json').read_text(encoding='utf8'))
    return dict(images=pics,origins=ORIGINS,basis=BASIS.tolist(),left=LEFT,crop=CROP,
                presets=[preset(wait,'等你'),preset(load_layout(None),'我们')],audio=b64(audio.read_bytes()),
                hit=b64(arr.tobytes()),moves=shifts[:,-2:].round(5).tolist())

def assemble(data):
    page=(ASSETS/'wait-studio.html').read_text(encoding='utf8')
    old=(ASSETS/'sand-studio.html').read_text(encoding='utf8')
    mux=old[old.index('// A single video chunk'):old.index("$('cancel').onclick")]
    if page.count('__MUX__')!=1 or page.count('__STUDIO_DATA__')!=1 or 'function encode()' not in mux:
        raise ValueError('Check HTML templates')
    return page.replace('__MUX__',mux).replace('__STUDIO_DATA__',json.dumps(data,separators=(',',':')))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('sea',type=Path)
    p.add_argument('out',type=Path,help='New directory')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    args=p.parse_args()
    data=build(args.sea,args.out,args.ffmpeg,args.probe)
    (args.out/'wait.html').write_text(assemble(data),encoding='utf8')
