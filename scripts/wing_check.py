"""Read the rendered portrait back against the declared positions, including small moving subjects."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess

import cv2
import numpy as np

from wing import cli, WIDTH, HEIGHT, PIXELS, COUNT, probe, decode, save
from wing_track import read
from wing_render import validate


def sound(file, ffmpeg):
    return subprocess.check_output([ffmpeg, '-nostdin', '-v', 'error', '-i', str(file), '-map', '0:a:0',
                                    '-c:a', 'copy', '-f', 'hash', '-hash', 'sha256', '-']).decode().strip()


def run(a):
    data = read(a.master, a.track)
    selected = json.loads(a.decision.read_text('utf-8-sig'))
    metrics = validate(data, selected)
    probe(a.master, a.ffprobe)
    probe(a.portrait, a.ffprobe, (720, 1280))
    raw = decode(a.master, a.ffmpeg)
    movie = decode(a.portrait, a.ffmpeg, size=720*1280*3//2)
    # Derive the inverse map independently. Compare codec luma in phone-size bins and local tiles.
    scale = data['cw']/720
    x = ((np.arange(720, dtype=np.float32) + .5)*scale - .5)
    y = ((np.arange(1280, dtype=np.float32) + .5)*scale - .5) + data['y']
    xx, yy = np.meshgrid(x, y)
    rows, flagged = [], []
    for i, (base, crop, left) in enumerate(zip(raw, movie, selected['x'], strict=True)):
        lum = np.frombuffer(base, np.uint8, count=PIXELS).reshape(HEIGHT, WIDTH)
        delivered = np.frombuffer(crop, np.uint8, count=720*1280).reshape(1280, 720)
        ref = cv2.remap(lum, xx+left, yy, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).clip(16, 235)
        error = cv2.absdiff(cv2.resize(ref, (180, 320), interpolation=cv2.INTER_AREA),
                            cv2.resize(delivered, (180, 320), interpolation=cv2.INTER_AREA))
        tile = error.reshape(32, 10, 18, 10).mean(axis=(1, 3))
        mae, peak = round(float(error.mean()), 5), round(float(tile.max()), 4)
        if mae > 2 or peak > 8:
            flagged.append(i)
        rows.append([i, left, mae, peak])
    same = sound(a.master, a.ffmpeg) == sound(a.portrait, a.ffmpeg)
    report = dict(frames=len(rows), mode=selected['mode'], outside=sum(m['outside'] for m in metrics),
                  encoded_audio_equal=same, max_mae=max(r[2] for r in rows), max_tile=max(r[3] for r in rows),
                  flagged=flagged, decision_sha256=hashlib.sha256(a.decision.read_bytes()).hexdigest())
    a.out.mkdir(parents=True, exist_ok=False)
    save(a.out / 'report.json', report)
    with (a.out / 'frames.csv').open('x', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['N', 'left', 'mae_Y', 'peak_tile_mae_Y'])
        writer.writerows(rows)
    print(json.dumps(report))
    if flagged or not same or len(rows) != COUNT:
        raise SystemExit(1)


if __name__ == '__main__':
    p = cli(__doc__)
    p.add_argument('master', type=Path)
    p.add_argument('track', type=Path)
    p.add_argument('decision', type=Path)
    p.add_argument('portrait', type=Path)
    p.add_argument('out', type=Path)
    run(p.parse_args())
