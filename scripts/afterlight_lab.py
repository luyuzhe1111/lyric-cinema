"""Build a local match-cut viewer and measure the two decoded edits, before JPEG scaling."""
import argparse
import base64
import csv
import json
import math
from pathlib import Path

import cv2
import numpy as np
from afterlight import ROOT, W, H, probe, plan


def head_point(gray):
    # First wide dark run of hair, then the median midpoint of the upper head.
    crop = cv2.GaussianBlur(gray[280:670,190:598],(7,7),1.4)
    ink=(crop<46).astype('uint8')
    transitions=np.diff(np.pad(ink,((0,0),(1,1))).astype('int16'),axis=1)
    starts=np.argwhere(transitions==1)
    ends=np.argwhere(transitions==-1)
    table=[]
    for (row,x),(_,stop) in zip(starts,ends):
        mid=(x+stop-1)/2+190
        if 64<=stop-x<=206 and 278<=mid<500 and x>0 and stop<408:
            table.append((row+280,mid,stop-x))
    if not table:
        return None
    top=table[0][0]
    # Scale the measurement region with head width. A fixed offset below the
    # hairline would mark a different part of the silhouette after a push-in.
    widths=[w for y,x,w in table if 30<=y-top<96]
    if len(widths)<43:
        return None
    diameter=float(np.median(widths))
    if not 104<=diameter<=192:
        return None
    top=next(y for y,x,w in table if w>=.5*diameter)
    band=[(x,y) for y,x,w in table if .28*diameter<=y-top<.62*diameter and w>=.74*diameter]
    if len(band)<.24*diameter:
        return None
    return [round(float(c),2) for c in np.median(band,axis=0)]


def bright_point(gray):
    # Only the lamp near the face. Exclude the ceiling practical and floor.
    y,x=np.nonzero(gray[400:640,180:712]>195)
    if len(x)<70:
        return None
    y+=400
    x+=180
    weight=gray[y,x].astype('float32')-195
    return [round(float(np.average(a,weights=weight)),2) for a in (x,y)]


def points(im):
    g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
    return dict(head=head_point(g),spot=bright_point(g))


def crop_preview(im):
    ok,b=cv2.imencode('.jpg',cv2.resize(im,(360,640),interpolation=cv2.INTER_AREA),
                      [cv2.IMWRITE_JPEG_QUALITY,91])
    if not ok:
        raise ValueError('Preview failed')
    return base64.b64encode(b).decode('ascii')


def measure(a):
    q=plan()
    cut=q['shots'][2]['n']
    data=dict(fps=q['fps'],cut=48,frames=[])
    readings=[]
    fit={}
    for v in 'AB':
        path=a.film/(v+'.mp4')
        probe(path,q['frames'],a.ffprobe)
        cap=cv2.VideoCapture(str(path))
        try:
            for n in range(cut+48):
                if not cap.grab():
                    raise ValueError('Short video')
                if n<cut-48:
                    continue
                ok,im=cap.retrieve()
                if not ok:
                    raise ValueError('Cannot decode')
                shot=q['shots'][1 if n<cut else 2]
                i=n-cut+48
                f=n-shot['n']+shot['f']
                if v=='A':
                    data['frames'].append(dict(n=n,src=shot['src'],f=f))
                r=points(im)
                if v=='A' and n in [cut-1,cut]:
                    ok,jpeg=cv2.imencode('.jpg',im,[cv2.IMWRITE_JPEG_QUALITY,95])
                    if not ok:
                        raise ValueError('Full size preview failed')
                    fit['left' if n<cut else 'right']=dict(**r,jpg=base64.b64encode(jpeg).decode('ascii'))
                row=[v,n,shot['src'],f,*(r['head'] or ['','']),*(r['spot'] or ['',''])]
                readings.append(row)
                data['frames'][i][v]=dict(**r,jpg=crop_preview(im))
        finally:
            cap.release()
    results={}
    for v in 'AB':
        a0,b0=(data['frames'][i][v] for i in (47,48))
        results[v]={}
        for p in ['head','spot']:
            if not a0[p] or not b0[p]:
                raise ValueError('Check measurement windows and grade')
            results[v][p]=dict(last=a0[p],first=b0[p],pixels=round(math.dist(a0[p],b0[p]),2))
    template=(ROOT/'assets/afterlight.html').read_text('utf8')
    if template.count('__STUDIO_DATA__')!=1:
        raise ValueError('Need the original page template')
    a.out.mkdir(parents=True,exist_ok=False)
    with (a.out/'positions.csv').open('x',encoding='utf-8-sig',newline='') as csvfile:
        w=csv.writer(csvfile)
        w.writerow(['version','N','source','F','head_x','head_y','lamp_x','lamp_y'])
        w.writerows(readings)
    (a.out/'jump.json').write_text(json.dumps(results,indent=2)+'\n','utf8')
    (a.out/'index.html').write_text(template.replace('__STUDIO_DATA__',json.dumps(data,separators=(',',':'))),'utf8')
    fit_template=(ROOT/'assets/afterlight-fit.html').read_text('utf8')
    if fit_template.count('__STUDIO_DATA__')!=1:
        raise ValueError('Need the two-point alignment template')
    (a.out/'fit.html').write_text(fit_template.replace('__STUDIO_DATA__',json.dumps(fit,separators=(',',':'))),'utf8')
    print('Cut',cut,results)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('film',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--ffprobe',default='ffprobe')
    measure(p.parse_args())
