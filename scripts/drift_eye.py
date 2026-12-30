"""Compare two crops of NOAA GOES-16 imagery of Dorian, 1 September 2019.

Source, caption and reuse terms (credit NOAA)
https://www.nesdis.noaa.gov/news/2019-look-the-best-images-above
https://www.nesdis.noaa.gov/s3/migrated/dorian_eye_nologo.gif
"""
import csv
import hashlib
import math
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageSequence

from wing import cli, encode, probe


SHA256 = 'd636a05903e7e568712a5c4523c9fe5b2bf6a2530da7087251eb056bce227ef6'
FPS, COUNT = 25, 200
SIZE = 1920, 1080
W, H, X, Y = 448, 288, 120, 120
COAST = 175, 265
LEFT, RIGHT, TOP = 48, 976, 224
BG, INK, PALE, RULE = '#081622', '#f4f1df', '#aec5ce', '#385365'
SEA, SUN = '#65ebd5', '#ffbf55'
LEVELS = (50, 65, 80)


def measure(path):
    """Estimate a display reference in the dark eye area. This has no geodetic meaning."""
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Use the matching NOAA dorian_eye_nologo.gif dated 2019-09-01')
    rows, elapsed = [], 0
    with Image.open(path) as source:
        if source.size != (573, 455) or source.n_frames != COUNT:
            raise ValueError('Unexpected image size or count')
        for i, frame in enumerate(ImageSequence.Iterator(source)):
            a = np.asarray(frame.convert('L'))
            duration = frame.info['duration']
            coast = int(a[COAST[1], COAST[0]])
            if duration != (1000 if i == COUNT-1 else 40) or coast < 230:
                raise ValueError(f'Unexpected timing or missing coastline at frame {i}')
            row = dict(F=i, candidate=int(i in (0, 100, 199)), gif_ms=elapsed, gif_delay_ms=duration,
                       movie_ms=i*1000//FPS, coast_x=COAST[0], coast_y=COAST[1], coast_luma=coast,
                       mean_luma=float(a.mean()))
            for threshold in LEVELS:
                y, x = np.nonzero(a[215:330, 180:435] < threshold)
                if not x.size:
                    raise ValueError('No dark pixels in the eye window')
                row[f'n{threshold}'] = x.size
                row[f'x{threshold}'] = 180 + float(x.mean())
                row[f'y{threshold}'] = 215 + float(y.mean())
            rows.append(row)
            elapsed += duration
    # Follow only the horizontal trend. Applying the raw centroid each frame would add jitter.
    shift = rows[-1]['x65'] - rows[0]['x65']
    for row in rows:
        x = X + shift*row['F']/(COUNT-1)
        row.update(fixed_left=X, moving_left=x, top=Y, width=W, height=H,
                   coast_fixed=COAST[0]-X, eye_fixed=row['x65']-X,
                   coast_moving=COAST[0]-x, eye_moving=row['x65']-x)
        for left in (X, x):
            if not (0 <= left <= 573-W and 0 <= Y <= 455-H
                    and left < COAST[0] < row['x65'] < left+W
                    and Y < COAST[1] < Y+H and Y < row['y65'] < Y+H):
                raise ValueError('Reference outside crop')
    return rows


def faces(path):
    def make(px, weight):
        f = ImageFont.truetype(str(path), px)
        try:
            axes = f.get_variation_axes()
        except (AttributeError, OSError):
            axes = []
        if len(axes) == 1 and axes[0]['minimum'] <= weight <= axes[0]['maximum']:
            f.set_variation_by_axes([weight])
        return f
    return [make(s, w) for s, w in [(56, 850), (35, 750), (30, 650), (26, 500), (23, 550)]]


def mark(d, x, y, color, r=11):
    # Distinguish the two points by shape as well as hue.
    if color == SEA:
        d.polygon([(x-r-3, y), (x, y+r+3), (x+r+3, y), (x, y-r-3)], BG)
        d.polygon([(x-r, y), (x, y+r), (x+r, y), (x, y-r)], color)
    else:
        d.ellipse((x-r-2, y-r-2, x+r+2, y+r+2), BG)
        d.ellipse((x-r+1, y-r+1, x+r-1, y+r-1), color)


def emblem(canvas):
    art = Image.new('RGB', (360, 360), BG)
    d = ImageDraw.Draw(art)
    for j in range(3):
        path = []
        for i in range(101):
            t = i/100
            a = .55 + j*2*math.pi/3 + 2.6*t
            r = 46 + 123*t*t
            path.append((180+r*math.cos(a), 180-r*math.sin(a)))
        d.line(path, SEA, 16, joint='curve')
    d.ellipse((160, 160, 200, 200), SUN)
    canvas.paste(art.resize((90, 90), Image.Resampling.LANCZOS), (48, 25))


