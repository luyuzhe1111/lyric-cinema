"""Check paired Afterlight masters without accessing the original stock clips."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import cv2
import numpy as np

from afterlight import W,H,plan,probe


def audio(path,ffmpeg):
    packets=subprocess.check_output([ffmpeg,'-nostdin','-v','error','-i',str(path),
                                     '-map','0:a:0','-c:a','copy','-f','adts','-'])
    if not packets:
        raise ValueError('Missing audio')
    return hashlib.sha256(packets).hexdigest()


def sample(n,move,im):
    t=np.clip((n-move['begin'])/(move['end']-move['begin']),0,1)
    if n>move['end']:
        t=0
    t=float(3*t*t-2*t*t*t)
    scale=1+t*(move['scale']-1)
    dx,dy=move['x']*t,move['y']*t
    if min(dx,dy)<0 or dx+W/scale>W+.0001 or dy+H/scale>H+.0001:
        raise ValueError('Out of bounds')
    if scale==1:
        return im
    xs=(np.arange(W,dtype='float32')+.5)/scale+dx-.5
    ys=(np.arange(H,dtype='float32')+.5)/scale+dy-.5
    return cv2.remap(im,*np.meshgrid(xs,ys),cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)


def compare(a):
    q=plan()
    t=json.loads((a.film/'timeline.json').read_text('utf8'))
    if any(t[k]!=q[k] for k in q if k!='move'):
        raise ValueError('Unexpected edit list or source references')
    for k in ('begin','end'):
        if t['move'][k]!=q['move'][k]:
            raise ValueError('Unexpected crop interval')
    files=[a.film/(v+'.mp4') for v in 'AB']
    for p in files:
        probe(p,t['frames'],a.ffprobe)
    same=audio(files[0],a.ffmpeg)==audio(files[1],a.ffmpeg)
    result=[]
    caps=[cv2.VideoCapture(str(p)) for p in files]
    try:
        for n in range(q['frames']):
            frames=[]
            for c in caps:
                ok,bgr=c.read()
                if not ok:
                    raise ValueError(f'Cannot read N{n}')
                frames.append(cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY))
            target=sample(n,t['move'],frames[0])
            # Average each 4x4 block before subtracting to reduce encoder noise.
            def thumb(x):
                return cv2.resize(x,(W//4,H//4),interpolation=cv2.INTER_AREA)
            delta=cv2.absdiff(thumb(target),thumb(frames[1]))
            direct=cv2.absdiff(thumb(frames[0]),thumb(frames[1]))
            result.append([n,round(float(delta.mean()),4),round(float(np.mean(delta>=16)),6),
                           round(float(direct.mean()),4)])
        if any(c.grab() for c in caps):
            raise ValueError('Unexpected trailing frames')
    finally:
        for c in caps:
            c.release()
    report=dict(frames=len(result),audio_payload_equal=same,
                worst_mean=max(r[1] for r in result),worst_area=max(r[2] for r in result),
                flagged=[r[0] for r in result if r[1]>1.6 or r[2]>.005])
    a.out.mkdir(parents=True,exist_ok=False)
    with (a.out/'pairs.csv').open('x',newline='',encoding='utf8') as f:
        w=csv.writer(f)
        w.writerow(['N','registered_mean','share_delta_ge_16','unregistered_mean'])
        w.writerows(result)
    (a.out/'report.json').write_text(json.dumps(report,indent=2)+'\n','utf8')
    print(report)
    if not same or report['flagged']:
        raise SystemExit('Review the paired versions and audio')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('film',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    compare(p.parse_args())
