"""Edit a stop-motion exposure sheet. Repeat whole pictures without frame interpolation.

python -B scripts/paper_expose.py scan shots poses.csv --prefix pose_ --hold 2
python -B scripts/paper_expose.py render shots poses.csv edition --fps 24

CSV columns: file,hold,note. Reorder the rows, duplicate an entry or use hold=0 to skip.
Use opaque 8-bit SDR JPEG/PNG files prepared for BT.709 delivery. No ICC conversion.
"""
import argparse
import csv
from fractions import Fraction
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image, ImageOps

from wing import encode, probe, save


HEAD = ['file', 'hold', 'note']
FORMATS = {'.jpg', '.jpeg', '.png'}


def cell(value):
    """Escape potentially active spreadsheet cells, including leading apostrophes."""
    if value.lstrip().startswith(('=', '+', '-', '@', "'")):
        return "'" + value
    return value


def scan(a):
    if a.hold < 1 or a.csv.suffix.lower() != '.csv':
        raise ValueError('请使用正整数 --hold 和未占用的 .csv 文件名')
    groups = {}
    for p in a.folder.iterdir():
        if not p.is_file() or p.suffix.lower() not in FORMATS:
            continue
        m = re.fullmatch(r'(.*?)([0-9]+)([^0-9]*)', p.stem)
        if m and (a.prefix is None or a.prefix == m[1]):
            groups.setdefault((m[1], m[3]), []).append((int(m[2]), p.name))
    if not groups:
        raise ValueError('未找到匹配的编号 JPEG / PNG。--prefix 为最后一组数字之前的完整文字')
    if len(groups) != 1:
        examples = ', '.join(f'{p}*{s}' for p,s in sorted(groups)[:6])
        raise ValueError(f'找到多组编号 {examples}。用 --prefix 选择一组，同前缀不同尾缀需分开存放')
    rows = []
    last = None
    for n, name in sorted(next(iter(groups.values()))):
        note = ''
        if last is not None and n == last:
            raise ValueError(f'同一编号 {n} 对应多个文件。请先确认 {rows[-1][0]} 与 {name}')
        if last is not None and n > last+1:
            note = f'前面缺号 {last+1}–{n-1}，未自动补帧'
            print(name, note, file=sys.stderr)
        rows.append((cell(name), a.hold, note))
        last = n
    with a.csv.open('x', newline='', encoding='utf-8-sig') as f:
        csv.writer(f).writerows([HEAD, *rows])
    print(f'{len(rows)} pictures, {len(rows)*a.hold} output frames. Edit {a.csv}')


def sheet(a):
    root = a.folder.resolve(strict=True)
    with a.csv.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.reader(f, strict=True)
        if next(reader, None) != HEAD:
            raise ValueError('首行应为 file,hold,note，请保存为 UTF-8 逗号分隔 CSV')
        for entry, row in enumerate(reader, 1):
            if len(row) != 3 or not re.fullmatch('[0-9]+', row[1].strip()):
                raise ValueError(f'第 {entry} 条须填三列，hold 为非负整数')
            name, value, note = row
            hold = int(value)
            if not hold:
                continue
            if name.startswith("'") and cell(name[1:]) == name:
                name = name[1:]
            file = root/name
            if (not name or any(c in name for c in '/\\:\r\n') or file.suffix.lower() not in FORMATS
                    or not file.is_file() or file.resolve().parent != root):
                raise ValueError(f'第 {entry} 条应为输入目录内的 JPEG / PNG 文件名，收到 {name!r}')
            yield entry, file, hold, note


def upright(file):
    with Image.open(file) as src:
        if (src.format not in ('JPEG','PNG') or getattr(src,'is_animated',False)
                or src.mode not in ('RGB','RGBA','P','L','LA')):
            raise ValueError(f'{file.name} 需为静态 SDR RGB 或灰度图')
        if src.format == 'PNG':
            with file.open('rb') as fp:
                if fp.read(25)[24] > 8:
                    raise ValueError(f'{file.name} 请先转换到 8 位 SDR')
        im = ImageOps.exif_transpose(src)
        if ('A' in im.getbands() or 'transparency' in im.info) and im.convert('RGBA').getchannel('A').getextrema()[0] != 255:
            raise ValueError(f'{file.name} 含透明像素，请先按所需底色合成')
        return im.convert('RGB')


