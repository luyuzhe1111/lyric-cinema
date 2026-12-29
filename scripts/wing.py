"""Cut the three source clips, grade in limited BT.709, add a designed ambience and save a landscape master."""
import argparse
import csv
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import subprocess
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FPS = Fraction(24000, 1001)
WIDTH, HEIGHT, COUNT = 1280, 720, 480
SAMPLES = int(48000 / FPS)
PIXELS = WIDTH * HEIGHT
SIZE = PIXELS * 3 // 2


def save(path, data):
    with path.open('x', encoding='utf8') as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write('\n')


def load():
    q = json.loads((ROOT / 'references/wing.json').read_text('utf8'))
    if (q['w'], q['h'], q['frames'], Fraction(q['fps'])) != (WIDTH, HEIGHT, COUNT, FPS):
        raise ValueError('Check the matching wing.json')
    if (q['cw'], q['ch'], q['y'], q['output']) != (396, 704, 8, [720, 1280]):
        raise ValueError('Expected a 396 by 704 crop and a 720 by 1280 portrait')
    n = 0
    for s in q['shots']:
        if s['n'] != n or not 0 <= s['f'] <= mapping(s)[-1] < s['full']:
            raise ValueError('Check shot boundaries')
        n += s['count']
    if n != COUNT:
        raise ValueError('Check sequence length')
    return q


def mapping(s):
    ratio = Fraction(s['fps']) / FPS
    return [s['f'] + round(i * ratio) for i in range(s['count'])]


def probe(path, ffprobe, size=(WIDTH, HEIGHT), count=COUNT, fps=FPS):
    data = json.loads(subprocess.check_output([
        ffprobe, '-v', 'error', '-select_streams', 'v:0', '-show_entries',
        'stream=width,height,pix_fmt,color_range,color_space,color_transfer,color_primaries,sample_aspect_ratio,time_base:packet=pts',
        '-of', 'json', str(path)]))
    s = data['streams'][0]
    fields = ('width', 'height', 'pix_fmt', 'color_range', 'color_space', 'color_transfer', 'color_primaries', 'sample_aspect_ratio')
    if tuple(s.get(k) for k in fields) != (*size, 'yuv420p', 'tv', 'bt709', 'bt709', 'bt709', '1:1'):
        raise ValueError('Check picture format of ' + str(path))
    times = sorted(int(p['pts']) for p in data['packets'])
    if len(times) != count or any(t * Fraction(s['time_base']) * fps != i for i, t in enumerate(times)):
        raise ValueError('Unexpected presentation timestamps in ' + str(path))


def decode(path, ffmpeg, vf=None, fmt='yuv420p', size=SIZE):
    cmd = [ffmpeg, '-v', 'error', '-nostdin', '-i', str(path), '-map', '0:v:0', '-an']
    if vf:
        cmd.extend(['-vf', vf])
    cmd.extend(['-fps_mode', 'passthrough', '-pix_fmt', fmt, '-f', 'rawvideo', 'pipe:1'])
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        try:
            while True:
                raw = proc.stdout.read(size)
                if not raw:
                    break
                if len(raw) != size:
                    raise ValueError('Truncated picture')
                yield raw
        finally:
            proc.stdout.close()
            if proc.poll() is None:
                try:
                    proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    proc.terminate()
        if proc.wait():
            raise ValueError('Decoder failure')


