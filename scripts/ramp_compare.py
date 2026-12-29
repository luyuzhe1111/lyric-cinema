"""Render two ramp.py output folders side by side, with muted audio and frame-accurate annotations."""
import csv
import json
import math
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont

from ramp import load, maps_for, continuous
from wing import FPS, cli, decode, encode, probe

CANVAS = 1920, 1080
W, H = 896, 504
PANES = (48, 976)
PAPER, INK, QUIET, RULE = '#f4f2eb', '#242520', '#62625c', '#cfcec4'
RED, DARK_RED, WASH = '#e53a14', '#c32c09', '#ffe1d0'
NOTES = {
    '44337': '看前轮怎样填满画面',
    '44346': '盯住前轮过石的瞬间',
    '44330': '等第二辆车的后轮离台',
    '44332': '看离台后身体怎样下压',
    '44343': '视线跟着车轮从树冠回到地面',
    '44328': '看两人之间的距离怎样变化',
}


def read_edit(folder, q, ffprobe):
    video = folder / 'film.mp4'
    probe(video, ffprobe, count=q['frames'])
    settings = json.loads((folder / 'choice.json').read_text('utf-8-sig'))
    maps = maps_for(q, settings)
    with (folder / 'frames.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    if len(rows) != q['frames']:
        raise ValueError('Frame count mismatch in ' + str(folder))
    shots = []
    for s, choice, frames in zip(q['shots'], settings['shots'], maps, strict=True):
        r, g = choice['r'], choice['g']
        pos = [continuous(s, i, r, g) for i in range(s['count'])]
        steps = [None] + [b-a for a, b in zip(frames, frames[1:])]
        speed = [None] + [abs(b-a) for a, b in zip(pos, pos[1:])]
        for i, frame in enumerate(frames):
            n = s['n']+i
            row = rows[n]
            if (int(row['N']), row['source'], int(row['F'])) != (n, s['src'], frame):
                raise ValueError(f'Frame map mismatch in {folder} at N{n}')
        shots.append(dict(r=r, g=g, frames=frames, speed=speed, steps=steps))
    return video, shots


def fonts(path):
    def face(size, weight):
        f = ImageFont.truetype(str(path), size)
        try:
            axes = f.get_variation_axes()
        except (AttributeError, OSError):
            axes = []
        if len(axes) == 1 and axes[0]['minimum'] <= weight <= axes[0]['maximum']:
            f.set_variation_by_axes([weight])
        return f
    return {key: face(size, weight) for key, size, weight in [
        ('title', 54, 900), ('head', 36, 800), ('bold', 31, 750),
        ('medium', 27, 650), ('body', 26, 500), ('small', 24, 500)]}


def label(d, x, y, text, font, color=INK, anchor='lm'):
    d.text((x, y), text, font=font, fill=color, anchor=anchor)


def logo(im):
    # Draw the same compact cycling mark as in the browser, with antialiasing.
    mark = Image.new('RGB', (384, 248), PAPER)
    d = ImageDraw.Draw(mark)
    def line(points, color, width):
        d.line([(x*4, y*4) for x, y in points], color, 4*width, joint='curve')
    line([(2, 57), (27, 44), (36, 47), (52, 37), (77, 51), (94, 40)], INK, 4)
    for x, y in [(29, 32), (74, 25)]:
        d.ellipse((4*x-40, 4*y-40, 4*x+40, 4*y+40), outline=INK, width=13)
    line([(29, 32), (41, 17), (52, 28), (29, 32)], INK, 3)
    line([(52, 28), (62, 10), (39, 17), (35, 14)], INK, 3)
    line([(56, 9), (64, 8), (74, 25)], INK, 3)
    line([(64, 9), (55, 14), (49, 10), (38, 18), (49, 21), (52, 29)], RED, 5)
    d.ellipse((194, 0, 238, 44), RED)
    line([(3, 19), (20, 19)], RED, 2)
    line([(10, 13), (33, 13)], RED, 2)
    im.paste(mark.resize((96, 62), Image.Resampling.LANCZOS), (48, 23))


def graph(d, font, s, left, right):
    """Draw continuous speeds and actual B frame steps. Return the frame cursor geometry."""
    label(d, 48, 797, '本镜速度', font['bold'])
    for x in range(268, 326, 19):
        d.line((x, 797, x+10, 797), QUIET, 3)
    label(d, 344, 797, 'A 匀速', font['small'], QUIET)
    d.line((494, 797, 550, 797), RED, 5)
    label(d, 565, 797, 'B 变速', font['small'], QUIET)
    d.ellipse((732, 791, 744, 803), PAPER, INK, 2)
    label(d, 761, 797, 'B 实际步进', font['small'], QUIET)
    d.rectangle((957, 787, 998, 807), WASH, '#da9e81')
    label(d, 1013, 797, '动作范围', font['small'], QUIET)
    limit = max(2, max(right['steps'][1:]), math.ceil(max(left['speed'][1:] + right['speed'][1:])-1e-7))
    def x(i):
        return 118 + round(i*992/(s['count']-1))
    def y(value):
        return 986 - round((value-1)*132/(limit-1))
    m, r = s['m'], right['r']
    d.rectangle((x(m-r), 836, x(m+r), 1001), WASH)
    for value in range(1, limit+1):
        d.line((118, y(value), 1110, y(value)), RULE, 2)
        label(d, 99, y(value), f'{value}×', font['small'], QUIET, 'rm')
    for y0 in range(836, 998, 12):
        d.line((x(m), y0, x(m), y0+5), '#ab7659', 2)
    d.polygon([(x(m), 826), (x(m)+8, 834), (x(m), 842), (x(m)-8, 834)], DARK_RED)
    for i in [0, m, s['count']-1]:
        label(d, x(i), 1026, f"N{s['n']+i}", font['small'], DARK_RED if i == m else QUIET, 'mm')
    for i in range(118, 1108, 21):
        d.line((i, y(left['speed'][1]), min(i+11, 1110), y(left['speed'][1])), QUIET, 3)
    path = [(x(i), y(v)) for i, v in enumerate(right['speed']) if i]
    d.line([(x(0), path[0][1])] + path, RED, 5, joint='curve')
    cursor = [(x(0), None)]
    for i, value in enumerate(right['steps'][1:], 1):
        xx, yy = x(i), y(value)
        d.ellipse((xx-4, yy-4, xx+4, yy+4), PAPER, QUIET, 2)
        cursor.append((xx, yy))
    return cursor


def layout(q, k, font, left, right):
    s = q['shots'][k]
    im = Image.new('RGB', CANVAS, PAPER)
    logo(im)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 1919, 7), INK)
    label(d, 162, 52, q['title'], font['title'])
    d.line((412, 29, 412, 79), RULE, 2)
    label(d, 440, 53, '山地车变速对照', font['bold'])
    label(d, 686, 55, '静音版', font['body'], QUIET)
    label(d, 1166, 55, '成片帧', font['body'], QUIET)
    label(d, 1435, 55, f"/  {q['frames']-1}", font['body'], QUIET)
    label(d, 1872, 55, f"/  {q['frames']/float(FPS):.3f} 秒", font['body'], QUIET, 'rm')
    d.line((48, 100, 1872, 100), INK, 3)
    for x, letter, heading, color in zip(PANES, 'AB', ('匀速', '变速'), (INK, RED)):
        d.polygon([(x+6, 114), (x+55, 114), (x+49, 155), (x, 155)], color)
        label(d, x+28, 133, letter, font['bold'], 'white', 'mm')
        label(d, x+74, 132, heading, font['bold'], INK if letter == 'A' else DARK_RED)
        label(d, x+213, 134, '素材帧', font['small'], QUIET)
        d.line((x+462, 119, x+462, 152), RULE, 2)
    # The six chapter widths correspond to their actual durations.
    for j, shot in enumerate(q['shots']):
        x0 = 48 + round(1824*shot['n']/q['frames'])
        x1 = 48 + round(1824*(shot['n']+shot['count'])/q['frames'])
        d.rectangle((x0, 685, x1-6, 691), RULE)
        label(d, (x0+x1)//2-3, 719, f"{j+1:02d}   {shot['name']}",
              font['medium'], DARK_RED if j == k else QUIET, 'mm')
    d.line((48, 756, 1872, 756), INK, 3)
    d.line((1174, 782, 1174, 1041), RULE, 2)
    cursor = graph(d, font, s, left, right)
    label(d, 1222, 798, '观察', font['medium'], DARK_RED)
    label(d, 1872, 798, '素材  '+s['src'], font['small'], QUIET, 'rm')
    label(d, 1222, 857, NOTES.get(s['src'], s['name']), font['head'])
    d.line((1222, 903, 1872, 903), RULE, 2)
    mid, r = s['n']+s['m'], right['r']
    label(d, 1222, 942, '共同锚点', font['body'], QUIET)
    label(d, 1398, 942, f"N{mid:03d}   /   F{s['pivot']:03d}", font['bold'])
    label(d, 1222, 1007, '动作范围', font['body'], QUIET)
    label(d, 1398, 1007, f'N{mid-r:03d} – N{mid+r:03d}', font['bold'], DARK_RED)
    label(d, 1872, 1007, '逐帧原速' if right['g'] == 100 else f"强度 {right['g']}%",
          font['medium'], DARK_RED, 'rm')
    return im, cursor


