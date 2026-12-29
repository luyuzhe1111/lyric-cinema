"""Follow the leading edge across an oblique, bright breaker on a measured patch of Mixkit 51505."""
import argparse,csv,hashlib
from pathlib import Path
from fractions import Fraction
import cv2
import numpy as np
from scipy.ndimage import median_filter,gaussian_filter1d
from tide_grade import probe
from coast_cut import frames

SHA='11d023d0628a8038bd18a22346f534e2bb5e5ffb76f99d4d4f4ba427b4babd71'
W,H=720,1280
START=75
COUNT=288
FPS=Fraction(24000,1001)
TOP,BOTTOM,RIGHT=800,1150,260
ROI=np.s_[TOP:BOTTOM,:RIGHT]
FIRST,LAST=96,148


def verify(path,fp):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=SHA or probe(path,fp)!=(509,FPS,W,H):
        raise ValueError('This patch and wave interval need the 51505 720x1280 HD Ready file')


def edge(pic,threshold=199):
    Y=pic[ROI]
    u=pic[H:].reshape(2,H//2,W//2)[0]
    U=cv2.resize(u[TOP//2:BOTTOM//2,:RIGHT//2],(RIGHT,BOTTOM-TOP))
    # White foam and cooler blue in the shade. Exclude isolated sand sparkle.
    rough=((Y>=threshold)|(U>=134)).astype(np.uint8)
    rough=cv2.morphologyEx(rough,cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
    rough=cv2.morphologyEx(rough,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,7)))
    n,labels,stats,_=cv2.connectedComponentsWithStats(rough,connectivity=8)
    ok=(stats[:,cv2.CC_STAT_TOP]<20)&(stats[:,cv2.CC_STAT_AREA]>=290)
    ok[0]=False
    wet=ok[labels]
    last=np.where(wet,np.arange(BOTTOM-TOP)[:,None]+1,0).max(axis=0)
    return gaussian_filter1d(median_filter(last.astype(float),7,mode='nearest'),1.35,mode='nearest')+TOP


def scan(src,ff,threshold=199):
    lines=np.stack([edge(pic,threshold) for pic in frames(src,FIRST,LAST+1,W,H,ff)])
    # Reject single-frame spikes before making removal permanent.
    smooth=median_filter(lines,size=(3,1),mode='nearest')
    return smooth,np.maximum.accumulate(smooth,axis=0)


def alpha(line,soft=2.4):
    z=(line.astype(np.float32)[None,:]-np.arange(TOP,BOTTOM,dtype=np.float32)[:,None]-.5)/soft
    q=np.clip(.5+.5*z,0,1)
    return q*q*(3-2*q)


def export(d,now,reach):
    with (d/'crest.csv').open('x',encoding='utf8',newline='') as file:
        table=csv.writer(file)
        table.writerow(['F','N']+['x'+str(x) for x in range(RIGHT)])
        for f,row in enumerate(reach,FIRST):
            table.writerow([f,f-START,*np.round(row,3)])
    np.savez_compressed(d/'crest.npz',current=now,history=reach)
    arrival=np.full((BOTTOM-TOP,RIGHT),65535,np.uint16)
    for f,row in enumerate(reach,FIRST):
        arrival[(arrival==65535)&(alpha(row)>=.5)]=f
    if not cv2.imwrite(str(d/'first-contact.png'),arrival):
        raise IOError('Could not write first-contact.png')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('src',type=Path)
    parser.add_argument('dest',type=Path)
    parser.add_argument('--ffmpeg',default='ffmpeg')
    parser.add_argument('--probe',default='ffprobe')
    parser.add_argument('--threshold',type=int,default=199,choices=range(189,210),metavar='189..209')
    a=parser.parse_args()
    verify(a.src,a.probe)
    a.dest.mkdir(parents=True,exist_ok=False)
    export(a.dest,*scan(a.src,a.ffmpeg,a.threshold))
