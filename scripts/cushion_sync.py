"""Map continuous CFR camera frames from two shared markers. Python 3.10+."""
import argparse
import csv
from dataclasses import dataclass
from fractions import Fraction as Q
import json
from math import ceil, floor
from pathlib import Path
import re

HEADER = ['camera', 'fps', 'frames', 'anchor_a', 'anchor_b']


@dataclass(frozen=True)
class Camera:
    name: str
    fps: Q
    frames: int
    marks: tuple[int, ...]

    @property
    def a(self):
        return self.marks[0]

    @property
    def span(self):
        return self.marks[1] - self.a


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as src:
        rows = csv.reader(src, strict=True)
        header = next(rows, [])
        checks = header[5:]
        if (header[:5] != HEADER or not checks or len(set(checks)) != len(checks)
                or not all(re.fullmatch(r'check_[a-zA-Z0-9_]+', k) for k in checks)):
            raise ValueError('Use camera,fps,frames,anchor_a,anchor_b,check_1[,check_2,...]')
        cams = []
        for row in rows:
            if not row:
                continue
            if len(row) != len(header):
                raise ValueError(f'Wrong column count in line {rows.line_num}')
            name, fps, *values = [item.strip() for item in row]
            if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', name) or any(
                    c.name.lower() == name.lower() for c in cams):
                raise ValueError('Use unique camera names starting with a letter, e.g. A, B, Cam_3')
            if not re.fullmatch(r'[0-9]+(?:/[1-9][0-9]*|\.[0-9]+)?', fps) or Q(fps) <= 0:
                raise ValueError(f'{name}: use a positive fps like 30 or 60000/1001')
            if not all(re.fullmatch(r'[0-9]+', x) for x in values):
                raise ValueError(f'{name}: counts and frame numbers must be unsigned integers')
            count, *marks = map(int, values)
            cam = Camera(name, Q(fps), count, tuple(marks))
            if max(marks) >= count or cam.span <= 0 or len(set(marks)) != len(marks):
                raise ValueError(f'{name}: use distinct in-range frames, with anchor_a < anchor_b')
            order = sorted(range(len(marks)), key=marks.__getitem__)
            if cams and any(cams[0].marks[i] >= cams[0].marks[j] for i, j in zip(order, order[1:])):
                raise ValueError(f'{name}: marker order disagrees with first camera')
            cams.append(cam)
    if len(cams) < 2:
        raise ValueError('Supply at least two cameras')
    return cams, checks


def nearest(x):
    """Pick the earlier frame on exact ties, including before frame 0."""
    return ceil(x - Q(1, 2))


def decimal(x):
    return f'{float(x):.6f}'


def make(path, out, start=0, stop=None):
    cams, checks = read_csv(path)
    master = cams[0]
    if stop is None:
        stop = master.frames
    if not 0 <= start < stop <= master.frames:
        raise ValueError('Use 0 <= start < stop <= first camera frame count')
    slopes = [Q(c.span, master.span) for c in cams]
    origins = [c.a - master.a * slope for c, slope in zip(cams, slopes)]
    report = dict(master=master.name, start=start, stop_exclusive=stop,
                  anchors=list(master.marks[:2]), cameras={})
    lo, hi = 0, master.frames - 1
    for cam, slope, origin in zip(cams, slopes, origins):
        # Conservative bounds. An out-of-range ideal sample never becomes an edge hold.
        first = max(0, ceil(-origin / slope))
        last = min(master.frames - 1, floor((cam.frames - 1 - origin) / slope))
        lo, hi = max(lo, first), min(hi, last)
        report['cameras'][cam.name] = dict(
            fps=str(cam.fps), frames=cam.frames, slope=str(slope), origin=str(origin),
            master_span_inclusive=[first, last],
            nominal_interval_difference_ms=round(float(
                1000 * (cam.span / cam.fps - master.span / master.fps)), 6))
    report['common_span_inclusive'] = [lo, hi]
    report['within_anchors_inclusive'] = list(master.marks[:2])
    report['checks_over_one_frame'] = []
    other = list(zip(cams[1:], slopes[1:], origins[1:]))
    out.mkdir(parents=True, exist_ok=False)
    with (out / 'checks.csv').open('x', newline='', encoding='utf8') as fp:
        wr = csv.writer(fp)
        wr.writerow(['event', 'master_F', 'camera', 'ideal_F', 'observed_F',
                     'observed_minus_ideal_F', 'observed_minus_ideal_ms', 'exceeds_one_frame'])
        for i, event in enumerate(checks, 2):
            f = master.marks[i]
            for c, slope, origin in other:
                ideal = origin + slope * f
                err = c.marks[i] - ideal
                if abs(err) > 1:
                    report['checks_over_one_frame'].append([event, c.name])
                wr.writerow([event, f, c.name, decimal(ideal), c.marks[i],
                             decimal(err), decimal(1000 * err / c.fps), int(abs(err) > 1)])
    with (out / 'frames.csv').open('x', newline='', encoding='utf8') as fp:
        wr = csv.writer(fp)
        fields = ['master_F', 'scope', 'all_in_range']
        for cam in cams[1:]:
            fields.extend(f'{cam.name}_{k}' for k in ['ideal_F', 'F', 'rounding_ms'])
        wr.writerow(fields)
        for f in range(start, stop):
            scope = 'before' if f < master.a else 'after' if f > master.marks[1] else 'between'
            row = [f, scope, int(lo <= f <= hi)]
            for c, slope, origin in other:
                ideal = origin + slope * f
                if not 0 <= ideal <= c.frames - 1:
                    row.extend([decimal(ideal), '', ''])
                    continue
                chosen = nearest(ideal)
                row.extend([decimal(ideal), chosen, decimal(1000 * (chosen - ideal) / c.fps)])
            wr.writerow(row)
    with (out / 'report.json').open('x', encoding='utf8') as fp:
        json.dump(report, fp, indent=2)
        fp.write('\n')
    for event, camera in report['checks_over_one_frame']:
        print(f'Review {camera} {event}: difference exceeds one local frame')
    print(f'{master.name} {start}..{stop-1}, all cameras {lo}..{hi}, '
          f'anchors {master.a}..{master.marks[1]}. Check checks.csv before cutting.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv', type=Path)
    p.add_argument('out', type=Path, help='A new directory')
    p.add_argument('--start', type=int, default=0, help='First master frame (zero based)')
    p.add_argument('--stop', type=int, help='Exclusive master frame limit')
    a = p.parse_args()
    try:
        make(a.csv, a.out, a.start, a.stop)
    except (ValueError, OSError, OverflowError, csv.Error) as e:
        p.error(str(e))


if __name__ == '__main__':
    main()
