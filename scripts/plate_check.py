"""Measure residual handwriting after clean_return. Use the exact local return.html."""
import argparse,base64,csv,json
from pathlib import Path
import subprocess as sp
import cv2
import numpy as np
from studio_check import check

def plates(html):
    # Read the embedded JPEG frames as data only. Never run the page.
    with html.open(encoding='utf8') as f:
        line=next((row for row in f if row.startswith('const DATA=')),'')
    if not line.endswith(';\n'):raise ValueError('Expected the generated return.html')
    data=json.loads(line[len('const DATA='):-2])
    if 'ends' not in data or len(data['images'])!=480:raise ValueError('Wrong studio')
    for f in data['images'][:36]:
        image=cv2.imdecode(np.frombuffer(base64.b64decode(f,validate=True),np.uint8),cv2.IMREAD_COLOR)
        if image.shape!=(720,405,3):raise ValueError('Unexpected plate dimensions')
        rgb=cv2.resize(image,(720,1280),interpolation=cv2.INTER_CUBIC)
        yield rgb.astype('float32')@np.array([.0722,.7152,.2126],dtype='float32')

def compare(a,b,ref):
    # Ignore differences outside both handwriting pads. Track only strong original grooves.
    roi=np.s_[780:1004,56:616]
    prior=(a-ref)[roi]
    err=(b-ref)[roi]
    marks=abs(prior)>=16
    m=prior[marks]
    score=None if len(m)<40 else float((err[marks]@m)/(m@m))
    return dict(strong=int(m.size),projection=score,mean_error=float(abs(err).mean()),
                p99_error=float(np.percentile(abs(err),99)),large=int((abs(err)>=16).sum()))

def inspect(movie,html,d,ff,fp):
    report=check(movie,fp,ff,359)
    if report['color']['color_range']!='pc' or report['color']['color_space']!='bt709':
        raise ValueError('Expected original full range BT.709 Chrome output')
    frames={}
    with sp.Popen([ff,'-v','error','-nostdin','-i',str(movie),'-an','-vf',
                  'select=lt(n\\,36)+gte(n\\,323),extractplanes=y','-fps_mode','passthrough',
                  '-pix_fmt','gray','-f','rawvideo','pipe:1'],stdout=sp.PIPE) as p:
        for n in [*range(36),*range(323,359)]:
            raw=p.stdout.read(720*1280)
            if len(raw)!=720*1280:raise ValueError('Could not read comparison frame')
            frames[n]=np.frombuffer(raw,'uint8').reshape(1280,720)
        if p.wait():raise ValueError('Decode error')
    rows=[]
    for f,ref in enumerate(plates(html)):
        a,b=frames[f],frames[f+323]
        rows.append(dict(F=f,N=f+323,**compare(a,b,ref)))
        if f==24:
            block=np.s_[710:1070,:]
            heat=np.clip(abs(b-ref)*6,0,255).astype('uint8')
            sheet=np.vstack([a[block],b[block],heat[block]])
            control=compare(a,a,ref)
    flags=[j['N'] for j in rows if j['mean_error']>3 or j['p99_error']>9 or j['large']>40 or
           (j['projection'] is not None and abs(j['projection'])>.12)]
    valid=sum(j['projection'] is not None for j in rows)
    summary=dict(movie=movie.name,frames=len(rows),measured=valid,inspect=flags,
                 original_as_return=control['projection'],max_p99=max(j['p99_error'] for j in rows),
                 max_abs_projection=max(abs(j['projection'] or 0) for j in rows),
                 note='Review prompt only. Weak or missing strokes can leave projection unmeasured.')
    d.mkdir(parents=True,exist_ok=False)
    with (d/'plates.csv').open('x',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    if not cv2.imwrite(str(d/'before-after-error.png'),sheet):raise ValueError('Image save failed')
    for name,payload in [('plate',summary),('cadence',report)]:
        (d/(name+'.json')).write_text(json.dumps(payload,indent=2),encoding='utf8')
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ['movie','html','out']:p.add_argument(key,type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    a=p.parse_args()
    print(json.dumps(inspect(a.movie,a.html,a.out,a.ffmpeg,a.probe),indent=2))
