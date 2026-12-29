"""Build a local split-screen lesson. Both sides share the same measured, stabilized sand crop."""
from pathlib import Path
import argparse,json,base64,hashlib
import numpy as np
import cv2
from two_waves import W,H,N,L,T,ROI,S,X,Y,frames,light,SHA


def image(pic):
    ok,arr=cv2.imencode('.jpg',pic,[cv2.IMWRITE_JPEG_QUALITY,92])
    if not ok:
        raise OSError('JPEG failed')
    return base64.b64encode(arr).decode('ascii')


def build(src,d,ff):
    meta=json.loads((d/'measure.json').read_text(encoding='utf8'))
    if hashlib.sha256(src.read_bytes()).hexdigest()!=SHA or meta['source_sha256']!=SHA:
        raise ValueError('Wrong plate')
    arr=np.load(d/'sand.npz',allow_pickle=False)
    shifts,hit,delta=(arr[k] for k in ['tracking','first','delta'])
    rows=np.loadtxt(d/'erase.csv',skiprows=1,delimiter=',')
    if hit.shape!=X.shape or shifts.shape!=(N,6) or rows.shape!=(N,8):
        raise ValueError('Check measurements')
    # Recompute instantaneous masks from the original plate with the measured threshold.
    from two_waves import detect
    masks,check=detect(src,ff,meta['threshold'])
    if not np.allclose(check,shifts,atol=.01):
        raise ValueError('Use the tracking data from the same OpenCV build')
    mask=masks.copy()
    mask[1:-1]=(masks[2:]+masks[1:-1]+masks[:-2])>=2
    pics=[]
    for i,pic in enumerate(frames(src,0,N,W,H,ff)):
        # Compare only differences in memory. Both sides use identical edge filtering.
        current=np.where(mask[i],0,65535).astype(np.uint16)
        dx,dy=shifts[i,-2:].astype(np.float32)
        def crop(when):
            q=light(pic,delta,when,shifts,i)
            y=(q[ROI].astype(np.float32)-16)/219
            uv=q[H:].reshape(2,H//2,W//2)
            u,v=[(cv2.resize(part[T//2:(T+S[1])//2,L//2:(L+S[0])//2],S).astype(np.float32)-128)/224 for part in uv]
            bgr=np.stack([y+1.8556*u,y-.187324*u-.468124*v,y+1.5748*v],axis=2)
            q=cv2.remap(bgr,X+dx,Y+dy,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
            return np.rint(255*q[10:-10,12:-12].clip(0,1)).astype(np.uint8)
        a,b=crop(current),crop(hit)
        pics.append([image(a),None if np.array_equal(a,b) else image(b)])
    data=dict(pics=pics,rows=rows.round(6).tolist(),shift=shifts[:,4:].round(3).tolist())
    temp=Path(__file__).resolve().parents[1]/'assets'/'wave-review.html'
    body=temp.read_text(encoding='utf8').replace('__STUDIO_DATA__',json.dumps(data,separators=(',',':')))
    with (d/'review.html').open('x',encoding='utf8') as f:
        f.write(body)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('measurements',type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    a=p.parse_args()
    build(a.source,a.measurements,a.ffmpeg)
