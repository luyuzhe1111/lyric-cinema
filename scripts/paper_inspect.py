"""Read-only check of numbered stop-motion stills, before repeating poses for playback.

python -B scripts/paper_inspect.py shots report --prefix pose_ --roi 32 32 160 100
The ROI is in upright image pixels. Choose a unique, fixed, matte, textured patch.
Without --roi the tool only checks numbering, decoding, size and exact repeats.
"""
import argparse
from collections import Counter
import csv
import hashlib
from pathlib import Path
import re

import cv2
import numpy as np
from PIL import Image, ImageOps


CODES = {
    'gap': '前面有缺号',
    'collision': '同一编号有多个文件',
    'repeat': '解码像素与较早一张完全相同',
    'unreadable': '读图失败或格式不支持',
    'size': '尺寸和首张不同',
    'no_anchor': '首张无法作为参考',
    'flat': '参考框图案太淡',
    'edge': '参考框贴边，无法向四周搜索，请框选画面内部',
    'weak': '框内匹配可信度低',
    'ambiguous': '有多个相似位置',
    'limit': '到达搜索边界',
    'shift': '参考框相对首张偏移',
    'uneven': '框内亮度变化不一致',
    'light': '参考框相对首张变亮或变暗',
    'pulse': '与相邻两张相比出现单张亮度突变',
}


def select(folder, prefix):
    groups = {}
    for p in folder.iterdir():
        if p.is_file() and p.suffix.lower() in {'.png', '.jpg', '.jpeg'}:
            m = re.fullmatch(r'(.*?)([0-9]+)', p.stem)
            if m:
                groups.setdefault(m[1], []).append((int(m[2]), p))
    if prefix is None:
        if len(groups) != 1:
            raise ValueError('需有一组结尾带编号的图片。多组时用 --prefix 指定前缀。')
        prefix = next(iter(groups))
    if prefix not in groups:
        raise ValueError('没有找到匹配的文件。前缀为末尾数字之前的完整文字，区分大小写。')
    return sorted(groups[prefix], key=lambda pair: (pair[0], pair[1].name))


def read(path):
    with Image.open(path) as im:
        # Avoid claiming equality after truncating high-bit-depth PNGs to 8 bits.
        if im.format == 'PNG':
            with path.open('rb') as src:
                if src.read(25)[24] > 8:
                    raise ValueError('16-bit PNG')
        if im.format not in {'JPEG','PNG'} or getattr(im,'is_animated',False) or im.mode == 'CMYK':
            raise ValueError('Unsupported format')
        pixels = np.asarray(ImageOps.exif_transpose(im).convert('RGBA'))
    key = (pixels.shape, hashlib.sha256(pixels).digest())
    return pixels, key


def measure(pixels, patch, xy, radius, row):
    """Integer translation by normalized correlation. Do not estimate exposure on weak matches."""
    x,y = xy
    h,w = patch.shape
    height,width = pixels.shape[:2]
    a,b = max(0,x-radius), max(0,y-radius)
    data = pixels[b:y+h+radius,a:x+w+radius]
    gray = cv2.cvtColor(data,cv2.COLOR_RGBA2GRAY)
    if patch.std() < 5 or gray.std() < 3:
        return 'flat'
    if min(x,y,width-x-w,height-y-h) < 1:
        return 'edge'
    scores = cv2.matchTemplate(gray,patch,cv2.TM_CCOEFF_NORMED)
    _,peak,_,(u,v) = cv2.minMaxLoc(scores)
    row['correlation'] = round(peak,4)
    if peak < .90:
        return 'weak'
    scores[max(0,v-3):v+4,max(0,u-3):u+4] = -1
    if scores.max() > peak-.04:
        return 'ambiguous'
    dx,dy = u+a-x, v+b-y
    if max(abs(dx),abs(dy)) == radius:
        return 'limit'
    if (dx and (u+a == 0 or u+a+w == width)) or (dy and (v+b == 0 or v+b+h == height)):
        return 'limit'
    row.update(dx_px=dx,dy_px=dy)
    delta = gray[v:v+h,u:u+w].astype(np.int16) - patch
    med = float(np.median(delta))
    row['mad'] = float(np.median(np.abs(delta-med)))
    if row['mad'] > 6:
        return 'uneven'
    row['delta_gray'] = med


