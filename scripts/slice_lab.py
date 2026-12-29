"""Build the interactive, offline pizza desk from the chronological teaching edit."""
import argparse
import base64
import csv
import json
from pathlib import Path
import cv2
import numpy as np
from slice import ROOT,load,LENGTH,probe

cv2.setNumThreads(3)


def plate(im,rect):
    x,y,w,h=rect
    p=im[y:y+h,x:x+w]
    return round(100*float(np.mean((p.min(2)>165)&(np.ptp(p,axis=2)<40))),3)


def build(a):
    q=load()
    probe(a.master,LENGTH,a.ffprobe)
    data={k:q[k] for k in ('fps','serve','defaultF','rect')}
    data.update(frames=[],shots=[{k:s[k] for k in ('n','name','tip','count')} for s in q['shots']])
    cap=cv2.VideoCapture(str(a.master))
    readings=[]
    try:
        for idx,s in enumerate(q['shots']):
            for offset in range(s['count']):
                ok,img=cap.read()
                if not ok:
                    raise ValueError('Expected all frames from A.mp4')
                n=s['n']+offset
                amount=None
                if n>=q['serve']:
                    amount=plate(img,q['rect'])
                    readings.append([offset,n,(n-q['serve']-q['defaultF'])%LENGTH,amount])
                ok,buf=cv2.imencode('.jpg',cv2.resize(img,(640,360),interpolation=cv2.INTER_AREA),
                                    [cv2.IMWRITE_JPEG_QUALITY,89])
                if not ok:
                    raise ValueError('Cannot save thumbnail')
                data['frames'].append(dict(jpg=base64.b64encode(buf).decode('ascii'),src=s['src'],
                                           f=s['f']+offset,shot=idx,amount=amount))
        if cap.grab() or max(x[-1] for x in readings[:35])>15 or min(x[-1] for x in readings[-12:])<72:
            raise ValueError('Check the source and sample region. Expected chronological A.mp4.')
    finally:
        cap.release()
    template=(ROOT/'assets/slice.html').read_text('utf8')
    if template.count('__STUDIO_DATA__')!=1:
        raise ValueError('Expected template assets/slice.html')
    a.out.mkdir(parents=True,exist_ok=False)
    with (a.out/'plate.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['F_42487','N_A','N_B','light_area_percent'])
        w.writerows(readings)
    (a.out/'index.html').write_text(template.replace('__STUDIO_DATA__',json.dumps(data,ensure_ascii=False,
                                   separators=(',',':'))),'utf8')
    print('Open',a.out/'index.html')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('master',type=Path,help='A.mp4')
    p.add_argument('out',type=Path)
    p.add_argument('--ffprobe',default='ffprobe')
    build(p.parse_args())
