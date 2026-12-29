"""Check 48 kHz PCM16 layers of the --foley studio against the exported shot list."""
import argparse
import csv
import json
from pathlib import Path
import re
import wave
import numpy as np

STEP = 2002
RATE = 48000
TOTAL = 288 * STEP


def pcm(path):
    with wave.open(str(path), 'rb') as f:
        if (f.getframerate(), f.getnchannels(), f.getsampwidth(), f.getnframes()) != (RATE, 2, 2, TOTAL):
            raise ValueError(f'{path}: expected 576576 stereo 48 kHz PCM16 samples per channel')
        return np.frombuffer(f.readframes(TOTAL), dtype='<i2').astype(np.int32).reshape(TOTAL, 2)


def intervals(table):
    pending = None
    prev = -1
    result = []
    with table.open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            match = re.fullmatch(r'([左右])字第(\d+)笔(落笔|完成)', row['动作'])
            if not match:
                continue
            side, index, event = match.groups()
            n = int(row['N'])
            if not 0 <= n < 288 or int(row['F']) != n + 52:
                raise ValueError(f'Invalid frame {n}')
            if event == '落笔':
                if pending or n <= prev:
                    raise ValueError(f'Overlapping stroke at {n}')
                pending = (side, index, n)
            else:
                if not pending or pending[:2] != (side, index) or n < pending[2]:
                    raise ValueError(f'Unpaired stroke at {n}')
                result.append((*pending, n))
                prev, pending = n, None
    if pending or not result:
        raise ValueError('Use the shot list from an animated stroke export')
    return result


def db(x):
    return round(20 * float(np.log10(x / 32768)), 3) if x else None


def check(bed, stem, mix, table, out):
    sea, rub, full = map(pcm, (bed, stem, mix))
    delta = full - sea - rub
    if delta.any():
        raise ValueError(f'Mix differs at sample {np.flatnonzero(delta.any(axis=1))[0]}')
    active = np.zeros(TOTAL, dtype=bool)
    rows = []
    last = 0
    for side, index, start, end in intervals(table):
        a, b = start * STEP, (end + 1) * STEP
        part = rub[a:b]
        if not part.any():
            raise ValueError(f'Missing stroke {index}')
        active[a:b] = True
        left, right = np.sqrt(np.mean(part.astype(float)**2, axis=0))
        rows.append(dict(side=side, stroke=int(index), N_start=start, N_end=end,
                         start_sample=a, stop_exclusive=b, pause_before_samples=a-last,
                         pause_before_ms=round((a-last)*1000/RATE, 3),
                         left_rms_dbfs=db(left), right_rms_dbfs=db(right),
                         peak_dbfs=db(np.abs(part).max())))
        last = b
    spill = (~active) & rub.any(axis=1)
    if spill.any():
        first = int(np.flatnonzero(spill)[0])
        raise ValueError(f'Unexpected pen sound at sample {first}, N{first//STEP}')
    report = dict(strokes=len(rows), samples_per_channel=TOTAL,
                  active_window_samples=int(active.sum()), silent_from_N=last//STEP,
                  nonzero_samples_outside_strokes=0, sum_max_error=0,
                  mix_sample_peak_dbfs=db(np.abs(full).max()), windows=rows)
    out.mkdir(parents=True, exist_ok=True)
    with (out/'strokes.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (out/'strokes.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('bed', 'stem', 'mix', 'table', 'out'):
        p.add_argument(name, type=Path)
    info = check(**vars(p.parse_args()))
    print(f"OK: {info['strokes']} strokes, sea alone from N{info['silent_from_N']}")