def audit(opts):
    files = select(opts.folder,opts.prefix)
    counts = Counter(i for i,_ in files)
    seen = {}
    rows = []
    shape = patch = None
    for j,(number,path) in enumerate(files):
        flags = []
        # A spreadsheet should treat camera filenames as text, even if renamed.
        name = path.name
        if name.lstrip().startswith(('=', '+', '-', '@')):
            name = "'" + name
        row = dict(number=number,file=name,flags=flags)
        rows.append(row)
        if j and number > files[j-1][0]+1:
            flags.append('gap')
            row.update(missing_from=files[j-1][0]+1,missing_to=number-1)
        if counts[number]>1:
            flags.append('collision')
        try:
            image,key = read(path)
        except (OSError,ValueError,IndexError,Image.DecompressionBombError):
            flags.append('unreadable')
            continue
        if key in seen:
            flags.append('repeat')
            row['same_as'] = seen[key]
        else:
            seen[key] = name
        if j == 0:
            shape = image.shape
        row.update(width=image.shape[1],height=image.shape[0])
        if shape is None:
            flags.append('no_anchor')
        elif shape != image.shape:
            flags.append('size')
        elif opts.roi:
            x,y,w,h = opts.roi
            if j == 0:
                if x+w > shape[1] or y+h > shape[0]:
                    raise ValueError('参考框超出首张图的范围，请核对转正后的坐标。')
                patch = cv2.cvtColor(image[y:y+h,x:x+w],cv2.COLOR_RGBA2GRAY)
            status = measure(image,patch,(x,y),opts.search,row)
            if status:
                flags.append(status)
            if np.hypot(row.get('dx_px',0),row.get('dy_px',0)) >= opts.motion:
                flags.append('shift')
            if abs(row.get('delta_gray',0)) >= opts.light:
                flags.append('light')
    for before,cur,after in zip(rows,rows[1:],rows[2:]):
        triple = (before,cur,after)
        if [a['number'] for a in triple] != list(range(cur['number']-1,cur['number']+2)):
            continue
        if any('delta_gray' not in a or counts[a['number']] > 1 for a in triple):
            continue
        a,b,c = [row['delta_gray'] for row in triple]
        if abs(a-c) <= opts.light/2 and min(abs(a-b),abs(b-c)) >= opts.light:
            cur['flags'].append('pulse')
    return rows


def write(opts, rows):
    cols = ('number','file','width','height','missing_from','missing_to','same_as',
            'dx_px','dy_px','delta_gray','mad','correlation','flags')
    opts.out.mkdir(parents=True,exist_ok=False)
    with (opts.out/'frames.csv').open('x',encoding='utf-8-sig',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=cols)
        writer.writeheader()
        for row in rows:
            writer.writerow({**row,'flags':'|'.join(row['flags'])})
    missing = sum(row['missing_to']-row['missing_from']+1 for row in rows if 'gap' in row['flags'])
    summary = [
        f'文件 {len(rows)} 张，编号 {rows[0]["number"]} 至 {rows[-1]["number"]}，区间内缺 {missing} 号。',
        '只检查选中的编号组。没有检测首尾范围之外的缺号。重复以转正后 8 位 RGBA 像素为准。',
        '位移与亮度参考首张。正值分别向右、向下、变亮。空白表示没有测得。'
    ]
    if opts.roi:
        summary.extend([
            f'参考框 x y w h 为 {opts.roi}，搜索半径 {opts.search} px。位移阈值 {opts.motion} px，亮度阈值 {opts.light} 级。',
            f'测得位移 {sum("dx_px" in r for r in rows)} 张，测得亮度差 {sum("delta_gray" in r for r in rows)} 张。',
            '仅估计整数平移和对齐后灰度差的中位数。运动物体、阴影、变焦和主动运镜都可能触发异常。'
        ])
    else:
        summary.append('未选 --roi，未检测位移和亮度。')
    summary.append('以下列出每类涉及的前 12 个文件编号。完整明细见 frames.csv。')
    for code,description in CODES.items():
        ids = [str(r['number']) for r in rows if code in r['flags']]
        if ids:
            summary.append(f'{code}  {description}  ·  {len(ids)} 张  ·  ' + ', '.join(ids[:12]))
    summary.append('请回看原片，分辨主动停格和误拍。没有改动原图。')
    (opts.out/'summary.txt').write_text('\n'.join(summary)+'\n',encoding='utf-8-sig')
    print(f"{len(rows)} images, {missing} missing numbers, {sum(bool(r['flags']) for r in rows)} rows to review.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path,help='Folder containing a numbered JPEG or PNG sequence')
    p.add_argument('out',type=Path,help='New output directory')
    p.add_argument('--prefix',help='Exact text before trailing digits, e.g. pose_')
    p.add_argument('--roi',nargs=4,type=int,metavar=('X','Y','W','H'),help='Upright first-frame coordinates')
    p.add_argument('--search',type=int,default=24,help='Search radius, pixels')
    p.add_argument('--motion',type=float,default=2,help='Report translations from this magnitude, pixels')
    p.add_argument('--light',type=float,default=8,help='Report absolute gray deltas from this level (0-255)')
    opts=p.parse_args()
    if opts.roi and (min(opts.roi[:2])<0 or min(opts.roi[2:])<16):
        p.error('Use non-negative X Y, W and H >= 16')
    if not 4 <= opts.search or not 0 < opts.motion < opts.search or not 0 < opts.light <= 255:
        p.error('Require search >= 4, 0 < motion < search, 0 < light <= 255')
    try:
        if opts.out.exists():
            p.error('Choose a new output directory')
        write(opts,audit(opts))
    except (ValueError,OSError,cv2.error) as e:
        p.error(str(e))


if __name__ == '__main__':
    main()
