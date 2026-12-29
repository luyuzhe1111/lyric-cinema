"""Make a graded assembly, then sample a fixed-duration speed curve with a fixed action frame."""
import base64
import csv
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path

import numpy as np

# Reuse the Skill's verified BT.709 decode and encode helpers.
from wing import ROOT, FPS, WIDTH, HEIGHT, PIXELS, cli, decode, encode, probe, save


def check_plan(q):
    if Fraction(q['fps']) <= 0 or not q['shots']:
        raise ValueError('Expected a frame rate and one or more shots')
    n = b = 0
    for s in q['shots']:
        if any(type(s[k]) is not int for k in ('f', 'last', 'm', 'count', 'r', 'rmax', 'pivot', 'n', 'base')):
            raise ValueError('Use whole frames')
        m, right = s['m'], s['count']-1-s['m']
        if (s['n'] != n or s['base'] != b or not 0 <= s['r'] <= s['rmax'] < min(m, right)
                or not 0 <= s['f'] < s['pivot'] < s['last'] < s['full']
                or s['pivot']-s['f'] < m or s['last']-s['pivot'] < right):
            raise ValueError('Check action point, segment boundaries and speed limits in ' + str(s['src']))
        n += s['count']
        b += s['last']-s['f']+1
    if n != q['frames'] or b != q['base_frames']:
        raise ValueError('Check output and base counts')
    return q


def load():
    q = check_plan(json.loads((ROOT / 'references/ramp.json').read_text('utf8')))
    if (Fraction(q['fps']), q['width'], q['height'], q['frames']) != (FPS, WIDTH, HEIGHT, 456):
        raise ValueError('Check the matching ramp.json')
    return q


def preset(q, g):
    return dict(version=1, frames=q['frames'], shots=[
        dict(src=s['src'], r=s['r'], g=g) for s in q['shots']])


def continuous(s, i, r, g):
    before = i < s['m']
    j = abs(i-s['m'])
    d = s['m'] if before else s['count']-1-s['m']
    extra = (s['pivot']-s['f'] if before else s['last']-s['pivot'])-d
    u = max(0.0, (j-r)/(d-r))
    return j + extra*((1-g/100)*j/d + (g/100)*u*u*(2-u))


def mapping(s, r, g):
    if type(r) is not int or type(g) is not int or not (0 <= r <= s['rmax'] and 0 <= g <= 100):
        raise ValueError('Invalid radius or strength for ' + s['src'])
    seq = []
    for i in range(s['count']):
        distance = math.floor(continuous(s, i, r, g) + .500000001)
        seq.append(s['pivot'] + (-distance if i < s['m'] else distance))
    if ([seq[0], seq[s['m']], seq[-1]] != [s['f'], s['pivot'], s['last']]
            or any(a >= b for a, b in zip(seq, seq[1:]))):
        raise ValueError('Lost endpoint, pivot or strictly increasing time')
    return seq


def maps_for(q, decision):
    if (not isinstance(decision, dict) or decision.get('version') != 1
            or decision.get('frames') != q['frames'] or not isinstance(decision.get('shots'), list)
            or len(decision['shots']) != len(q['shots'])):
        raise ValueError('Use the choice JSON from this edit')
    result = []
    for s, p in zip(q['shots'], decision['shots']):
        if not isinstance(p, dict) or p.get('src') != s['src']:
            raise ValueError('Source order mismatch')
        result.append(mapping(s, p.get('r'), p.get('g')))
    return result


def source_indices(q, maps):
    return [s['base']+f-s['f'] for s, seq in zip(q['shots'], maps, strict=True) for f in seq]


def grade(raw, yy, cc):
    return raw[:PIXELS].translate(yy)+raw[PIXELS:].translate(cc)


def assembly(a, q):
    for s in q['shots']:
        path = a.takes / (s['src']+'.mp4')
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != s['sha256']:
            raise ValueError('Check the matching licensed 720 file from ' + s['page'])
        probe(path, a.ffprobe, count=s['full'])
    def clips():
        for s in q['shots']:
            path = a.takes / (s['src']+'.mp4')
            yy = np.rint(np.interp(np.arange(256), q['luma'], s['curve'])).astype('uint8').tobytes()
            cc = np.rint(np.clip(128+(np.arange(256)-128)*s['chroma'], 16, 240)).astype('uint8').tobytes()
            for raw in decode(path, a.ffmpeg, f"trim=start_frame={s['f']}:end_frame={s['last']+1}"):
                yield grade(raw, yy, cc)
    a.out.mkdir(parents=True, exist_ok=False)
    base = a.out / 'base.mp4'
    encode(base, clips(), (WIDTH, HEIGHT), None, a.ffmpeg, crf=13, count=q['base_frames'])
    probe(base, a.ffprobe, count=q['base_frames'])
    save(a.out / 'base.json', q)
    print(base, q['base_frames'], 'frames, no sound')


