"""Check the actual encoded disk in a lunar.py master using an independent area/side test."""
import csv
import json
from pathlib import Path
import math
import argparse
import cv2
import numpy as np


def check(movie, out):
    cap=cv2.VideoCapture(str(movie))
    if abs(cap.get(cv2.CAP_PROP_FPS)-24)>.0001:
        raise ValueError("Use a 24 fps lunar master")
    x=np.arange(640,dtype=np.float32)+.5-320
    mask=(x[:,None]**2+x[None,:]**2)<319**2
    rows=[]
    for n in range(480):
        ok,im=cap.read()
        if not ok or im.shape[:2]!=(1080,1920):
            raise ValueError(f"Expected 1920x1080 at N{n}")
        # Raw 8-bit decoded grey. A one-pixel margin excludes the decorative rim.
        patch=im[182:822,1054:1694]
        y=cv2.cvtColor(patch,cv2.COLOR_BGR2GRAY)
        # The unlit hemisphere has a blue tint. A plain luminance threshold loses
        # low-albedo terrain near the terminator. Check channel order as well.
        warm=patch[:,:,2].astype(np.int16)-patch[:,:,0].astype(np.int16)

        lit=((y>53)|(warm>=-4))&mask
        ratio=lit.sum()/mask.sum()
        expected=math.sin(math.pi*n/480)**2
        side=int(lit[:,320:].sum())-int(lit[:,:320].sum())
        if n in (60,120,180,300,360,420) and side*(240-n)<=0:
            raise ValueError(f"Wrong bright side at N{n}")
        rows.append([n,round(expected,6),round(float(ratio),6),round(abs(float(ratio)-expected),6),side])
    if cap.read()[0]:
        raise ValueError("Too many frames")
    cap.release()
    worst=max(rows,key=lambda r:r[3])
    if worst[3]>.02:
        raise ValueError(f"Check N{worst[0]}: >2 percentage points of disk area error")
    summary=dict(file=movie.name,frames=len(rows),worst_frame=worst[0],max_fraction_error=worst[3],
                 checkpoints=[r for r in rows if r[0]%60==0],threshold=53,red_minus_blue_min=-4)
    out.mkdir(parents=True,exist_ok=False)
    with (out/"disk.csv").open("x",encoding="utf8",newline="") as f:
        w=csv.writer(f)
        w.writerow(["N","expected","observed","abs_error","right_minus_left_pixels"])
        w.writerows(rows)
    (out/"disk.json").write_text(json.dumps(summary,indent=2),"utf8")
    return summary


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("movie",type=Path)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    print(json.dumps(check(args.movie,args.out),indent=2))