def pictures(q, a, b, font, ffmpeg):
    vf = f'scale={W}:{H}:flags=lanczos:in_color_matrix=bt709:in_range=tv:out_range=pc'
    streams = [decode(v, ffmpeg, vf, 'rgb24', W*H*3) for v in (a[0], b[0])]
    try:
        for k, s in enumerate(q['shots']):
            edits = a[1][k], b[1][k]
            template, cursor = layout(q, k, font, *edits)
            for i in range(s['count']):
                n = s['n']+i
                im = template.copy()
                d = ImageDraw.Draw(im)
                label(d, 1290, 53, f'N{n:03d}', font['head'], DARK_RED)
                label(d, 1680, 55, f'{n/float(FPS):.3f}', font['medium'], INK, 'rm')
                for x, frames, source, color in zip(PANES, edits, streams, (INK, DARK_RED)):
                    raw = next(source, None)
                    if raw is None:
                        raise ValueError(f'Missing source picture at N{n}')
                    im.paste(Image.frombytes('RGB', (W, H), raw), (x, 167))
                    label(d, x+310, 132, f"F{frames['frames'][i]:03d}", font['head'], color)
                    if i:
                        label(d, x+642, 133, f"{frames['speed'][i]:.2f}×", font['bold'], color, 'rm')
                        label(d, x+W, 134, f"步进  +{frames['steps'][i]}", font['medium'], QUIET, 'rm')
                    else:
                        label(d, x+W, 134, '本镜首帧', font['medium'], QUIET, 'rm')
                for shot in q['shots'][:k+1]:
                    start = 48 + round(1824*shot['n']/q['frames'])
                    end = 48 + round(1824*(shot['n']+shot['count'])/q['frames']) - 6
                    d.rectangle((start, 685, min(end, 48+round(1824*(n+1)/q['frames'])), 691), RED)
                cx, cy = cursor[i]
                d.line((cx, 839, cx, 1001), INK, 3)
                if cy:
                    d.ellipse((cx-8, cy-8, cx+8, cy+8), INK, PAPER, 2)
                yield im.tobytes()
        if any(next(stream, None) is not None for stream in streams):
            raise ValueError('Unexpected extra video frames')
    finally:
        for stream in streams:
            stream.close()