def poster(font):
    im = Image.new('RGB', SIZE, BG)
    d = ImageDraw.Draw(im)
    emblem(im)
    d.text((162, 66), '风眼在移，还是镜头在移？', INK, font[0], anchor='lm')
    d.text((884, 49), '飓风多里安    /    巴哈马 · 大阿巴科岛附近', INK, font[3], anchor='lm')
    d.text((884, 92), '2019.09.01     ·     卫星影像  NOAA / GOES-16', PALE, font[4], anchor='lm')
    d.text((1872, 66), '/  199', PALE, font[2], anchor='rm')
    d.line((48, 134, 1872, 134), RULE, 3)
    for x, color, tag, name, note in [
            (LEFT, SEA, 'A', '固定取景', '看暗区逐渐靠近岛线'),
            (RIGHT, SUN, 'B', '跟随取景', '裁切框匀速向左移动')]:
        d.rectangle((x, 166, x+42, 207), color)
        d.text((x+21, 185), tag, BG, font[2], anchor='mm')
        d.text((x+62, 185), name, INK, font[1], anchor='lm')
        d.text((x+2*W, 185), note, PALE, font[3], anchor='rm')
        d.line((x, 836, x+2*W, 836), RULE, 3)
        for j in range(29):
            d.line((x+32*j, 836, x+32*j, 836+(13 if j%4 == 0 else 7)), RULE, 2)
        d.text((x, 878), '0', PALE, font[4], anchor='lm')
        d.text((x+2*W, 878), '448 px', PALE, font[4], anchor='rm')
    d.line((48, 925, 1872, 925), RULE, 2)
    for x, c, t in [(62, SEA, '岛线参照'), (286, SUN, '暗区重心')]:
        mark(d, x, 985, c)
        d.text((x+30, 984), t, c, font[2], anchor='lm')
    d.text((48, 1037), '刻度为框内横坐标，单位为原图像素。', PALE, font[3], anchor='lm')
    d.text((1872, 984), '暗区重心随明暗变化，仅用于取景。', INK, font[2], anchor='rm')
    d.text((1872, 1037), '判断实际移动需查气象路径记录。', PALE, font[3], anchor='rm')
    return im


def render(template, frame, row, font):
    im = template.copy()
    d = ImageDraw.Draw(im)
    d.text((1760, 65), f"F {row['F']:03d}", SEA, font[1], anchor='rm')
    d.line((48, 134, 48+round(1824*(row['F']+1)/COUNT), 134), SEA, 3)
    for x, left in [(LEFT, row['fixed_left']), (RIGHT, row['moving_left'])]:
        box = (left, Y, left+W, Y+H)
        crop = frame.resize((2*W, 2*H), Image.Resampling.LANCZOS, box=box)
        im.paste(crop, (x, TOP))
        for u, v, c in [(*COAST, SEA), (row['x65'], row['y65'], SUN)]:
            sx, sy = x+round(2*(u-left)+.5), TOP+round(2*(v-Y)+.5)
            mark(d, sx, sy, c, 9)
            d.line((sx, 809, sx, 836), c, 3)
            mark(d, sx, 836, c, 9)
            d.text((sx, 878), f'{u-left:.1f}', c, font[2], anchor='mm')
    return im


def pictures(path, rows, font):
    template = poster(font)
    with Image.open(path) as source:
        for frame, row in zip(ImageSequence.Iterator(source), rows, strict=True):
            yield render(template, frame.convert('RGB'), row, font).tobytes()


def run(args):
    if args.out.exists():
        raise FileExistsError('Choose a new output directory')
    rows, font = measure(args.gif), faces(args.font)
    args.out.mkdir(parents=True)
    film = args.out/'compare.mp4'
    encode(film, pictures(args.gif, rows, font), SIZE, None, args.ffmpeg, rgb=True, crf=15, fps=FPS, count=COUNT)
    probe(film, args.ffprobe, size=SIZE, count=COUNT, fps=FPS)
    if subprocess.check_output([args.ffprobe, '-v', 'error', '-select_streams', 'a', '-show_entries',
                                'stream=index', '-of', 'csv=p=0', str(film)]).strip():
        raise ValueError('Unexpected audio')
    with (args.out/'frames.csv').open('x', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        for row in rows:
            writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})
    print(film, COUNT, 'frames at', FPS, 'fps, silent')


if __name__ == '__main__':
    p = cli(__doc__)
    p.add_argument('gif', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--font', required=True, type=Path, help='Chinese font such as NotoSansSC-VF.ttf')
    run(p.parse_args())
