"""Compile relative millisecond cues into a single frame clock and a Resolve subtitle track."""
import argparse
import csv
import json
from pathlib import Path


def check(condition, why):
    if not condition:
        raise ValueError(why)


def stamp(ms):
    s, ms = divmod(ms, 1000)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def compile_plan(p):
    fps = p["fps"]
    check(type(fps) is int and 1 <= fps <= 120, "Use integer fps, e.g. 24, 25, 30, 50 or 60")
    for k in ["width", "height"]:
        check(type(p[k]) is int and p[k] >= 16 and p[k] % 2 == 0, k + " must be positive and even")
    def frame(t):
        check(type(t) is int and t >= 0, "Use non-negative integer milliseconds")
        return (t * fps + 500) // 1000
    n = frame(p["duration_ms"])
    check(n > 0 and p["cues"], "Missing duration or lyrics")
    result = dict(p, frames=n, cues=[], impacts=[])
    for ms, word, shot in p.get("drops", []):
        f = frame(ms)
        check(f < n and word and shot, "Invalid landscape / ink impact")
        check(not result["impacts"] or f > result["impacts"][-1]["resolve_offset"], "Duplicate or unsorted impact")
        result["impacts"].append(dict(ms=ms, word=word, shot=shot, blender_frame=f+1, resolve_offset=f))
    last = 0
    subs = []
    for i, c in enumerate(p["cues"], 1):
        a, b = frame(c["in"]), frame(c["out"])
        check(last <= c["in"] < c["out"] <= p["duration_ms"] and a < b, f"Cue {i}: overlap, outside audio or subframe")
        check(isinstance(c["text"], str) and c["text"].strip(), f"Cue {i}: missing text")
        last = c["out"]
        events = []
        prev = c["in"]
        for token, ms in c.get("hits", []):
            f = frame(ms)
            check(token and prev <= ms < last and a <= f < b, f"Cue {i}: hit outside cue or out of order")
            prev = ms
            events.append(dict(token=token, frame=f+1))
        result["cues"].append(dict(c, first=a+1, last=b, events=events))
        sub = c.get("subtitle", c["text"])
        if sub:
            start, stop = [stamp((f * 1000 + fps // 2) // fps) for f in (a,b)]
            subs.append(f"{len(subs)+1}\n{start} --> {stop}\n{sub.strip()}\n\n")
    for impact in result["impacts"]:
        check(any(c["first"] <= impact["blender_frame"] <= c["last"] for c in result["cues"]), "Impact outside lyric cue")
    return result, "".join(subs)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result, sub = compile_plan(json.loads(args.plan.read_text(encoding="utf-8-sig")))
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "timeline.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    if sub:
        (args.output / "lyrics.srt").write_text(sub, encoding="utf-8-sig")
    with (args.output / "cuts.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["事件", "Blender帧", "达芬奇相对帧", "文字", "镜头"])
        rows = [("进句", c["first"], c["first"]-1, c["text"], c.get("shot","")) for c in result["cues"]]
        rows.extend(("鼓点大景", d["blender_frame"], d["resolve_offset"], d["word"], d["shot"]) for d in result["impacts"])
        w.writerows(sorted(rows, key=lambda row: row[1]))
    print(f"{result['frames']} frames at {result['fps']} fps | {len(result['cues'])} cues")


if __name__ == "__main__":
    main()
