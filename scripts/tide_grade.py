"""Create a 33-point SDR creative LUT and animate its strength over a checked CFR shot."""
import argparse
import csv
import json
import math
from fractions import Fraction
from pathlib import Path
import subprocess as sp
import numpy as np

LUT="ebb-silver-33.cube"


def finish(rgb):
    # Full-range, display-referred R'G'B', not a log conversion or a radiance model.
    y=rgb @ np.array([.2126,.7152,.0722])
    level=np.interp(y,[0,.075,.18,.35,.58,.78,.93,1],[.007,.063,.146,.298,.514,.732,.915,.994])
    window=np.maximum(0,np.sin(np.pi*y))**.82
    saturation=.31+.10*(1-window)
    # Offset has approximately zero Rec.709 luma. Keep some warmth in the brightest spray.
    tint=np.array([-.112,.020,.132])
    c=(rgb-y[...,None])*saturation[...,None]+window[...,None]*tint
    c-= (c@np.array([.2126,.7152,.0722]))[...,None]
    # Reduce chroma uniformly if any channel would leave the output gamut.
    pos=c.max(axis=-1).clip(min=1e-8)
    neg=(-c.min(axis=-1)).clip(min=1e-8)
    scale=np.minimum(1,np.minimum(level/neg,(1-level)/pos))
    return (level[...,None]+scale[...,None]*c).clip(0,1)


def make_lut(d):
    b,g,r=np.meshgrid(*([np.linspace(0,1,33)]*3),indexing="ij")
    data=finish(np.stack([r,g,b],axis=-1).reshape(-1,3))
    assert data.shape==(35937,3) and np.isfinite(data).all()
    with (d/LUT).open("x",encoding="ascii",newline="\n") as f:
        f.write('TITLE "Ebb Silver - SDR Rec709"\nLUT_3D_SIZE 33\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n')
        np.savetxt(f,data,fmt="%.8f")


def verify_lut(d,ff):
    # Actual filter round trip on all grid nodes, in packed RGB. Detect a swapped axis or channel.
    b,g,r=np.meshgrid(*([np.linspace(0,1,33)]*3),indexing="ij")
    patch=np.rint(np.stack([r,g,b],axis=-1).reshape(-1,3)*65535).astype("<u2")
    raw=sp.run([ff,"-v","error","-nostdin","-f","rawvideo","-pix_fmt","rgb48le","-s","1089x33",
                "-i","pipe:0","-vf",f"lut3d=file={LUT}:interp=tetrahedral","-frames:v","1",
                "-f","rawvideo","-pix_fmt","rgb48le","pipe:1"],input=patch.tobytes(),cwd=d,
                capture_output=True,check=True).stdout
    out=np.frombuffer(raw,dtype="<u2").reshape(-1,3)
    delta=abs(out.astype(float)-65535*finish(patch.astype(float)/65535))
    if out.shape!=patch.shape or delta.max()>12:
        raise ValueError(f"LUT check failed: {delta.max():.2f} / 65535")
    return dict(grid_nodes=len(patch),max_code_error_16bit=round(float(delta.max()),4),
                mean_code_error_16bit=round(float(delta.mean()),4))


def probe(src,ffprobe):
    args=[ffprobe,"-v","error","-select_streams","v:0","-show_streams","-show_frames",
          "-show_entries","stream=width,height,pix_fmt,avg_frame_rate,time_base,color_range,color_space,color_transfer,color_primaries:frame=best_effort_timestamp:stream_side_data=rotation",
          "-of","json",str(src)]
    info=json.loads(sp.check_output(args))
    v=info["streams"][0]
    if (v.get("pix_fmt")!="yuv420p" or v.get("color_range")!="tv" or
        any(v.get(k)!="bt709" for k in ("color_primaries","color_transfer","color_space")) or
        any(side.get("rotation",0) for side in v.get("side_data_list",[]))):
        raise ValueError("Expected unrotated limited-range 8-bit BT.709 yuv420p SDR")
    pts=np.array([int(row["best_effort_timestamp"]) for row in info["frames"]],dtype=np.int64)
    fps=Fraction(v["avg_frame_rate"])
    times=pts*float(Fraction(v["time_base"]))*float(fps)
    if len(times)<2 or abs(times-np.arange(len(pts))).max()>.05:
        raise ValueError("Use a zero-start CFR video with regular presentation timestamps")
    return len(pts),fps,v["width"],v["height"]


