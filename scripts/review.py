"""Read a local clip sequentially. Make a contact sheet and check a cues.py export."""
import argparse
import csv
import json
import math
import re
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np


def targets(plan):
    n = plan["frames"]
    if type(n) is not int or n < 1:
        raise ValueError("Invalid timeline length")
    points = {0, n - 1}
    for d in plan.get("impacts", []):
        t = d["resolve_offset"]
        if type(t) is not int or not 0 <= t < n or d["blender_frame"] != t + 1:
            raise ValueError("Invalid impact in timeline.json")
        points.update(range(max(0, t - 2), min(n, t + 3)))
    for c in plan["cues"]:
        a, b = c["first"] - 1, c["last"]
        if not 0 <= a < b <= n:
            raise ValueError("Bad cue bounds")
        points.update((max(0, a - 1), a, b - 1, min(n - 1, b)))
    return sorted(points)


def thumbnail(img, index, fps, event):
    h, w = img.shape[:2]
    scale = min(360 / w, 204 / h)
    x, y = max(1, round(w * scale)), max(1, round(h * scale))
    tile = np.zeros((236, 368, 3), np.uint8)
    left, top = (368 - x) // 2, (204 - y) // 2
    tile[top:top+y, left:left+x] = cv2.resize(img, (x, y), interpolation=cv2.INTER_AREA)
    label = f"F{index}  {index/fps:.3f}s" + ("   " + event if event else "")
    color = (64, 210, 255) if event else (222, 222, 222)
    cv2.putText(tile, label, (8, 225), cv2.FONT_HERSHEY_SIMPLEX, .55, color, 1, cv2.LINE_AA)
    return tile


def extend_run(runs, index):
    """Record contiguous hits as half-open intervals in source frame order."""
    if runs and runs[-1][1] == index:
        runs[-1][1] += 1
    else:
        runs.append([index, index + 1])


