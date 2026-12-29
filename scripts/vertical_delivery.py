"""Make a 9:16 phone delivery without cropping the lyric area out of a 16:9 master."""
import argparse
import json
import subprocess as sp
from fractions import Fraction
from pathlib import Path


def probe(path, ffprobe):
    raw = sp.check_output([ffprobe, "-v", "error", "-select_streams", "v:0",
                           "-show_streams", "-of", "json", str(path)])
    v = json.loads(raw)["streams"][0]
    expected = (1280, 720, "yuv420p", "tv", Fraction(24000, 1001))
    actual = (int(v["width"]), int(v["height"]), v.get("pix_fmt"),
              v.get("color_range"), Fraction(v["avg_frame_rate"]))
    if actual != expected or any(v.get(k) != "bt709"
                                 for k in ("color_space", "color_transfer",
                                           "color_primaries")):
        raise ValueError("Use a 1280x720, 24000/1001, limited BT.709 yuv420p master")
    return v


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--ffmpeg", default="ffmpeg")
    cli.add_argument("--ffprobe", default="ffprobe")
    args = cli.parse_args()
    if args.output.exists():
        cli.error("Choose a new output path")
    probe(args.source, args.ffprobe)
    filt = (
        "[0:v]split=2[bg][fg];"
        "[bg]scale=720:1280:force_original_aspect_ratio=increase,"
        "crop=720:1280,boxblur=20:10,eq=brightness=-0.12:saturation=0.65[bg2];"
        "[fg]scale=720:405:flags=lanczos[fg2];"
        "[bg2][fg2]overlay=0:437,format=yuv420p,"
        "setparams=range=limited:color_primaries=bt709:"
        "color_trc=bt709:colorspace=bt709[v]"
    )
    cmd = [args.ffmpeg, "-hide_banner", "-loglevel", "error", "-n",
           "-i", str(args.source), "-filter_complex", filt, "-map", "[v]",
           "-map", "0:a:0", "-c:v", "libx264", "-crf", "18", "-preset", "fast",
           "-c:a", "copy", "-movflags", "+faststart", "-color_range", "tv",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc",
           "bt709", str(args.output)]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    sp.run(cmd, check=True)
    print(f"Wrote 720x1280 vertical delivery to {args.output}")


if __name__ == "__main__":
    main()