def render(a):
    d=a.output.resolve()
    src=a.video.resolve()
    first,end=a.ramp
    n,fps,w,h=probe(src,a.probe)
    if not (0<=first<end<n and 0<=a.strength<=1 and 0<=a.crf<=30 and
            sorted(set(a.cuts))==a.cuts and all(0<i<n for i in a.cuts)):
        raise ValueError("Check frame ramp, strength, CRF and cut positions")
    d.mkdir(parents=True,exist_ok=False)
    make_lut(d)
    check=verify_lut(d,a.ffmpeg)
    with (d/"strength.csv").open("x",encoding="utf8",newline="") as f:
        rows=csv.writer(f)
        rows.writerow(["frame","seconds","strength"])
        for i in range(n):
            u=min(1,max(0,(i-first)/(end-first)))
            rows.writerow([i,round(i/float(fps),7),round(a.strength*(.5-.5*math.cos(math.pi*u)),8)])
    # Use timestamps in seconds, so this does not depend on the filter's numbering convention.
    ramp=f"clip((T*{fps.numerator}/{fps.denominator}-{first})/{end-first},0,1)"
    expr=f"A+(B-A)*{a.strength}*(0.5-0.5*cos(PI*{ramp}))"
    vf=("scale=in_range=tv:in_color_matrix=bt709:out_range=pc:flags=bicubic+accurate_rnd+full_chroma_int,"
        "format=gbrp16le,split[orig][lut];"
        f"[lut]lut3d=file={LUT}:interp=tetrahedral[cold];"
        f"[orig][cold]blend=all_expr='{expr}',"
        "scale=in_range=pc:out_range=tv:out_color_matrix=bt709:flags=bicubic+accurate_rnd,"
        "format=yuv420p,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709")
    (d/"filter.txt").write_text(vf,encoding="utf8")
    cmd=[a.ffmpeg,"-nostdin","-v","error","-n","-noautorotate","-i",str(src),"-map","0:v:0","-map","0:a?",
         "-vf",vf,"-fps_mode","passthrough","-c:v","libx264","-crf",str(a.crf),"-preset","fast",
         "-color_range","tv","-color_primaries","bt709","-colorspace","bt709","-color_trc","bt709",
         "-pix_fmt","yuv420p","-c:a","copy","-movflags","+faststart","ebb.mp4"]
    sp.run(cmd,cwd=d,check=True)
    if probe(d/"ebb.mp4",a.probe)!=(n,fps,w,h):
        raise ValueError("Output timeline differs from input")
    plan=dict(fps=str(fps),width=w,height=h,frames=n,cuts=a.cuts,cues=[],impacts=[])
    (d/"timeline.json").write_text(json.dumps(plan,indent=2),encoding="utf8")
    report=dict(source=src.name,ramp=a.ramp,strength=a.strength,crf=a.crf,lut=check,**plan)
    (d/"grade.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print(json.dumps(report))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--ramp",nargs=2,type=int,required=True,metavar=("FIRST","END"))
    p.add_argument("--strength",type=float,default=1)
    p.add_argument("--crf",type=int,default=14)
    p.add_argument("--cuts",type=int,nargs="*",default=[])
    p.add_argument("--ffmpeg",default="ffmpeg")
    p.add_argument("--probe",default="ffprobe")
    args=p.parse_args()
    if Path(args.ffmpeg).is_file():
        args.ffmpeg=str(Path(args.ffmpeg).resolve())
    render(args)
