"""Make the square film from versioned, locally licensed Mixkit clips. No network access."""
import argparse
import csv
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import subprocess
import wave

import cv2
import numpy as np
from wing import ROOT, decode, encode, probe, save

FPS = Fraction(24)
SIZE = (720, 720)
COUNT = 624


def plan():
    q = json.loads((ROOT/'references/atrium.json').read_bytes())
    if (q['fps'], tuple(q['size']), q['frames']) != (FPS, SIZE, COUNT):
        raise ValueError('Use the matching atrium.json')
    n = 0
    for s in q['shots']:
        info = q['sources'][s['src']]
        if not (n == s['n'] and s['count'] > 0 and 0 <= s['f'] <= info['full']-s['count']
                and all(0 <= s[k] <= dim-720 for k, dim in zip(('x','y'), info['size']))):
            raise ValueError('Check the cut list at N'+str(n))
        n += s['count']
    if n != COUNT:
        raise ValueError('Unexpected length')
    return q


def source(path, ffprobe):
    """Check time, orientation and delivery assumptions before applying pixel coordinates."""
    if not path.is_file():
        raise FileNotFoundError(path)
    cmd = [ffprobe, '-v', 'error', '-select_streams', 'v:0', '-show_streams',
           '-show_entries', 'packet=pts', '-of', 'json', str(path)]
    meta = json.loads(subprocess.check_output(cmd))
    st = meta['streams'][0]
    if (st.get('pix_fmt') != 'yuv420p' or st.get('field_order', 'unknown') not in ('progressive','unknown')
            or st.get('sample_aspect_ratio', '1:1') != '1:1'
            or any(st.get(key, 'unknown') not in ('bt709', 'unknown') for key in
                   ('color_space', 'color_transfer', 'color_primaries'))
            or st.get('color_range','tv') != 'tv'
            or float(st.get('tags',{}).get('rotate',0)) != 0
            or any(s.get('rotation',0) for s in st.get('side_data_list',[]))):
        raise ValueError('Convert to upright, square pixel SDR BT.709 limited yuv420p first')
    if st.get('avg_frame_rate','0/0') == '0/0':
        raise ValueError('Use constant frame rate video')
    fps = Fraction(st['avg_frame_rate'])
    times = sorted(int(p['pts']) for p in meta['packets'])
    if fps <= 0 or not times or any((t-times[0])*Fraction(st['time_base'])*fps != i for i,t in enumerate(times)):
        raise ValueError('Use constant frame rate video')
    return (st['width'],st['height']), fps, len(times)


def rgb(path, size, start, count, ffmpeg):
    w,h = size
    vf = (f'trim=start_frame={start}:end_frame={start+count},'
          'scale=in_range=tv:in_color_matrix=bt709:out_range=pc,format=rgb24')
    n = 0
    for buf in decode(path, ffmpeg, vf, 'rgb24', 3*w*h):
        n += 1
        yield np.frombuffer(buf, dtype=np.uint8).reshape(h,w,3)
    if n != count:
        raise ValueError(f'Decoded {n} of {count} expected frames')


def verify(q, folder, ffprobe):
    for key,s in q['sources'].items():
        path = folder/(key+'.mp4')
        if hashlib.sha256(path.read_bytes()).hexdigest() != s['sha256']:
            raise ValueError(f'Different source for {key}. Reconfirm framing, timing and license.')
        if source(path,ffprobe) != (tuple(s['size']), FPS, s['full']):
            raise ValueError('Wrong format '+key)


def grade(a):
    # Gentle shoulder for the daylight cut. Keep shadow detail and pale stone.
    x = np.array([0,16,52,128,203,235,255])
    y = np.array([4,18,52,128,200,227,243])
    lut = np.rint(np.interp(np.arange(256),x,y)).astype('uint8')
    return cv2.LUT(a,lut)


def pictures(q, folder, ffmpeg):
    for s in q['shots']:
        x,y,key = s['x'],s['y'],s['src']
        for im in rgb(folder/(key+'.mp4'),q['sources'][key]['size'],s['f'],s['count'],ffmpeg):
            yield grade(im[y:y+720,x:x+720])


def check(out, q, folder, ffmpeg, ffprobe):
    path = out/'film.mp4'
    probe(path,ffprobe,SIZE,COUNT,FPS)
    worst, worst_n, count, repeated = 0,0,0,[]
    last = None
    refs = pictures(q,folder,ffmpeg)
    got = rgb(path,SIZE,0,COUNT,ffmpeg)
    with (out/'frames.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['N','id','F','left','top','rgb_mae','changed_from_previous'])
        for n,(im,test) in enumerate(zip(refs,got,strict=True)):
            s = next(s for s in q['shots'] if s['n'] <= n < s['n']+s['count'])
            mae = float(cv2.absdiff(im,test).mean())
            diff = None if last is None else float(cv2.absdiff(last,test).mean())
            writer.writerow([n,s['src'],s['f']+n-s['n'],s['x'],s['y'],round(mae,5),
                             '' if diff is None else round(diff,5)])
            if diff == 0:
                repeated.append(n)
            if mae > worst:
                worst,worst_n = mae,n
            count += 1
            last = test
    report = dict(decoded=count, worst_rgb_mae=round(worst,5), worst_n=worst_n, same_as_previous=repeated)
    save(out/'readback.json',report)
    print(report)
    if count != COUNT or worst > 6:
        raise ValueError('Review frame matches')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('media', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--sound', type=Path, help='48 kHz, stereo PCM 16, 26 seconds')
    p.add_argument('--ffmpeg', default='ffmpeg')
    p.add_argument('--ffprobe', default='ffprobe')
    a = p.parse_args()
    q = plan()
    verify(q,a.media,a.ffprobe)
    if a.sound:
        if a.sound.suffix.lower() != '.wav':
            p.error('Use the matching stereo WAV file')
        with wave.open(str(a.sound),'rb') as f:
            if f.getparams()[:4] != (2,2,48000,1248000):
                raise ValueError('Use the matching 26 s stereo WAV')
    a.out.mkdir(parents=True)
    encode(a.out/'film.mp4',(im.tobytes() for im in pictures(q,a.media,a.ffmpeg)), SIZE,
           a.sound, a.ffmpeg, rgb=True, fps=FPS, count=COUNT)
    save(a.out/'timeline.json',dict(width=720,height=720,frames=COUNT,fps=24,
         cuts=[s['n'] for s in q['shots'][1:]],impacts=[dict(resolve_offset=n,blender_frame=n+1) for n in (25,45,78,86,492,529,539)],
         cues=[dict(first=s['n']+1,last=s['n']+s['count']) for s in q['shots']]))
    check(a.out,q,a.media,a.ffmpeg,a.ffprobe)


if __name__ == '__main__':
    main()
