"""Make a tightly scoped visibility matte in delivery coordinates for marks on the near sand."""
import argparse,csv,json
from pathlib import Path
import numpy as np
import cv2
from foam_line import alpha,W,H,RIGHT,FIRST,LAST,START,COUNT,TOP
from slant_tide import camera


def build(folder,dest):
    with np.load(folder/'crest.npz',allow_pickle=False) as z:
        values=z['history']
    if (values.shape!=(LAST-FIRST+1,RIGHT) or not np.isfinite(values).all()
        or (np.diff(values,axis=0)<0).any() or values.min()<TOP or values.max()>1150):
        raise ValueError('Check cumulative shoreline history')
    tl=json.loads((folder/'timeline.json').read_text(encoding='utf8'))
    if (tl['width'],tl['height'],tl['frames'],tl['fps'])!=(W,H,COUNT,'24000/1001'):
        raise ValueError('Check target dimensions and frame count')
    # Window coordinates coincide with the sketchpad boundary x=60..480, y=240..550 at 2x.
    z,top=camera(0,'wide')
    dest.mkdir(parents=True,exist_ok=False)
    last=np.full((H,W),255,np.uint8)
    matte=np.zeros_like(last)
    with (dest/'matte.csv').open('x',encoding='utf8',newline='') as f:
        log=csv.writer(f)
        log.writerow(['N','B','visible_sum_255','pixels_nonzero'])
        for n in range(COUNT):
            if n+START<=LAST:
                er=alpha(values[n+START-FIRST]) if n+START>=FIRST else np.zeros((350,RIGHT),np.float32)
                inside=np.zeros_like(er)
                inside[120:275,30:240]=1-er[120:275,30:240]
                m=np.array([[1/z,0,.5/z-.5],[0,1/z,top-TOP+.5/z-.5]])
                matte=cv2.warpAffine(np.rint(inside*255).astype(np.uint8),m,(W,H),
                                     flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP)
            if (matte>last).any() or (n>=69 and matte.any()):
                raise ValueError('Matte leaked after the static section')
            if not cv2.imwrite(str(dest/f'keep_{n+1:04}.png'),matte):
                raise IOError('Could not write matte')
            log.writerow([n,n+1,int(matte.sum()),int(np.count_nonzero(matte))])
            last=matte


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('layers',type=Path,help='Contains crest.npz and timeline.json from slant_tide.py')
    p.add_argument('dest',type=Path)
    a=p.parse_args()
    build(a.layers,a.dest)
