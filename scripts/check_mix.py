"""Read back a short delivery. Check encoded audio identity and/or PCM sync."""
import argparse
import hashlib
import json
import re
import subprocess
from fractions import Fraction
from pathlib import Path


def run(cmd):
    proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True)
    log = proc.stderr.decode("utf-8", "replace")
    if proc.returncode:
        raise ValueError(log[-800:] or f"{cmd[0]} could not read media")
    return proc.stdout, log


def probe(file):
    raw, _ = run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(file)])
    streams = json.loads(raw)["streams"]
    video = [s for s in streams if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    return video, audio


def encoded_hash(path):
    """Hash the first demuxed audio stream, ignoring container metadata and PTS."""
    raw, _ = run(["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-i", str(path),
                  "-map", "0:a:0", "-c:a", "copy", "-f", "hash", "-hash", "SHA256", "-"])
    digest = re.fullmatch(rb"SHA256=([0-9a-fA-F]{64})", raw.strip())
    if not digest or digest[1].decode().lower() == hashlib.sha256(b"").hexdigest():
        raise ValueError("Missing or empty encoded audio in " + path.name)
    return digest[1].decode().lower()


def meter(file):
    _, log = run(["ffmpeg", "-hide_banner", "-nostats", "-nostdin", "-xerror", "-i", str(file),
                  "-map", "0:a:0", "-af", "ebur128=peak=true:framelog=verbose", "-f", "null", "-"])
    summary = log.rsplit("Summary:", 1)[-1]
    def value(key):
        match = re.search(r"(?m)^\s*" + key + r":\s*([-+]?(?:\d+(?:\.\d+)?|inf))", summary)
        if not match:
            raise ValueError("Cannot parse ebur128 " + key + ". Check FFmpeg build.")
        val = match.group(1)
        return None if "inf" in val else float(val)
    return {"integrated_lufs": value("I"), "lra_lu": value("LRA"), "true_peak_dbtp": value("Peak")}


def number(stream, name):
    try:
        return float(stream[name])
    except (ValueError, KeyError, TypeError):
        return None


def compare(file, ref, plan, pts_delta):
    import numpy as np
    rate = 12000
    def pcm(path):
        raw, _ = run(["ffmpeg", "-loglevel", "error", "-nostdin", "-xerror", "-i", str(path),
                      "-map", "0:a:0", "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"])
        return np.frombuffer(raw, dtype="<f4").astype("float64")
    x, y = pcm(ref), pcm(file)
    n = min(len(x), len(y))
    window = min(rate, n // 3)
    radius = min(rate // 4, n // 8)
    if n < rate:
        return [{"state": "too short for comparison"}]
    half = window // 2
    def bound(i):
        return max(half + radius, min(i, n - window + half - radius))
    centers = {bound(0), bound(n // 4), bound(n // 2), bound(3 * n // 4), bound(n)}
    for hit in plan.get("impacts", []):
        centers.add(bound(round(hit["resolve_offset"] * rate / plan["fps"])))
    for cut in plan.get("cuts", []):
        if type(cut) is not int or not 0 < cut < plan["frames"]:
            raise ValueError("Expected integer cut positions inside the timeline")
        centers.add(bound(round(cut * rate / plan["fps"])))
    rows = []
    for mid in sorted(centers):
        i = mid - half
        template = x[i:i+window].copy()
        template -= template.mean()
        region = y[i-radius:i+window+radius]
        row = {"center_s": round(mid / rate, 4)}
        rows.append(row)
        if np.mean(template**2) < 1e-10:
            row["state"] = "quiet reference"
            continue
        size = 1 << (len(region) + window - 2).bit_length()
        dots = np.fft.irfft(np.fft.rfft(region, size) * np.fft.rfft(template[::-1], size), size)
        dots = dots[window-1:len(region)]
        def sums(a):
            c = np.concatenate(([0.], np.cumsum(a)))
            return c[window:] - c[:-window]
        energy = np.maximum(sums(region**2) - sums(region)**2 / window, 1e-15)
        score = dots / np.sqrt(energy * np.dot(template, template))
        k = int(np.argmax(score))
        other = score[np.abs(np.arange(len(score)) - k) > rate * .01]
        row["correlation"] = round(float(score[k]), 4)
        if score[k] < .65 or (len(other) and score[k] - other.max() < .06) or k in (0, len(score)-1):
            row["state"] = "ambiguous peak"
            continue
        row["state"] = "matched"
        row["waveform_lag_ms"] = round((k - radius) * 1000 / rate, 3)
        if pts_delta is not None:
            row["lag_vs_video_ms"] = round(row["waveform_lag_ms"] + pts_delta * 1000, 3)
    return rows


def check(args):
    if args.output.exists():
        raise ValueError("Choose a new report directory")
    files = [args.video, args.timeline] + [p for p in (args.reference, args.source_audio) if p]
    if any(not p.is_file() for p in files):
        raise ValueError("Supply existing local files")
    plan = json.loads(args.timeline.read_text(encoding="utf-8-sig"))
    fps, frames = plan["fps"], plan["frames"]
    if isinstance(fps, str) and re.fullmatch(r"[1-9][0-9]*/[1-9][0-9]*",fps):
        fps = plan["fps"] = float(Fraction(fps))
    elif type(fps) is not int:
        raise ValueError("Use integer fps or a positive rational string like 24000/1001")
    if type(frames) is not int or min(fps, frames) <= 0:
        raise ValueError("Use a positive integer frame count and positive rate")
    videos, audios = probe(args.video.resolve())
    errors, notes = [], []
    def fields(s):
        keys = ("index", "codec_name", "start_time", "duration", "sample_rate", "channel_layout",
                "channels", "width", "height", "avg_frame_rate", "nb_frames", "pix_fmt", "color_space",
                "color_primaries", "color_transfer", "color_range")
        return {k: s[k] for k in keys if k in s}
    report = dict(file=args.video.name, expected_duration_s=frames/fps,
                  video=[fields(s) for s in videos], audio=[fields(s) for s in audios],
                  errors=errors, inspect=notes)
    if len(videos) != 1:
        errors.append(f"Expected one video stream, got {len(videos)}")
    if not audios:
        errors.append("Missing audio stream")
    if len(audios) > 1:
        notes.append("Multiple audio streams. Only the first was measured.")
    for name, streams in [("video", videos), ("audio", audios)]:
        if not streams:
            continue
        duration = number(streams[0], "duration")
        if duration is None:
            notes.append(f"Unknown {name} duration")
        elif abs(duration - frames / fps) > 1/fps + 1e-6:
            errors.append(f"{name} duration differs from plan by over one frame")
    delta = None
    if videos:
        v = videos[0]
        if (v["width"], v["height"]) != (plan["width"], plan["height"]):
            errors.append("Video size mismatch")
        if v.get("avg_frame_rate", "0/0") in ("0/0", "N/A"):
            notes.append("Unknown average frame rate")
        elif abs(float(Fraction(v["avg_frame_rate"])) - fps) > .001:
            errors.append("Average fps mismatch")
        if number(v, "nb_frames") not in (None, frames):
            errors.append("Declared video frame count mismatch")
        for key in ("color_space", "color_transfer", "color_primaries", "color_range"):
            if v.get(key, "unknown") in ("unknown", "unspecified"):
                notes.append("Unspecified " + key)
    if audios:
        a = audios[0]
        if args.source_audio:
            source = args.source_audio.resolve()
            _, originals = probe(source)
            if not originals:
                raise ValueError("No source audio stream in " + source.name)
            expected = encoded_hash(source)
            actual = encoded_hash(args.video.resolve())
            fields_to_check = ("codec_name", "profile", "sample_rate", "channels", "channel_layout")
            diff = [key for key in fields_to_check if originals[0].get(key) != a.get(key)]
            report["encoded_audio"] = dict(source=source.name, stream="0:a:0",
                                            source_sha256=expected, delivery_sha256=actual,
                                            payload_equal=expected == actual, format_differences=diff)
            if diff:
                errors.append("Original audio format changed: " + ", ".join(diff))
            if expected != actual:
                errors.append("First audio payload differs from source")
            if not args.reference:
                notes.append("Payload check excludes timestamps. Add --reference for waveform sync.")
        elif a.get("channels") != getattr(args,"channels",2) or number(a, "sample_rate") != 48000:
            notes.append(f"Check target layout or rate, expected {getattr(args,'channels',2)} channel(s) at 48 kHz")
        if videos:
            starts = [number(s, "start_time") for s in (a, videos[0])]
            if None not in starts:
                delta = starts[0] - starts[1]
                report["audio_minus_video_start_ms"] = round(delta * 1000, 3)
                if abs(delta) >= .5 / fps:
                    notes.append("Stream start offset reaches half a frame")
            else:
                notes.append("Stream start unknown. Waveform lag excludes container offsets.")
        levels = meter(args.video.resolve())
        report["first_audio"] = levels
        if levels["true_peak_dbtp"] is None:
            errors.append("No finite true peak. Check silent mix.")
        elif levels["true_peak_dbtp"] >= 0:
            notes.append("True peak reaches 0 dBTP. Check for clipping and allow headroom.")
        if args.reference:
            _, ref_audio = probe(args.reference.resolve())
            if len(ref_audio) != 1 or not ref_audio[0]["codec_name"].startswith("pcm_"):
                raise ValueError("Use a single PCM reference mix starting at picture frame 0")
            duration = number(ref_audio[0], "duration")
            if duration is not None and abs(duration-frames/fps) > 1/fps + 1e-6:
                errors.append("Reference duration differs from plan by over one frame")
            matches = compare(args.video.resolve(), args.reference.resolve(), plan, delta)
            report["reference"] = args.reference.name
            report["matches"] = matches
            for row in matches:
                if row["state"] != "matched":
                    notes.append(f"Check sync near {row.get('center_s', '?')}s: {row['state']}")
                elif abs(row.get("lag_vs_video_ms", row["waveform_lag_ms"])) >= 500/fps:
                    notes.append(f"Check sync near {row['center_s']}s: lag reaches half a frame")
    args.output.mkdir(parents=True, exist_ok=False)
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    (args.output / "mix.json").write_text(text, encoding="utf8")
    print(text)
    return 2 if errors else 0


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("video", type=Path)
    cli.add_argument("timeline", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--channels", type=int, choices=(1, 2), default=2, help="Expected 48 kHz mix channel count without --source-audio")
    cli.add_argument("--reference", type=Path, help="Optional exact pre-encode PCM WAV mix, requires NumPy")
    cli.add_argument("--source-audio", type=Path, help="Require an exact copy of the first encoded audio stream from this file")
    try:
        return check(cli.parse_args())
    except (OSError, ValueError, KeyError, ImportError, TypeError, ZeroDivisionError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
