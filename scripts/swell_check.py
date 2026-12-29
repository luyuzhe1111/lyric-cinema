"""Compare every exported wave frame to the motion fingerprint of the prepared shoreline."""
import argparse,base64,csv,json,subprocess as sp
from pathlib import Path
import cv2
import numpy as np
from studio_check import check

def fingerprint(luma):
    # Avoid the lettering. Match only moving highlights in the upper part.
    return cv2.resize(luma[80:560,40:680],(64,48),interpolation=cv2.INTER_AREA).astype('float32').ravel()

def reference(html,camera):
    with html.open(encoding='utf8') as f:
        line=next((row for row in f if row.startswith('const DATA=')),'')
    if not line.endswith(';\n'):raise ValueError('Expected wave.html')
    data=json.loads(line[len('const DATA='):-2])
    if len(data['images'])!=288 or 'layouts' not in data:raise ValueError('Wrong studio')
    result=[]
    for i,jpg in enumerate(data['images']):
        bgr=cv2.imdecode(np.frombuffer(base64.b64decode(jpg,validate=True),np.uint8),cv2.IMREAD_COLOR)
        if bgr.shape!=(720,405,3):raise ValueError('Unexpected plate shape')
        t=np.clip((i-144)/124,0,1)
        z=1 if camera=='hold' else 1+.12*(1-t*t*(3-2*t))
        k=z*16/9
        M=np.array([[k,0,(1-z)*360+(k-1)/2],[0,k,(1-z)*820+(k-1)/2]])
        gray=bgr.astype('float32')@np.array([.0722,.7152,.2126],dtype='float32')
        match=cv2.warpAffine(gray,M,(720,560),flags=cv2.INTER_LINEAR)
        result.append(fingerprint(match))
    return np.array(result)

def nearest(ref,frames):
    # Compare with all 288 candidates, even if the nominal timestamps look correct.
    delta=(frames**2).mean(1)[:,None]+(ref**2).mean(1)[None,:]-2*(frames@ref.T)/frames.shape[1]
    pairs=np.argsort(delta,axis=1)[:,:2]
    scores=np.sqrt(np.maximum(0,np.take_along_axis(delta,pairs,axis=1)))
    return pairs,scores

def inspect(movie,html,camera,out,ff,fp):
    cadence=check(movie,fp,ff,288)
    signal_range=cadence['color']['color_range']
    if signal_range not in ('pc','tv') or cadence['color']['color_space']!='bt709':
        raise ValueError('Expected BT.709 with explicit pc or tv range')
    ref=reference(html,camera)
    batch=[]
    with sp.Popen([ff,'-v','error','-nostdin','-i',str(movie),'-an','-vf','extractplanes=y',
                   '-fps_mode','passthrough','-pix_fmt','gray','-f','rawvideo','pipe:1'],stdout=sp.PIPE) as p:
        for n in range(288):
            raw=p.stdout.read(720*1280)
            if len(raw)!=720*1280:raise ValueError('Decode error')
            y=np.frombuffer(raw,'uint8').reshape(1280,720)
            # extractplanes returns stored luma codes, regardless of range tags.
            if signal_range=='tv':y=(y.astype('float32')-16)*(255/219)
            batch.append(fingerprint(y))
        if p.wait():raise ValueError('Decode failed')
    batch=np.array(batch)
    pairs,scores=nearest(ref,batch)
    wrong=np.flatnonzero(pairs[:,0]!=np.arange(288))
    ambiguous=np.flatnonzero((scores[:,1]-scores[:,0]<1)|(scores[:,0]>4))
    # Negative control: simulate pasting the previous frame at N85 in memory.
    altered=batch.copy()
    altered[85]=batch[84]
    control=nearest(ref,altered)[0][85,0]
    report=dict(movie=movie.name,camera=camera,frames=288,source_start=52,source_end_inclusive=339,
        mismatches=wrong.tolist(),inspect=ambiguous.tolist(),max_rms=float(scores[:,0].max()),
        min_margin=float((scores[:,1]-scores[:,0]).min()),control_85_should_match_84=int(control))
    out.mkdir(parents=True,exist_ok=False)
    with (out/'matches.csv').open('x',encoding='utf8',newline='') as f:
        tab=csv.writer(f)
        tab.writerow(['N','expected_F','best_F','rms','runner_up_F','runner_up_rms'])
        for n,((a,b),(x,y)) in enumerate(zip(pairs,scores,strict=True)):
            tab.writerow([n,n+52,a+52,round(float(x),4),b+52,round(float(y),4)])
    for name,value in [('cadence',cadence),('matches',report)]:
        (out/(name+'.json')).write_text(json.dumps(value,indent=2),encoding='utf8')
    return report

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    for key in ['movie','html','out']:cli.add_argument(key,type=Path)
    cli.add_argument('--camera',choices=['hold','pull'],required=True)
    cli.add_argument('--ffmpeg',default='ffmpeg')
    cli.add_argument('--probe',default='ffprobe')
    a=cli.parse_args()
    report=inspect(a.movie,a.html,a.camera,a.out,a.ffmpeg,a.probe)
    print(json.dumps(report,indent=2))
    if report['mismatches'] or report['inspect'] or report['control_85_should_match_84']!=84:
        raise SystemExit('Review matches.csv and camera selection')
