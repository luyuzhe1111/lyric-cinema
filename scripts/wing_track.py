"""Measure the three graded shots and generate a crop schedule and optional self-contained viewing desk."""
import base64
import csv
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d, median_filter

from wing import ROOT, COUNT, WIDTH, HEIGHT, PIXELS, cli, load, mapping, decode, probe, save

MODES = ('fixed', 'lock', 'follow')
cv2.setNumThreads(3)


def measure(y, s, f, q):
    """Return a reference rectangle with exclusive right and bottom boundaries, in landscape pixels."""
    if s['src'] == '2560':
        p = np.asarray(q['branch'], dtype=float)
        return [round(np.interp(f, p[:, 0], p[:, i])) for i in range(1, 5)]
    if s['src'] == '1706':
        # This region excludes the sun and bright clouds. The single dark target remains isolated.
        x0, y0, pad = 180, 70, 16
        patch = y[y0:588, x0:780]
        mask = np.uint8(patch < 78)
        stats = cv2.connectedComponentsWithStats(mask, connectivity=8)[2][1:]
        if not len(stats):
            raise ValueError(f'No silhouette at F{f}')
        x, top, w, h, area = map(int, stats[stats[:, -1].argmax()])
        if not (1400 <= area <= 8500 and 36 <= w <= 134 and 72 <= h <= 208):
            raise ValueError(f'Check bird and background at F{f}: {w} x {h}, area {area}')
    elif s['src'] == '51490':
        # Retain the outside members of this particular flock. Never interpret component count as bird count.
        x0, y0, pad = 238, 314, 10
        patch = y[y0:(514 if f < 90 else 568), x0:768]
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
        delta = cv2.morphologyEx(patch, cv2.MORPH_BLACKHAT, kernel)
        stats = cv2.connectedComponentsWithStats(np.uint8(delta > 19), connectivity=8)[2][1:]
        use = stats[stats[:, 4] >= 3]
        if len(use) < 3:
            raise ValueError(f'Check flock at F{f}')
        x, top = map(int, use[:, :2].min(0))
        w, h = map(int, (use[:, :2] + use[:, 2:4]).max(0) - [x, top])
        if not (50 <= w <= 215 and 19 <= h <= 154):
            raise ValueError(f'Inspect flock box at F{f}: {w} x {h}')
    else:
        raise ValueError('Use this measurement only on the named shots')
    return [x0 + x - pad, y0 + top - pad, x0 + x + w + pad, y0 + top + h + pad]


def paths(boxes, offsets, sigma, pad, width, cw):
    """Generic horizontal reframing given annotated boxes. Smooth each shot separately."""
    b = np.asarray(boxes, float)
    offsets = np.asarray(offsets, float)
    if (b.ndim != 2 or b.shape[1] != 4 or len(b) < 1 or offsets.shape != (len(b),)
            or not np.isfinite(b).all() or not np.isfinite(offsets).all()
            or not 0 < cw <= width or not np.isfinite(pad) or pad < 0 or not np.isfinite(sigma) or sigma <= 0
            or np.any(b[:, 0] < 0) or np.any(b[:, 2] > width) or np.any(b[:, 0] >= b[:, 2])):
        raise ValueError('Check annotated boxes, crop width and smoothing parameters')
    lo = np.maximum(0, b[:, 2] + pad - cw)
    hi = np.minimum(width - cw, b[:, 0] - pad)
    if np.any(lo > hi):
        raise ValueError(f'Cannot fit subject and padding at local frame {int(np.argmax(lo > hi))}')
    middle = (b[:, 0] + b[:, 2] - cw) * .5
    lock = middle.clip(0, width - cw)
    desired = median_filter(middle + offsets, size=5, mode='nearest')
    smooth = gaussian_filter1d(desired, sigma, mode='nearest', truncate=3)
    # A final soft pass removes kinks when the safety bound becomes active. Always recheck against it.
    clipped = smooth.clip(lo, hi)
    follow = gaussian_filter1d(clipped, 2.0, mode='nearest', truncate=3).clip(lo, hi)
    return dict(fixed=np.full(len(b), (width - cw) / 2), lock=lock, follow=follow)


