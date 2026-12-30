"""Extract a closed interval from a local Atlantic HURDAT2 file. Retain all fix times.

NHC format: https://www.nhc.noaa.gov/data/hurdat/hurdat2-format-atl-1851-2021.pdf
Only the first eight data fields are used. Status and wind radii are not exported.
"""
import argparse
import csv
from datetime import datetime, timedelta
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
import re


FIELDS = ('utc', 'lat', 'lon', 'wind_kt', 'pressure_mb', 'record')
ISO = '%Y-%m-%dT%H:%M:%SZ'


def utc(text):
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z', text):
        raise ValueError('Use UTC timestamps such as 2019-09-01T12:00:00Z')
    return datetime.strptime(text, ISO)


def coord(text, hemispheres, limit):
    if not re.fullmatch(r'[0-9]{1,3}[.][0-9][' + hemispheres + ']', text):
        raise ValueError(f'Bad {hemispheres} coordinate {text!r}')
    value = float(text[:-1])
    if value > limit:
        raise ValueError(f'Coordinate out of range: {text}')
    return -value if text[-1] in 'SW' else value


def measurement(text, wind):
    # Some non-developing depressions in the Atlantic file have wind = -99.
    if text == '-999' or (wind and text == '-99'):
        return ''
    if not re.fullmatch(r'[0-9]+', text) or (not wind and int(text) == 0):
        raise ValueError('Invalid or missing ' + ('wind' if wind else 'pressure'))
    return int(text)


def fix(fields):
    day, clock, mark, status, lat, lon, wind, pressure = fields[:8]
    if not re.fullmatch('[0-9]{8}', day) or not re.fullmatch('[0-9]{4}', clock):
        raise ValueError('Expected YYYYMMDD, HHMM')
    time = datetime.strptime(day + clock, '%Y%m%d%H%M')
    if time.strftime('%Y%m%d%H%M') != day + clock:
        raise ValueError('Invalid fix date or time')
    if not re.fullmatch('[A-Z]?', mark) or not re.fullmatch('[A-Z]{2}', status):
        raise ValueError('Invalid record identifier or status')
    return (time, coord(lat, 'NS', 90), coord(lon, 'EW', 180),
            measurement(wind, True), measurement(pressure, False), mark)


def read_track(source, storm):
    if not re.fullmatch('AL[0-9]{6}', storm):
        raise ValueError('Expected an Atlantic storm ID such as AL052019')
    result = []
    with source.open(encoding='utf-8-sig', newline='') as file:
        reader = csv.reader(file, strict=True)
        for raw in reader:
            header = [x.strip() for x in raw]
            if not any(header):
                continue
            if (len(header) < 3 or not re.fullmatch('AL[0-9]{6}', header[0])
                    or not re.fullmatch('[0-9]+', header[2]) or int(header[2]) < 1
                    or any(header[3:])):
                raise ValueError(f'Line {reader.line_num}: invalid Atlantic header or row count')
            selected = header[0] == storm
            if selected and result:
                raise ValueError(f'Duplicate header for {storm}')
            for _ in range(int(header[2])):
                row = next(reader, None)
                if row is None or len(row) < 8 or row[0].strip().startswith('AL'):
                    raise ValueError(f'Truncated {header[0]} data near line {reader.line_num}')
                if selected:
                    try:
                        point = fix([value.strip() for value in row[:8]])
                        if result and point[0] <= result[-1][0]:
                            raise ValueError('Duplicate or out-of-order UTC timestamp')
                    except ValueError as exc:
                        raise ValueError(f'Line {reader.line_num}: {exc}') from exc
                    result.append(point)
    if not result:
        raise ValueError(f'No storm {storm} in input file')
    return result


def distance(a, b):
    y1, x1 = map(radians, a[1:3])
    y2, x2 = map(radians, b[1:3])
    h = sin((y2-y1)/2)**2 + cos(y1)*cos(y2)*sin((x2-x1)/2)**2
    return 2 * 6371 * asin(sqrt(min(1, h)))


def run(args):
    start, end = utc(args.start), utc(args.end)
    if end < start:
        raise ValueError('End precedes start')
    track = read_track(args.source, args.storm)
    rows = {r[0]: r for r in track if start <= r[0] <= end}
    if not rows:
        raise ValueError('No fixes in this interval')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8', newline='') as file:
        writer = csv.writer(file, lineterminator='\n')
        writer.writerow(FIELDS)
        for time, point in rows.items():
            writer.writerow([time.strftime(ISO), *point[1:]])
    print(args.storm, len(rows), 'fixes from', min(rows).strftime(ISO),
          'to', max(rows).strftime(ISO), 'including',
          sum(bool(r[-1]) for r in rows.values()), 'marked records')
    # Non-overlapping days anchored at the requested start. Never round or fill missing endpoints.
    day = timedelta(hours=24)
    pairs = 0
    for t in rows:
        if (t-start) % day == timedelta(0) and end-t >= day and t+day in rows:
            print(t.strftime(ISO), 'to', (t+day).strftime(ISO),
                  f'24 h net displacement ~{distance(rows[t], rows[t+day]):.0f} km')
            pairs += 1
    if pairs != (end-start)//day:
        print('Skipped', (end-start)//day-pairs, '24 h windows with missing endpoints')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Local Atlantic HURDAT2 text file')
    parser.add_argument('output', type=Path, help='New CSV file')
    parser.add_argument('--storm', required=True, type=str.upper, help='Storm ID, e.g. AL052019')
    parser.add_argument('--start', required=True, help='Inclusive UTC, YYYY-MM-DDTHH:MM:SSZ')
    parser.add_argument('--end', required=True, help='Inclusive UTC, YYYY-MM-DDTHH:MM:SSZ')
    try:
        run(parser.parse_args())
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
