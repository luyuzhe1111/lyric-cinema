"""Retime one short progressive CFR BT.709 clip. Zero-based frames, inclusive bounds, silent output."""
import csv
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import subprocess

from ramp import continuous, maps_for, preset
from wing import cli, decode, encode, probe


def inspect(path, ffprobe):
    # Verify presentation order on decoded pictures, including files with B frames.
    fields = ('width', 'height', 'pix_fmt', 'sample_aspect_ratio', 'color_range',
              'color_space', 'color_transfer', 'color_primaries')
    fmt = ','.join(fields)
    entries = (f'stream={fmt},field_order,time_base:stream_side_data=side_data_type,rotation:'
               f'frame={fmt},pts,duration,interlaced_frame')
    info = json.loads(subprocess.check_output([
        ffprobe, '-v', 'error', '-select_streams', 'v', '-show_entries', entries, '-of', 'json', str(path)]))
    frames = info.get('frames', [])
    if len(info.get('streams', [])) != 1 or len(frames) < 3:
        raise ValueError('Use a single video stream with at least three frames')
    stream = info['streams'][0]
    if (stream.get('field_order') != 'progressive' or any(
            item.get('side_data_type') == 'Display Matrix' or item.get('rotation', 0)
            for item in stream.get('side_data_list', []))):
        raise ValueError('Use progressive video with no display rotation or transform')
    w, h = stream['width'], stream['height']
    expected = (w, h, 'yuv420p', '1:1', 'tv', 'bt709', 'bt709', 'bt709')
    if w % 2 or h % 2 or tuple(stream.get(k) for k in fields) != expected:
        raise ValueError('Use even dimensions, square pixels and explicitly tagged limited BT.709 yuv420p')
    if any(f.get('interlaced_frame') or tuple(f.get(k, stream[k]) for k in fields) != expected for f in frames):
        raise ValueError('Input field order, size or picture format changes within the clip')
    if any('pts' not in f for f in frames):
        raise ValueError('Missing frame timestamps')
    first = frames[0]['pts']
    delta = frames[1]['pts'] - first
    if delta <= 0 or any(f['pts'] != first+i*delta or f.get('duration', delta) != delta
                         for i, f in enumerate(frames)):
        raise ValueError('Use CFR video with exactly uniform presentation timestamps and durations')
    return (w, h), len(frames), 1 / (Fraction(stream['time_base']) * delta)


def source_id(path, a):
    # Bind a browser choice to the original bytes and both frame domains.
    # Keep the file path private and leave r/g adjustable across renders.
    key = (a.first, a.last, a.pivot, a.count, a.m)
    digest = hashlib.sha256(json.dumps(key).encode('ascii'))
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            digest.update(chunk)
    return digest.hexdigest()[:16]


def desk(path, out, q, vf, ffmpeg):
    from ramp import write_desk
    w, h = q['width'], q['height']
    scale = min(640/w, 360/h)
    pw, ph = max(1, round(w*scale)), max(1, round(h*scale))
    filters = (f'{vf},scale={pw}:{ph}:flags=lanczos:in_color_matrix=bt709:in_range=tv:out_range=pc,'
               'format=bgr24,pad=640:360:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1')
    write_desk(out, q, decode(path, ffmpeg, filters, 'bgr24', 640*360*3))


def run(a):
    path, out = a.video.absolute(), a.out.absolute()
    if not path.is_file():
        raise ValueError('Expected a local video file')
    if out.exists():
        raise ValueError('Choose a new output directory')
    right = a.count-1-a.m
    if not (0 <= a.first < a.pivot < a.last and 0 < a.m <= a.pivot-a.first and 0 < right <= a.last-a.pivot):
        raise ValueError('Use an interior pivot and m with enough distinct source frames on both sides')
    choice = getattr(a, 'choice', None)
    preview = getattr(a, 'desk', False)
    if not choice and not (0 <= a.r < min(a.m, right) and 0 <= a.g <= 100):
        raise ValueError('Require 0 <= r < min(m, count-1-m) and 0 <= g <= 100')
    encoders = subprocess.check_output([a.ffmpeg, '-v', 'error', '-encoders'])
    if b'libx264' not in encoders.split():
        raise ValueError('Use --ffmpeg to select a build with the libx264 encoder')
    size, total, fps = inspect(path, a.ffprobe)
    if a.last >= total:
        raise ValueError(f'Last frame must be at most {total-1}')
    src = source_id(path, a) if choice or preview else 'input'
    shot = dict(src=src, name='动作特写', tip='先看动作锚点，再逐帧比较它前后两侧的步进。',
                n=0, base=0, f=a.first, last=a.last, full=total, count=a.count, pivot=a.pivot,
                m=a.m, r=a.r, g=a.g, rmax=min(a.m, right)-1)
    q = dict(own=True, title='动作变速', width=size[0], height=size[1], fps=str(fps),
             frames=a.count, base_frames=a.last-a.first+1, shots=[shot])
    pick = json.loads(choice.read_text('utf-8-sig')) if choice else preset(q, a.g)
    if choice and isinstance(pick, dict):
        rows = pick.get('shots')
        if isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict) and rows[0].get('src') != src:
            raise ValueError('This choice requires the same file, first, last, pivot, count and m')
    seq, = maps_for(q, pick)
    shot.update(r=pick['shots'][0]['r'], g=pick['shots'][0]['g'])
    want = set(seq)
    vf = f'trim=start_frame={a.first}:end_frame={a.last+1}'
    source = decode(path, a.ffmpeg, vf, size=size[0]*size[1]*3//2)
    frames = (raw for f, raw in enumerate(source, a.first) if f in want)
    out.mkdir(parents=True, exist_ok=False)
    if preview:
        desk(path, out / 'index.html', q, vf, a.ffmpeg)
    target = out / 'film.mp4'
    encode(target, frames, size, None, a.ffmpeg, fps=fps, count=a.count)
    probe(target, a.ffprobe, size, a.count, fps)
    with (out / 'frames.csv').open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['N', 'F', 'step', 'smooth_step', 'anchor', 'seconds', 'source_seconds', 'fps'])
        previous = None
        for n, f in enumerate(seq):
            distance = continuous(shot, n, shot['r'], shot['g'])
            writer.writerow([n, f, f-seq[n-1] if n else '', round(abs(distance-previous), 5) if n else '',
                             int(n == a.m), round(n/float(fps), 6), round(f/float(fps), 6), str(fps)])
            previous = distance
    print(target, size, str(fps), 'fps,', a.count, 'frames, silent,', f'N{a.m} = F{a.pivot}')


if __name__ == '__main__':
    p = cli(__doc__)
    p.add_argument('video', type=Path)
    p.add_argument('out', type=Path, help='New directory for film.mp4 and frames.csv')
    p.add_argument('--first', type=int, required=True, help='First source frame')
    p.add_argument('--last', type=int, required=True, help='Last source frame, inclusive')
    p.add_argument('--pivot', type=int, required=True, help='Source action frame')
    p.add_argument('--count', type=int, required=True, help='Output frame count')
    p.add_argument('--m', type=int, required=True, help='Output index of the action frame')
    p.add_argument('--r', type=int, required=True, help='Radius in output frames')
    p.add_argument('--g', type=int, default=100, help='Curve strength 0 to 100 (default 100)')
    p.add_argument('--desk', action='store_true', help='Also write index.html with embedded comparison previews')
    p.add_argument('--choice', type=Path, help='Override r and g with JSON exported from this clip and frame range')
    try:
        run(p.parse_args())
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        p.error(str(exc))
