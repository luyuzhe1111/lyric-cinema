"""Check ink.py single-layer OpenEXR frames against compiled cues and ink paths."""
import argparse
import csv
import json
from pathlib import Path

try:
    import numpy as np
    import OpenEXR
except ImportError as exc:
    raise SystemExit("Requires numpy and OpenEXR >= 3.3 for Python. " + str(exc))


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def schedule(plan, strokes):
    spans = []
    if not isinstance(strokes, list) or not strokes:
        raise ValueError("Expected a non-empty ink path list")
    for i, stroke in enumerate(strokes):
        k = stroke["cue"]
        offset, draw = stroke["offset"], stroke["draw"]
        if any(type(x) is not int for x in (k, offset, draw)) or not 1 <= k <= len(plan["cues"]):
            raise ValueError(f"Stroke {i}: invalid cue or frame data")
        cue = plan["cues"][k - 1]
        first = cue["first"] + offset
        if not 1 <= cue["first"] <= first <= first + draw <= cue["last"] <= plan["frames"]:
            raise ValueError(f"Stroke {i}: invalid span")
        spans.append((first, first + draw, cue["last"]))
    return spans


def inspect(file, frame, width, height):
    with OpenEXR.File(str(file)) as source:
        if len(source.parts) != 1 or set(source.channels()) != {"RGBA"}:
            raise ValueError("expected single-part RGBA")
        img = source.channels()["RGBA"].pixels
        if img.shape != (height, width, 4) or img.dtype != np.float16:
            raise ValueError(f"expected {width}x{height} HALF RGBA, got {img.shape} {img.dtype}")
        meta = source.header()
        if "Frame" in meta and int(meta["Frame"]) != frame:
            raise ValueError(f"header Frame={meta['Frame']} differs from filename")
        if not np.isfinite(img).all():
            raise ValueError("NaN or infinity in RGBA")
        alpha = img[:, :, 3].astype(np.float32)
        if alpha.min() < 0 or alpha.max() > 1:
            raise ValueError("alpha outside [0,1]")
        y, x = np.nonzero(alpha)
        box = [int(x.min()), int(y.min()), int(x.max()), int(y.max())] if len(x) else []
        return dict(visible_pixels=len(x), alpha_area=round(float(alpha.sum(dtype=np.float64)), 4),
                    bbox=box, samples=meta.get("cycles.ViewLayer.samples", ""),
                    color=meta.get("colorInteropID", ""))


def check(args):
    plan = load(args.timeline)
    spans = schedule(plan, load(args.paths))
    n = plan["frames"]
    requested = sorted(set(args.frames)) if args.frames else range(1, n + 1)
    if requested[0] < 1 or requested[-1] > n:
        raise ValueError("Use Blender frame numbers 1 through " + str(n))
    if not args.sequence.is_dir():
        raise ValueError("Missing EXR directory")
    if not hasattr(OpenEXR, "File"):
        raise ValueError("Requires the OpenEXR.File API, version 3.3 or newer")
    args.output.mkdir(parents=True, exist_ok=False)
    errors, notes, rows = [], [], []
    if not args.frames:
        expected = {f"ink_{f:04d}.exr" for f in requested}
        extra = [p.name for p in args.sequence.glob("ink_*.exr") if p.name not in expected]
        if extra:
            errors.append(f"{len(extra)} extra sequence files, e.g. {sorted(extra)[0]}")
    for f in requested:
        file = args.sequence / f"ink_{f:04d}.exr"
        active = any(start <= f <= last for start, end, last in spans)
        row = dict(blender=f, resolve=f-1, expected_ink=active, status="ok")
        rows.append(row)
        try:
            if not file.is_file():
                raise ValueError("missing EXR")
            row.update(inspect(file, f, plan["width"], plan["height"]))
            visible = row["visible_pixels"] > 0
            if visible and not active:
                raise ValueError("unexpected ink outside planned strokes")
            if not visible and active:
                if any(end <= f <= last for start, end, last in spans):
                    raise ValueError("blank frame after a scheduled stroke completed")
                notes.append(f"{f}: no pixels during partial draw, inspect tip size")
                row["status"] = "inspect"
            box = row["bbox"]
            if box and (0 in box[:2] or box[2] == plan["width"]-1 or box[3] == plan["height"]-1):
                notes.append(f"{f}: ink touches frame boundary")
                row["status"] = "inspect"
        except (ValueError, OSError, RuntimeError, TypeError) as exc:
            row["status"] = "error"
            errors.append(f"{f}: {exc}")
    fields = ["blender", "resolve", "expected_ink", "visible_pixels", "alpha_area",
              "bbox", "samples", "color", "status"]
    with (args.output / "ink.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        table = csv.DictWriter(stream, fieldnames=fields)
        table.writeheader()
        table.writerows(rows)
    report = dict(mode="selected" if args.frames else "full", checked=len(rows),
                  visible=sum(bool(row.get("visible_pixels")) for row in rows),
                  errors=errors, inspect=notes)
    (args.output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    print(f"{len(rows)} frames, {report['visible']} with ink, {len(errors)} errors, {len(notes)} to inspect")
    return 2 if errors else 0


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("timeline", "paths", "sequence", "output"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--frames", type=int, nargs="+", help="Check only these 1-based Blender frames")
    args = cli.parse_args()
    try:
        return check(args)
    except (OSError, ValueError, TypeError, IndexError, KeyError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
