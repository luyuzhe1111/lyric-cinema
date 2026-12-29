"""Check the 1440 x 1800 New York study against local silent reference frames."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import cv2
import numpy as np
from city import PLAN, W, H, TOP, SLOT, frames, inspect, load


def small(im):
    return cv2.resize(im, (288, 216), interpolation=cv2.INTER_AREA)


def error(a,b):
    return float(cv2.absdiff(a,b).mean())


def expected(img, shot):
    # Independent rendering on a small canvas. Keep the guide frame out of all comparisons.
    if shot['sar'] == '1:1':
        return small(img)
    square = cv2.resize(img, (1920,1080), interpolation=cv2.INTER_LINEAR)
    # The reserved 168 encoded pixels are 224 display pixels on each side.
    return small(cv2.copyMakeBorder(cv2.resize(square[:,224:1696], (1440,1056),
                      interpolation=cv2.INTER_LINEAR),12,12,0,0,cv2.BORDER_CONSTANT))


def check(a):
    data = load(a.media, a.plan, a.ffprobe)
    s, count = inspect(a.video, a.ffprobe)
    streams = json.loads(subprocess.check_output([a.ffprobe,'-v','error','-show_entries',
              'stream=codec_type,pix_fmt,color_range,color_space,color_transfer,color_primaries',
              '-of','json',str(a.video)]))['streams']
    spec = (s['width'],s['height'],s['sample_aspect_ratio'],len(streams))
    if spec != (W,H,'1:1',1) or count != sum(x['count'] for x in data['shots']):
        raise ValueError('Unexpected raster, frame count, pixel aspect ratio or extra streams')
    video = cv2.VideoCapture(str(a.video))
    rows, summary, fails = [], [], []
    try:
        for k,shot in enumerate(data['shots']):
            prev = None
            first = len(rows)
            for i,raw in enumerate(frames(a.media, shot)):
                n = len(rows)
                ok, img = video.read()
                if not ok:
                    raise ValueError(f'Cannot read export at N{n}')
                rendered = small(cv2.cvtColor(img[TOP:TOP+SLOT], cv2.COLOR_BGR2GRAY))
                normal = small(raw)
                target = expected(raw, shot)
                err = error(rendered, target)
                wrong = error(rendered, normal) if shot['trim_x'] else None
                diff = error(normal,prev) if prev is not None else None
                prev = normal
                if err>4 or (wrong is not None and wrong >= 3 and wrong <= err):
                    fails.append(n)
                rows.append([n,k+1,shot['in_frame']+i,float(normal.mean()),diff,err,wrong])
            subset = rows[first:]
            med = lambda col: float(np.median([r[col] for r in subset]))
            summary.append(dict(shot=k+1,first=first,last=len(rows)-1,
                source_pairs=len(subset)-1,similar_pairs=sum(r[4]<=3 for r in subset[1:]),
                max_error=max(r[5] for r in subset),median_error=med(5),
                median_square_error=med(6) if shot['trim_x'] else None))
        if video.read()[0]:
            raise ValueError('Additional frames after end of timeline')
    finally:
        video.release()
    result = dict(stream=streams[0],shots=summary,frames=len(rows),failed_frames=fails)
    a.out.mkdir(exist_ok=False,parents=True)
    with (a.out/'match.csv').open('x',encoding='utf8',newline='') as f:
        w=csv.writer(f)
        w.writerow(['N','shot','F','mean_source','source_step','error','error_if_square'])
        w.writerows(rows)
    (a.out/'match.json').write_text(json.dumps(result,indent=2),'utf8')
    print(json.dumps(result,indent=2))
    if fails:
        raise SystemExit(f'Check image or edit timing at N{fails[0]} ({len(fails)} flagged)')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('media',type=Path)
    p.add_argument('video',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--plan',type=Path,default=PLAN)
    p.add_argument('--ffprobe',default='ffprobe')
    check(p.parse_args())
