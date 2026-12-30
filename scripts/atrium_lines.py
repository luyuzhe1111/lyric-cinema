"""Draw two vertical guides offline. Reuse ONE correction on a fixed-attitude shot."""
import argparse
import base64
import json
from pathlib import Path

import cv2
import numpy as np
from atrium import ROOT, encode, probe, rgb, save, source


def geometry(config):
    w,h,p,t = [config[k] for k in ('width','height','points','strength')]
    if (any(type(v) is not int or v < 2 for v in (w,h))
            or type(t) is not int or not 0 <= t <= 100):
        raise ValueError('Use integer dimensions and an integer strength from 0 to 100')
    m = np.asarray(p, dtype=float)
    if (m.shape != (4,2) or not np.isfinite(m).all()
            or (m < 0).any() or (m > [w-1,h-1]).any()):
        raise ValueError('Use four points within the frame')
    a,b = (w-1)/2, (h-1)/2
    def line(u,v):
        x,y = u-[a,b]
        dx,dy = v-u
        if abs(dy) < h*.12:
            raise ValueError('Use longer vertical segments')
        return x-y*dx/dy, dx/dy
    l,sl = line(*m[:2])
    r,sr = line(*m[2:])
    if r-l < w*.08:
        raise ValueError('Place guides left then right, farther apart')
    k = (sr-sl)/(r-l)
    s = (sl-k*l)*t/100
    k *= t/100
    z = 1+abs(k)*b+abs(s)*b/a
    if abs(k)*b >= .95 or z > 2.5:
        raise ValueError('Extreme perspective. Reduce strength and check the lines.')
    C = np.array([[1,0,-a],[0,1,-b],[0,0,1]])
    T = np.linalg.inv(C) @ np.array([[z,-z*s,0],[0,z,0],[0,k,1]]) @ C
    def apply(g,pts):
        v = np.c_[pts, np.ones(len(pts))] @ g.T
        return v[:,:2]/v[:,2:]
    corners = np.array([[0,0],[w-1,0],[w-1,h-1],[0,h-1]],float)
    crop = apply(np.linalg.inv(T),corners)
    if (crop < -1e-6).any() or (crop > [w-1+1e-6,h-1+1e-6]).any():
        raise ValueError('Invalid crop')
    x,y = crop.T
    retained = .5*abs(x@np.roll(y,1)-y@np.roll(x,1))/((w-1)*(h-1))
    dest = apply(T,m)
    return dict(zoom=float(z), area_percent=float(retained*100),
                guides_out=dest.tolist(), source_quad=crop.tolist(), matrix=T.tolist())


def warp(im, matrix):
    return cv2.warpPerspective(im,np.array(matrix),im.shape[1::-1],flags=cv2.INTER_LINEAR,
                               borderMode=cv2.BORDER_CONSTANT,borderValue=0)


def desk(dst, image, cfg):
    if image:
        raw = image.read_bytes()
        if not raw.startswith((b'\x89PNG\r\n\x1a\n',b'\xff\xd8\xff')):
            raise ValueError('Use a PNG or JPEG frame')
        im = cv2.imdecode(np.frombuffer(raw,'uint8'),cv2.IMREAD_COLOR)
        if im is None or im.shape[1::-1] != (cfg['width'],cfg['height']):
            raise ValueError('Image and guide dimensions differ')
        mime = 'png' if raw.startswith(b'\x89') else 'jpeg'
    else:
        raw = (ROOT/'references/atrium-column.jpg').read_bytes()
        mime = 'jpeg'
    data = dict(image='data:image/'+mime+';base64,'+base64.b64encode(raw).decode('ascii'),config=cfg)
    template = (ROOT/'assets/atrium.html').read_text('utf8')
    if template.count('__STUDIO_DATA__') != 1:
        raise ValueError('Check atrium.html')
    with dst.open('x',encoding='utf8') as file:
        file.write(template.replace('__STUDIO_DATA__',json.dumps(data).replace('<',r'\u003c')))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_subparsers(dest='action',required=True)
    p = group.add_parser('desk',help='Build a self-contained offline guide editor')
    p.add_argument('html',type=Path)
    p.add_argument('--image',type=Path,help='Local PNG/JPEG, must also supply matching --guides')
    p.add_argument('--guides',type=Path)
    p = group.add_parser('render',help='Correct a local CFR clip. Outputs a SILENT video, plus JSON.')
    p.add_argument('video',type=Path)
    p.add_argument('guides',type=Path)
    p.add_argument('out',type=Path,help='New directory')
    p.add_argument('--start',type=int,default=0)
    p.add_argument('--count',type=int)
    p.add_argument('--strength',type=int,choices=range(101),metavar='0..100')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    opt = cli.parse_args()
    if opt.action == 'desk' and bool(opt.image) != bool(opt.guides):
        cli.error('Supply both --image and --guides together')
    cfg = (json.loads(opt.guides.read_bytes()) if opt.guides else
           dict(width=1280,height=720,points=[[230,377],[195,675],[1049,377],[1084,675]],strength=70))
    if opt.action == 'render' and opt.strength is not None:
        cfg['strength'] = opt.strength
    try:
        result = geometry(cfg)
    except (KeyError, TypeError, ValueError) as exc:
        cli.error('Invalid guides. ' + str(exc))
    if opt.action == 'desk':
        desk(opt.html,opt.image,cfg)
        return
    size, fps, n = source(opt.video,opt.ffprobe)
    if size != (cfg['width'],cfg['height']):
        cli.error('Source and calibration sizes differ')
    count = opt.count if opt.count is not None else n-opt.start
    if not 0 <= opt.start < opt.start+count <= n:
        cli.error('Check zero-based input range')
    mask = warp(np.full(size[::-1],255,'uint8'),result['matrix'])
    if mask.min() != 255:
        raise ValueError('Resampling uses pixels outside the frame')
    opt.out.mkdir(parents=True)
    frames = rgb(opt.video,size,opt.start,count,opt.ffmpeg)
    path = opt.out/'corrected.mp4'
    encode(path,(warp(im,result['matrix']).tobytes() for im in frames),size,None,opt.ffmpeg,
           rgb=True,fps=fps,count=count)
    probe(path,opt.ffprobe,size,count,fps)
    save(opt.out/'geometry.json',dict(calibration=cfg,**result,
         start=opt.start,frames=count,fps=str(fps),audio=False,mask_min=int(mask.min())))
    print(f"{count} frames, {result['zoom']:.4f}x, source area {result['area_percent']:.2f}%, silent")


if __name__ == '__main__':
    main()
