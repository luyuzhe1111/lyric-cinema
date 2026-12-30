"""Build a Blender 5 video edit for the Dorian portrait. Append --verify to reopen and check it.

blender -b --factory-startup --python-exit-code 1 -P scripts/drift_vse.py -- master
"""
import argparse
import csv
from datetime import datetime
from fractions import Fraction
from math import ceil
from pathlib import Path
import sys
import wave

import bpy


FPS, COUNT, RATE = 25, 850, 48000
SIZE = 1080, 1920
MOVIE, SOUND = 'map/portrait.mp4', 'zh/voice.wav'
SHOTS = ((0, 200, '01 风眼 · GOES-16'),
         (200, 675, '02 路径 · 三个 24 小时'),
         (675, 850, '03 导引气流 · Terra MODIS'))


def markers(folder):
    with (folder/'events.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    reference = Path(__file__).resolve().parents[1]/'references/drift.csv'
    with reference.open(encoding='utf-8-sig', newline='') as f:
        track = list(csv.DictReader(f))
    if len(rows) != 15 or len(track) != 15:
        raise ValueError('Expected all 15 Dorian fixes')
    result = []
    for i, (row, fix) in enumerate(zip(rows, track)):
        time = datetime.strptime(row['utc'], '%Y-%m-%dT%H:%M:%SZ')
        seconds = int((time-datetime(2019, 9, 1, 12)).total_seconds())
        # The map runs at 6 frames per hour. A half-frame fix must wait for the next frame.
        exact = 200 + Fraction(seconds, 600)
        frame = int(row['blender_frame'])
        if ((row['utc'], row['record']) != (fix['utc'], fix['record'])
                or int(row['event']) != i or Fraction(row['exact_frame']) != exact
                or int(row['show_from_N']) != ceil(exact) or frame != 1+ceil(exact)):
            raise ValueError(f'Check event {i} against the portrait clock')
        title = time.strftime('%m-%d %H:%MZ') + (' 登陆' if row['record'] == 'L' else '')
        result.append((frame, title))
    return result


def inputs(folder):
    if not (folder/MOVIE).is_file():
        raise FileNotFoundError(folder/MOVIE)
    n = COUNT*RATE//FPS
    with wave.open(str(folder/SOUND), 'rb') as wav:
        if wav.getparams()[:4] != (1, 2, RATE, n) or len(wav.readframes(n)) != n*2:
            raise ValueError('Use the complete 34 s mono PCM16 voice.wav at 48 kHz')
    return markers(folder)


def handles(strip):
    if hasattr(strip, 'frame_final_start'):
        return 'frame_final_start', 'frame_final_end', 'frame_duration', 'frame_offset_start'
    return 'left_handle', 'right_handle', 'content_duration', 'left_handle_offset'


def verify(folder, events, *, saved=True):
    scene = bpy.context.scene
    render = scene.render
    seq = scene.sequence_editor
    if ((scene.frame_start, scene.frame_end, render.fps, render.fps_base) != (1, COUNT, FPS, 1)
            or (render.resolution_x, render.resolution_y) != SIZE or render.resolution_percentage != 100
            or not render.use_sequencer or not seq or len(seq.strips) != 4
            or render.ffmpeg.audio_mixrate != RATE or render.ffmpeg.audio_channels != 'MONO'
            or render.ffmpeg.audio_codec != 'AAC' or render.ffmpeg.codec != 'H264'):
        raise ValueError('Check frame range, rate, resolution, strips and output settings')
    if sorted((m.frame, m.name) for m in scene.timeline_markers) != events:
        raise ValueError('Timeline markers differ from events.csv')
    expected = [('SOUND', 1, 0, COUNT, SOUND)] + [('MOVIE', 2, a, b, MOVIE) for a, b, _ in SHOTS]
    strips = sorted(seq.strips, key=lambda s: (s.channel, getattr(s, handles(s)[0])))
    for strip, (kind, ch, a, b, path) in zip(strips, expected):
        actual = tuple(getattr(strip, attr) for attr in handles(strip))
        if (strip.type != kind or strip.channel != ch or strip.mute or seq.channels[ch].mute
                or actual != (1+a, 1+b, COUNT, a)):
            raise ValueError(f'Check trim, mute and channel of {strip.name}: {actual}')
        if kind == 'MOVIE':
            elem = strip.elements[0]
            if (elem.orig_width, elem.orig_height) != SIZE or abs(strip.fps-FPS) > .0001:
                raise ValueError(f'Check source dimensions and fps of {path}')
            stored = strip.filepath
        else:
            if not strip.sound or strip.volume != 1 or strip.sound_offset != 0:
                raise ValueError('Check narration level and offset')
            stored = strip.sound.filepath
        if ((saved and stored.replace('\\', '/') != '//'+path)
                or Path(bpy.path.abspath(stored)).resolve() != (folder/path).resolve()):
            raise ValueError(f'Expected a relative path to {path}, got {stored}')
    if saved:
        print('Verified 850 frames at 25 fps, three shots, 34 s mono voice and 15 UTC markers.')


def build(folder, project, events):
    if project.exists():
        raise FileExistsError(project)
    bpy.ops.wm.read_factory_settings(app_template='Video_Editing')
    scene = bpy.context.scene
    scene.name = '慢下来的风眼'
    scene.frame_start, scene.frame_end = 1, COUNT
    scene.sync_mode = 'AUDIO_SYNC'
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'
    r = scene.render
    r.fps, r.fps_base = FPS, 1
    r.resolution_x, r.resolution_y = SIZE
    r.resolution_percentage = 100
    r.pixel_aspect_x = r.pixel_aspect_y = 1
    r.use_sequencer, r.use_overwrite = True, False
    r.image_settings.file_format = 'FFMPEG'
    r.ffmpeg.format = 'MPEG4'
    r.ffmpeg.codec = 'H264'
    r.ffmpeg.constant_rate_factor = 'HIGH'
    r.ffmpeg.audio_codec = 'AAC'
    r.ffmpeg.audio_mixrate = RATE
    r.ffmpeg.audio_channels = 'MONO'
    r.ffmpeg.audio_bitrate = 160
    r.filepath = '//renders/dorian-'
    seq = scene.sequence_editor_create()
    seq.channels[1].name = 'A1 讲解'
    seq.channels[2].name = 'V1 画面'
    audio = seq.strips.new_sound('普通话旁白 · 34 秒', str(folder/SOUND), 1, 1)
    audio.show_waveform = True
    audio.volume = 1.0
    audio.color_tag = 'COLOR_04'
    audio.select = False
    for (a, b, label), tag in zip(SHOTS, ('COLOR_05', 'COLOR_02', 'COLOR_06')):
        # Source N0 always aligns to scene frame 1. Trim handles only, leaving the media clock intact.
        strip = seq.strips.new_movie(label, str(folder/MOVIE), 2, 1)
        left, right, _, _ = handles(strip)
        setattr(strip, left, 1+a)
        setattr(strip, right, 1+b)
        strip.channel = 2
        strip.color_tag = tag
        strip.select = False
        if a == 0:
            seq.active_strip = strip
    seq.active_strip.select = True
    for frame, label in events:
        scene.timeline_markers.new(label, frame=frame)
    scene.frame_set(1)
    for area in bpy.context.screen.areas:
        if area.type == 'SEQUENCE_EDITOR':
            space = area.spaces.active
            if space.view_type == 'SEQUENCER':
                space.show_region_channels = True
                space.show_markers = True
                space.show_seconds = False
            else:
                space.use_zoom_to_fit = True
    verify(folder, events, saved=False)
    audio.sound.filepath = '//'+SOUND
    for item in seq.strips:
        if item.type == 'MOVIE':
            item.filepath = '//'+MOVIE
    if project.exists():
        raise FileExistsError(project)
    bpy.ops.wm.save_as_mainfile(filepath=str(project), relative_remap=False)
    print('Saved', project)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    p.add_argument('--verify', action='store_true', help='Only reopen and check the saved timeline')
    a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
    if (not bpy.app.background or bpy.app.version < (5, 0, 0)
            or '--factory-startup' not in sys.argv[:sys.argv.index('--')] or bpy.data.filepath):
        p.error('Run Blender 5+ in a fresh -b --factory-startup process')
    folder = a.folder.resolve()
    project = folder/'dorian.blend'
    events = inputs(folder)
    if not a.verify:
        build(folder, project, events)
    if not project.is_file():
        raise FileNotFoundError(project)
    bpy.ops.wm.open_mainfile(filepath=str(project), load_ui=False, use_scripts=False)
    verify(folder, events)
