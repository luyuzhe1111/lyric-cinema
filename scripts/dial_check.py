"""Read the decoded seconds hand on a moving clock face; check edits and Foley timing."""
import argparse
import csv
from fractions import Fraction
import json
from pathlib import Path
import subprocess

import cv2
import numpy as np

W,H=1280,720
FOCAL=W*72/36
MARKS=np.array([[-.718,-.137,1.107],[0,-.137,1.825],[.718,-.137,1.107]])
ANGLES=np.arange(720)*.5
RADII=np.linspace(.09,.164,22)
GRID=np.deg2rad(ANGLES)[:,None]
PROBES=np.stack([np.sin(GRID)*RADII,np.full((720,len(RADII)),-.1425),
                 .730+np.cos(GRID)*RADII],axis=-1)


def lift(row):
    az,el=np.deg2rad([row['camera'],row['elevation']])
    right=np.array([np.cos(az),np.sin(az),0])
    direction=np.array([-np.sin(az)*np.cos(el),np.cos(az)*np.cos(el),-np.sin(el)])
    up=np.cross(right,direction)
    basis=np.stack([right,up,direction])
    xy=(np.array(row['marks'])-[W/2,H/2])/[FOCAL,-FOCAL]
    a=np.concatenate([right-xy[:,0,None]*direction,up-xy[:,1,None]*direction])
    b=(a*np.tile(MARKS,(2,1))).sum(1)
    pos=np.linalg.lstsq(a,b,rcond=None)[0]
    return pos,basis


def needle(img,row):
    center,basis=lift(row)
    projected=(PROBES-center)@basis.T
    uv=(projected[:,:,:2]/projected[:,:,2:3]*[FOCAL,-FOCAL]+[W/2-.5,H/2-.5]).astype(np.float32)
    # Use only the long red half, avoiding the brass axle, the small counterweight and the scale.
    pixels=cv2.remap(img,uv,None,cv2.INTER_LINEAR).astype(np.float32)
    red=pixels[:,:,2]-.65*pixels[:,:,1]-.35*pixels[:,:,0]
    scores=red.mean(1)
    peak=int(scores.argmax())
    ids=(np.arange(-6,7)+peak)%720
    weight=np.maximum(scores[ids]-scores.mean(),0)
    offset=0 if not weight.sum() else np.average(np.arange(-6,7),weights=weight)
    return float((peak+offset)*.5%360),float(scores[peak])


def check_video(a,mode,source):
    path=a.film/source
    rows=json.loads((a.master/mode/'camera.json').read_text('utf8'))
    count=240 if mode=='hero' else 72
    if len(rows)!=count:
        raise ValueError('Unexpected metadata length')
    info=json.loads(subprocess.check_output([a.ffprobe,'-v','error','-select_streams','v:0',
         '-show_entries','stream=time_base,width,height,sample_aspect_ratio:packet=pts','-of','json',str(path)]))
    spec=info['streams'][0]
    pts=sorted(int(x['pts']) for x in info['packets'])
    if (spec['width'],spec['height'],spec.get('sample_aspect_ratio'))!=(W,H,'1:1') or len(pts)!=count:
        raise ValueError('Unexpected raster or duration')
    if any(p*Fraction(spec['time_base'])*24!=n for n,p in enumerate(pts)):
        raise ValueError('Expected zero-based 24 fps presentation order')
    data=[]
    cap=cv2.VideoCapture(str(path))
    try:
        for n,r in enumerate(rows):
            ok,img=cap.read()
            if not ok:
                raise ValueError(f'Failed to decode {source} N{n}')
            deg,score=needle(img,r)
            want=37+(n+12)//24 if mode=='hero' else 37
            err=abs((deg-6*want+180)%360-180)
            data.append([n,want,round(deg,3),round(err,3),round(score,2)])
        if cap.read()[0]:
            raise ValueError('Extra frames')
    finally:
        cap.release()
    with (a.out/(mode+'.csv')).open('x',encoding='utf8',newline='') as f:
        w=csv.writer(f)
        w.writerow(['N','expected_second','decoded_angle_deg','abs_error_deg','red_score'])
        w.writerows(data)
    return dict(frames=len(data),max_deg=max(z[3] for z in data),min_red=min(z[4] for z in data),
                flagged=[z[0] for z in data if z[3]>=3 or z[4]<20])


def clicks(a):
    raw=subprocess.check_output([a.ffmpeg,'-v','error','-nostdin','-i',str(a.film/'index-01.mp4'),
                 '-map','0:a:0','-ar','48000','-ac','1','-f','f32le','-'])
    x=np.frombuffer(raw,dtype='<f4')
    if abs(len(x)-480000)>1024:
        raise ValueError('Unexpected audio duration')
    y=x[:480000].reshape(-1,48)
    # High-frequency transients in one-ms bins, compared against a local quiet floor.
    energy=np.sqrt(np.mean(np.diff(y,axis=1)**2,axis=1))
    hits=[]
    for n in range(12,240,24):
        target=round(1000*n/24)
        nearby=energy[target-65:target+65]
        lag=int(nearby.argmax())-65
        ratio=float(nearby.max()/max(np.median(nearby),1e-8))
        hits.append(dict(n=n,peak_ms=lag,ratio=round(ratio,2)))
    return hits


def run(a):
    a.out.mkdir(exist_ok=False,parents=True)
    reports={mode:check_video(a,mode,fn) for mode,fn in [('A','A.mp4'),('B','B.mp4'),('hero','index-01.mp4')]}
    beats=clicks(a)
    out=dict(hand=reports,ticks=beats)
    (a.out/'result.json').write_text(json.dumps(out,indent=2),'utf8')
    print(json.dumps(out,indent=2))
    if any(r['flagged'] for r in reports.values()) or any(abs(i['peak_ms'])>20 or i['ratio']<3 for i in beats):
        raise SystemExit('Check flagged hand positions or the ticks')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ['master','film','out']:
        p.add_argument(key,type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    run(p.parse_args())