def describe(master, q, ffmpeg):
    rows = []
    raw = decode(master, ffmpeg)
    for idx, s in enumerate(q['shots']):
        fs = mapping(s)
        boxes = []
        for f in fs:
            y = np.frombuffer(next(raw), dtype=np.uint8, count=PIXELS).reshape(HEIGHT, WIDTH)
            b = measure(y, s, f, q)
            if b[1] < q['y'] or b[3] > q['y'] + q['ch']:
                raise ValueError(f'Check vertical clearance at F{f}')
            boxes.append(b)
        lead = np.asarray(s['lead'])
        offsets = np.interp(fs, lead[:, 0], lead[:, 1])
        lines = paths(boxes, offsets, s['sigma'], s['pad'], q['w'], q['cw'])
        for i, (f, box) in enumerate(zip(fs, boxes)):
            rows.append(dict(f=f, shot=idx, box=list(map(int, box)),
                             **{k: round(float(v[i]), 3) for k, v in lines.items()}))
    if next(raw, None) is not None:
        raise ValueError('More frames than scheduled')
    data = {k: q[k] for k in ('title', 'fps', 'w', 'h', 'cw', 'ch', 'y')}
    data['shots'] = [{k: s[k] for k in ('src', 'name', 'tip', 'n', 'count')} for s in q['shots']]
    data['frames'] = rows
    data['master_sha256'] = hashlib.sha256(master.read_bytes()).hexdigest()
    return data


def read(master, schedule):
    data = json.loads(schedule.read_text('utf-8-sig'))
    if data.get('master_sha256') != hashlib.sha256(master.read_bytes()).hexdigest():
        raise ValueError('Expected the exact landscape master used for this schedule')
    q = load()
    if (len(data['frames']) != COUNT or any(data[k] != q[k] for k in ('fps', 'w', 'h', 'cw', 'ch', 'y'))
            or [s['src'] for s in data['shots']] != [s['src'] for s in q['shots']]):
        raise ValueError('Schedule format mismatch')
    return data


def desk(master, data, ffmpeg, path):
    html = (ROOT / 'assets/wing.html').read_text('utf8')
    if html.count('__STUDIO_DATA__') != 1:
        raise ValueError('Expected the matching wing.html')
    imgs = decode(master, ffmpeg, 'scale=640:360:flags=lanczos:in_color_matrix=bt709:in_range=tv:out_range=pc',
                  'bgr24', 640 * 360 * 3)
    payload = dict(data, frames=[])
    for row, buf in zip(data['frames'], imgs, strict=True):
        ok, jpeg = cv2.imencode('.jpg', np.frombuffer(buf, np.uint8).reshape(360, 640, 3),
                                [cv2.IMWRITE_JPEG_QUALITY, 91])
        if not ok:
            raise ValueError('Cannot compress desk thumbnail')
        payload['frames'].append(dict(row, jpg=base64.b64encode(jpeg).decode('ascii')))
    text = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    with path.open('x', encoding='utf8') as file:
        file.write(html.replace('__STUDIO_DATA__', text))


def stats(data, xs):
    x = np.asarray(xs, dtype=float)
    result = []
    for s in data['shots']:
        sl = slice(s['n'], s['n'] + s['count'])
        w = x[sl]
        r = np.array([f['box'] for f in data['frames'][sl]], dtype=float)
        gaps = np.minimum(r[:, 0] - w, w + data['cw'] - r[:, 2])
        result.append(dict(src=s['src'], outside=int((gaps < 0).sum()),
                           worst_N=int(s['n'] + gaps.argmin()), margin=round(float(gaps.min()), 3),
                           travel=round(float(np.abs(np.diff(w)).sum()), 2),
                           fastest=round(float(np.abs(np.diff(w)).max()), 3),
                           accel_rms=round(float(np.sqrt(np.mean(np.diff(w, 2)**2))), 4)))
    return result


def run(a):
    probe(a.master, a.ffprobe)
    data = describe(a.master, load(), a.ffmpeg)
    metrics = {k: stats(data, [f[k] for f in data['frames']]) for k in MODES}
    a.out.mkdir(parents=True, exist_ok=False)
    save(a.out / 'track.json', data)
    save(a.out / 'metrics.json', metrics)
    with (a.out / 'track.csv').open('x', encoding='utf-8-sig', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(['N', 'src', 'F', 'left', 'top', 'right_excl', 'bottom_excl', *MODES])
        for n, r in enumerate(data['frames']):
            writer.writerow([n, data['shots'][r['shot']]['src'], r['f'], *r['box'], *(r[k] for k in MODES)])
    if not a.no_desk:
        desk(a.master, data, a.ffmpeg, a.out / 'index.html')
    print(json.dumps(metrics))


if __name__ == '__main__':
    p = cli(__doc__)
    p.add_argument('master', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--no-desk', action='store_true')
    run(p.parse_args())
