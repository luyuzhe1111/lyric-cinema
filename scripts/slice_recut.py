"""Render an offline Slice desk decision using the chronological picture and its three WAV stems."""
import argparse
import json
from pathlib import Path
import shutil

from slice import LENGTH, audio_in, load, probe, render


def decision(q, choice):
    if not isinstance(choice, dict) or set(choice) != {'frames', 'mode', 'start', 'f'}:
        raise ValueError('Choose the JSON exported by the desk, not the shot list')
    for k in ('frames', 'start', 'f'):
        if type(choice[k]) is not int:
            raise ValueError('Frame positions must be integers')
    if (choice['frames'] != LENGTH or choice['mode'] not in ('process', 'slice')
            or not 0 <= choice['f'] < LENGTH - q['serve']):
        raise ValueError('Wrong version or serving frame')
    start = 0 if choice['mode'] == 'process' else q['serve'] + choice['f']
    if choice['start'] != start:
        raise ValueError('Start and serving frame disagree')
    return start


def run(a):
    q = load()
    start = decision(q, json.loads(a.choice.read_text('utf-8-sig')))
    probe(a.folder / 'A.mp4', LENGTH, a.ffprobe)
    stems = audio_in(a.folder)
    a.out.mkdir(parents=True, exist_ok=False)
    render(q, a, 'C', start, stems, from_master=True)
    # Blender expects the reference master next to C.json, even after moving the folder.
    shutil.copyfile(a.folder / 'A.mp4', a.out / 'A.mp4')
    shutil.copyfile(a.choice, a.out / 'choice.json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, help='Folder with A.mp4 and A-room/hands/oven.wav')
    parser.add_argument('choice', type=Path, help='Decision exported from the offline desk')
    parser.add_argument('out', type=Path, help='New output folder')
    parser.add_argument('--ffmpeg', default='ffmpeg')
    parser.add_argument('--ffprobe', default='ffprobe')
    run(parser.parse_args())
