"""Estimate transient candidates in a WAV. Frames use the selected rational picture rate."""
import argparse
import csv
import hashlib
import json
from fractions import Fraction
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import find_peaks, stft


def read_audio(path):
    rate, data = wavfile.read(path)
    if (not 8000 <= rate <= 192000 or data.ndim not in (1, 2)
            or (data.ndim == 2 and data.shape[1] not in (1, 2))
            or len(data) < rate / 4):
        raise ValueError('Use mono/stereo PCM or float WAV at 8-192 kHz, at least 0.25 seconds')
    x = data.astype(np.float32).reshape(len(data), -1)
    if data.dtype.kind == 'u':
        x -= 128
    if not np.isfinite(x).all():
        raise ValueError('Non-finite WAV data')
    x -= x.mean(axis=0, dtype=np.float64)
    peak = np.abs(x).max()
    if peak <= 1e-12:
        raise ValueError('Audio is silent or constant')
    return int(rate), x / peak


def features(x, hop):
    # Shared window center for energy and positive spectral change. Chunk for long files.
    window = 2*hop
    nfft = 1 << (4*hop-1).bit_length()
    count = (len(x)+hop-1)//hop
    padded = np.pad(x, ((hop, count*hop-len(x)), (0, 0)))
    energy = np.zeros(count)
    flux = np.zeros(count)
    step = max(8, min(768, 2000000//nfft))
    for k in range(x.shape[1]):
        last = None
        for start in range(0, count, step):
            stop = min(start+step, count)
            y = padded[start*hop:(stop+1)*hop, k]
            squares = np.square(y).reshape(-1, hop).mean(axis=1, dtype=np.float64)
            energy[start:stop] += (squares[1:] + squares[:-1])*.5
            _, _, spec = stft(y, window='hann', nperseg=window, noverlap=hop,
                              nfft=nfft, boundary=None, padded=False)
            mag = np.abs(spec)
            if last is None:
                last = mag[:, :1]
            diff = np.diff(mag, axis=1, prepend=last)
            flux[start:stop] += np.maximum(diff, 0).sum(axis=0)
            last = mag[:, -1:].copy()
    return flux/x.shape[1], np.sqrt(energy/x.shape[1])


def robust(v):
    lo, hi = np.percentile(v, [10, 98])
    return np.clip((v-lo)/max(hi-lo, .08*float(v.max()-lo), 1e-10), 0, 1)


def accents(path, fps=Fraction(24000,1001), hop_ms=10, min_gap_ms=220, sensitivity=.72):
    fps = Fraction(fps)
    if not (1 <= fps <= 240 and 1 <= hop_ms <= 50 and 1 <= min_gap_ms <= 60000
            and 0 < sensitivity <= 1):
        raise ValueError('Check fps, hop (1-50 ms), gap (1-60000 ms), sensitivity (0,1]')
    rate, x = read_audio(path)
    hop = max(1, round(rate*hop_ms/1000))
    flux, rms = map(robust, features(x, hop))
    score = .58*flux + .42*rms
    distance = max(1, (rate*min_gap_ms + 1000*hop - 1)//(1000*hop))
    peaks, _ = find_peaks(score, distance=distance, prominence=max(.03, .18*sensitivity))
    if len(peaks):
        peaks = peaks[score[peaks] >= np.quantile(score[peaks], sensitivity)]
    selected = {}
    for i in peaks:
        sample = int(i)*hop
        exact = Fraction(sample, rate)*fps
        frame = int(exact+Fraction(1,2))
        if frame*rate >= len(x)*fps:
            frame -= 1
        if frame not in selected or score[i] > selected[frame][0]:
            selected[frame] = (score[i], i, sample)
    rows = []
    for frame, (value, i, sample) in sorted(selected.items()):
        delta = Fraction(sample,rate)-frame/fps
        rows.append(dict(index=len(rows), seconds=round(sample/rate, 7), frame=frame,
                         score=round(float(value), 6), flux=round(float(flux[i]), 6),
                         rms=round(float(rms[i]), 6), sample=sample,
                         minus_frame_ms=round(float(delta*1000), 4)))
    config = dict(hop_ms=hop_ms, hop_samples=hop, min_gap_ms=min_gap_ms,
                  sensitivity=sensitivity, fps=str(fps), duration_s=round(len(x)/rate,7))
    return rate, len(x), rows, config


def write(path, dest, fps, hop_ms, min_gap_ms, sensitivity):
    rate, samples, rows, config = accents(path, fps, hop_ms, min_gap_ms, sensitivity)
    dest.mkdir(parents=True, exist_ok=False)
    fields = ['index','seconds','frame','score','flux','rms','sample','minus_frame_ms']
    with (dest/'accents.csv').open('x',newline='',encoding='utf8') as f:
        out = csv.DictWriter(f, fieldnames=fields)
        out.writeheader()
        out.writerows(rows)
    result = dict(audio=Path(path).name, audio_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                  sample_rate=rate, samples=samples,
                  config=config, accents=rows)
    (dest/'beat-map.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    (dest/'README.txt').write_text(
        '候选由分声道频谱变化和能量估计。请试听后再定剪点。sample 为分析窗中心，'
        'minus_frame_ms 为声音候选减去最近画面帧起点，正值表示更晚。\n', encoding='utf8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audio',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--fps',type=Fraction,default=Fraction(24000,1001))
    parser.add_argument('--hop-ms',type=int,default=10)
    parser.add_argument('--min-gap-ms',type=int,default=220)
    parser.add_argument('--sensitivity',type=float,default=.72)
    args=parser.parse_args()
    result=write(args.audio,args.output,args.fps,args.hop_ms,args.min_gap_ms,args.sensitivity)
    print(json.dumps(dict(config=result['config'],candidates=len(result['accents'])),indent=2))
