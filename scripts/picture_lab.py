"""Build a self-contained local picture and split-edit comparison for Sea Picture."""
import argparse,base64,csv,json,subprocess as sp
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from sea_picture import H,W,STEP,TOTAL,START,FINISH,FPS,probe


def b64(data):
    return base64.b64encode(data).decode('ascii')


def thumbnails(path,ff,fp):
    if probe(path,fp)!=(TOTAL,FPS,W,H):
        raise ValueError('Check output video')
    cmd=[ff,'-v','error','-nostdin','-i',str(path),'-map','0:v:0','-an',
         '-vf','scale=576:324:flags=lanczos:in_color_matrix=bt709:out_color_matrix=bt601:in_range=tv:out_range=pc',
         '-fps_mode','passthrough','-c:v','mjpeg','-pix_fmt','yuvj420p','-q:v','5','-f','image2pipe','pipe:1']
    chunks=sp.check_output(cmd).split(b'\xff\xd9')
    if len(chunks)!=TOTAL+1 or chunks[-1] or not all(p.startswith(b'\xff\xd8') for p in chunks[:-1]):
        raise ValueError('Incomplete JPEG stream')
    return [b64(p+b'\xff\xd9') for p in chunks[:-1]]


def build(d,out,ff,fp):
    data={}
    for key in ['pull','cut']:
        data[key]=thumbnails(d/(key+'.mp4'),ff,fp)
    stems={}
    waves={}
    for key in ['surf','room','mix']:
        hz,x=wavfile.read(d/(key+'.wav'))
        if hz!=48000 or x.shape!=(TOTAL*STEP,2) or x.dtype!=np.int16:
            raise ValueError('Check sample alignment')
        stems[key]=x.astype(np.int32)
        if key!='mix':
            data[key]=b64(x.astype('<i2').tobytes())
            rms=np.sqrt(np.mean((x.reshape(TOTAL,-1)/32768.)**2,axis=1))
            waves[key]=np.maximum(-72,20*np.log10(rms+1e-8)).round(2).tolist()
    if not np.array_equal(stems['mix'],stems['surf']+stems['room']):
        raise ValueError('Stem sum mismatch')
    data['levels']=waves
    with (d/'tracking.csv').open(encoding='utf8') as f:
        table=list(csv.DictReader(f))
    if [int(i['N']) for i in table]!=list(range(START,TOTAL)):
        raise ValueError('Check track')
    data['quad']=[[[round(float(i['screen_'+k+c]),3) for c in 'xy'] for k in ('tl','tr','br','bl')] for i in table]
    template=Path(__file__).resolve().parents[1]/'assets'/'picture-lab.html'
    t=template.read_text(encoding='utf8')
    pack=json.dumps(data,separators=(',',':'))
    if '<' in pack or t.count('__STUDIO_DATA__')!=1:
        raise ValueError('Bad template or payload')
    with out.open('x',encoding='utf8') as f:
        f.write(t.replace('__STUDIO_DATA__',pack))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output_folder',type=Path)
    p.add_argument('page',type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    a=p.parse_args()
    build(a.output_folder,a.page,a.ffmpeg,a.probe)
