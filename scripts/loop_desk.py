"""Turn two join review folders into a local, frame-aligned A/B viewer."""
import argparse,base64,json,subprocess as sp
from pathlib import Path
import cv2
import numpy as np
from scipy.io import wavfile
from tide_grade import probe
from glint import FPS

def encode(buf):
    return base64.b64encode(buf).decode('ascii')

def package(d,ff,fp):
    spec=json.loads((d/'join.json').read_text(encoding='utf8'))
    n=spec['join_after_frames']
    src=d/'join.mp4'
    if probe(src,fp)!=(2*n,FPS,720,1280) or spec['join_after_samples']!=n*2002:
        raise ValueError('Expected a vertical 24000/1001 join proof')
    hz,pcm=wavfile.read(d/'join.wav')
    if hz!=48000 or pcm.shape!=(2*n*2002,2) or abs(pcm).max()>1 or pcm.dtype.kind!='f':
        raise ValueError('Expected float stereo join PCM within full scale')
    a=sp.check_output([ff,'-nostdin','-v','error','-i',str(src),'-an','-vf',
        'scale=243:432:in_color_matrix=bt709:in_range=tv:out_range=pc,format=bgr24',
        '-fps_mode','passthrough','-f','rawvideo','pipe:1'])
    data=np.frombuffer(a,'uint8').reshape(2*n,432,243,3)
    pictures=[]
    for pic in data:
        ok,v=cv2.imencode('.jpg',pic,[cv2.IMWRITE_JPEG_QUALITY,89])
        if not ok:raise ValueError('JPEG encoder failed')
        pictures.append(encode(v))
    return dict(info=spec,pics=pictures,audio=encode(np.rint(pcm*32767).astype('<i2').tobytes()))

def build(a,b,dest,ff='ffmpeg',fp='ffprobe'):
    if dest.exists():raise ValueError('Choose a new HTML file')
    data=[package(p,ff,fp) for p in (a,b)]
    if len(data[0]['pics'])!=len(data[1]['pics']):raise ValueError('Use the same span')
    t=(Path(__file__).resolve().parents[1]/'assets/loop-desk.html').read_text(encoding='utf8')
    dest.write_text(t.replace('__STUDIO_DATA__',json.dumps(data,separators=(',',':'))),encoding='utf8')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('before',type=Path)
    p.add_argument('after',type=Path)
    p.add_argument('dest',type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    a=p.parse_args()
    build(a.before,a.after,a.dest,a.ffmpeg,a.probe)
