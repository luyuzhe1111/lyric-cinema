"""Build an offline audition desk from the two-wave practice pack, without remote media."""
import argparse
import base64
import csv
import hashlib
import json
from pathlib import Path
import subprocess as sp
import numpy as np
from scipy.io import wavfile
from beat_map import write
from tide_grade import probe
from fractions import Fraction

RATE=48000
STEP=2002
FPS=Fraction(24000,1001)
TEMPLATE=Path(__file__).resolve().parents[1]/'assets'/'sync-desk.html'
LABELS={'touch':'右点初触','lost':'右点将尽','gone':'右点归零','cut':'切到远景',
        'again':'第二道浪','half':'整字过半','clear':'沙沟清空','pullback':'开始拉远','full':'露出全景'}


def encode(b):
    return base64.b64encode(b).decode('ascii')


def frames(video,ffmpeg,count):
    cmd=[ffmpeg,'-v','error','-nostdin','-i',str(video),'-map','0:v:0','-an',
         '-vf','scale=576:324:flags=lanczos:in_color_matrix=bt709:out_color_matrix=bt601:in_range=tv:out_range=pc',
         '-fps_mode','passthrough','-c:v','mjpeg','-pix_fmt','yuvj420p','-q:v','5','-f','image2pipe','pipe:1']
    raw=sp.check_output(cmd)
    parts=raw.split(b'\xff\xd9')
    if len(parts)!=count+1 or parts[-1] or not all(p.startswith(b'\xff\xd8') for p in parts[:-1]):
        raise ValueError('Check JPEG preview stream')
    return [encode(p+b'\xff\xd9') for p in parts[:-1]]


def build(root,out,ffmpeg,ffprobe):
    out.mkdir(exist_ok=False,parents=True)
    data={}
    for mode,count in [('short',288),('long',480)]:
        folder=root/mode
        video=folder/'beach.mp4'
        wav=folder/'mix.wav'
        if probe(video,ffprobe)!=(count,FPS,1280,720):
            raise ValueError('Use the checked two-wave export')
        rate,x=wavfile.read(wav)
        if rate!=RATE or x.dtype!=np.int16 or x.shape!=(count*STEP,2):
            raise ValueError('Expected the corresponding stereo 48 kHz PCM16 reference mix')
        with (folder/'edit.csv').open(encoding='utf-8-sig') as f:
            edit=list(csv.DictReader(f))
        source=[int(row['F']) for row in edit]
        expected=[n+(192 if mode=='short' and n>=96 else 0) for n in range(count)]
        if source!=expected or [int(row['N']) for row in edit]!=list(range(count)):
            raise ValueError('Check the original frame mapping')
        plan=json.loads((folder/'timeline.json').read_text(encoding='utf8'))
        if plan['frames']!=count or Fraction(plan['fps'])!=FPS:
            raise ValueError('Wrong timeline')
        marks={m['name']:m['frame'] for m in plan['markers']}
        marks['gone']=source.index(84)
        for cut in plan['cuts']:
            marks['cut']=cut
        events=[dict(key=key,n=n,f=source[n],label=LABELS[key]) for key,n in sorted(marks.items(),key=lambda kv:kv[1])]
        result=write(wav,out/mode,FPS,10,220,.72)
        hits=[a['sample'] for a in result['accents']]
        matches=[]
        for event in events:
            n=event['n']
            sample=min(hits,key=lambda p:abs(p-n*STEP)) if hits else None
            distance=None if sample is None else sample-n*STEP
            matches.append([event['key'],n,event['f'],n*STEP,sample,
                            None if distance is None else round(distance/48,4),
                            None if distance is None else round(distance/STEP,4),
                            'review' if distance is not None and abs(distance)<=6*STEP else 'far'])
        with (out/mode/'compare.csv').open('x',encoding='utf8',newline='') as f:
            c=csv.writer(f)
            c.writerow(['event','N','F','event_sample','nearest_sample','sound_minus_event_ms','frames','within_6'])
            c.writerows(matches)
        data[mode]=dict(events=events,frames=frames(video,ffmpeg,count),source=source,
                        audio=encode(wav.read_bytes()),hash=hashlib.sha256(wav.read_bytes()).hexdigest(),hits=hits)
    template=TEMPLATE.read_text(encoding='utf8')
    bundle=json.dumps(data,separators=(',',':'),ensure_ascii=False)
    if template.count('__STUDIO_DATA__')!=1 or '<' in bundle:
        raise ValueError('Bad template or embedded payload')
    with (out/'desk.html').open('x',encoding='utf8') as f:
        f.write(template.replace('__STUDIO_DATA__',bundle))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('two_waves',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    a=p.parse_args()
    build(a.two_waves,a.output,a.ffmpeg,a.probe)
