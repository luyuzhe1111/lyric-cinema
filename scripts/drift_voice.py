"""Place ten narration WAVs on the Drift timeline, write sidecar subtitles and mux a video copy."""
import argparse
from fractions import Fraction
import json
from math import gcd
from pathlib import Path
import subprocess

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly


ROOT = Path(__file__).resolve().parents[1]
COUNT, FPS, RATE = 850, 25, 48000
STEP = RATE // FPS


def stamp(frame):
    t = frame * 1000 // FPS
    return f'{t//3600000:02}:{t//60000%60:02}:{t//1000%60:02},{t%1000:03}'


def narration(folder):
    lines = json.loads((ROOT/'references/drift-lines.json').read_text('utf-8-sig'))
    if not isinstance(lines, list) or len(lines) != 10:
        raise ValueError('Expected ten [start, stop, text] lines')
    pcm = np.zeros(COUNT*STEP, dtype='<i2')
    subs, placed = [], []
    previous = 0
    for i, line in enumerate(lines, 1):
        if not isinstance(line, list) or len(line) != 3:
            raise ValueError(f'Bad cue {i}')
        start, stop, text = line
        if (type(start) is not int or type(stop) is not int or not previous <= start < stop <= COUNT
                or not isinstance(text, str) or not text.strip() or len(text.splitlines()) != 1):
            raise ValueError(f'Overlapping or invalid cue {i}')
        previous = stop
        path = folder/f'{start}.wav'
        rate, raw = wavfile.read(path)
        if raw.ndim != 1 or raw.dtype != np.int16 or rate <= 0:
            raise ValueError(f'Expected mono PCM16 in {path.name}')
        x = raw.astype(np.float64)
        active = np.flatnonzero(np.abs(x) > 30)
        if not len(active):
            raise ValueError(f'Silent or empty clip {path.name}')
        margin = round(.04*rate)
        a = max(0, int(active[0])-margin)
        b = min(len(x), int(active[-1])+1+margin)
        d = gcd(rate, RATE)
        y = resample_poly(x[a:b]/32768, RATE//d, rate//d)
        first = start*STEP
        spare = (stop-start)*STEP - len(y)
        if spare < 0:
            raise ValueError(f'{path.name} exceeds its cue by {-spare/RATE:.3f} s. Shorten the recording.')
        fade = min(round(.008*RATE), len(y)//4)
        if fade:
            ramp = np.linspace(0, 1, fade)
            y[:fade] *= ramp
            y[-fade:] *= ramp[::-1]
        peak = float(np.max(np.abs(y)))
        if peak == 0:
            raise ValueError(f'No usable signal in {path.name}')
        gain = min(.11/np.sqrt(np.mean(y*y)), .75/peak)
        pcm[first:first+len(y)] = np.rint(32767*gain*y).astype('<i2')
        subs.append(f'{i}\n{stamp(start)} --> {stamp(stop)}\n{text}\n')
        placed.append(dict(text=text, file=path.name, start=start, stop=stop, source_rate=rate,
                           source_samples=len(x), trim_start=a, trim_stop=b, gain=round(gain, 6),
                           first_sample=first, stop_sample=first+len(y), spare_ms=round(spare/48, 3)))
    return pcm, '\n'.join(subs), placed


def probe(path, ffprobe, spoken):
    fields = ('stream=index,codec_type,codec_name,width,height,start_pts,time_base,duration_ts,'
              'channels,sample_rate:packet=stream_index,pts,data_hash')
    info = json.loads(subprocess.check_output([
        ffprobe, '-v', 'error', '-show_packets', '-show_data_hash', 'sha256', '-show_entries', fields,
        '-of', 'json', str(path)]))
    videos = [s for s in info['streams'] if s['codec_type'] == 'video']
    audio = [s for s in info['streams'] if s['codec_type'] == 'audio']
    if len(videos) != 1 or len(audio) != int(spoken):
        raise ValueError('Expected one video stream and ' + ('one audio stream' if spoken else 'silent input'))
    v = videos[0]
    tick = Fraction(v['time_base'])
    packets = [p for p in info['packets'] if p['stream_index'] == v['index']]
    pts = sorted(p['pts'] for p in packets)
    if (len(pts) != COUNT or any(t*tick*FPS != i for i, t in enumerate(pts))
            or v['duration_ts']*tick != Fraction(COUNT, FPS)):
        raise ValueError('Expected 850 frames starting at zero, exactly 25 fps and 34 s')
    if spoken:
        a = audio[0]
        if ((a['codec_name'], int(a['sample_rate']), a['channels'], a['start_pts']) != ('aac', RATE, 1, 0)
                or a['duration_ts']*Fraction(a['time_base']) != Fraction(COUNT, FPS)):
            raise ValueError('Expected 34 s of 48 kHz mono AAC starting at zero')
    return v['width'], v['height'], [(p['pts']*tick, p['data_hash']) for p in packets]


def build(args):
    if args.out.exists():
        raise FileExistsError('Use a new output directory')
    if not args.picture.is_file():
        raise ValueError('Supply a local silent video')
    w, h, packets = probe(args.picture, args.ffprobe, False)
    pcm, srt, placed = narration(args.clips)
    args.out.mkdir(parents=True, exist_ok=False)
    wav = args.out/'voice.wav'
    film = args.out/'film.mp4'
    with wav.open('xb') as f:
        wavfile.write(f, RATE, pcm)
    with (args.out/'zh.srt').open('x', encoding='utf-8-sig', newline='\n') as f:
        f.write(srt)
    subprocess.run([args.ffmpeg, '-nostdin', '-n', '-v', 'error', '-i', str(args.picture), '-i', str(wav),
                    '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k',
                    '-metadata:s:a:0', 'language=zho', '-movie_timescale', str(RATE), '-movflags', '+faststart',
                    str(film)], check=True)
    if probe(film, args.ffprobe, True) != (w, h, packets):
        raise ValueError('Video payload or timing changed')
    report = dict(width=w, height=h, fps=FPS, frames=COUNT, sample_rate=RATE,
                  samples=len(pcm), channels=1, video_copy_verified=True, lines=placed,
                  cues=[dict(first=p['start']+1, last=p['stop']) for p in placed],
                  impacts=[dict(resolve_offset=p['start'], blender_frame=p['start']+1) for p in placed])
    with (args.out/'voice.json').open('x', encoding='utf8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(film, '34 s, picture copy verified, minimum voice headroom (ms):',
          min(p['spare_ms'] for p in placed))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('picture', type=Path, help='Silent 850-frame 25 fps portrait.mp4')
    p.add_argument('clips', type=Path, help='Folder of mono PCM16 files named for start frames, e.g. 8.wav')
    p.add_argument('out', type=Path, help='New folder for film.mp4, voice.wav, zh.srt and voice.json')
    p.add_argument('--ffmpeg', default='ffmpeg')
    p.add_argument('--ffprobe', default='ffprobe')
    try:
        build(p.parse_args())
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        p.error(str(exc))
