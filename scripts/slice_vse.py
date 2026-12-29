"""Build an editable pizza cut in a fresh Blender 5 background process.

blender -b --factory-startup --python-exit-code 1 -P scripts/slice_vse.py -- film B
Video strips reference A.mp4. The three WAV stems already follow the chosen edit.
To export a remixed WAV after saving edits, open the project in the background:
blender -b film/B.blend --python-exit-code 1 -P scripts/slice_vse.py -- film B --mix-only new.wav
"""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import sys
import tempfile
import wave

import bpy


FRAMES = 432
RATE = Fraction(24000, 1001)
SIZE = (1280, 720)
SAMPLES = int(FRAMES * 48000 / RATE)
STEMS = (('room', 'A1 厨房环境'), ('hands', 'A2 手与食材'), ('oven', 'A3 烤炉与铲'))


def inputs(folder, version):
    if not version or version in ('.', '..') or Path(version).name != version:
        raise ValueError('Give a version name such as A or B, without a folder')
    target = folder / (version + '.blend')
    if target.exists():
        raise FileExistsError(target)
    if not (folder / 'A.mp4').is_file():
        raise FileNotFoundError(folder / 'A.mp4')
    plan = json.loads((folder / (version + '.json')).read_text('utf-8-sig'))
    if (Fraction(plan['fps']), plan['frames'], (plan['width'], plan['height'])) != (RATE, FRAMES, SIZE):
        raise ValueError('Expected 432 frames at 24000/1001 fps and 1280x720')
    source_frames = []
    for shot in plan['shots']:
        n, base, count = (shot[k] for k in ('n', 'base', 'count'))
        if any(type(x) is not int for x in (n, base, count)):
            raise ValueError('Frame numbers must be integers')
        if n != len(source_frames) or count < 1 or base < 0 or base + count > FRAMES:
            raise ValueError(f'Invalid timeline or source trim at N{n}')
        source_frames.extend(range(base, base + count))
    if len(source_frames) != FRAMES or any(b != (source_frames[0] + i) % FRAMES
                                          for i, b in enumerate(source_frames)):
        raise ValueError('Expected one complete rotation of A.mp4 without dropped or repeated frames')
    for stem, _ in STEMS:
        path = folder / f'{version}-{stem}.wav'
        with wave.open(str(path), 'rb') as wav:
            if (wav.getnchannels(), wav.getframerate(), wav.getnframes()) != (2, 48000, SAMPLES):
                raise ValueError(f'{path} must have {SAMPLES} stereo PCM frames at 48000 Hz')
            if len(wav.readframes(SAMPLES)) != SAMPLES * 2 * wav.getsampwidth():
                raise ValueError(f'Truncated audio data in {path}')
    return plan['shots'], target


def handles(strip):
    if hasattr(strip, 'frame_final_start'):
        return 'frame_final_start', 'frame_final_end', 'frame_duration', 'frame_offset_start'
    return 'left_handle', 'right_handle', 'content_duration', 'left_handle_offset'


def verify(strip, channel, n, count, base):
    actual = tuple(getattr(strip, k) for k in handles(strip)) + (strip.channel,)
    expected = (1 + n, 1 + n + count, FRAMES, base, channel)
    if actual != expected:
        raise ValueError(f'Check {strip.name} trim {actual}, expected {expected}')


