"""Make a local phone-size pressure proxy and a first-frame cover from a 9:16 master."""
import argparse
import json
import subprocess as sp
from fractions import Fraction
from pathlib import Path


def probe(path, ffprobe):
    raw = sp.check_output([ffprobe, "-v", "error", "-select_streams", "v:0",
                           "-show_streams", "-of", "json", str(path)])
    v = json.loads(raw)["streams"][0]
    actual = (int(v["width"]), int(v["height"]), v.get("pix_fmt"),
              v.get("color_range"), Fraction(v["avg_frame_rate"]))
    if actual != (720, 1280, "yuv420p", "tv", Fraction(24000, 1001)):
        raise ValueError("Use a 720x1280, 24000/1001, limited BT.709 yuv420p master")
    if any(v.get(k) != "bt709" for k in ("color_space", "color_transfer", "color_primaries")):
        raise ValueError("Master must carry BT.709 color tags")
    return int(v["nb_frames"]), float(v["duration"])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path, help="new directory for proxy, cover and report")
    cli.add_argument("--ffmpeg", default="ffmpeg")
    cli.add_argument("--ffprobe", default="ffprobe")
    args = cli.parse_args()
    if args.output.exists():
        cli.error("Choose a new output directory")
    frames, duration = probe(args.source, args.ffprobe)
    args.output.mkdir(parents=True)
    proxy = args.output / "mobile-pressure.mp4"
    cover = args.output / "cover.jpg"
    vf = ("scale=540:960:flags=lanczos,format=yuv420p,setparams=range=limited:"
          "color_primaries=bt709:color_trc=bt709:colorspace=bt709")
    cmd = [args.ffmpeg, "-hide_banner", "-loglevel", "error", "-n", "-i",
           str(args.source), "-map", "0:v:0", "-map", "0:a:0", "-vf", vf,
           "-c:v", "libx264", "-crf", "28", "-preset", "slow", "-maxrate",
           "1200k", "-bufsize", "2400k", "-c:a", "aac", "-b:a", "96k",
           "-ar", "48000", "-ac", "2", "-movflags", "+faststart",
           "-color_range", "tv", "-colorspace", "bt709", "-color_primaries",
           "bt709", "-color_trc", "bt709", str(proxy)]
    sp.run(cmd, check=True)
    sp.run([args.ffmpeg, "-hide_banner", "-loglevel", "error", "-n", "-i",
            str(args.source), "-vf", "select=eq(n\\,0),scale=720:1280:flags=lanczos",
            "-frames:v", "1", "-q:v", "2", str(cover)], check=True)
    report = {"source": args.source.name, "master_frames": frames,
              "master_duration_s": duration, "proxy": proxy.name,
              "proxy_size": [540, 960], "proxy_video_crf": 28,
              "proxy_maxrate": "1200k", "cover": cover.name,
              "safe_zone": {"left": 48, "right": 48, "top": 160,
                            "bottom": 220},
              "note": "Local compression pressure test. It is not a platform transcode result."}
    (args.output / "mobile-qc.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
