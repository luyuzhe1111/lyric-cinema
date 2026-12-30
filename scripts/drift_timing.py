"""Map an irregular list of UTC events to absolute edit frames. Standard library only."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
import re


def parse(value):
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z', value):
        raise ValueError('Use ISO UTC, e.g. 2024-08-01T05:20:10Z')
    return datetime.fromisoformat(value[:-1]+'+00:00').astimezone(timezone.utc)


def micros(td):
    return (td.days*86400+td.seconds)*1000000+td.microseconds


def timing(rows, first, last, fps):
    if first < 0 or last <= first or fps <= 0 or len(rows)<2:
        raise ValueError('Need two or more events, 0 <= first < last and positive fps')
    dates=[parse(r['utc']) for r in rows]
    if any(t<=s for s,t in zip(dates,dates[1:])):
        raise ValueError('Events must be in strictly increasing UTC order')
    span=micros(dates[-1]-dates[0])
    frames=[first+Fraction(micros(t-dates[0])*(last-first),span) for t in dates]
    triggers=[-(-f.numerator//f.denominator) for f in frames]
    counts=Counter(triggers)
    for i,(r,f,n) in enumerate(zip(rows,frames,triggers,strict=True)):
        equal=first+Fraction(i*(last-first),len(rows)-1)
        yield [i,r['utc'],r.get('record',''),str(f),n,n+1,round(float(n/fps),6),
               round(float((n-f)*1000/fps),4),counts[n],round(float(equal-f),4)]


def run(a):
    with a.source.open(encoding='utf-8-sig',newline='') as file:
        reader=csv.DictReader(file,strict=True)
        keys=reader.fieldnames or []
        if 'utc' not in keys or len(keys)!=len(set(keys)):
            raise ValueError('Need a UTC column named utc and unique headers')
        rows=list(reader)
    if any(None in r or None in r.values() for r in rows):
        raise ValueError('Inconsistent number of CSV fields')
    result=list(timing(rows,a.first,a.last,Fraction(a.fps)))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x',encoding='utf-8-sig',newline='') as file:
        writer=csv.writer(file)
        writer.writerow(['event','utc','record','exact_frame','show_from_N','blender_frame','show_seconds',
                         'late_ms_on_video','events_at_N','equal_spacing_error_frames'])
        writer.writerows(result)
    collisions=sorted(set(r[4] for r in result if r[8]>1))
    print(len(result),'events. Frames with simultaneous cues:',collisions or 'none')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path,help='CSV with a utc column, optional record code')
    p.add_argument('output',type=Path)
    p.add_argument('--first',type=int,required=True,help='First event frame, zero-based')
    p.add_argument('--last',type=int,required=True,help='Last event frame, inclusive')
    p.add_argument('--fps',required=True,help='Edit fps, e.g. 25 or 24000/1001')
    try:
        run(p.parse_args())
    except (OSError,ValueError,ZeroDivisionError,csv.Error) as exc:
        p.error(str(exc))
