"""Reference-based similarity tracking for one stable, textured plane. All frames zero based."""
import argparse
import csv
from pathlib import Path

import cv2 as cv
import numpy as np


def map_points(m, xy):
    return np.asarray(xy) @ m[:, :2].T + m[:, 2]


class Plane:
    def __init__(self, img, box, min_span=.45):
        self.gray = cv.cvtColor(img, cv.COLOR_BGR2GRAY)
        x,y,r,b = box
        h,w = self.gray.shape
        if not 0 <= x < r <= w or not 0 <= y < b <= h:
            raise ValueError("ROI must be left top right bottom in the decoded reference frame")
        mask = np.zeros_like(self.gray)
        mask[y:b,x:r] = 255
        self.ref = cv.goodFeaturesToTrack(self.gray, 240, .019, 9, mask=mask, blockSize=5)
        if self.ref is None or len(self.ref)<18:
            raise ValueError("Too few corners in reference ROI")
        self.min_span = min_span*(r-x)
        self.m = np.eye(2,3)

    def solve(self,img):
        gray = cv.cvtColor(img,cv.COLOR_BGR2GRAY)
        if gray.shape != self.gray.shape:
            raise ValueError("Frame size changed")
        pars = dict(winSize=(21,21),maxLevel=2,flags=cv.OPTFLOW_USE_INITIAL_FLOW,
                    criteria=(cv.TERM_CRITERIA_EPS | cv.TERM_CRITERIA_COUNT,25,.01))
        pred = map_points(self.m,self.ref).astype(np.float32)
        q,a,_ = cv.calcOpticalFlowPyrLK(self.gray,gray,self.ref,pred,**pars)
        back,b,_ = cv.calcOpticalFlowPyrLK(gray,self.gray,q,self.ref.copy(),**pars)
        good = ((a[:,0]==1)&(b[:,0]==1)&(np.linalg.norm(back-self.ref,axis=2)[:,0]<.8))
        p = self.ref[good,0]
        q = q[good,0]
        if len(q)<12:
            raise ValueError(f"Lost track, {len(q)} points survived forward/backward check")
        m, kept = cv.estimateAffinePartial2D(p,q,method=cv.RANSAC,ransacReprojThreshold=1.25,
                                             maxIters=1200,confidence=.995,refineIters=12)
        if m is None or not np.isfinite(m).all():
            raise ValueError("No valid similarity fit")
        keep = kept.ravel().astype(bool)
        if keep.sum()<12 or keep.mean()<.65 or np.ptp(p[keep,0])<self.min_span:
            raise ValueError(f"Inadequate inlier spread or count ({keep.sum()}/{len(q)})")
        err = np.linalg.norm(map_points(m,p[keep])-q[keep],axis=1)
        self.m = m
        return m, (len(self.ref),len(p),int(keep.sum()),float(np.percentile(err,95)))


HEADER = ["frame","corners","fb_ok","inliers","fit_p95_px","m00","m01","tx","m10","m11","ty"]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plate")
    cli.add_argument("csv",type=Path)
    cli.add_argument("--roi",nargs=4,type=int,required=True,metavar=("LEFT","TOP","RIGHT","BOTTOM"))
    cli.add_argument("--start",type=int,default=0)
    cli.add_argument("--stop",type=int,required=True)
    args = cli.parse_args()
    if not 0 <= args.start < args.stop:
        cli.error("Use [start,stop) within the source")
    cap = cv.VideoCapture(args.plate)
    rows = []
    try:
        for i in range(args.stop):
            ok,im = cap.read()
            if not ok:
                raise ValueError(f"Cannot read frame {i}")
            if i<args.start:
                continue
            try:
                if i==args.start:
                    tracker = Plane(im,args.roi)
                m, diag = tracker.solve(im)
            except ValueError as exc:
                raise SystemExit(f"F{i}: {exc}. Split at the last good frame and choose another ROI.") from exc
            rows.append([i,*diag,*m.ravel()])
    finally:
        cap.release()
    with args.csv.open("x",newline="",encoding="utf8") as f:
        out=csv.writer(f)
        out.writerow(HEADER)
        out.writerows(rows)
    print(f"Tracked {len(rows)} frames. Inspect independent landmarks before applying.")


if __name__=="__main__":
    main()
