"""Render the saved VSE edit plus a separate PCM mix in a fresh background instance."""
import argparse
import sys
from pathlib import Path
import bpy


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("project",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:])
    if not bpy.app.background or bpy.app.version<(5,3,0):
        p.error("Use a fresh background instance of Blender 5.3+")
    dest=args.output.resolve()
    project=(args.project/"edit.blend").resolve(strict=True)
    bpy.ops.wm.open_mainfile(filepath=str(project),use_scripts=False)
    s=bpy.context.scene
    if not s.sequence_editor or not s.render.use_sequencer or s.frame_step!=1 or s.frame_start!=1 or s.use_preview_range:
        p.error("Check VSE, start, frame step and preview range")
    for item in s.sequence_editor.strips_all:
        path=item.filepath if item.type=="MOVIE" else item.sound.filepath if item.type=="SOUND" else None
        if path is not None and not Path(bpy.path.abspath(path)).is_file():
            raise FileNotFoundError(path)
    dest.mkdir(parents=True,exist_ok=False)
    result=bpy.ops.sound.mixdown(filepath=str(dest/"mix.wav"),accuracy=128,container="WAV",
                    codec="PCM",format="S16",channels="STEREO",mixrate=48000)
    if "FINISHED" not in result:
        raise RuntimeError("Mixdown failed")
    s.render.filepath=str(dest/"picture.mp4")
    s.render.ffmpeg.audio_codec="NONE"
    if "FINISHED" not in bpy.ops.render.render(animation=True) or not (dest/"picture.mp4").is_file():
        raise RuntimeError("Check MPEG4/H264 output and filename")


if __name__=="__main__":
    main()
