"""Register the near pane of Mixkit 42037, estimate the local exposure and export a stable mask."""
import csv
import argparse
from pathlib import Path
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter
from tide_grade import probe
from coast_cut import frames
from fractions import Fraction

# Calibrated in the unscaled 1280 x 720 view. x right and y down.
START=16
COUNT=288
PILLAR=([160,210,270,330,390,445,480,500],[895,878,858,839,821,806,798,793])
ROOF=([0,50,110,200,300,400,500,600,700,800,900],[46,32,26,28,36,47,59,75,96,120,154])


def estimate(y):
    # Search along a calibrated curve, using rows far away from the top and door.
    Y=np.arange(183,470,2)[:,None]
    offsets=np.arange(-54,55)
    X=np.rint(np.interp(Y,*PILLAR)).astype(int)+offsets
    profile=np.log(np.maximum(0,y[Y,X].astype(np.float32)-16)+8)
    profile=cv2.GaussianBlur(profile,(7,1),1.25)
    a=(profile[:,:-8]-profile[:,8:]).clip(-.7,.7)
    score=a.mean(axis=0)
    dx=offsets[score.argmax()+4]
    xx=np.arange(125,760,3)[:,None]
    yy=np.rint(np.interp(xx,*ROOF)).astype(int)+np.arange(-26,27)
    v=np.log(np.maximum(0,y[yy,xx+dx].astype(np.float32)-16)+8)
    q=(v[:,10:]-v[:,:-10]).clip(-.7,.7).mean(axis=0)
    dy=q.argmax()-21
    return np.array([dx,dy,score.max(),q.max(),float(y[150:445,45:748].mean())])


def stabilize(raw):
    a=raw[:,:2].copy()
    for i,limit in enumerate([.15,.12]):
        robust=median_filter(a[:,i],5,mode='nearest')
        unreliable=(raw[:,i+2]<limit)|(abs(a[:,i]-robust)>(18 if i==0 else 10))
        pos=np.arange(len(raw))
        a[unreliable,i]=np.interp(pos[unreliable],pos[~unreliable],a[~unreliable,i])
        a[:,i]=gaussian_filter1d(a[:,i],.48,mode="nearest")
    return a


def pane():
    y,x=np.indices((720,1280),np.float32)
    top=np.interp(x,*ROOF)
    bottom=np.interp(x,[0,230,450,610,800],[469,469,473,479,473])
    post=np.interp(y,*PILLAR)
    inner=np.minimum(np.minimum(y-top-25,bottom-y-15),post-x-31)
    alpha=np.clip(inner/21,0,1).astype(np.float32)
    return alpha**2*(3-2*alpha)


def measure(src,d,ff,fp):
    if probe(src,fp)!=(310,Fraction(24000,1001),1280,720):
        raise ValueError("Expected 42037 HD Ready 1280 x 720 at 24000/1001")
    d.mkdir(exist_ok=False,parents=True)
    raw=np.stack([estimate(p[:720]) for p in frames(src,START,START+COUNT,1280,720,ff)])
    xy=stabilize(raw)
    if np.any(abs(xy[:,0])>40) or np.any(abs(xy[:,1])>22):
        raise ValueError("Motion outside crop, remeasure geometry")
    # Keep much of the color change while limiting very fast luminance excursions.
    signal=np.maximum(raw[:,4]-16,5)
    target=gaussian_filter1d(np.log(signal),3.1,mode="nearest")
    gain=np.exp(.78*(target-np.log(signal))).clip(.48,1.40)
    with (d/"track.csv").open("x",encoding="utf8",newline="") as f:
        log=csv.writer(f)
        log.writerow(["N","F","dx","dy","pillar_score","roof_score","Y","move_x","move_y","gain"])
        for i,row in enumerate(raw):
            log.writerow([i,START+i,*np.round(row,6),*np.round(xy[i],5),round(gain[i],7)])
    if not cv2.imwrite(str(d/"pane.png"),np.rint(pane()*65535).astype(np.uint16)):
        raise OSError("Could not write pane matte")
    return raw,xy,gain


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("src",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--ffmpeg",default="ffmpeg")
    p.add_argument("--probe",default="ffprobe")
    a=p.parse_args()
    measure(a.src,a.output,a.ffmpeg,a.probe)
