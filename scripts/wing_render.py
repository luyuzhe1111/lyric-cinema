"""Render a portrait composition or a timed three-up comparison. Keep the landscape master's encoded audio."""
import csv
import json
import math
from pathlib import Path

import cv2
import numpy as np

from wing import PIXELS, WIDTH, HEIGHT, cli, load, probe, decode, encode, save, timeline
from wing_track import MODES, read, stats


def choice(data, mode):
    return dict(version=1, mode=mode, sources=[s['src'] for s in data['shots']],
                frames=len(data['frames']), x=[f[mode] for f in data['frames']])


def validate(data, selected):
    if not isinstance(selected, dict) or set(selected) != {'version', 'mode', 'sources', 'frames', 'x'}:
        raise ValueError('Use the decision downloaded from the Wing desk')
    if (selected['version'] != 1 or selected['sources'] != [s['src'] for s in data['shots']]
            or selected['frames'] != len(data['frames']) or selected['mode'] not in (*MODES, 'manual')):
        raise ValueError('Decision belongs to a different edit')
    xs = selected['x']
    if (not isinstance(xs, list) or len(xs) != len(data['frames']) or
            any(type(x) not in (float, int) or not math.isfinite(x) or not 0 <= x <= data['w']-data['cw'] for x in xs)):
        raise ValueError('Expected one finite horizontal position per frame inside the master')
    if selected['mode'] in MODES:
        ref = choice(data, selected['mode'])['x']
        if max(abs(b-c) for b, c in zip(xs, ref)) > .001:
            raise ValueError('Preset positions changed. Choose manual for custom positions')
    return stats(data, xs)


def plane(a, x, y, width, height, scale, chroma=False):
    # The first chroma sample is co-sited on the left and vertically centered between two luma rows.
    left = x / 2 + .25 * (1 / scale - 1) if chroma else x + .5 * (1 / scale - 1)
    top = (y / 2 if chroma else y) + .5 * (1 / scale - 1)
    inverse = np.array([[1 / scale, 0, left], [0, 1 / scale, top]], dtype=float)
    return cv2.warpAffine(a, inverse, (width, height), flags=cv2.WARP_INVERSE_MAP | cv2.INTER_CUBIC,
                          borderMode=cv2.BORDER_REPLICATE)


