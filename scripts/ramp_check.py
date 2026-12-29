"""Check the sampling table, cues, PCM sum and decoded luma of a Ramp render."""
import csv
import json
from pathlib import Path
import tempfile
import wave

import cv2
import numpy as np

from ramp import load, maps_for, report, sampled, source_indices, timeline
from ramp_sound import cue_frames
from wing import WIDTH, HEIGHT, SAMPLES, cli, decode, probe, save


def read_json(path):
    return json.loads(path.read_text('utf-8-sig'))


def read_frames(path):
    with path.open(encoding='utf-8-sig', newline='') as file:
        return list(csv.reader(file))


def track(path, length):
    with wave.open(str(path), 'rb') as wav:
        if wav.getparams()[:4] != (2, 2, 48000, length):
            raise ValueError('Check stereo PCM format and duration in ' + str(path))
        data = np.frombuffer(wav.readframes(length), '<i2').reshape(length, 2)
        return data.astype(np.int32)


def small(buf):
    y = np.frombuffer(buf, np.uint8, count=WIDTH*HEIGHT).reshape(HEIGHT, WIDTH)
    return cv2.resize(y, (320, 180), interpolation=cv2.INTER_AREA)


def main(a):
    q = load()
    pick = read_json(a.edit/'choice.json')
    maps = maps_for(q, pick)
    indices = source_indices(q, maps)
    stamps = timeline(q, cue_frames(q['shots'], maps))
    if read_json(a.edit/'film.json') != stamps:
        raise ValueError('Timeline or sound cue mismatch')
    with tempfile.TemporaryDirectory() as td:
        report(Path(td), q, pick, maps)
        if read_frames(Path(td)/'frames.csv') != read_frames(a.edit/'frames.csv'):
            raise ValueError('CSV and selection disagree')
    length = q['frames']*SAMPLES
    mix = track(a.edit/'mix.wav', length)
    if not np.array_equal(mix, sum(track(a.edit/f, length) for f in ('air.wav', 'wheels.wav', 'hits.wav'))):
        raise ValueError('Stems do not add up to the reference mix')
    film = a.film or a.edit/'film.mp4'
    probe(a.base, a.ffprobe, count=q['base_frames'])
    probe(film, a.ffprobe, count=q['frames'])
    a.out.mkdir(parents=True, exist_ok=False)
    reference = sampled(a.base, a.ffmpeg, indices)
    errors, peaks, flagged = [], [], []
    with (a.out/'luma.csv').open('x', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['N', 'base_frame', 'mean_abs', 'max_tile_mean_abs', 'inspect'])
        for n, (idx, original, rendered) in enumerate(zip(indices, reference, decode(film, a.ffmpeg), strict=True)):
            delta = cv2.absdiff(small(original), small(rendered))
            mae = float(delta.mean())
            peak = float(delta.reshape(9, 20, 16, 20).mean(axis=(1, 3)).max())
            warn = mae > 1.5 or peak > 5.0
            if warn:
                flagged.append(n)
            errors.append(mae)
            peaks.append(peak)
            writer.writerow([n, idx, round(mae, 5), round(peak, 5), int(warn)])
    summary = dict(frames=len(errors), source_frames=q['base_frames'], max_mae=max(errors),
                   max_tile_mae=max(peaks), thresholds=dict(mae=1.5, tile=5.0),
                   exact_stem_sum=True, stereo_sample_frames=length, cue_count=len(stamps['impacts']),
                   flagged=flagged)
    save(a.out/'report.json', summary)
    print('Read', len(errors), 'frames. Inspect', len(flagged), 'in', a.out/'report.json')
    if flagged:
        raise SystemExit(1)


if __name__ == '__main__':
    p = cli(__doc__)
    p.add_argument('base', type=Path)
    p.add_argument('edit', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--film', type=Path, help='Optional alternative picture to test against this edit')
    main(p.parse_args())
