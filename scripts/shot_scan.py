"""Suggest boundaries in an edited source, using small decoded pictures and a separate near-black test."""
from pathlib import Path
import argparse
import csv
import json
import cv2
import numpy as np


def scan(src,out,threshold=25.0,black=7.0):
    cap=cv2.VideoCapture(str(src))
    if not cap.isOpened():raise ValueError('Cannot open source')
    fps=cap.get(cv2.CAP_PROP_FPS)
    reported=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    rows=[];starts=[];prev=None;was_dark=False
    while True:
        ok,im=cap.read()
        if not ok:break
        frame=cv2.resize(im,(128,72),interpolation=cv2.INTER_AREA).astype('float32')
        n=len(rows)
        difference=0.0 if prev is None else float(np.abs(frame-prev).mean())
        average=float(frame.mean())
        dark=average<black
        if not n or dark!=was_dark or (not dark and difference>=threshold):
            starts.append((n,dark))
        rows.append([n,round(difference,4),round(average,4),int(dark)])
        prev=frame
        was_dark=dark
    cap.release()
    if not rows:raise ValueError('No frames decoded')
    spans=[]
    for i,(start,dark) in enumerate(starts):
        stop=starts[i+1][0] if i+1<len(starts) else len(rows)
        spans.append(dict(start=start,stop=stop,count=stop-start,near_black=dark))
    report=dict(file=src.name,nominal_fps=fps,decoded=len(rows),reported=reported,
                check_length=reported>0 and len(rows)!=reported,threshold=threshold,black=black,spans=spans)
    out.mkdir(parents=True,exist_ok=False)
    with (out/'frames.csv').open('x',encoding='utf8',newline='') as f:
        w=csv.writer(f)
        w.writerow(['F','mean_abs_bgr_difference','mean_bgr','near_black'])
        w.writerows(rows)
    (out/'spans.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),'utf8')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('src',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--threshold',type=float,default=25.0)
    p.add_argument('--black',type=float,default=7.0)
    a=p.parse_args()
    if not 0<a.threshold<=255 or not 0<=a.black<=255:p.error('Invalid threshold')
    print(json.dumps(scan(**vars(a)),ensure_ascii=False,indent=2))
