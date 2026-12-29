"""Render four silent New York studies from verified local clips or full digital copies."""
import argparse
import base64
import csv
from fractions import Fraction
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import subprocess
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'references/city.json'
INK = '#143632'
RED = '#a43920'
RULE = '#909a88'
W, H, TOP = 1440, 1800, 260
SLOT = 1080
FPS = 24


def inspect(src, probe='ffprobe'):
    opts = ['stream=width,height,avg_frame_rate,sample_aspect_ratio,time_base,codec_type:packet=pts']
    doc = json.loads(subprocess.check_output([probe, '-v', 'error', '-select_streams', 'v:0',
                     '-show_entries', *opts, '-of', 'json', str(src)]))
    video = doc['streams'][0]
    pts = sorted(int(x['pts']) for x in doc['packets'])
    tick = Fraction(video['time_base']) * FPS
    if not pts or Fraction(video['avg_frame_rate']) != FPS or any(p*tick != i for i,p in enumerate(pts)):
        raise ValueError(f'{src.name} needs a zero-based constant 24 fps video stream')
    return video, len(pts)


def load(folder, plan=PLAN, probe='ffprobe'):
    data = json.loads(plan.read_text('utf-8-sig'))
    if data['fps'] != FPS or len(data['shots']) != 4:
        raise ValueError('This layout expects four chapters at 24 fps')
    for s in data['shots']:
        name = s['file']
        if Path(name).name != name or not name.endswith('.mp4'):
            raise ValueError('Use local MP4 file names')
        p = folder / name
        meta, count = inspect(p, probe)
        if (meta['width'], meta['height'], meta['sample_aspect_ratio']) != (W, SLOT, s['sar']):
            raise ValueError(f'{name}: resolution or pixel aspect ratio mismatch')
        if (s['sar'], s['trim_x']) not in [('1:1', 0), ('4:3', 168)]:
            raise ValueError('Check the side bars visually before changing the layout')
        if count == s['clip_stop'] - s['clip_start']:
            if hashlib.sha256(p.read_bytes()).hexdigest() != s['sha256']:
                raise ValueError(f'{name}: clip does not match the reference pack')
            origin = s['clip_start']
        elif count == s['full_frames']:
            origin = 0
        else:
            raise ValueError(f'{name}: expected the lesson clip or catalog version. Got {count} frames')
        first, length = s['in_frame'], s['count']
        if not all(type(v) is int for v in [first, length]) or not (origin <= first < first+length <= origin+count):
            raise ValueError(f'{name}: frames outside available handles')
        s['origin'] = origin
        if len(s['examples']) != 3 or not all(type(k) is int and first <= k < first+length for k in s['examples']):
            s['examples'] = [first,first+length//2,first+length-1]
    return data


def frames(folder, s):
    c = cv2.VideoCapture(str(folder / s['file']))
    try:
        start = s['in_frame'] - s['origin']
        if not c.isOpened() or (start and not c.set(cv2.CAP_PROP_POS_FRAMES, start)):
            raise ValueError('Could not open or seek ' + s['file'])
        for i in range(s['count']):
            ok, img = c.read()
            if not ok or abs(c.get(cv2.CAP_PROP_POS_FRAMES) - start - i - 1) > 0.1:
                raise ValueError(f"Read failed at F{s['in_frame']+i}")
            yield cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    finally:
        c.release()


def fit(raw, shot):
    """Retain a guard band in the pillarboxed transfer. Assumes this specific LOC master."""
    x = shot['trim_x']
    if not x:
        return raw
    if max(int(raw[:, :x].max()), int(raw[:, -x:].max())) > 16:
        raise ValueError('Side bars contain picture, verify the transfer and use a full fit')
    picture = cv2.resize(raw[:, x:-x], (W, 1056), interpolation=cv2.INTER_LANCZOS4)
    return cv2.copyMakeBorder(picture, 12, 12, 0, 0, cv2.BORDER_CONSTANT, value=0)


@lru_cache(maxsize=32)
def font(path, size, weight):
    f = ImageFont.truetype(str(path), size)
    try:
        axes = f.get_variation_axes()
        if axes and axes[0]['name'].lower() == b'weight':
            f.set_variation_by_axes([max(axes[0]['minimum'], min(weight, axes[0]['maximum']))])
    except OSError:
        pass
    return f


def label(draw, xy, string, face, size, color=INK, weight=500, anchor='lm', limit=None):
    f = font(face, size, weight)
    l, t, r, b = draw.textbbox((0, 0), string, font=f)
    if limit is not None and r-l > limit:
        raise ValueError(f'Shorten this line or reduce font size: {string}')
    x, y = xy
    x -= {'l':l, 'm':(l+r)/2, 'r':r}[anchor[0]]
    draw.text((round(x), round(y-(t+b)/2)), string, fill=color, font=f)


def paper(w, h):
    noise = np.random.default_rng(1899).normal(0, 1.35, (h, w, 1)).astype(np.int16)
    return Image.fromarray((noise + [245, 240, 225]).clip(0, 255).astype('uint8'))


def masthead(plan, j, serif, sans):
    shot = plan['shots'][j]
    panel = paper(W, H)
    d = ImageDraw.Draw(panel)
    # A small four-track printer's ornament, with one track in red per shot.
    for k in range(4):
        color = RED if k == j else INK
        x = 83+k*22
        d.line([(x, 68), (x, 128), (x+40, 188)], width=10, fill=color, joint='curve')
        d.ellipse((x-8, 59, x+8, 75), fill=color)
    label(d, (248, 123), plan['title'], serif, 116, weight=780, limit=695)
    label(d, (1358, 91), 'N E W   Y O R K', serif, 42, weight=700, anchor='rm')
    label(d, (1358, 166), '1899    —    1905', serif, 45, RED, 630, 'rm')
    d.line((72, 226, 1368, 226), fill=INK, width=3)
    d.line((72, 236, 1368, 236), fill=INK, width=1)
    # No titles or markers obscure the archive itself.
    label(d, (76, 1442), shot['photographed'][:4], serif, 106, RED, 680)
    d.line((386, 1398, 386, 1486), fill=RULE, width=3)
    label(d, (434, 1442), shot['place'], serif, 78, weight=710, limit=926)
    label(d, (80, 1581), shot['move'], sans, 50, RED, 720, limit=220)
    d.line((320, 1583, 372, 1583), width=3, fill=RED)
    label(d, (409, 1581), shot['caption'], sans, 47, weight=530, limit=960)
    label(d, (79, 1721), 'LIBRARY OF CONGRESS', serif, 32, weight=620)
    label(d, (1361, 1721), f'无声档案选段     /     0{j+1}   ·   04', sans, 32, weight=610, anchor='rm')
    return np.array(panel)


def compose(panel, image, j, fraction):
    panel[TOP:TOP+SLOT] = image[:, :, None]
    for k in range(4):
        x = 76 + k*326
        panel[1658:1662, x:x+310] = [173, 177, 158]
        done = 1.0 if k < j else fraction if k == j else 0.0
        panel[1658:1662, x:x+round(310*done)] = [164, 57, 32]
    return panel


def render(a):
    data = load(a.media, a.plan, a.ffprobe)
    dest = a.out
    dest.mkdir(parents=True, exist_ok=False)
    panels = [masthead(data, j, a.serif, a.sans) for j in range(4)]
    marks, cues, rows, thumbs = [], [], [], []
    cmd = [a.ffmpeg, '-v', 'error', '-nostdin', '-n', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
           '-s', f'{W}x{H}', '-r', str(FPS), '-i', 'pipe:0', '-an',
           '-vf', 'scale=in_range=pc:out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1,setparams=range=limited:color_primaries=bt709:color_trc=iec61966-2-1:colorspace=bt709',
           '-colorspace', 'bt709', '-color_trc','iec61966-2-1', '-color_primaries', 'bt709',
           '-color_range','tv', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '17',
           '-movflags', '+faststart', str(dest / 'city.mp4')]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        try:
            for j, s in enumerate(data['shots']):
                n0 = len(rows)
                if j:
                    marks.append(n0)
                cues.append(dict(first=n0+1, last=n0+s['count'], name=s['place']))
                for i, raw in enumerate(frames(a.media, s)):
                    n = n0+i
                    f = s['in_frame']+i
                    surface = compose(panels[j], fit(raw, s), j, (i+1)/s['count'])
                    proc.stdin.write(memoryview(surface))
                    if f == s['examples'][1]:
                        Image.fromarray(surface).save(dest / f'scene-{j+1}.jpg', quality=94)
                    rows.append([n,j+1,s['photographed'],s['file'],f,f-s['origin'],s['sar'],s['catalog']])
                    if not a.no_desk:
                        small = cv2.resize(raw, (512,384), interpolation=cv2.INTER_AREA)
                        ok, buf = cv2.imencode('.jpg', small, [cv2.IMWRITE_JPEG_QUALITY, 76])
                        if not ok:
                            raise RuntimeError('Cannot encode preview')
                        thumbs.append(base64.b64encode(buf).decode('ascii'))
                print(s['place'], n0, len(rows)-1, flush=True)
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError('Video export failed')
    with (dest/'frames.csv').open('x', encoding='utf-8-sig', newline='') as fo:
        writer = csv.writer(fo)
        writer.writerow(['N','shot','photographed','source','F','media_frame','SAR','catalog'])
        writer.writerows(rows)
    timeline = dict(frames=len(rows), fps=FPS, width=W, height=H, cuts=marks, cues=cues)
    (dest/'timeline.json').write_text(json.dumps(timeline, ensure_ascii=False, indent=2), 'utf8')
    if thumbs:
        page = (ROOT/'assets/city.html').read_text('utf8')
        data['frames'] = thumbs
        value = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
        if page.count('__STUDIO_DATA__') != 1:
            raise ValueError('Invalid viewer template')
        (dest/'city.html').write_text(page.replace('__STUDIO_DATA__', value), 'utf8')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('media', type=Path)
    ap.add_argument('out', type=Path)
    ap.add_argument('--plan', type=Path, default=PLAN)
    ap.add_argument('--serif', type=Path, default=Path('C:/Windows/Fonts/NotoSerifSC-VF.ttf'))
    ap.add_argument('--sans', type=Path, default=Path('C:/Windows/Fonts/NotoSansSC-VF.ttf'))
    ap.add_argument('--ffmpeg', default='ffmpeg')
    ap.add_argument('--ffprobe', default='ffprobe')
    ap.add_argument('--no-desk', action='store_true')
    render(ap.parse_args())
