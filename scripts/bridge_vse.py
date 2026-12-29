"""Create a Blender VSE project from edit_bridge.py. Run only in a fresh background process."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import sys
import bpy


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("project",type=Path)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:])
    if not bpy.app.background or bpy.app.version<(5,3,0):
        p.error("Run a fresh Blender 5.3+ background process or matching bpy environment")
    d=a.project.resolve()
    dest=d/"edit.blend"
    spec=json.loads((d/"edit.json").read_text(encoding="utf8"))
    if dest.exists():
        p.error("Use a fresh package or keep the existing edit.blend")
    for item in spec["video"]+spec["audio"]:
        path=(d/item["file"]).resolve()
        if not path.is_relative_to(d) or not path.is_file():
            raise ValueError("Missing local package media")
    bpy.ops.wm.read_factory_settings(app_template="Video_Editing")
    scene=bpy.context.scene
    scene.name="Lyric Cinema"
    rate=Fraction(spec["fps"])
    out=scene.render
    out.fps=round(rate)
    out.fps_base=float(out.fps/rate)
    out.resolution_x=spec["width"]
    out.resolution_y=spec["height"]
    out.resolution_percentage=100
    out.pixel_aspect_x=out.pixel_aspect_y=1
    out.use_sequencer=True
    out.use_overwrite=False
    out.image_settings.file_format="FFMPEG"
    out.ffmpeg.format="MPEG4"
    out.ffmpeg.codec="H264"
    out.ffmpeg.constant_rate_factor="HIGH"
    out.ffmpeg.audio_codec="AAC"
    out.ffmpeg.audio_mixrate=48000
    out.ffmpeg.audio_bitrate=192
    out.filepath="//renders/edit"
    scene.view_settings.view_transform="Standard"
    scene.frame_start=1
    scene.frame_end=spec["frames"]
    scene.sync_mode="AUDIO_SYNC"
    e=scene.sequence_editor_create()
    channel=1+len(spec["audio"])
    e.channels[channel].name="V1"
    for j,item in enumerate(spec["video"]):
        strip=e.strips.new_movie(item["name"],str(d/item["file"]),channel,
                                 1+item["start"]-item["in"])
        strip.left_handle=1+item["start"]
        strip.right_handle=1+item["end"]
        strip.channel=channel
        strip.filepath="//"+item["file"]
        strip.color_tag=("COLOR_03","COLOR_05","COLOR_06")[j%3]
        strip.select=False
        if (strip.content_duration!=item["length"] or strip.left_handle_offset!=item["in"] or
                strip.duration!=item["end"]-item["start"] or strip.channel!=channel):
            raise ValueError("Check movie duration, trim or overlap")
    for i,item in enumerate(spec["audio"],1):
        strip=e.strips.new_sound(item["name"],str(d/item["file"]),i,1)
        strip.sound.filepath="//"+item["file"]
        strip.volume=1
        strip.show_waveform=True
        strip.color_tag=("COLOR_04","COLOR_02","COLOR_07")[(i-1)%3]
        strip.select=False
        e.channels[i].name=item["name"].split(" - ")[0]
        if strip.duration!=spec["frames"]:
            raise ValueError("Check WAV duration")
    for mark in spec["markers"]:
        scene.timeline_markers.new(mark["name"],frame=mark["frame"]+1)
    for ar in bpy.context.screen.areas:
        if ar.type=="SEQUENCE_EDITOR":
            space=ar.spaces.active
            if space.view_type=="SEQUENCER":
                space.show_region_channels=True
                space.show_markers=True
                space.show_seconds=False
            else:
                space.use_zoom_to_fit=True
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(dest),relative_remap=False)
    print("Written",dest)


if __name__=="__main__":
    main()
