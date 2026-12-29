"""Plan a last-stroke delay in frames. Apply the remap to the writing layer only."""
import argparse
import csv
from pathlib import Path


def plan(at=34, complete=40, water=56, gap=6, minimum=10, stop=312):
    if not (0 < at <= complete < water < stop <= 100000):
        raise ValueError('Use 0 < last stroke <= completed < first contact < stop <= 100000')
    if minimum < 1 or gap < 0:
        raise ValueError('Negative delay or no reading time')
    budget = water - complete - minimum
    if gap > budget:
        raise ValueError(f'Only {water-complete} intact frames available before delay. '
                         f'Need {minimum} after delay. Move the writing earlier or reduce the delay.')
    for n in range(stop):
        source = n if n < at else max(at-1, n-gap)
        stage = ('before' if n < at else 'pause' if n < at+gap else
                 'last' if n < complete+gap else 'read' if n < water else 'wash')
        yield (n, round(n*1001/24000, 7), n+1, n, min(source, complete), n,
               n*2002, stage)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    for key, default in [('at',34),('complete',40),('water',56),('gap',6),('minimum',10),('stop',312)]:
        parser.add_argument('--'+key, type=int, default=default)
    args = vars(parser.parse_args())
    dst = args.pop('csv')
    try:
        rows = list(plan(**args))
    except ValueError as exc:
        parser.error(str(exc))
    with dst.open('x', newline='', encoding='utf8') as f:
        writer = csv.writer(f)
        writer.writerow(['N','seconds_24000_1001','B','plate_N','writing_N','wash_N',
                         'audio_sample_48000','stage'])
        writer.writerows(rows)
    intact = sum(row[-1]=='read' for row in rows)
    print(f'Intact: {intact} frames ({intact*1001/24000:.4f} s). Leave plate, wash and sound on N.')