def portrait(raw, x, y, cw, source=(WIDTH, HEIGHT), size=(720, 1280)):
    w, h = source
    ow, oh = size
    scale = ow / cw
    data = np.frombuffer(raw, np.uint8)
    luminance = data[:w*h].reshape(h, w)
    dst = plane(luminance, x, y, ow, oh, scale)
    out = bytearray(dst.clip(16, 235).tobytes())
    for c in data[w*h:].reshape(2, h//2, w//2):
        result = plane(c, x, y, ow//2, oh//2, scale, True)
        out.extend(result.clip(16, 240).tobytes())
    return out


def render(a, data, selected):
    metrics = validate(data, selected)
    mode = selected['mode']
    a.out.mkdir(parents=True, exist_ok=False)
    q = load()
    save(a.out / 'decision.json', selected)
    save(a.out / 'metrics.json', metrics)
    save(a.out / 'portrait.json', timeline(q, q['output'], mode))
    with (a.out / 'crop.csv').open('x', newline='', encoding='utf-8-sig') as file:
        writer = csv.writer(file)
        writer.writerow(['N', 'source', 'F', 'x', 'y', 'width', 'height', 'gap_left', 'gap_right'])
        for n, (row, x) in enumerate(zip(data['frames'], selected['x'])):
            l, _, r, _ = row['box']
            writer.writerow([n, data['shots'][row['shot']]['src'], row['f'], x, data['y'], data['cw'],
                             data['ch'], round(l-x, 3), round(x+data['cw']-r, 3)])
    frames = (portrait(buf, x, data['y'], data['cw'])
              for buf, x in zip(decode(a.master, a.ffmpeg), selected['x'], strict=True))
    target = a.out / 'portrait.mp4'
    encode(target, frames, tuple(q['output']), a.master, a.ffmpeg)
    probe(target, a.ffprobe, tuple(q['output']))
    print(mode, 'reference rectangle outside on', sum(r['outside'] for r in metrics), 'frames', target)


def panels(a, data):
    from PIL import Image, ImageDraw, ImageFont
    def face(px, weight=500, font=None):
        ft = ImageFont.truetype(str(font or a.font), px)
        try:
            axes = ft.get_variation_axes()
        except (AttributeError, OSError):
            axes = []
        if len(axes) == 1 and axes[0]['minimum'] <= weight <= axes[0]['maximum']:
            ft.set_variation_by_axes([weight])
        return ft
    title = face(51, 790, a.serif)
    body, note, num = face(29, 730), face(23), face(23, 620)
    ink, teal, rust, pale = '#163238', '#145456', '#ac471b', '#c9d3cb'
    plate = Image.new('RGB', (1440, 1080), '#f7f7f1')
    d = ImageDraw.Draw(plate)
    def label(x, y, text, font, color=ink, anchor='lm'):
        d.text((x, y), text, fill=color, font=font, anchor=anchor)
    d.rectangle((0, 0, 1439, 8), fill=ink)
    label(76, 68, '借一阵风', title, teal)
    label(347, 73, '同一段飞鸟，三种竖屏构图', body)
    d.line((74, 120, 1366, 120), fill=ink, width=2)
    positions = [74, 513, 952]
    for j, (x, text) in enumerate(zip(positions, ['固定居中', '机械追中', '留白跟随'])):
        label(x, 161, '0'+str(j+1), num, rust)
        label(x+48, 159, text, body, teal)
        d.line((x, 949, x+413, 949), fill=pale, width=4)
    label(74, 1045, '两侧余量取较小值，按横幅像素计算。负值表示参考框被裁。', note)
    label(1366, 1045, 'Mixkit     2560   /   1706   /   51490', note, teal, 'rm')
    raw = decode(a.master, a.ffmpeg, 'scale=in_color_matrix=bt709:in_range=tv:out_range=pc',
                 'rgb24', PIXELS*3)
    for n, (r, buf) in enumerate(zip(data['frames'], raw, strict=True)):
        src = np.frombuffer(buf, np.uint8).reshape(HEIGHT, WIDTH, 3)
        shot = data['shots'][r['shot']]
        im = plate.copy()
        d = ImageDraw.Draw(im)
        label(1366, 73, f"{shot['name']}      N{n:03d}    /    F{r['f']:03d}", body, teal, 'rm')
        for x, mode in zip(positions, MODES):
            left = r[mode]
            small = plane(src, left, data['y'], 414, 736, 414/data['cw'])
            im.paste(Image.fromarray(small), (x, 193))
            gap = min(r['box'][0]-left, left+data['cw']-r['box'][2])
            color = rust if gap < 0 else teal
            text = f'余量 {gap:+.1f}'
            label(x+414, 161, text, num, color, 'rm')
            d.line((x, 949, x+round(413*(n-shot['n']+1)/shot['count']), 949), fill=color, width=4)
        label(74, 991, shot['tip'], body, ink)
        yield im.tobytes()


def run(a):
    probe(a.master, a.ffprobe)
    data = read(a.master, a.schedule)
    if a.compare:
        if not a.font:
            raise ValueError('Please supply a Chinese font for the comparison')
        a.out.mkdir(parents=True, exist_ok=False)
        size = 1440, 1080
        dest = a.out / 'compare.mp4'
        encode(dest, panels(a, data), size, a.master, a.ffmpeg, rgb=True)
        probe(dest, a.ffprobe, size)
        save(a.out / 'compare.json', timeline(load(), size, 'compare'))
        print(dest)
    else:
        selected = json.loads(a.choice.read_text('utf-8-sig')) if a.choice else choice(data, a.mode or 'follow')
        render(a, data, selected)


if __name__ == '__main__':
    parser = cli(__doc__)
    parser.add_argument('master', type=Path)
    parser.add_argument('schedule', type=Path, help='track.json')
    parser.add_argument('out', type=Path, help='New folder')
    sel = parser.add_mutually_exclusive_group()
    sel.add_argument('--mode', choices=MODES)
    sel.add_argument('--choice', type=Path, help='Decision exported by the desk')
    sel.add_argument('--compare', action='store_true')
    parser.add_argument('--font')
    parser.add_argument('--serif')
    run(parser.parse_args())