def review(opts):
    if not opts.video.is_file():
        raise ValueError("Expected a local video file")
    if opts.output.exists():
        raise ValueError("Use a new output folder")
    plan = None
    impacts = set()
    cuts = sorted(set(opts.cuts or []))
    if any(t < 0 for t in cuts):
        raise ValueError("Cuts are zero-based, non-negative indices")
    radius = 2 if opts.radius is None else opts.radius
    if not 0 <= radius <= 24:
        raise ValueError("Choose a cut radius from 0 to 24 frames")
    picks = []
    if opts.timeline or opts.frames is not None or cuts:
        if any(v is not None for v in (opts.start, opts.stop, opts.count)):
            raise ValueError("Do not mix --timeline, --cuts or --frames with interval sampling")
    if opts.frames is not None:
        if min(opts.frames) < 0:
            raise ValueError("Use non-negative frame indices")
        picks = sorted(set(opts.frames))
    if opts.timeline:
        plan = json.loads(opts.timeline.read_text(encoding="utf-8-sig"))
        if isinstance(plan["fps"], str):
            if not re.fullmatch(r"[1-9][0-9]*/[1-9][0-9]*",plan["fps"]):
                raise ValueError("Use a positive rational rate like 24000/1001")
            plan["fps"] = float(Fraction(plan["fps"]))
        picks = sorted(set(picks).union(targets(plan)))
        extra = plan.get("cuts", [])
        if any(type(i) is not int or not 0 < i < plan["frames"] for i in extra):
            raise ValueError("Expected integer cut positions inside the timeline")
        cuts = sorted(set(cuts).union(extra))
        impacts = {d["resolve_offset"] for d in plan.get("impacts", [])}
    if opts.radius is not None and not cuts:
        raise ValueError("--radius requires --cuts or timeline cuts")
    cap = cv2.VideoCapture(str(opts.video))
    try:
        if not cap.isOpened():
            raise ValueError("Cannot open video with OpenCV. Try an accessible CFR review proxy.")
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not math.isfinite(fps) or fps <= 0:
            raise ValueError("Missing usable nominal fps")
        if not picks and not cuts:
            start = 0 if opts.start is None else opts.start
            stop = opts.stop
            count = 5 if opts.count is None else opts.count
            if stop is None:
                length = cap.get(cv2.CAP_PROP_FRAME_COUNT)
                if not math.isfinite(length) or length < 1:
                    raise ValueError("Unknown length. Supply --stop explicitly.")
                stop = round(length)
            if not 0 <= start < stop or not 2 <= count <= 60:
                raise ValueError("Need 0 <= start < stop and 2 <= count <= 60")
            picks = sorted({start + round(i * (stop - start - 1) / (count - 1)) for i in range(count)})
        out = opts.output
        out.mkdir(parents=True, exist_ok=False)
        required = set(picks).union(cuts)
        wanted = required.copy()
        for t in cuts:
            wanted.update(range(max(0, t - radius), t + radius + 1))
        last_pick = max(wanted)
        n = 0
        rows = []
        errors = []
        page = None
        dims = None
        dark = []
        repeats = []
        prev_img = None
        while opts.scan or plan is not None or cuts or n <= last_pick:
            ok, img = cap.read()
            if not ok:
                break
            size = [img.shape[1], img.shape[0]]
            if dims is None:
                dims = size
            if size != dims and "variable frame size" not in errors:
                errors.append("variable frame size")
            if opts.scan:
                if int(img.max()) <= 8:
                    extend_run(dark, n)
                if prev_img is not None and np.array_equal(img, prev_img):
                    extend_run(repeats, n)
                prev_img = img
            if n in wanted:
                k = len(rows)
                pos = k % 12
                if pos == 0:
                    page = np.zeros((236 * 4, 368 * 3, 3), np.uint8)
                name = f"sheet_{k // 12 + 1:03d}.jpg"
                x, y = (pos % 3) * 368, (pos // 3) * 236
                event = "DROP" if n in impacts else ("CUT" if n in cuts else "")
                page[y:y+236, x:x+368] = thumbnail(img, n, fps, event)
                rows.append((name, pos + 1, n, f"{n/fps:.6f}", event))
                if pos == 11:
                    cv2.imencode(".jpg", page)[1].tofile(str(out / name))
                    page = None
            n += 1
        if page is not None:
            cv2.imencode(".jpg", page[:y+236])[1].tofile(str(out / name))
        missing = sorted(required.difference(row[2] for row in rows))
        if missing:
            errors.append(f"Requested frames outside decoded range: {missing}")
        if plan is not None:
            if n != plan["frames"]:
                errors.append(f"decoded {n} frames, planned {plan['frames']}")
            if abs(fps - plan["fps"]) > .001:
                errors.append(f"nominal fps {fps}, planned {plan['fps']}")
            if dims != [plan["width"], plan["height"]]:
                errors.append(f"size {dims}, planned {[plan['width'], plan['height']]}")
        with (out / "frames.csv").open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(["sheet", "tile", "frame_zero_based", "nominal_s", "planned_event"])
            writer.writerows(rows)
        mode = "timeline" if plan else ("cuts" if cuts else ("frames" if opts.frames else "sample"))
        report = dict(source=opts.video.name, mode=mode, nominal_fps=fps,
                      fps_approx=str(Fraction(fps).limit_denominator(1001)),
                      size=dims, frames_read=n, samples=len(rows),
                      errors=errors, note="Nominal CFR only. Check actual cuts, text, color, motion and audio manually.")
        if cuts:
            marks = [t for t in cuts if t < n]
            report["cut_radius"] = radius
            report["cut_intervals"] = [
                dict(first=a, stop=b, frames=b-a, seconds=round((b-a)/fps, 4))
                for a, b in zip(marks, marks[1:] + [n])]
            report["cut_note"] = "Supplied cut frames to next supplied cut or EOF. Not automatic detection."
        if opts.scan:
            declared = cap.get(cv2.CAP_PROP_FRAME_COUNT)
            report["scan"] = dict(near_black=dark, identical_to_previous=repeats,
                                  ranges="[start,stop), zero-based. Inspect before trimming.",
                                  container_frame_estimate=round(declared) if math.isfinite(declared) and declared > 0 else None)
        (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False))
        return 2 if errors else 0
    finally:
        cap.release()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--start", type=int)
    p.add_argument("--stop", type=int)
    p.add_argument("--count", type=int)
    p.add_argument("--timeline", type=Path)
    p.add_argument("--frames", type=int, nargs="+", help="Exact zero-based indices, combined with timeline and cuts")
    p.add_argument("--cuts", type=int, nargs="+", help="Zero-based first frames of shots. Read to EOF for intervals")
    p.add_argument("--radius", type=int, help="Frames either side of each supplied cut (default 2, range 0-24)")
    p.add_argument("--scan", action="store_true", help="Scan the full video for near-black and exactly repeated frames")
    try:
        return review(p.parse_args())
    except (OSError, KeyError, TypeError, ValueError, cv2.error) as err:
        p.error(str(err))


if __name__ == "__main__":
    raise SystemExit(main())
