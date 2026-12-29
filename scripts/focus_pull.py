"""Measure loss of foreground texture and arrival of a fixed background pattern in one shot."""
import argparse
import csv
import json
from pathlib import Path

import cv2 as cv
import numpy as np
from coast_cut import frames,probe


def gradient(y,box):
    x0,y0,x1,y1=box
    patch=y[y0:y1,x0:x1].astype(np.float32)
    patch=cv.GaussianBlur(patch,(5,5),.9)
    return np.stack([cv.Sobel(patch,cv.CV_32F,i,1-i,ksize=3,scale=.125)
                     for i in (1,0)],axis=-1)[2:-2,2:-2]


def run(a):
    w,h,fps=probe(a.video,a.probe)
    for l,t,r,b in (a.near,a.far):
        if not (0<=l<r<=w and 0<=t<b<=h and r-l>=16 and b-t>=16):
            raise ValueError("Both boxes must fit the frame and be at least 16x16")
    if not (0<=a.start<a.stop and 2<=a.ref<=32 and a.stop-a.start>=3*a.ref):
        raise ValueError("Select one shot with stable handles of at least --ref frames")
    def decode(lo,hi):
        return frames(a.video,lo,hi,w,h,a.ffmpeg)
    # Average the last stable frames. A fixed keypad has consistent signed edges.
    template=np.mean([gradient(y,a.far) for y in decode(a.stop-a.ref,a.stop)],axis=0)
    energy=float(np.mean(template*template))
    if energy<.01:
        raise ValueError("End pattern has too little structure")
    raw=[]
    offsets=[]
    margin=a.search
    if not 0<=margin<=16:
        raise ValueError("Use a small search radius from 0 to 16 pixels")
    l,t,r,b=a.far
    outer=[l-margin,t-margin,r+margin,b+margin]
    if outer[0]<0 or outer[1]<0 or outer[2]>w or outer[3]>h:
        raise ValueError("Far box needs room for the offset search")
    for y in decode(a.start,a.stop):
        close=gradient(y,a.near)
        field=gradient(y,outer)
        heat=cv.matchTemplate(field,template,cv.TM_CCORR_NORMED)
        _,score,_,(dx,dy)=cv.minMaxLoc(heat)
        far=field[dy:dy+template.shape[0],dx:dx+template.shape[1]]
        offsets.append((dx-margin,dy-margin,round(score,6)))
        rms=float(np.sqrt(np.mean(close**2)))
        projection=float(np.mean(far*template)/energy)
        raw.append((rms,projection))
    data=np.array(raw)
    smooth=np.median(np.lib.stride_tricks.sliding_window_view(
        np.pad(data,((2,2),(0,0)),mode="edge"),5,axis=0),axis=-1)
    first=np.median(smooth[:a.ref],axis=0)
    last=np.median(smooth[-a.ref:],axis=0)
    span=last-first
    if span[0]>=-.15 or span[1]<=.12:
        raise ValueError("No clear near-to-far change. Check direction, handle length, boxes and drift")
    progress=(smooth-first)/span
    def crossing(x,cut):
        for i in range(len(x)-4):
            if np.all(x[i:i+5]>=cut):
                return int(a.start+i)
        return None
    result=dict(source=a.video.name,fps=str(fps),start=a.start,stop=a.stop,
                near=a.near,far=a.far,reference_frames=a.ref,search_px=margin,first=first.tolist(),last=last.tolist(),
                note="Thresholds are image cues, not lens distance. Inspect motion and compression manually.")
    for j,name in enumerate(("near_loss","far_arrival")):
        result[name]={str(i):crossing(progress[:,j],i/100) for i in (10,50,90)}
    result["both_90"]=crossing(progress.min(axis=1),.9)
    a.output.mkdir(parents=True,exist_ok=False)
    with (a.output/"focus.csv").open("x",encoding="utf8",newline="") as f:
        log=csv.writer(f)
        log.writerow(["N","seconds","near_rms","far_projection","near_loss","far_arrival","dx","dy","correlation"])
        for i,(v,q) in enumerate(zip(data,progress)):
            log.writerow([i+a.start,round((i+a.start)/float(fps),7),*v.round(6),*q.round(6),*offsets[i]])
    (a.output/"focus.json").write_text(json.dumps(result,indent=2),encoding="utf8")
    print(json.dumps(result))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path)
    p.add_argument("start",type=int)
    p.add_argument("stop",type=int)
    p.add_argument("output",type=Path)
    p.add_argument("--near",nargs=4,type=int,required=True)
    p.add_argument("--far",nargs=4,type=int,required=True)
    p.add_argument("--ref",type=int,default=10)
    p.add_argument("--search",type=int,default=6)
    p.add_argument("--ffmpeg",default="ffmpeg")
    p.add_argument("--probe",default="ffprobe")
    run(p.parse_args())
