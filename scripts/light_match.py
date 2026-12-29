"""Plan a uniform scale and translation to join two bright subjects without exposing edges."""
import argparse, base64, math, json
from pathlib import Path
import numpy as np
import cv2


def plan(size,point,target,scale=1.0,limit=2.0):
    """Pixel centers are 0..width-1. A matrix maps source coordinates to output."""
    if any(not math.isfinite(x) for x in (*size,*point,*target,scale,limit)) or min(size)<2 or scale<1 or limit<1:
        raise ValueError('Check frame size, coordinates and scale')
    need=1.
    for length,p,q in zip(size,point,target,strict=True):
        last=length-1
        if not (0<p<last and 0<=q<=last):
            raise ValueError('Source point must be interior and target must be visible')
        need=max(need,q/p,(last-q)/(last-p))
    z=max(need,scale)
    if z>limit:
        raise ValueError(f'Scale {z:.4f} exceeds {limit:.4f}. Move target, try another frame or leave more margin.')
    dx,dy=[q-z*p for p,q in zip(point,target)]
    return dict(required_scale=need,scale=z,tx=dx,ty=dy,
                source_bounds=[-dx/z,-dy/z,(size[0]-1-dx)/z,(size[1]-1-dy)/z],
                original_gap_px=math.dist(point,target))


def bright(rgb,rect,rmin=210,gmin=175):
    x,y,b,c=rect
    if not (0<=x<b<=rgb.shape[1] and 0<=y<c<=rgb.shape[0]):
        raise ValueError('Check search rectangle')
    patch=rgb[y:c,x:b]
    mask=(patch[:,:,0]>rmin)&(patch[:,:,1]>gmin)
    count,labels,stat,centers=cv2.connectedComponentsWithStats(mask.astype('uint8'))
    if count<2:
        raise ValueError('No bright object')
    k=1+np.argmax(stat[1:,4])
    l,t,w,h,n=map(int,stat[k])
    if n<16 or l==0 or t==0 or l+w==b-x or t+h==c-y:
        raise ValueError('Small or clipped highlight. Review the region.')
    return tuple(centers[k]+[x,y]),n,(x+l,y+t,w,h)


def release(p,u):
    """Blend back to identity using log scale and a constant pivot."""
    if not 0<=u<=1:
        raise ValueError('phase must be in [0,1]')
    e=u**3*(10-15*u+6*u*u)
    z=p['scale']**(1-e)
    k=(z-1)/(p['scale']-1) if p['scale']>1 else 0
    return np.array([[z,0,k*p['tx']],[0,z,k*p['ty']]],np.float64)


def desk(images,page,point,target,scale):
    data=dict(frames=[],points=[target,point],zoom=round(scale*100))
    for path in images:
        a=cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),cv2.IMREAD_COLOR)
        if a is None or a.shape[:2]!=(720,1280):
            raise ValueError('Expected 1280x720 stills for the desk')
        ok,buf=cv2.imencode('.jpg',a,[cv2.IMWRITE_JPEG_QUALITY,97])
        if not ok:
            raise ValueError('Still encoding failed')
        data['frames'].append(base64.b64encode(buf).decode('ascii'))
    tpl=Path(__file__).resolve().parents[1]/'assets/light-match.html'
    with page.open('x',encoding='utf8') as out:
        out.write(tpl.read_text(encoding='utf8').replace('__STUDIO_DATA__',json.dumps(data)))


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--size',type=int,nargs=2,default=(1280,720),metavar=('W','H'))
    a.add_argument('--point',type=float,nargs=2,required=True,help='incoming point x y')
    a.add_argument('--target',type=float,nargs=2,required=True,help='outgoing point x y')
    a.add_argument('--scale',type=float,default=1)
    a.add_argument('--limit',type=float,default=2)
    a.add_argument('--images',type=Path,nargs=2,metavar=('OUTGOING','INCOMING'))
    a.add_argument('--page',type=Path)
    args=a.parse_args()
    p=plan(args.size,args.point,args.target,args.scale,args.limit)
    if args.images or args.page:
        if not (args.images and args.page and tuple(args.size)==(1280,720) and p['scale']<=2):
            a.error('Use --images and --page together for a 1280x720 example within 2x')
        desk(args.images,args.page,args.point,args.target,args.scale)
    print(json.dumps(p,indent=2))