def build(folder, version):
    if not bpy.app.background or bpy.app.version < (5, 0, 0):
        raise ValueError('Run in a fresh Blender 5+ background process')
    shots, target = inputs(folder, version)
    bpy.ops.wm.read_factory_settings(app_template='Video_Editing')
    scene = bpy.context.scene
    scene.name = '少了一角 · ' + version
    scene.frame_start, scene.frame_end = 1, FRAMES
    scene.sync_mode = 'AUDIO_SYNC'
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'
    r = scene.render
    r.fps, r.fps_base = 24, float(24 / RATE)
    r.resolution_x, r.resolution_y = SIZE
    r.resolution_percentage = 100
    r.pixel_aspect_x = r.pixel_aspect_y = 1
    r.use_sequencer = True
    r.use_overwrite = False
    r.image_settings.file_format = 'FFMPEG'
    r.ffmpeg.format = 'MPEG4'
    r.ffmpeg.codec = 'H264'
    r.ffmpeg.constant_rate_factor = 'HIGH'
    r.ffmpeg.audio_codec = 'AAC'
    r.ffmpeg.audio_mixrate = 48000
    r.ffmpeg.audio_channels = 'STEREO'
    r.ffmpeg.audio_bitrate = 256
    r.filepath = '//renders/' + version + '-'
    seq = scene.sequence_editor_create()
    for channel, (stem, title) in enumerate(STEMS, 1):
        filename = f'{version}-{stem}.wav'
        audio = seq.strips.new_sound(title, str(folder / filename), channel, 1)
        audio.sound.filepath = '//' + filename
        audio.show_waveform = True
        audio.volume = 1.0
        audio.select = False
        audio.color_tag = ('COLOR_04', 'COLOR_03', 'COLOR_02')[channel-1]
        seq.channels[channel].name = title
        verify(audio, channel, 0, FRAMES, 0)
    seq.channels[4].name = 'V1 工序'
    for i, shot in enumerate(shots, 1):
        n, base, count = (shot[k] for k in ('n', 'base', 'count'))
        label = f"{i:02d} {shot['name']}"
        # Placing source frame zero at 1+n-base makes A[base] visible at Blender frame 1+n.
        video = seq.strips.new_movie(f'{label} · A{base}', str(folder / 'A.mp4'), 4, 1 + n - base)
        left, right, _, _ = handles(video)
        setattr(video, left, 1 + n)
        setattr(video, right, 1 + n + count)
        video.channel = 4
        video.select = False
        video.color_tag = ('COLOR_01', 'COLOR_02', 'COLOR_05')[(i-1) % 3]
        verify(video, 4, n, count, base)
        elem = video.elements[0]
        if (elem.orig_width, elem.orig_height) != SIZE or abs(video.fps - float(RATE)) > .0001:
            raise ValueError('Check A.mp4 picture size and frame rate')
        video.filepath = '//A.mp4'
        scene.timeline_markers.new(label, frame=1+n)
        if i == 1:
            seq.active_strip = video
    seq.active_strip.select = True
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
    bpy.ops.wm.save_as_mainfile(filepath=str(target), relative_remap=False)
    print('Saved', target, len(shots), 'picture strips and three stereo stems')


def mix(folder, version, name):
    """Mix the saved, unchanged-length timeline and discard Blender's extra buffer tail."""
    if not bpy.app.background or not bpy.data.filepath:
        raise ValueError('Open the saved project with blender -b film/B.blend')
    project = Path(bpy.data.filepath).resolve()
    if project.parent != folder or project.name != version + '.blend':
        raise ValueError('The file open in Blender must match the folder and version')
    if Path(name).name != name or Path(name).suffix.lower() != '.wav':
        raise ValueError('Choose a new WAV filename inside the project folder')
    target = folder / name
    if target.exists():
        raise FileExistsError(target)
    scene = bpy.context.scene
    if (scene.frame_start, scene.frame_end) != (1, FRAMES) or abs(
            scene.render.fps / scene.render.fps_base - float(RATE)) > .0001:
        raise ValueError('This export expects frames 1 to 432 at 24000/1001 fps')
    if not scene.sequence_editor:
        raise ValueError('No timeline in this scene')
    for sound in (s for s in scene.sequence_editor.strips if s.type == 'SOUND' and not s.mute):
        if not sound.sound or not Path(bpy.path.abspath(sound.sound.filepath)).is_file():
            raise FileNotFoundError(f'Missing stem for {sound.name}')
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        raw = Path(tmp) / 'mix.wav'
        bpy.ops.sound.mixdown(filepath=str(raw), check_existing=False, container='WAV',
                              codec='PCM', format='S16', channels='STEREO', mixrate=48000,
                              split_channels=False)
        with wave.open(str(raw), 'rb') as src:
            pcm = src.readframes(SAMPLES)
            if src.getparams()[:3] != (2, 2, 48000) or len(pcm) != 4 * SAMPLES:
                raise ValueError('Check the rendered WAV format and length')
        with target.open('xb') as file, wave.open(file, 'wb') as dst:
            dst.setnchannels(2)
            dst.setsampwidth(2)
            dst.setframerate(48000)
            dst.writeframes(pcm)
    print('Saved', target, SAMPLES, 'stereo PCM frames')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('version', nargs='?', default='B')
    parser.add_argument('--mix-only', metavar='NEW.wav', help='Mix the opened project without rebuilding')
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    if args.mix_only:
        mix(args.folder.resolve(), args.version, args.mix_only)
    else:
        build(args.folder.resolve(), args.version)
