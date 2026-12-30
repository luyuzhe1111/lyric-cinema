"""Check the portrait's UTC table, decoded marker positions and satellite edits against their sources."""
from datetime import datetime, timezone
import csv
import json
from pathlib import Path
from math import cos, radians, hypot

import cv2
import numpy as np
from PIL import Image

from drift import sources
from wing import ROOT, cli, decode, probe, save


def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def clock(t):
    return datetime.fromisoformat(t.replace('Z','+00:00')).timestamp()


def expected():
    fixes = rows(ROOT/'references/drift.csv')
    times = np.array([clock(r['utc']) for r in fixes])
    targets = clock('2019-09-01T12:00:00Z')+np.minimum(np.arange(475),432)*600
    if times[0]!=targets[0] or times[-1]!=targets[-1] or not (np.diff(times)>0).all():
        raise ValueError('Unexpected order or UTC interval')
    lon, lat = (np.interp(targets,times,[float(r[key]) for r in fixes]) for key in ['lon','lat'])
    for i,t in enumerate(targets):
        status = 'hold' if i>432 else ('fix' if t in times else 'interpolated')
        x = 540+(lon[i]+78.38)*208*cos(radians(27))
        y = 800+(28-lat[i])*208
        yield datetime.fromtimestamp(t,timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),status,lon[i],lat[i],x,y


def check_csv(folder):
    q = json.loads((folder/'timeline.json').read_text('utf8'))
    data = rows(folder/'frames.csv')
    if (len(data),q['frames'],q['fps'],q['cuts'],q['day_boundaries']) != (850,850,25,[200,675],[200,344,488,632]):
        raise ValueError('Frame count, frame rate, day index or cuts changed')
    locations = list(expected())
    for i,r in enumerate(data):
        if int(r['N'])!=i or abs(float(r['t_s'])-i/25)>.00001:
            raise ValueError(f'Bad frame index at N{i}')
        if 200<=i<675:
            t,kind,x,y,sx,sy=locations[i-200]
            if ((r['utc'],r['status'],r['layer'])!=(t,kind,'map')
                    or abs(float(r['source_or_interpolated_lon'])-x)>.000001
                    or abs(float(r['source_or_interpolated_lat'])-y)>.000001
                    or abs(float(r['screen_x'])-sx)>.001 or abs(float(r['screen_y'])-sy)>.001):
                raise ValueError(f'Check table and original UTC points near N{i}')
        elif (r['utc'] or r['layer']!=('GOES-16' if i<200 else 'Terra MODIS')
              or r['gif_frame']!=(str(i) if i<200 else '')):
            raise ValueError(f'Check source assignment at N{i}')
    return locations


def offset(rgb,x,y):
    # The solid gold disk has radius 13. The decorative ring starts beyond radius 18.
    u,v=round(x),round(y)
    patch=rgb[v-18:v+19,u-18:u+19]
    yy,xx=np.ogrid[-18:19,-18:19]
    gold=(patch[:,:,0]>208)&(patch[:,:,1]>135)&(patch[:,:,2]<130)&(xx*xx+yy*yy<=18**2)
    ys,xs=np.where(gold)
    if len(xs)<365:
        return None
    return hypot(xs.mean()+u-18-x,ys.mean()+v-18-y)


def satellite_mae(n,rgb,eye,modis):
    # Compare fully visible rows, away from the two gradient edges.
    if n<200:
        eye.seek(n)
        src=eye.convert('RGB').resize((1080,858),Image.Resampling.LANCZOS)
        start=401
    else:
        f=(n-675)/174
        z=1+.115*f*f*(3-2*f)
        x,y=1050*(1-1/z),850*(1-1/z)
        src=modis.resize((1080,972),Image.Resampling.BICUBIC,box=(x,y,x+2000/z,y+1800/z))
        start=352
    def small(img):
        return cv2.resize(img[120:720],(270,150),interpolation=cv2.INTER_AREA)
    return float(cv2.absdiff(small(rgb[start:]),small(np.asarray(src))).mean())


def main(a):
    sources(a.media,False)
    coords=check_csv(a.map)
    probe(a.video,a.ffprobe,(1080,1920),850,25)
    frames=decode(a.video,a.ffmpeg,'scale=in_range=tv:out_range=pc:in_color_matrix=bt709','rgb24',1080*1920*3)
    a.out.mkdir(parents=True,exist_ok=False)
    flagged,errors,sat=[],[],[]
    with Image.open(a.media/'eye.gif') as eye, Image.open(a.media/'modis.jpg') as photo, \
            (a.out/'positions.csv').open('x',encoding='utf-8-sig',newline='') as f:
        out=csv.writer(f)
        out.writerow(['N','utc','marker_error_px','image_mae','inspect'])
        for n,raw in zip(range(850),frames,strict=True):
            rgb=np.frombuffer(raw,np.uint8).reshape(1920,1080,3)
            if 200<=n<675:
                t,_,_,_,x,y=coords[n-200]
                delta=offset(rgb,x,y)
                warn=delta is None or delta>2
                if delta is not None:
                    errors.append(delta)
                out.writerow([n,t,'missing' if delta is None else round(delta,4),'',int(warn)])
            else:
                err=satellite_mae(n,rgb,eye,photo)
                sat.append(err)
                warn=err>3
                out.writerow([n,'','',round(err,4),int(warn)])
            if warn:
                flagged.append(n)
    summary=dict(frame_count=850,markers_found=len(errors),max_marker_error_px=max(errors,default=None),
                 images=len(sat),max_image_mae=max(sat),flagged=flagged)
    save(a.out/'report.json',summary)
    print(summary if not flagged else f'Inspect {len(flagged)} frames in {a.out}')
    if flagged:
        raise SystemExit(1)


if __name__=='__main__':
    p=cli(__doc__)
    p.add_argument('video',type=Path,help='Rendered portrait with or without narration')
    p.add_argument('media',type=Path)
    p.add_argument('map',type=Path,help='Directory containing frames.csv and timeline.json')
    p.add_argument('out',type=Path)
    main(p.parse_args())
