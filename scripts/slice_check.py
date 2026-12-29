"""Compare a Slice delivery to its chronological master, frame map and uncompressed sound."""
import argparse
import csv
import json
from pathlib import Path
import wave

import cv2
import numpy as np

from slice import LENGTH, LAYERS, RATE, SPF, load, order, probe, save

cv2.setNumThreads(3)


def pictures(path, ffprobe):
    probe(path, LENGTH, ffprobe)
    cap = cv2.VideoCapture(str(path))
    try:
        for n in range(LENGTH):
            ok, frame = cap.read()
            if not ok:
                raise ValueError(f'Cannot decode {path} frame {n}')
            yield cv2.resize(frame, (320, 180), interpolation=cv2.INTER_AREA)
        if cap.grab():
            raise ValueError('Unexpected additional frames')
    finally:
        cap.release()


def pcm(path):
    with wave.open(str(path), 'rb') as audio:
        if audio.getparams()[:4] != (2, 2, RATE, SPF * LENGTH):
            raise ValueError(f'Check format of {path}')
        return np.frombuffer(audio.readframes(SPF * LENGTH), '<i2').reshape(SPF * LENGTH, 2)


def sound(master, folder, v, start):
    errors = {}
    mix = np.zeros((SPF * LENGTH, 2), np.int32)
    for suffix in ['-' + k for k in LAYERS] + ['']:
        expected = np.roll(pcm(master / ('A' + suffix + '.wav')), -start * SPF, axis=0)
        actual = pcm(folder / (v + suffix + '.wav'))
        errors[suffix[1:] or 'mix'] = int(np.count_nonzero(np.any(actual != expected, axis=1)))
        if suffix:
            mix += actual
    errors['sum_vs_mix'] = int(np.count_nonzero(np.any(actual != mix, axis=1)))
    return errors


def run(a):
    q = load()
    v = a.version
    t = json.loads((a.folder / (v + '.json')).read_text('utf-8-sig'))
    start = t['start']
    if t != order(q, start) or (v == 'B' and start != q['serve'] + q['defaultF']):
        raise ValueError('Wrong cut or cue list')
    segments = [(r['src'], r['f'] + i) for r in t['shots'] for i in range(r['count'])]
    base = list(pictures(a.master / 'A.mp4', a.ffprobe))
    audio = sound(a.master, a.folder, v, start)
    rows = []
    flagged = []
    with (a.folder / (v + '.csv')).open(encoding='utf-8-sig', newline='') as stream:
        mapping = list(csv.reader(stream))[1:]
    if len(mapping) != LENGTH:
        raise ValueError('Expected one line per frame')
    for n, frame in enumerate(pictures(a.folder / (v + '.mp4'), a.ffprobe)):
        b = (n + start) % LENGTH
        src, f = segments[n]
        if mapping[n][:6] != list(map(str, [n, b, src, f, n * SPF, (n+1) * SPF - 1])):
            raise ValueError(f'Check mapping at N{n}')
        diff = cv2.absdiff(frame, base[b])
        mae = float(diff.mean())
        changed = float(np.mean(np.max(diff, axis=2) > 20))
        # Calibrated on these encodes only. Still sections may conceal timing errors.
        if mae > 2.0 or changed > .01:
            flagged.append(n)
        rows.append([n, b, src, f, round(mae, 5), round(changed, 7)])
    result = dict(version=v, start=start, frames=len(rows), first=rows[0][:4], last=rows[-1][:4],
                  max_mae=max(r[4] for r in rows), max_fraction_above_20=max(r[5] for r in rows),
                  flagged=flagged, pcm_frames_per_channel=SPF * LENGTH, pcm_errors=audio)
    a.out.mkdir(parents=True, exist_ok=False)
    save(a.out / 'report.json', result)
    with (a.out / 'frames.csv').open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['N', 'base_A', 'source', 'F', 'MAE_BGR_320x180', 'fraction_max_channel_diff_gt20'])
        writer.writerows(rows)
    print(json.dumps(result, ensure_ascii=False))
    if flagged or any(audio.values()):
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('master', type=Path, help='Folder with A.mp4, A.wav and A stems')
    parser.add_argument('folder', type=Path, help='Folder with the rotated MP4, CSV, JSON and WAVs')
    parser.add_argument('version', choices=['B', 'C'])
    parser.add_argument('out', type=Path, help='New report directory')
    parser.add_argument('--ffprobe', default='ffprobe')
    run(parser.parse_args())
