"""Build a separate transparent Blender scene from original pressure paths. Run in a fresh process."""
import bpy
import json
import sys
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def keys(obj, prop, pairs):
    for frame, value in pairs:
        setattr(obj, prop, value)
        obj.keyframe_insert(data_path=prop, frame=frame)


def make_ink(data, strokes, directory, samples=16):
    scene = bpy.data.scenes.new("Lyric Ink")
    bpy.context.window.scene = scene
    r = scene.render
    r.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.seed = 0
    scene.cycles.use_animated_seed = False
    scene.cycles.use_denoising = False
    w, h = data["width"], data["height"]
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    r.fps, r.fps_base = data["fps"], 1.0
    scene.frame_start, scene.frame_end = 1, data["frames"]
    r.film_transparent = True
    r.image_settings.file_format = "OPEN_EXR"
    r.image_settings.color_mode = "RGBA"
    r.image_settings.color_depth = "16"
    r.image_settings.exr_codec = "ZIP"
    r.filepath = str(directory / "ink_####.exr")
    r.use_overwrite = False
    camera = bpy.data.cameras.new("Front")
    camera.type = 'ORTHO'
    camera.ortho_scale = 10
    camera.sensor_fit = 'HORIZONTAL'
    scene.camera = bpy.data.objects.new("Front", camera)
    scene.collection.objects.link(scene.camera)
    scene.camera.location.z = 12
    for d in data.get("impacts", []):
        scene.timeline_markers.new("DROP " + d["word"], frame=d["blender_frame"])
    for index, cue in enumerate(data["cues"], 1):
        scene.timeline_markers.new(f"{index} {cue['text']}", frame=cue["first"])
        for e in cue["events"]:
            scene.timeline_markers.new(e["token"], frame=e["frame"])
    if not strokes:
        raise ValueError("Supply designed strokes, not an empty ink pass")
    for idx, stroke in enumerate(strokes):
        n = stroke["cue"]
        if not 1 <= n <= len(data["cues"]):
            raise ValueError(f"stroke {idx}: invalid cue")
        cue = data["cues"][n - 1]
        first, last = cue["first"], cue["last"]
        start = first + stroke["offset"]
        end = start + stroke["draw"]
        pts = stroke["points"]
        if not (first <= start <= end <= last and len(pts) >= 2):
            raise ValueError(f"stroke {idx}: invalid timing or points")
        curve = bpy.data.curves.new(f"Ink {n}.{idx}", "CURVE")
        curve.dimensions = "3D"
        curve.resolution_u = 12
        curve.bevel_depth = 10 / w
        curve.bevel_resolution = 3
        curve.use_fill_caps = True
        curve.bevel_factor_mapping_end = 'SPLINE'
        spline = curve.splines.new("BEZIER")
        spline.bezier_points.add(len(pts) - 1)
        for p, (x, y, radius) in zip(spline.bezier_points, pts):
            if not (0 <= x <= 1 and 0 <= y <= 1 and radius > 0):
                raise ValueError(f"stroke {idx}: out-of-range pressure path")
            p.co = ((x - .5) * 10, (.5 - y) * 10 * h/w, 0)
            p.radius = radius
            p.handle_left_type = p.handle_right_type = "AUTO"
        mat = bpy.data.materials.new(curve.name)
        if bpy.app.version < (5, 0, 0):
            mat.use_nodes = True
        tree = mat.node_tree
        tree.nodes.clear()
        output = tree.nodes.new("ShaderNodeOutputMaterial")
        emission = tree.nodes.new("ShaderNodeEmission")
        emission.inputs["Color"].default_value = (*stroke.get("rgb", [1, .75, .025]), 1)
        tree.links.new(emission.outputs[0], output.inputs["Surface"])
        curve.materials.append(mat)
        obj = bpy.data.objects.new(curve.name, curve)
        obj.location.z = idx * .0001
        scene.collection.objects.link(obj)
        if start < end:
            keys(curve, "bevel_factor_end", [(start, .015), (end, 1.0)])
        for prop in ("hide_render", "hide_viewport"):
            keys(obj, prop, [(start-1, True), (start, False), (last+1, True)])
    scene.frame_set(1)
    return scene


def main(args):
    import argparse
    cli = argparse.ArgumentParser()
    cli.add_argument("timeline")
    cli.add_argument("strokes")
    cli.add_argument("output", type=Path)
    cli.add_argument("--render", choices=["all", "samples"])
    cli.add_argument("--frames", type=int, nargs="+")
    cli.add_argument("--samples", type=int, default=16,
                     help="Fixed Cycles samples per pixel for the ink layer (default 16)")
    options = cli.parse_args(args)
    if not 1 <= options.samples <= 16777216:
        cli.error("Use 1 to 16777216 samples per pixel")
    if options.frames and options.render != "samples":
        cli.error("--frames requires --render samples")
    data, strokes = load(options.timeline), load(options.strokes)
    dst = options.output.resolve()
    scene = make_ink(data, strokes, dst, options.samples)
    if options.render == "samples" and (not options.frames or not all(1 <= f <= data["frames"] for f in options.frames)):
        cli.error("Supply --frames within the timeline")
    dst.mkdir(parents=True, exist_ok=False)
    scene.render.filepath = "//ink_####.exr"
    bpy.ops.wm.save_as_mainfile(filepath=str(dst / "ink.blend"), relative_remap=False)
    if options.render == "all":
        bpy.ops.render.render(animation=True, scene=scene.name)
    elif options.render == "samples":
        for f in sorted(set(options.frames)):
            scene.frame_set(f)
            scene.render.filepath = str(dst / f"ink_{f:04}.exr")
            bpy.ops.render.render(write_still=True, scene=scene.name)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:])
