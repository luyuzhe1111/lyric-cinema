"""Use one fixed SDR grade per shot. Export .cube, compare settings, or process a silent clip."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np

from atrium import source, rgb
from wing import ROOT, encode, probe, save

KEYS = ('warm','green','light','contrast','saturation')
N = 33
COEF = np.array([.2126,.7152,.0722])


def validate(p):
    if not isinstance(p,dict) or set(p)!=set(KEYS):
        raise ValueError('Use only the five sliders from the underwater desk')
    if any(type(x) is not int or abs(x)>100 for x in p.values()):
        raise ValueError('Use whole numbers in [-100, 100]')
    return p


def grade(x,p):
    """Operate on full-range nonlinear R'G'B' [0,1]. Preserve luma after the tone curve."""
    validate(p)
    w,g,l,c,s = (p[k]/100 for k in KEYS)
    y = x @ COEF
    mid = 4*y*(1-y)
    water = np.clip((x[...,2]-x[...,0]-.08)/.35,0,1)
    water = water*water*(3-2*water)
    red = np.clip((x[...,0]-.01)/.23,0,1)
    red = red*red*(3-2*red)
    warm = w*.30*mid*(.25+.75*red)*(1-.65*water)
    green = g*.18*mid
    col = x+np.stack((warm,green,-.45*warm-.35*green),axis=-1)
    light = np.clip(y+mid*(.14*l+.65*c*(y-.5)),0,1)
    chroma = (col-(col@COEF)[...,None])*(1+.60*s)
    # Shrink excursions along a common ray about neutral. No independent clipping of channels.
    a = np.minimum(1.,light/np.maximum(1.e-10,-chroma.min(-1)))
    a = np.minimum(a,(1-light)/np.maximum(1.e-10,chroma.max(-1)))
    return np.clip(light[...,None]+chroma*a[...,None],0,1)


def lattice(p):
    b,g,r=np.meshgrid(*([np.linspace(0,1,N)]*3),indexing='ij')
    return grade(np.stack([r,g,b],axis=-1),p)


def cube(file,p):
    table=lattice(p)
    with file.open('x',encoding='ascii',newline='\n') as f:
        f.write('TITLE "Depth - SDR"\nLUT_3D_SIZE 33\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n')
        np.savetxt(f,table.reshape(-1,3),fmt='%.7f')


@contextmanager
def frames(path,params,ffmpeg,size,start,count):
    """Use a generated, known local filename inside the FFmpeg filter expression."""
    if params is None:
        yield rgb(path,size,start,count,ffmpeg)
        return
    w,h=size
    with tempfile.TemporaryDirectory() as tmp:
        cube(Path(tmp)/'depth.cube',params)
        vf=(f'trim=start_frame={start}:end_frame={start+count},'
            'scale=in_range=tv:in_color_matrix=bt709:out_range=pc,format=rgb24,'
            'lut3d=file=depth.cube:interp=trilinear,format=rgb24')
        cmd=[ffmpeg,'-v','error','-nostdin','-i',str(path.resolve()),'-map','0:v:0',
             '-an','-vf',vf,'-fps_mode','passthrough','-f','rawvideo','-pix_fmt','rgb24','pipe:1']
        if Path(ffmpeg).is_file():
            cmd[0]=str(Path(ffmpeg).resolve())
        with subprocess.Popen(cmd,stdout=subprocess.PIPE,cwd=tmp) as proc:
            def stream():
                for _ in range(count):
                    buf=proc.stdout.read(w*h*3)
                    if len(buf)!=w*h*3:
                        raise ValueError('Unexpected clip length')
                    yield np.frombuffer(buf,'uint8').reshape(h,w,3)
                if proc.stdout.read(1) or proc.wait():
                    raise ValueError('LUT render failed or generated too many pictures')
            try:
                yield stream()
            finally:
                if proc.poll() is None:
                    proc.terminate()


def desk(file):
    template=(ROOT/'assets/depth.html').read_text('utf8')
    if template.count('__STUDIO_DATA__')!=1:
        raise ValueError('Check depth.html')
    import base64
    from io import BytesIO
    from PIL import Image
    previews=[]
    with Image.open(ROOT/'references/depth.jpg') as sheet:
        if sheet.size!=(1656,2304):
            raise ValueError('Use the matching six-frame sheet')
        for i in range(6):
            buf=BytesIO()
            y=154+i*348
            sheet.crop((36,y,548,y+288)).save(buf,'PNG')
            previews.append('data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode('ascii'))
    q=json.loads((ROOT/'references/depth.json').read_bytes())
    data=json.dumps(dict(shots=q['shots'],images=previews),
                    separators=(',',':'),ensure_ascii=False).replace('<',r'\u003c')
    with file.open('x',encoding='utf8') as page:
        page.write(template.replace('__STUDIO_DATA__',data))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='action',required=True)
    d=sub.add_parser('desk')
    d.add_argument('page',type=Path)
    c=sub.add_parser('cube')
    c.add_argument('json',type=Path)
    c.add_argument('file',type=Path)
    r=sub.add_parser('render',help='Apply the five parameters to one shot, with no audio')
    r.add_argument('clip',type=Path)
    r.add_argument('json',type=Path)
    r.add_argument('folder',type=Path)
    r.add_argument('--start',type=int,default=0)
    r.add_argument('--count',type=int)
    r.add_argument('--ffmpeg',default='ffmpeg')
    r.add_argument('--ffprobe',default='ffprobe')
    a=p.parse_args()
    if a.action=='desk':
        desk(a.page)
        return
    preset=validate(json.loads(a.json.read_bytes()))
    if a.action=='cube':
        cube(a.file,preset)
        return
    size,fps,length=source(a.clip,a.ffprobe)
    if any(dim % 2 for dim in size):
        p.error('Use even dimensions for 4:2:0 output')
    count=length-a.start if a.count is None else a.count
    if not 0<=a.start<a.start+count<=length:
        p.error('Check the zero-based clip range')
    a.folder.mkdir(parents=True)
    save(a.folder/'grade.json',preset)
    cube(a.folder/'grade.cube',preset)
    file=a.folder/'graded.mp4'
    with frames(a.clip,preset,a.ffmpeg,size,a.start,count) as seq:
        encode(file,(im.tobytes() for im in seq),size,None,a.ffmpeg,rgb=True,
               crf=15,fps=fps,count=count)
    probe(file,a.ffprobe,size,count,fps)
    save(a.folder/'render.json',dict(start=a.start,frames=count,size=size,fps=str(fps),audio=False))


if __name__=='__main__':
    main()