def build(args):
    if args.out.exists():
        raise FileExistsError(args.out)
    q = load()
    a, b = (read_edit(folder, q, args.ffprobe) for folder in (args.a, args.b))
    if any(shot['g'] != 0 or max(shot['speed'][1:])-min(shot['speed'][1:]) > 1e-6 for shot in a[1]):
        raise ValueError('Left input must be the uniform-speed edit from ramp.py render --g 0')
    frames = pictures(q, a, b, fonts(args.font), args.ffmpeg)
    encode(args.out, frames, CANVAS, None, args.ffmpeg, rgb=True, count=q['frames'], crf=16)
    probe(args.out, args.ffprobe, size=CANVAS, count=q['frames'])
    audio = subprocess.check_output([args.ffprobe, '-v', 'error', '-select_streams', 'a',
                                    '-show_entries', 'stream=index', '-of', 'csv=p=0', str(args.out)])
    if audio.strip():
        raise ValueError('Expected a silent comparison')
    print(args.out, CANVAS, q['frames'], 'frames', FPS, 'silent')


if __name__ == '__main__':
    p = cli(__doc__)
    p.add_argument('a', type=Path, help='Uniform-speed folder with film.mp4, frames.csv, choice.json')
    p.add_argument('b', type=Path, help='Variable-speed folder with film.mp4, frames.csv, choice.json')
    p.add_argument('out', type=Path, help='New silent comparison MP4')
    p.add_argument('--font', required=True, type=Path, help='Chinese sans font, e.g. NotoSansSC-VF.ttf')
    build(p.parse_args())
