"""Measure visible motion in two horizontal bands. Do not interpret flow as camera speed."""
import argparse
import csv
import json
from pathlib import Path

import cv2 as cv
import numpy as np


def measure(path, first, stop, out, bands=((.08,.25),(.60,.94))):
    if not (0<=first<stop-1 and all(0<=a<b<=1 for a,b in bands)):
        raise ValueError("Use [first, stop) inside one shot, at least two frames and valid bands")
    cap=cv.VideoCapture(str(path))
    w,h=int(cap.get(cv.CAP_PROP_FRAME_WIDTH)),int(cap.get(cv.CAP_PROP_FRAME_HEIGHT))
    fps=cap.get(cv.CAP_PROP_FPS)
    if not cap.isOpened() or min(w,h)<64 or fps<=0:
        raise ValueError("Could not read dimensions or rate")
    # Work on a scaled frame and convert displacement back to input pixels per decoded pair.
    ww=min(480,w)
    hh=round(h*ww/w)
    if min(hh,ww)<32 or any(round(a*hh)>=round(b*hh) for a,b in bands):
        raise ValueError("Bands too small")
    yy,xx=np.mgrid[:hh,:ww].astype(np.float32)
    rows=[]
    prev=None
    cv.setNumThreads(1)
    try:
        for n in range(stop):
            if n<first:
                if not cap.grab():
                    raise ValueError(f"Could not skip frame {n}")
                continue
            ok,frame=cap.read()
            if not ok or frame.shape[:2]!=(h,w):
                raise ValueError(f"Missing frame or size changed at {n}")
            cur=cv.cvtColor(cv.resize(frame,(ww,hh),interpolation=cv.INTER_AREA),cv.COLOR_BGR2GRAY)
            if prev is not None:
                args=(None,.5,3,21,3,5,1.2,0)
                forward=cv.calcOpticalFlowFarneback(prev,cur,*args)
                backward=cv.calcOpticalFlowFarneback(cur,prev,*args)
                tx,ty=xx+forward[:,:,0],yy+forward[:,:,1]
                back=cv.remap(backward,tx,ty,cv.INTER_LINEAR,borderMode=cv.BORDER_CONSTANT)
                err=np.linalg.norm(forward+back,axis=2)
                v=prev.astype(np.float32)
                avg=cv.blur(v,(9,9))
                textured=cv.blur(v*v,(9,9))-avg*avg>=16
                keep=textured & (err<=1) & (tx>=2) & (ty>=2) & (tx<ww-2) & (ty<hh-2)
                for k,(a,b) in enumerate(bands):
                    region=(xx>=.08*ww)&(xx<.92*ww)&(yy>=round(a*hh))&(yy<round(b*hh))
                    valid=region & keep
                    rate=float(valid.sum()/region.sum())
                    row=dict(n=n-1,band=k,coverage=round(rate,5),dx=None,dy=None,p50=None,p90=None)
                    if rate>=.08:
                        uv=forward[valid]*np.array([w/ww,h/hh])
                        dx,dy=np.median(uv,axis=0)
                        p50,p90=np.percentile(np.linalg.norm(uv,axis=1),[50,90])
                        row.update(dx=round(float(dx),4),dy=round(float(dy),4),
                                   p50=round(float(p50),4),p90=round(float(p90),4))
                    rows.append(row)
            prev=cur
    finally:
        cap.release()
    def summarize(group):
        valid=[item for item in group if item['p50'] is not None]
        def med(key,items):
            return round(float(np.median([row[key] for row in items])),4) if items else None
        return dict(pairs=len(group),usable=len(valid),coverage=med('coverage',group),
                    **{k:med(k,valid) for k in ('dx','dy','p50','p90')})
    result=dict(file=path.name,first=first,stop=stop,fps=fps,size=[w,h],proxy=[ww,hh],
                units="source pixels / consecutive pair, apparent motion only",bands=[])
    for k,band in enumerate(bands):
        group=[a for a in rows if a["band"]==k]
        result["bands"].append(dict(range=band,total=summarize(group),
            opening=summarize(group[:24]),closing=summarize(group[-24:])))
    out.mkdir(parents=True,exist_ok=False)
    with (out/"pairs.csv").open("x",newline="",encoding="utf8") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (out/"motion.json").write_text(json.dumps(result,indent=2),encoding="utf8")
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path)
    p.add_argument("first",type=int)
    p.add_argument("stop",type=int)
    p.add_argument("out",type=Path)
    p.add_argument("--bands",type=float,nargs=4,default=[.08,.25,.60,.94])
    a=p.parse_args()
    print(json.dumps(measure(a.video,a.first,a.stop,a.out,[a.bands[:2],a.bands[2:]]),indent=2))