def timeline(q, marks, size=(WIDTH, HEIGHT)):
    return dict(title=q['title'], width=size[0], height=size[1], frames=q['frames'], fps=q['fps'],
                cuts=[s['n'] for s in q['shots'][1:]],
                cues=[dict(first=s['n']+1, last=s['n']+s['count']) for s in q['shots']],
                anchors=[dict(src=s['src'], F=s['pivot'], N=s['n']+s['m']) for s in q['shots']],
                impacts=[dict(name=t['name'], src=t['src'], target_F=t['f'],
                              resolve_offset=t['n'], blender_frame=t['n']+1) for t in marks])


def report(folder, q, decision, maps):
    save(folder / 'choice.json', decision)
    with (folder / 'frames.csv').open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['N', 'shot', 'source', 'F', 'base_frame', 'step', 'smooth_step', 'anchor', 'seconds'])
        for s, p, seq in zip(q['shots'], decision['shots'], maps, strict=True):
            for i, frame in enumerate(seq):
                n = s['n']+i
                now = continuous(s, i, p['r'], p['g'])
                step = abs(now-continuous(s, i-1, p['r'], p['g'])) if i else None
                w.writerow([n, s['name'], s['src'], frame, s['base']+frame-s['f'],
                            frame-seq[i-1] if i else '', round(step, 5) if i else '',
                            int(i == s['m']), round(n/float(Fraction(q['fps'])), 6)])


def sampled(path, ffmpeg, indices, w=WIDTH, h=HEIGHT):
    if any(a >= b for a, b in zip(indices, indices[1:])):
        raise ValueError('Expected ascending picture indices')
    want = set(indices)
    for i, buf in enumerate(decode(path, ffmpeg, size=w*h*3//2)):
        if i in want:
            yield buf


def make(a, q):
    from ramp_sound import build, cue_frames
    probe(a.base, a.ffprobe, count=q['base_frames'])
    pick = json.loads(a.choice.read_text('utf-8-sig')) if a.choice else preset(q, a.g)
    maps = maps_for(q, pick)
    a.out.mkdir(parents=True, exist_ok=False)
    report(a.out, q, pick, maps)
    build(a.out, q['shots'], maps)
    save(a.out/'film.json', timeline(q, cue_frames(q['shots'], maps)))
    movie = a.out/'film.mp4'
    encode(movie, sampled(a.base, a.ffmpeg, source_indices(q, maps)), (WIDTH, HEIGHT), a.out/'mix.wav',
           a.ffmpeg, count=q['frames'])
    probe(movie, a.ffprobe, count=q['frames'])
    print(movie, q['frames'], q['fps'])


def desk(base, out, q, ffmpeg):
    frames = decode(base, ffmpeg, 'scale=640:360:flags=lanczos:in_color_matrix=bt709:in_range=tv:out_range=pc',
                    'bgr24', 640*360*3)
    write_desk(out, q, frames)


def write_desk(out, q, frames):
    import cv2
    t = (ROOT/'assets/ramp.html').read_text('utf8')
    if t.count('__STUDIO_DATA__') != 1:
        raise ValueError('Expected the matching ramp.html')
    payload = dict(q, shots=[])
    frames = iter(frames)
    for s in q['shots']:
        images = []
        for f in range(s['f'], s['last']+1):
            frame = np.frombuffer(next(frames), np.uint8).reshape(360, 640, 3)
            ok, jpg = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 87])
            if not ok:
                raise ValueError('JPEG compression failed')
            images.append(base64.b64encode(jpg).decode('ascii'))
        payload['shots'].append(dict(s, jpg=images))
    if next(frames, None) is not None:
        raise ValueError('More base frames than scheduled')
    data = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    with out.open('x', encoding='utf8') as f:
        f.write(t.replace('__STUDIO_DATA__', data))
    print(out)


if __name__ == '__main__':
    p = cli(__doc__)
    sub = p.add_subparsers(dest='action', required=True)
    part = sub.add_parser('assemble')
    part.add_argument('takes', type=Path)
    part.add_argument('out', type=Path)
    edit = sub.add_parser('render')
    edit.add_argument('base', type=Path)
    edit.add_argument('out', type=Path)
    opt = edit.add_mutually_exclusive_group()
    opt.add_argument('--choice', type=Path)
    opt.add_argument('--g', type=int, default=100)
    lab = sub.add_parser('desk')
    lab.add_argument('base', type=Path)
    lab.add_argument('out', type=Path)
    a = p.parse_args()
    q = load()
    if a.action == 'assemble':
        assembly(a, q)
    elif a.action == 'render':
        make(a, q)
    else:
        probe(a.base, a.ffprobe, count=q['base_frames'])
        desk(a.base, a.out, q, a.ffmpeg)
