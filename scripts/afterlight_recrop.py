"""Apply a fit.html crop to the Afterlight A master. Retain encoded audio and verify the pair."""
import argparse
import csv
import json
from pathlib import Path
import shutil
import subprocess

import numpy as np
from afterlight import W,H,plan,probe,window,transform
from afterlight_check import compare
from afterlight_lab import measure


def planes(raw,win):
    # Keep limited-range YUV samples, including chroma. A BGR round-trip can
    # shift the black level. Source 4:2:0 sites are left-aligned horizontally.
    x,y,z=win
    if z==1:
        return raw
    pixels=W*H
    data=np.frombuffer(raw,dtype=np.uint8)
    luma=transform(data[:pixels].reshape(H,W),win)
    chroma=(x/2+(1-1/z)/4,y/2,z)
    result=bytearray(luma.tobytes())
    for plane in data[pixels:].reshape(2,H//2,W//2):
        result.extend(transform(plane,chroma).tobytes())
    if len(result)!=len(raw):
        raise ValueError('Unexpected plane sizes')
    return result


def recrop(a):
    q=plan()
    fit=json.loads(a.fit.read_text('utf-8-sig'))
    if (fit['width'],fit['height'])!=(W,H):
        raise ValueError('This recut uses the 720x1280 Afterlight master')
    if not 1<=fit['scale']<=1.6:
        raise ValueError('Use a 1.00 to 1.60 crop')
    q['move'].update({k:float(fit[k]) for k in ('x','y','scale')})
    if not all(np.isfinite(q['move'][key]) for key in ('scale','x','y')):
        raise ValueError('Check crop numbers')
    windows=[window(q['move'],i,'B') for i in range(q['frames'])]
    probe(a.video,q['frames'],a.ffprobe)
    a.out.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(a.video,a.out/'A.mp4')
    shutil.copyfile(a.fit,a.out/'fit.json')
    cmd=[a.ffmpeg,'-nostdin','-v','error','-n','-f','rawvideo','-s','720x1280','-pix_fmt','yuv420p',
         '-r','24','-i','pipe:0','-i',str(a.video),'-map','0:v:0','-map','1:a:0',
         '-vf','setsar=1,'
         'setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709',
         '-c:v','libx264','-preset','fast','-crf','14','-threads','5','-c:a','copy',
         '-movflags','+faststart',str(a.out/'B.mp4')]
    read=[a.ffmpeg,'-v','error','-nostdin','-i',str(a.video),'-map','0:v:0','-an',
          '-pix_fmt','yuv420p','-f','rawvideo','pipe:1']
    with subprocess.Popen(read,stdout=subprocess.PIPE) as source, \
         subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc, \
         (a.out/'crop.csv').open('x',encoding='utf8',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['N','crop_left','crop_top','scale'])
        try:
            for n,win in enumerate(windows):
                raw=source.stdout.read(W*H*3//2)
                if len(raw)!=W*H*3//2:
                    raise ValueError(f'Cannot decode N{n}')
                writer.writerow([n,*win])
                proc.stdin.write(planes(raw,win))
        finally:
            proc.stdin.close()
            source.stdout.close()
        if source.wait() or proc.wait():
            raise ValueError('Could not encode')
    q['cuts']=[s['n'] for s in q['shots'][1:]]
    q['cues']=[dict(first=s['n']+1,last=s['n']+s['count']) for s in q['shots']]
    q['impacts']=[dict(name='floor',resolve_offset=n,blender_frame=n+1) for n in q['impact_frames']]
    (a.out/'timeline.json').write_text(json.dumps(q,ensure_ascii=False,indent=2)+'\n','utf8')
    compare(argparse.Namespace(film=a.out,out=a.out/'check',ffmpeg=a.ffmpeg,ffprobe=a.ffprobe))
    try:
        measure(argparse.Namespace(film=a.out,out=a.out/'lab',ffprobe=a.ffprobe))
    except ValueError as e:
        if 'measurement windows' not in str(e):
            raise
        print('Saved both movies. Subject left the automatic measurement regions. Check manually.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('video',type=Path,help='A.mp4')
    p.add_argument('fit',type=Path,help='Decision exported from fit.html')
    p.add_argument('out',type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    recrop(p.parse_args())
