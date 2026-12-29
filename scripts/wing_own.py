"""Use the Wing desk with your own short, constant-rate BT.709 landscape clip and box annotations."""
import csv
from fractions import Fraction
import hashlib
import itertools
import json
from pathlib import Path
import subprocess

import numpy as np

from wing import cli, decode, encode, probe, save
from wing_render import choice, portrait, validate
from wing_track import desk, paths, MODES

HEADER = ['shot', 'N', 'left', 'top', 'right', 'bottom', 'lead']


def inspect(path, ffprobe):
    streams = json.loads(subprocess.check_output([ffprobe, '-v', 'error', '-show_streams',
                                                 '-of', 'json', str(path)]))['streams']
    vids = [s for s in streams if s['codec_type'] == 'video']
    audio = [s for s in streams if s['codec_type'] == 'audio']
    if len(vids) != 1 or len(audio) > 1:
        raise ValueError('Choose a file with one picture and at most one audio stream')
    s = vids[0]
    w, h = int(s['width']), int(s['height'])
    n, fps = int(s.get('nb_frames', 0)), Fraction(s['avg_frame_rate'])
    if (16*h != 9*w or h < 64 or h % 2 or w % 2 or fps <= 0 or n < 3
            or s.get('chroma_location') not in ('left', None)
            or s.get('field_order') not in ('progressive', 'unknown', None)
            or any(r.get('rotation', 0) for r in s.get('side_data_list', []))):
        raise ValueError('Use progressive 16:9 with known frame count, square pixels, left chroma and no rotation')
    probe(path, ffprobe, (w, h), n, fps)
    if audio:
        t = audio[0]
        if (t['codec_name'] != 'aac' or abs(float(t.get('start_time', 1))) > .001
                or abs(float(t.get('duration', 0))-n/float(fps)) > 1/float(fps)):
            raise ValueError('Prepare a zero-start AAC track matched to picture, or use silent footage')
    return w, h, n, fps, bool(audio)


def schedule(path, csv_path, w, h, n, fps, sigma, pad):
    # Largest even, exact 9:16 crop in the frame. Center it vertically.
    ch, cw = h//32*32, h//32*18
    y = (h-ch)//2
    if not 0 < sigma <= n:
        raise ValueError('Set a positive smoothing sigma no longer than the clip')
    with csv_path.open(encoding='utf-8-sig', newline='') as stream:
        rows = csv.reader(stream)
        if next(rows, None) != HEADER:
            raise ValueError('Expected CSV header ' + ','.join(HEADER))
        groups = [(name, list(rows)) for name, rows in itertools.groupby(rows, key=lambda r: r[0])]
    sig = hashlib.sha256(path.read_bytes()).hexdigest()
    doc = dict(title='我的跟拍', w=w, h=h, fps=str(fps), cw=cw, ch=ch, y=y,
               master_sha256=sig, frames=[], shots=[])
    for k, (name, rows) in enumerate(groups):
        if not name.strip() or len(rows) < 2 or any(len(row) != 7 for row in rows):
            raise ValueError('Give each shot a name and at least its first and last annotation')
        pts = np.array([list(map(float, r[1:])) for r in rows])
        times = pts[:, 0]
        if (not np.isfinite(pts).all() or np.any(times != np.floor(times)) or times[0] != len(doc['frames'])
                or np.any(np.diff(times) <= 0) or times[-1] >= n or times[-1]-times[0] < 2
                or np.any(pts[:, 2] < y) or np.any(pts[:, 4] > y+ch) or np.any(pts[:, 2] >= pts[:, 4])):
            raise ValueError(f'Check frame coverage, order or vertical clearance for {name} (y={y}, height={ch})')
        indices = np.arange(int(times[0]), int(times[-1])+1)
        b = np.stack([np.interp(indices, times, v) for v in pts[:, 1:5].T], axis=1)
        lead = np.interp(indices, times, pts[:, 5])
        lines = paths(b, lead, sigma, pad, w, cw)
        doc['shots'].append(dict(src=sig[:10]+'-'+str(k+1), name=name, n=int(times[0]), count=len(indices),
                                 tip='逐帧检查参考框和主体，尤其是两个标注点之间。'))
        for j, box in enumerate(b):
            doc['frames'].append(dict(shot=k, f=int(indices[j]), box=box.round(3).tolist(),
                                      **{m: round(float(lines[m][j]), 3) for m in MODES}))
    if len(doc['frames']) != n:
        raise ValueError(f'Cover every frame, including N0 and N{n-1}')
    return doc


def run(a):
    w, h, n, fps, sound = inspect(a.master, a.ffprobe)
    data = schedule(a.master, a.csv, w, h, n, fps, a.sigma, a.pad)
    plan = (json.loads(a.choice.read_text('utf-8-sig')) if a.choice else choice(data, a.mode or 'follow'))
    metrics = validate(data, plan)
    a.out.mkdir(parents=True, exist_ok=False)
    save(a.out / 'track.json', data)
    save(a.out / 'decision.json', plan)
    save(a.out / 'metrics.json', metrics)
    if not a.no_desk:
        desk(a.master, data, a.ffmpeg, a.out / 'index.html')
    size = (720, 1280)
    seq = (portrait(raw, left, data['y'], data['cw'], (w, h), size)
           for raw, left in zip(decode(a.master, a.ffmpeg, size=w*h*3//2), plan['x'], strict=True))
    target = a.out / 'portrait.mp4'
    encode(target, seq, size, a.master if sound else None, a.ffmpeg, fps=fps, count=n)
    probe(target, a.ffprobe, size, n, fps)
    save(a.out / 'portrait.json', dict(width=size[0], height=size[1], frames=n, fps=str(fps),
         cuts=[s['n'] for s in data['shots'][1:]], impacts=[],
         cues=[dict(first=s['n']+1, last=s['n']+s['count']) for s in data['shots']]))
    print(target, n, 'frames', str(fps), 'outside:', sum(item['outside'] for item in metrics))


if __name__ == '__main__':
    p = cli(__doc__)
    p.add_argument('master', type=Path)
    p.add_argument('csv', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--pad', type=float, default=12, help='Minimum horizontal margin in input pixels')
    p.add_argument('--sigma', type=float, default=6, help='Gaussian smoothing width in frames')
    p.add_argument('--no-desk', action='store_true', help='Avoid embedding previews of long clips')
    opt = p.add_mutually_exclusive_group()
    opt.add_argument('--mode', choices=MODES)
    opt.add_argument('--choice', type=Path)
    run(p.parse_args())