def encode(path, frames, size, audio, ffmpeg, *, rgb=False, crf=15, fps=FPS, count=COUNT):
    w, h = size
    cmd = [ffmpeg, '-v', 'error', '-nostdin', '-n', '-f', 'rawvideo', '-pix_fmt',
           'rgb24' if rgb else 'yuv420p', '-s', f'{w}x{h}', '-r', str(fps), '-i', 'pipe:0']
    if audio:
        cmd += ['-i', str(audio), '-map', '0:v:0', '-map', '1:a:0']
    else:
        cmd += ['-map', '0:v:0', '-an']
    vf = 'setsar=1'
    if rgb:
        vf += ',scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p'
    vf += ',setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709'
    cmd += ['-vf', vf, '-color_range', 'tv', '-colorspace', 'bt709', '-color_trc', 'bt709',
            '-color_primaries', 'bt709', '-c:v', 'libx264', '-crf', str(crf), '-threads', '5',
            '-g', '48', '-preset', 'fast']
    if audio:
        cmd += ['-c:a', 'aac', '-b:a', '224k'] if audio.suffix.lower() == '.wav' else ['-c:a', 'copy']
    cmd += ['-movflags', '+faststart', str(path)]
    n = 0
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        try:
            for raw in frames:
                if len(raw) != w * h * 3 // (1 if rgb else 2):
                    raise ValueError('Wrong frame size')
                proc.stdin.write(raw)
                n += 1
        finally:
            proc.stdin.close()
        if proc.wait() or n != count:
            raise ValueError('Check encoder and frame count')


def timeline(q, size, mode):
    return dict(title=q['title'], version=mode, width=size[0], height=size[1], frames=COUNT, fps=str(FPS),
                shots=[{k: s[k] for k in ('src', 'n', 'count', 'f', 'fps', 'name')} for s in q['shots']],
                cuts=[s['n'] for s in q['shots'][1:]], impacts=[],
                cues=[dict(first=s['n'] + 1, last=s['n'] + s['count']) for s in q['shots']])


def graded(q, s, path, ffmpeg):
    yy = np.rint(np.interp(np.arange(256), q['lumaIn'], s['luma'])).astype('uint8').tobytes()
    cc = np.rint(np.clip(128 + s['chroma'] * (np.arange(256) - 128), 16, 240)).astype('uint8').tobytes()
    want = set(mapping(s))
    vf = f"trim=start_frame={s['f']}:end_frame={max(want)+1}"
    for f, raw in enumerate(decode(path, ffmpeg, vf), s['f']):
        if f in want:
            yield raw[:PIXELS].translate(yy) + raw[PIXELS:].translate(cc)


def run(a):
    from wing_sound import build
    q = load()
    for s in q['shots']:
        path = a.takes / (s['src'] + '.mp4')
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != s['sha256']:
            raise ValueError('Check the licensed 720 version of ' + s['page'])
        probe(path, a.ffprobe, count=s['full'], fps=Fraction(s['fps']))
    a.out.mkdir(parents=True, exist_ok=False)
    build(a.out)
    mix = a.out / 'air.wav'
    with wave.open(str(mix), 'rb') as wav:
        if wav.getparams()[:4] != (2, 2, 48000, COUNT * SAMPLES):
            raise ValueError('Check stereo master')
    master = a.out / 'wide.mp4'
    frames = (raw for s in q['shots'] for raw in graded(q, s, a.takes / (s['src'] + '.mp4'), a.ffmpeg))
    encode(master, frames, (WIDTH, HEIGHT), mix, a.ffmpeg, crf=13)
    probe(master, a.ffprobe)
    save(a.out / 'wide.json', timeline(q, (WIDTH, HEIGHT), 'wide'))
    with (a.out / 'sources.csv').open('x', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['N', 'source', 'F', 'source_fps', 'output_seconds', 'first_pcm_sample', 'shot'])
        for s in q['shots']:
            for i, f in enumerate(mapping(s)):
                n = s['n'] + i
                writer.writerow([n, s['src'], f, s['fps'], round(n / float(FPS), 6), n * SAMPLES, s['name']])
    print(master, COUNT, str(FPS))


def cli(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--ffmpeg', default='ffmpeg')
    parser.add_argument('--ffprobe', default='ffprobe')
    return parser


if __name__ == '__main__':
    p = cli(__doc__)
    p.add_argument('takes', type=Path)
    p.add_argument('out', type=Path)
    run(p.parse_args())