def render(a):
    if a.out.exists():
        raise ValueError('输出目录已存在，请换一个新目录名')
    entries = list(sheet(a))
    count = sum(row[2] for row in entries)
    if not count:
        raise ValueError('至少一项的 hold 应大于零')
    fps = Fraction(a.fps)
    if fps <= 0:
        raise ValueError('帧率必须为正数，例如 24 或 24000/1001')
    w,h = a.size if a.size else upright(entries[0][1]).size
    if min(w,h) < 2 or w%2 or h%2:
        raise ValueError('yuv420p 需要偶数宽高，可指定相同比例的 --size 宽 高')
    size = (w,h)

    def frames(log):
        n = 0
        for entry,file,hold,note in entries:
            im = upright(file)
            if im.size != size:
                if not a.size or im.width*h != im.height*w:
                    raise ValueError(f'{file.name} 转正后为 {im.width}×{im.height}，目标为 {w}×{h}。'
                                     '默认尺寸须一致，指定 --size 也须保持宽高比')
                im = im.resize(size, Image.Resampling.LANCZOS)
            pixels = im.tobytes()
            for offset in range(hold):
                log.writerow([n, f'{float(n/fps):.9f}', cell(file.name), entry, offset, hold, cell(note)])
                yield pixels
                n += 1

    a.out.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=a.out.parent) as temp:
        stage = Path(temp)
        target = stage/'film.mp4'
        with (stage/'frames.csv').open('x', encoding='utf-8-sig', newline='') as fp:
            log = csv.writer(fp)
            log.writerow(['N','time_s','file','entry','offset','hold','note'])
            encode(target, frames(log), size, None, a.ffmpeg, rgb=True, fps=fps, count=count)
        probe(target, a.ffprobe, size, count, fps)
        cues = []
        n = 0
        for entry,file,hold,_ in entries:
            cues.append(dict(first=n+1, last=n+hold, entry=entry, file=file.name))
            n += hold
        save(stage/'timeline.json', dict(width=w, height=h, frames=count, cues=cues,
            fps=f'{fps.numerator}/{fps.denominator}', impacts=[], cuts=[]))
        a.out.mkdir()
        for file in stage.iterdir():
            file.replace(a.out/file.name)
    print(f'{w}x{h}, {count} frames at {fps} fps, {float(count/fps):.6f} s, silent. {a.out}')


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    modes = cli.add_subparsers(dest='action', required=True)
    scan_cmd = modes.add_parser('scan', help='Write a new UTF-8 CSV ordered by the last numeric group')
    scan_cmd.add_argument('folder', type=Path)
    scan_cmd.add_argument('csv', type=Path)
    scan_cmd.add_argument('--prefix', help='Exact text before the last number, e.g. pose_')
    scan_cmd.add_argument('--hold', type=int, default=2, help='Frames per pose, default 2')
    run = modes.add_parser('render', help='Render a silent H.264 MP4 in sheet order')
    run.add_argument('folder', type=Path)
    run.add_argument('csv', type=Path)
    run.add_argument('out', type=Path, help='New directory')
    run.add_argument('--fps', default='24', help='Constant output frame rate, default 24')
    run.add_argument('--size', nargs=2, type=int, metavar=('WIDTH','HEIGHT'), help='Resize only at matching aspect')
    run.add_argument('--ffmpeg', default='ffmpeg')
    run.add_argument('--ffprobe', default='ffprobe')
    a = cli.parse_args()
    try:
        (scan if a.action == 'scan' else render)(a)
    except (ValueError, OSError, ZeroDivisionError, IndexError, csv.Error, Image.DecompressionBombError,
            subprocess.CalledProcessError) as exc:
        cli.error(str(exc))


if __name__ == '__main__':
    main()
