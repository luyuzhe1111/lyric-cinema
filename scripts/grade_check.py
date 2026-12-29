"""Compare two same-timeline 8-bit SDR 709 videos using decoded Y'CbCr and a fixed ROI."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np
from coast_cut import frames
from tide_grade import probe


def detail(patch):
    # Adjacent luma differences are sensitive to edge contrast, compression and noise.
    a=patch.astype(np.int16)
    return float((abs(np.diff(a,axis=0)).mean()+abs(np.diff(a,axis=1)).mean())*.5)


def inspect(p,h,box):
    l,t,r,b=box
    y=p[:h]
    roi=y[t:b,l:r]
    uv=p[h:].reshape(2,h//2,y.shape[1]//2)[:,t//2:b//2,l//2:r//2]
    hist=np.bincount(y.ravel(),minlength=256)
    q=np.searchsorted(hist.cumsum(),np.ceil(y.size*np.array([.01,.50,.99])))
    return dict(y01=int(q[0]),y50=int(q[1]),y99=int(q[2]),mean=round(float(y.mean()),3),
                low_pct=round(float(hist[:17].sum()*100/y.size),6),
                high_pct=round(float(hist[235:].sum()*100/y.size),6),
                roi_y=round(float(roi.mean()),3),cb=round(float(uv[0].mean()),3),
                cr=round(float(uv[1].mean()),3),detail=round(detail(roi),4))


def run(a):
    n,rate,w,h=probe(a.original,a.probe)
    if (n,rate,w,h)!=probe(a.graded,a.probe):
        raise ValueError("Check frame count, dimensions, rate and timestamps")
    l,t,r,b=a.roi
    if not (0<=l<r<=w and 0<=t<b<=h and all(x%2==0 for x in a.roi)):
        raise ValueError("Specify an even-edged ROI inside the image")
    if not all(0<=i<n for i in a.samples):
        raise ValueError("Sample outside timeline")
    table=[]
    for key,path in (("in",a.original),("out",a.graded)):
        for i,frame in enumerate(frames(path,0,n,w,h,a.ffmpeg)):
            if key=="in":
                table.append({"N":i})
            table[i].update({key+"_"+k:v for k,v in inspect(frame,h,a.roi).items()})
    a.output.mkdir(parents=True,exist_ok=False)
    with (a.output/"levels.csv").open("x",encoding="utf8",newline="") as stream:
        rows=csv.DictWriter(stream,fieldnames=list(table[0]))
        rows.writeheader()
        rows.writerows(table)
    values={}
    for field in ("in_low_pct","in_high_pct","out_low_pct","out_high_pct"):
        worst=max(table,key=lambda row:row[field])
        values[field]=dict(N=worst["N"],percent=worst[field])
    report=dict(frames=n,fps=str(rate),roi=a.roi,original=a.original.name,graded=a.graded.name,
                extreme_y_percent=values,samples=[table[i] for i in a.samples],
                note="At/beyond codes 16 and 235. Not proof of clipping. Detail includes noise.")
    (a.output/"levels.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print(json.dumps(values))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("original","graded","output"):
        p.add_argument(name,type=Path)
    p.add_argument("--roi",type=int,nargs=4,required=True)
    p.add_argument("--samples",type=int,nargs="+",default=[0])
    p.add_argument("--ffmpeg",default="ffmpeg")
    p.add_argument("--probe",default="ffprobe")
    run(p.parse_args())
