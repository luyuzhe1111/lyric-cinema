"""Build the timed Blender study. Only render unique frames, then hold the last."""
import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ink import make_ink


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("config", type=Path)
    cli.add_argument("strokes", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:])
    p, strokes = [json.loads(f.read_text(encoding="utf-8-sig")) for f in (args.config, args.strokes)]
    w,h = p["size"]
    rate = Fraction(p["rate"])
    n = p["stop"]-p["start"]
    if not 1 <= p["hold"] <= n or any(s["offset"]+s["draw"]+1 > p["hold"] for s in strokes):
        cli.error("Hold must include the end of every stroke and stay within the shot.")
    data = dict(fps=round(rate),width=w,height=h,frames=n,
                cues=[dict(first=1,last=n,text="心",events=[])])
    out = args.output.resolve()
    scene = make_ink(data, strokes, out, 32)
    scene.render.fps_base = float(round(rate)/rate)
    scene.render.filepath = "//ink_####.exr"
    out.mkdir(parents=True, exist_ok=False)
    bpy.ops.wm.save_as_mainfile(filepath=str(out/"ink.blend"),relative_remap=False)
    for b in range(1,p["hold"]+1):
        scene.frame_set(b)
        scene.render.filepath = str(out/f"ink_{b:04}.exr")
        bpy.ops.render.render(write_still=True,scene=scene.name)


if __name__ == "__main__":
    main()
