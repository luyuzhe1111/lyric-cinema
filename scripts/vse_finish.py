"""Remove only verified silent PCM padding and remux a checked SDR picture."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess as sp
import wave
from tide_grade import probe


def trim(src,expected):
    with wave.open(str(src),"rb") as f:
        if (f.getframerate(),f.getsampwidth(),f.getnchannels(),f.getcomptype())!=(48000,2,2,"NONE"):
            raise ValueError("Expected stereo PCM16, 48000 Hz")
        extra=f.getnframes()-expected
        if not 0<=extra<=4096:
            raise ValueError(f"Unexpected WAV length, difference {extra} samples per channel")
        data=f.readframes(expected)
        tail=f.readframes(extra)
        if len(data)!=expected*4 or len(tail)!=extra*4 or any(tail):
            raise ValueError("Truncated WAV or non-silent tail. Inspect mix manually.")
    return data,extra


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("project","render","output"):
        p.add_argument(arg,type=Path)
    p.add_argument("--probe",default="ffprobe")
    p.add_argument("--ffmpeg",default="ffmpeg")
    a=p.parse_args()
    spec=json.loads((a.project/"edit.json").read_text(encoding="utf8"))
    fps=Fraction(spec["fps"])
    n=spec["frames"]
    duration=n/fps
    src=a.render/"picture.mp4"
    if probe(src,a.probe)!=(n,fps,spec["width"],spec["height"]):
        p.error("Render does not match original timing or size")
    expected=round(duration*48000)
    data,extra=trim(a.render/"mix.wav",expected)
    d=a.output
    d.mkdir(parents=True,exist_ok=False)
    with wave.open(str(d/"exact.wav"),"wb") as f:
        f.setparams((2,2,48000,0,"NONE","not compressed"))
        f.writeframes(data)
    dest=d/"final.mp4"
    sp.run([a.ffmpeg,"-nostdin","-v","error","-n","-i",str(src),"-i",str(d/"exact.wav"),
            "-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-b:a","192k",
            "-movie_timescale","48000","-movflags","+faststart",str(dest)],check=True)
    streams=json.loads(sp.check_output([a.probe,"-v","error","-show_streams","-of","json",str(dest)]))["streams"]
    if ([i["codec_type"] for i in streams]!=["video","audio"] or
        any(int(i["start_pts"])!=0 or abs(int(i["duration_ts"])*Fraction(i["time_base"])-duration)>Fraction(1,48000)
            for i in streams) or probe(dest,a.probe)!=(n,fps,spec["width"],spec["height"])):
        raise ValueError("Check final display times, do not deliver")
    report=dict(frames=n,rate=str(fps),seconds=float(duration),pcm_frames=expected,silent_padding_removed=extra,
                stream_seconds=[float(i["duration"]) for i in streams])
    (d/"timing.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print(report)


if __name__=="__main__":
    main()
