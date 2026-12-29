"""Compare visible sand-groove contrast in an encoded master and a local pressure proxy."""
import argparse,csv,json,subprocess as sp,sys
from pathlib import Path
import numpy as np
import cv2
from we_mobile import FPS,probe,frames


def contrast(reference,picture):
    # Subtract the plain sand before comparing projected luma. Avoid unstable near-empty samples.
    bare,lit=reference.astype(np.float64)
    v=lit-bare
    use=abs(v)>=6
    if use.sum()<160:
        return None
    x=v[use]
    y=(picture-bare)[use]
    return [int(use.sum()),round(float(x@y/(x@x)),5),round(float(np.sqrt(((y-x)**2).mean())),4)]


def run(d,ff,fp):
    movie=d/(d.name+'.mp4')
    folder=d/'phone'
    count,fps,w,h=probe(movie,fp)
    if (fps,w,h)!=(FPS,720,1280):
        raise ValueError('Check master')
    sp.run([sys.executable,'-B',Path(__file__).with_name('mobile_qc.py'),movie,folder,
            '--ffmpeg',ff,'--ffprobe',fp],check=True,stdout=sp.PIPE)
    proxy=folder/'mobile-pressure.mp4'
    if probe(proxy,fp)!=(count,FPS,540,960):
        raise ValueError('Check proxy timing')
    with (d/'edit.csv').open(encoding='utf8') as f:
        rows=list(csv.DictReader(f))
    if len(rows)!=count:
        raise ValueError('Missing edit rows')
    with np.load(d/'luma.npz',allow_pickle=False) as refs:
        results=[]
        for name,file,width,height in [('master',movie,w,h),('proxy',proxy,540,960)]:
            for i,pic in enumerate(frames(file,0,count,width,height,ff)):
                if str(i) not in refs.files:
                    continue
                luma=pic[:height]
                if width!=w:
                    luma=cv2.resize(luma,(w,h),interpolation=cv2.INTER_CUBIC)
                x,y,u,v=[int(rows[i][k]) for k in ('x0','y0','x1','y1')]
                score=contrast(refs[str(i)],luma[y:v,x:u])
                if score:
                    results.append([name,i,*score])
    with (folder/'contrast.csv').open('x',newline='',encoding='utf8') as file:
        cw=csv.writer(file)
        cw.writerow(['version','N','pixels','contrast_gain','rmse_Y_codes'])
        cw.writerows(results)
    for name in ['master','proxy']:
        selected=[item for item in results if item[0]==name]
        print(d.name,name,len(selected),'N0',selected[0], 'min',min(selected,key=lambda a:a[3]),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('edition',type=Path,help='A new we_mobile output folder ending in standard, tall or echo')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    a=p.parse_args()
    run(a.edition,a.ffmpeg,a.probe)
