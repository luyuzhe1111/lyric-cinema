"""Rebuild the 18.018 s coast edit or measure a cut on a local 8-bit BT.709 master."""
import argparse
import hashlib
import json
import subprocess as sp
from pathlib import Path
from fractions import Fraction

import numpy as np


def probe(path, ffprobe):
    raw=sp.check_output([ffprobe,"-v","error","-select_streams","v:0","-show_streams","-of","json",str(path)])
    v=json.loads(raw)["streams"][0]
    if v["pix_fmt"]!="yuv420p" or v.get("color_range")!="tv" or any(
            v.get(k)!="bt709" for k in ("color_space","color_transfer","color_primaries")):
        raise ValueError("Use 8-bit limited-range yuv420p SDR BT.709 input")
    if Fraction(v["avg_frame_rate"])!=Fraction(v["r_frame_rate"]):
        raise ValueError("Check rate and conform to constant frame rate first")
    return v["width"],v["height"],Fraction(v["avg_frame_rate"])


def frames(path,start,stop,w,h,ff):
    if not 0<=start<stop or w%2 or h%2:
        raise ValueError("Check frame interval and dimensions")
    args=[ff,"-nostdin","-loglevel","error","-noautorotate","-i",str(path),"-map","0:v:0","-an",
          "-vf",f"trim=start_frame={start}:end_frame={stop}","-fps_mode","passthrough",
          "-f","rawvideo","-pix_fmt","yuv420p","pipe:1"]
    with sp.Popen(args,stdout=sp.PIPE) as reader:
        for i in range(start,stop):
            b=reader.stdout.read(w*h*3//2)
            if len(b)!=w*h*3//2:
                raise ValueError(f"Short input at {i}")
            yield np.frombuffer(b,np.uint8).reshape(h*3//2,w)
        if reader.wait():
            raise ValueError("Video decode failed")


def stats(group,box):
    l,t,r,b=box
    hist=np.zeros(256,np.int64)
    roi=hist.copy()
    ch=[]
    for p in group:
        h,w=p.shape[0]*2//3,p.shape[1]
        if not (0<=l<r<=w and 0<=t<b<=h and all(i%2==0 for i in box)):
            raise ValueError("Use even ROI edges inside the decoded frame")
        hist+=np.bincount(p[:h].ravel(),minlength=256)
        roi+=np.bincount(p[t:b,l:r].ravel(),minlength=256)
        uv=p[h:].reshape(2,h//2,w//2)[:,t//2:b//2,l//2:r//2]
        ch.append(uv.mean(axis=(1,2)))
    def describe(a):
        p=np.searchsorted(a.cumsum(),np.ceil(a.sum()*np.array([.05,.5,.95])))
        return dict(p05_p50_p95=p.tolist(),mean=round(float(a@np.arange(256)/a.sum()),2))
    return dict(frames=len(ch),full=describe(hist),roi=describe(roi),
                roi_uv=np.mean(ch,axis=0).round(2).tolist())


def inspect(args):
    w,h,fps=probe(args.video,args.probe)
    n=args.window
    if n<1 or n>120 or args.cut<n:
        raise ValueError("Check cut and window, use 1 to 120 frames per side")
    out={"fps":str(fps),"roi":args.roi,"cut":args.cut}
    for label,start in (("outgoing",args.cut-n),("incoming",args.cut)):
        out[label]=stats(frames(args.video,start,start+n,w,h,args.ffmpeg),args.roi)
    return out


def sound(wav,dest):
    from scipy.io import wavfile
    from scipy import signal
    rate,src=wavfile.read(str(wav))
    if rate!=48000 or src.shape!=(288*2002,2) or src.dtype!=np.int16:
        raise ValueError("Use the 288-frame, 48 kHz stereo PCM16 surf.wav")
    n=432*2002
    start,end=252*2002,282*2002
    t=np.arange(n)/rate
    rng=np.random.default_rng(44496)
    def noise(lo,hi):
        sos=signal.butter(3,[lo,hi],fs=rate,output="sos",btype="bandpass")
        x=signal.sosfilt(sos,rng.standard_normal(n))
        return x/x.std()
    low=noise(60,255)
    body=noise(185,910)
    swell=np.interp(t,np.array([252,268,288,319,354,390,432])*2002/rate,
                    [.75,.91,.77,.46,.64,.49,.32])
    wind=np.column_stack([.046*low+.028*body+.021*noise(350,1900)+.011*noise(1900,5400) for _ in range(2)])
    wind*=swell[:,None]
    a=np.pad(src.astype(np.float64)/32768,((0,n-len(src)),(0,0)))
    u=np.clip((np.arange(n)-start)/(end-start),0,1)
    tail=np.sin(np.clip((n-1-np.arange(n))/(rate*1.2),0,1)*np.pi/2)**2
    y=(a*np.cos(u[:,None]*np.pi/2)+wind*np.sin(u[:,None]*np.pi/2))*tail[:,None]
    if np.max(np.abs(y))>.98:
        raise ValueError("Check mix headroom")
    wavfile.write(str(dest),rate,np.rint(y*32768).astype(np.int16))


def build(args):
    d=args.output
    for path,sha in [(args.first,"2ca8507ec222d8819b83cd6c3e510bfff77564ff0db34f65a6e7b8e70d0cbc68"),
                     (args.second,"7a2e747d71fd95b8c59e8fecc19d4debd14af7b455f664720d9ac3f8719fdf7a")]:
        with path.open("rb") as stream:
            if hashlib.file_digest(stream,"sha256").hexdigest()!=sha:
                raise ValueError(f"{path.name} differs from the measured shot. Use the supplied sand-heart.mp4 and 44496 HD Ready.")
        if probe(path,args.probe)!=(1280,720,Fraction(24000,1001)):
            raise ValueError("Unexpected source format")
    d.mkdir(parents=True,exist_ok=False)
    sound(args.surf,d/"coast.wav")
    timeline=dict(fps="24000/1001",frames=432,width=1280,height=720,cues=[],impacts=[],cuts=[264])
    (d/"timeline.json").write_text(json.dumps(timeline,indent=2),encoding="utf8")
    ff=args.ffmpeg
    box=[480,360,800,560]
    data={"A258_264":stats(frames(args.first,258,264,1280,720,ff),box)}
    for i in (0,12,26,44):
        data[f"B{i}_{i+6}"]=stats(frames(args.second,i,i+6,1280,720,ff),box)
    # Fixed shadow/midtone curve and one broad pool of reflected light. Leave UV unchanged.
    yy,xx=np.ogrid[:720,:1280]
    spot=np.exp(-.5*(((xx-630)/224)**2+((yy-465)/134)**2)).astype(np.float32)
    lift=np.interp(np.arange(256),[0,16,28,55,92,120,150,185,235,255],[0,0,6,6,2,0,-2,-3,0,0]).astype(np.float32)
    mid=np.interp(np.arange(256),[0,40,90,135,177,220,255],[0,0,.72,1,.45,0,0]).astype(np.float32)
    cmd=[ff,"-loglevel","error","-nostdin","-n","-f","rawvideo","-s","1280x720","-pix_fmt","yuv420p",
         "-framerate","24000/1001","-color_range","tv","-colorspace","bt709","-color_primaries","bt709",
         "-color_trc","bt709","-i","pipe:0","-i",str(d/"coast.wav"),"-map","0:v","-map","1:a",
         "-c:v","libx264","-preset","fast","-crf","15","-color_range","tv","-colorspace","bt709",
         "-color_trc","bt709","-color_primaries","bt709","-x264-params","colorprim=bt709:transfer=bt709:colormatrix=bt709",
         "-c:a","aac","-b:a","192k","-movflags","+faststart",str(d/"coast.mp4")]
    with sp.Popen(cmd,stdin=sp.PIPE) as proc:
        try:
            for img in frames(args.first,0,264,1280,720,ff):
                proc.stdin.write(img.tobytes())
            for n,img in enumerate(frames(args.second,26,194,1280,720,ff)):
                a=img.copy()
                y=img[:720]
                u=min(1,n/52)
                weight=1-u*u*(3-2*u)
                a[:720]=np.rint(y+lift[y]+19*weight*spot*mid[y]).clip(16,235).astype(np.uint8)
                proc.stdin.write(a.tobytes())
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Encoding failed")
    args.video=d/"coast.mp4"
    args.cut,args.window,args.roi=264,6,box
    data["delivery"]=inspect(args)
    (d/"match.json").write_text(json.dumps(data,indent=2),encoding="utf8")
    return data["delivery"]


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ffmpeg",default="ffmpeg")
    p.add_argument("--probe",default="ffprobe")
    sub=p.add_subparsers(dest="mode",required=True)
    q=sub.add_parser("measure")
    q.add_argument("video",type=Path)
    q.add_argument("--cut",type=int,required=True)
    q.add_argument("--window",type=int,default=6)
    q.add_argument("--roi",type=int,nargs=4,required=True)
    q=sub.add_parser("build")
    for name in ("first","second","surf","output"):
        q.add_argument(name,type=Path)
    args=p.parse_args()
    print(json.dumps(build(args) if args.mode=="build" else inspect(args),indent=2))
