"""Downsample a dual-pad short and compare letter contrast before and after a local encode."""
import argparse,base64,csv,json,subprocess as sp
from pathlib import Path
import cv2
import numpy as np
from studio_check import check

def run(src,page,audit,out,ff,fp):
    check(src,fp,ff,288)
    with audit.open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    if len(rows)!=288 or any(int(row['N'])!=n or int(row['F'])!=n+52 for n,row in enumerate(rows)):
        raise ValueError('Use the 288-frame tall-screen audit CSV for this cut')
    if any(row['camera'] not in ['hold','pull'] for row in rows):raise ValueError('Unknown camera')
    with page.open(encoding='utf8') as f:
        raw=next((line for line in f if line.startswith('const DATA=')),'')
    if not raw.endswith(';\n'):raise ValueError('Use the generated wave.html')
    data=json.loads(raw[len('const DATA='):-2])
    if len(data['images'])!=288 or 'layouts' not in data:raise ValueError('Wrong studio')
    out.mkdir(parents=True,exist_ok=False)
    target=out/'proxy.mp4'
    vf='scale=360:640:flags=lanczos:in_range=pc:out_range=pc,format=yuv420p'
    sp.run([ff,'-nostdin','-n','-v','error','-i',str(src),'-map','0:v:0','-map','0:a:0',
            '-vf',vf,'-c:v','libx264','-crf','28','-preset','fast','-color_range','pc',
            '-colorspace','bt709','-color_trc','iec61966-2-1','-color_primaries','bt709',
            '-c:a','copy','-movie_timescale','48000','-movflags','+faststart',str(target)],check=True)
    def read(path,filters):
        args=[ff,'-nostdin','-v','error','-xerror','-i',str(path),'-vf',filters+'extractplanes=y,crop=360:250:0:284',
              '-an','-fps_mode','passthrough','-f','rawvideo','-pix_fmt','gray','pipe:1']
        return np.frombuffer(sp.check_output(args),dtype='uint8').reshape(288,250,360)
    a,b=read(src,vf+','),read(target,'')
    summary=[];pictures=[]
    for n,row in enumerate(rows):
        if row['state']=='empty':continue
        rgb=cv2.imdecode(np.frombuffer(base64.b64decode(data['images'][n],validate=True),'uint8'),cv2.IMREAD_COLOR)
        if rgb.shape!=(720,405,3):raise ValueError('Wrong background shape')
        gray=rgb.astype('float32')@np.array([.0722,.7152,.2126],dtype='float32')
        z=float(row['zoom'])
        if not 1<=z<=1.12:raise ValueError('Unexpected scale')
        k=z*16/9
        m=np.array([[k,0,(1-z)*360+(k-1)/2],[0,k,(1-z)*820+(k-1)/2]])
        ref=cv2.warpAffine(gray,m,(720,1280),flags=cv2.INTER_CUBIC)
        ref=cv2.resize(ref,(360,640),interpolation=cv2.INTER_LANCZOS4)[284:534]
        # Only deep marks: exclude the water above the pads and compare at fixed screen scale.
        delta=a[n]-ref
        use=(delta<-18)&(np.indices(delta.shape)[0]>=38)
        use=cv2.morphologyEx(use.astype('uint8'),cv2.MORPH_OPEN,np.ones((2,2),'uint8')).astype(bool)&use
        if use.sum()<100:continue
        x=delta[use].astype('float64')
        y=(b[n]-ref)[use].astype('float64')
        ratio=float(x@y/(x@x))
        summary.append([n,row['phase'],int(use.sum()),round(ratio,5)])
        if row['phase']=='完整读字' and not pictures:
            pictures.append(np.hstack([a[n],b[n]]))
    valid=[r[3] for r in summary if r[1]=='完整读字']
    if not valid:raise ValueError('No measurable hold interval. Check the plate, crop and pen density')
    with (out/'contrast.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['N','phase','dark_pixels','retained_projection']);w.writerows(summary)
    if not cv2.imwrite(str(out/'read.png'),pictures[0]):raise ValueError('Image save failed')
    result=dict(file=src.name,frames=len(valid),first_read=next(r[0] for r in summary if r[1]=='完整读字'),
                median=float(np.median(valid)),lo=min(valid),hi=max(valid),
                note='Approximate dark-stroke contrast at 360x640, not a measure of comprehension.')
    (out/'summary.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    return result

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    for key in ['src','page','audit','out']:cli.add_argument(key,type=Path)
    cli.add_argument('--ffmpeg',default='ffmpeg')
    cli.add_argument('--probe',default='ffprobe')
    a=cli.parse_args()
    print(json.dumps(run(a.src,a.page,a.audit,a.out,a.ffmpeg,a.probe),indent=2))
