"""Plan full-height 9:16 crops for a CFR edit. Validate supplied rectangles before rendering."""
from pathlib import Path
from fractions import Fraction
from math import ceil, floor
import argparse
import json
import subprocess as sp


def plan(p):
    w,h,n=p["width"],p["height"],p["frames"]
    tw,th=p["target"]
    if any(type(k) is not int or k<=0 for k in (w,h,n,tw,th)) or tw%2 or th%2 or tw*16!=th*9:
        raise ValueError("Use positive dimensions and even 9:16 output")
    cw=Fraction(h*tw,th)
    if cw.denominator!=1 or cw>w:
        raise ValueError("Need full-height crop with integral width, e.g. a 720p or 2160p source")
    cw=int(cw)
    k=Fraction(th,h)
    l,t,r,b=p["margins"]
    if any(type(v) is not int or v<0 for v in (l,t,r,b)) or l+r>=tw or t+b>=th:
        raise ValueError("Invalid output margins")
    rows=[]
    shots=p["shots"]
    if not shots or shots[0]["first"]!=0:
        raise ValueError("First shot must start on frame 0")
    for i,s in enumerate(shots):
        start=s["first"]
        stop=shots[i+1]["first"] if i+1<len(shots) else n
        x=s["left"]
        a,y,c,z=s["keep"]
        if any(type(v) is not int for v in (start,stop,x,a,y,c,z)) or not (
                0<=start<stop<=n and 0<=a<c<=w and 0<=y<z<=h):
            raise ValueError(f"Invalid frames or rectangle for shot {i+1}")
        lo=max(0,ceil(c-(tw-r)/k))
        hi=min(w-cw,floor(a-l/k))
        if lo>hi or y*k<t or z*k>th-b:
            raise ValueError(f"Shot {i+1}: rectangle cannot fit. Recompose or preserve full width.")
        if not lo<=x<=hi:
            raise ValueError(f"Shot {i+1}: left must be in [{lo},{hi}]")
        box=[float(v*k) for v in (a-x,y,c-x,z)]
        rows.append(dict(first=start,stop=stop,allowed_left=[lo,hi],crop=[x,0,x+cw,h],
                         mapped_box=[round(v,2) for v in box],label=s.get("label","")))
    return rows


def probe(fp,src):
    return json.loads(sp.check_output([fp,"-v","error","-show_streams","-of","json",str(src)]))["streams"]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan",type=Path)
    parser.add_argument("source",type=Path,nargs="?")
    parser.add_argument("output",type=Path,nargs="?")
    parser.add_argument("--ffmpeg",default="ffmpeg")
    parser.add_argument("--ffprobe",default="ffprobe")
    a=parser.parse_args()
    p=json.loads(a.plan.read_text(encoding="utf-8-sig"))
    rows=plan(p)
    print(json.dumps(rows,ensure_ascii=False,indent=2))
    if not a.source and not a.output:
        return
    if not a.source or not a.output or a.output.exists():
        parser.error("Supply input and a new output directory together")
    streams=probe(a.ffprobe,a.source)
    v=next(s for s in streams if s["codec_type"]=="video")
    audio=next((s for s in streams if s["codec_type"]=="audio"),None)
    if (audio is None or audio["codec_name"]!="aac" or v["pix_fmt"]!="yuv420p" or
        v.get("color_range")!="tv" or any(v.get(k)!="bt709" for k in ("color_space","color_transfer","color_primaries")) or
        v.get("sample_aspect_ratio","N/A") not in ("1:1","N/A") or
        any(d.get("rotation",0) for d in v.get("side_data_list",[])) or
        (v["width"],v["height"],int(v.get("nb_frames",0)))!=(p["width"],p["height"],p["frames"]) or
        any(Fraction(v[field])!=Fraction(p["fps"]) for field in ("avg_frame_rate","r_frame_rate"))):
        parser.error("Check source against plan. Use square-pixel, unrotated limited 709 yuv420p with AAC.")
    # 'n' is the zero-based frame index at the crop input. No interpolation across cuts.
    expr=str(rows[0]["crop"][0])
    for row in rows[1:]:
        expr=f"if(gte(n,{row['first']}),{row['crop'][0]},{expr})"
    cw=rows[0]["crop"][2]-rows[0]["crop"][0]
    tw,th=p["target"]
    vf=(f"format=yuv444p,crop=w={cw}:h=ih:x='{expr}':y=0:exact=1,"
        f"scale={tw}:{th}:flags=lanczos:in_range=tv:out_range=tv,setsar=1,format=yuv420p,"
        "setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709")
    d=a.output
    d.mkdir(parents=True,exist_ok=False)
    dest=d/"portrait.mp4"
    sp.run([a.ffmpeg,"-nostdin","-n","-loglevel","error","-i",str(a.source),
            "-map","0:v:0","-map","0:a:0","-vf",vf,"-fps_mode","passthrough",
            "-c:v","libx264","-preset","fast","-crf","16","-c:a","copy",
            "-color_range","tv","-color_primaries","bt709","-color_trc","bt709",
            "-colorspace","bt709","-movflags","+faststart",str(dest)],check=True)
    result=probe(a.ffprobe,dest)
    out=next(s for s in result if s["codec_type"]=="video")
    if (out["width"],out["height"],int(out["nb_frames"]),Fraction(out["avg_frame_rate"]))!=(
            tw,th,p["frames"],Fraction(p["fps"])):
        raise ValueError("Output failed dimensions, length or rate check")
    timeline=dict(width=tw,height=th,frames=p["frames"],fps=p["fps"],cues=[],impacts=[],
                  cuts=[row["first"] for row in rows[1:]])
    for name,data in [("timeline",timeline),("crop",rows)]:
        (d/(name+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")


if __name__=="__main__":
    main()
