"""Measure and compare aligned hard cuts and linear-light dissolves on two SDR shots."""
import argparse
import csv
import hashlib
import json
import math
import subprocess as sp
from fractions import Fraction
from pathlib import Path
import cv2
import numpy as np
from coast_cut import frames,sound
from tide_grade import probe

FPS=Fraction(24000,1001)
COLOR=["-color_range","tv","-colorspace","bt709","-color_trc","bt709","-color_primaries","bt709"]
SOURCES={"sand":"683e18cb4d5821db84f69e03d6c1b4aa0a768acaae9df94a0ebc99cb9979f778",
         "mix":"9253f1a376e2c5009c6beba10419c4331c5ac2a19f28cbbdf537786879ccded8",
         "inlet":"ee6a6fd26a92b10c264777042dfce74a9a7a676a880ea75a63f8ac7e3198942a"}
MODES={"cut":0,"short":12,"long":36}
W,H=1280,720
FIRST,MID,END,N=246,264,282,432


def ease(t):
    return .5-.5*math.cos(math.pi*min(1,max(0,t)))


def weight(n,cut,length):
    if length==0:
        return float(n>=cut)
    return ease((n+.5-cut)/length+.5)


def read(path,lo,hi,ff):
    return frames(path,lo,hi,W,H,ff)


def aim(y,top,bottom,threshold):
    # Weight only the excess above the selected luma code, in the band under review.
    band=y[top:bottom].astype(np.float32)
    w=np.maximum(band-threshold,0)**2
    total=float(w.sum(dtype=np.float64))
    x=round(float(np.arange(y.shape[1])@w.sum(axis=0,dtype=np.float64)/total),2) if total>0 else None
    return dict(center_x=x,above=int(np.count_nonzero(w)),band_y=round(float(band.mean()),3),
                full_y=round(float(y.mean()),3),p99=int(np.percentile(y,99)))


def inspect(src,d,ff,fp,lo,hi,top,bottom,threshold):
    n,fps,w,h=probe(src,fp)
    if not (0<=lo<hi<=n and 0<=top<bottom<=h and 16<=threshold<=234):
        raise ValueError("Check [start,stop), row range and threshold (16..234)")
    d.mkdir(parents=True,exist_ok=False)
    with (d/"glint.csv").open("x",encoding="utf-8",newline="") as f:
        log=csv.writer(f)
        log.writerow(["N","seconds","center_x","above","band_y","full_y","p99"])
        for i,pic in enumerate(frames(src,lo,hi,w,h,ff),lo):
            log.writerow([i,round(float(i/fps),6),*aim(pic[:h],top,bottom,threshold).values()])
    (d/"settings.json").write_text(json.dumps(dict(file=src.name,range=[lo,hi],rows=[top,bottom],
        threshold=threshold,fps=str(fps),width=w,height=h),indent=2),encoding="utf8")


def geometry(f):
    q=1-ease((f-18)/132)
    return 1-.18*q,210*q,126*q


def lagoon(pic,f):
    scale,left,top=geometry(f)
    def crop(ch,k):
        if scale==1:
            return ch
        matrix=np.array([[scale,0,(left+.5*(scale-1))/k],[0,scale,(top+.5*(scale-1))/k]],float)
        return cv2.warpAffine(ch,matrix,ch.shape[::-1],flags=cv2.INTER_CUBIC|cv2.WARP_INVERSE_MAP,
                              borderMode=cv2.BORDER_REPLICATE)
    y=crop(pic[:H],1)
    u,v=[crop(channel,2) for channel in pic[H:].reshape(2,H//2,W//2)]
    a=1-ease((f-18)/110)
    code=np.arange(256)
    # Lift the dark water near the transition, roll off encoded highlights.
    lut=np.interp(code,[0,16,40,76,112,176,203,225,235,255],
                  [16,16,39+6*a,75+11*a,110+10*a,171+4*a,200,222,229,234])
    out=np.empty_like(pic)
    out[:H]=np.rint(lut[y]).clip(16,235)
    low=cv2.resize(y.astype(np.float32),(W//2,H//2),interpolation=cv2.INTER_AREA)
    q=np.clip((low-183)/40,0,1)
    q=q*q*(3-2*q)
    # Neutralize the dark turquoise solar core when it comes into view.
    # This is a shot-specific cosmetic repair, not restored highlight detail.
    if f>36:
        key=np.clip((127-v[:140].astype(np.float32))/24,0,1)
        key*=np.clip((low[:140]-201)/16,0,1)*ease((f-36)/24)
        key*=np.clip((138-np.arange(140)[:,None])/24,0,1)
        key=cv2.GaussianBlur(key,(0,0),1.2)
        lift=cv2.resize(key,(W,280))*14
        out[:280]=np.rint(out[:280].astype(np.float32)+lift).clip(16,234)
    mid=np.clip((low-16)/46,0,1)
    uu=(u.astype(np.float32)-128)*.78-(3+7*a)*mid
    vv=(v.astype(np.float32)-128)*.78+(4+9*a)*mid
    chroma=out[H:].reshape(2,H//2,W//2)
    chroma[0]=np.rint(128+uu*(1-q)-5*q).clip(16,240)
    chroma[1]=np.rint(128+vv*(1-q)+2*q).clip(16,240)
    return out


def rgb(p):
    y=(p[:H].astype(np.float32)-16)/219
    u,v=[cv2.resize((c.astype(np.float32)-128)/224,(W,H),interpolation=cv2.INTER_LINEAR)
         for c in p[H:].reshape(2,H//2,W//2)]
    return np.stack([y+1.5748*v,y-.187324*u-.468124*v,y+1.8556*u],axis=2).clip(0,1)


def yuv(a):
    r,g,b=a.transpose(2,0,1)
    y=.2126*r+.7152*g+.0722*b
    out=np.empty((H*3//2,W),np.uint8)
    out[:H]=np.rint(16+219*y).clip(16,235)
    for i,c in enumerate(((b-y)/1.8556,(r-y)/1.5748)):
        small=cv2.resize(c,(W//2,H//2),interpolation=cv2.INTER_AREA)
        out[H:].reshape(2,H//2,W//2)[i]=np.rint(128+224*small).clip(16,240)
    return out


def linear(a):
    return np.where(a<.081,a/4.5,((a+.099)/1.099)**(1/.45))


def dissolve(a,b,t):
    if t<=0:
        return a
    if t>=1:
        return b
    x=linear(rgb(a))*(1-t)+linear(rgb(b))*t
    return yuv(np.where(x<.018,4.5*x,1.099*x**.45-.099))


def encode(path,ff,images):
    cmd=[ff,"-nostdin","-v","error","-n","-f","rawvideo","-video_size","1280x720",
         "-pix_fmt","yuv420p","-framerate",str(FPS),*COLOR,"-i","pipe:0","-an",
         "-c:v","libx264","-bf","0","-crf","15","-preset","fast",*COLOR,
         "-x264-params","open-gop=0:scenecut=0:colorprim=bt709:transfer=bt709:colormatrix=bt709",
         "-video_track_timescale","24000",str(path)]
    with sp.Popen(cmd,stdin=sp.PIPE) as enc:
        try:
            for pic in images:
                enc.stdin.write(pic.tobytes())
        finally:
            enc.stdin.close()
        if enc.wait():
            raise RuntimeError("Encoding failed")


def splice(d,key,ff,fp,folder,bridge):
    # Read only our own named chunks. Make a local manifest with simple file names.
    manifest=d/(key+".ffconcat")
    manifest.write_bytes(("ffconcat version 1.0\nfile start.mp4\n"
        f"duration {float(FIRST/FPS):.6f}\nfile {bridge}\n"
        f"duration {float((END-FIRST)/FPS):.6f}\nfile end.mp4\n").encode("ascii"))
    final=d/(key+".mp4")
    sp.run([ff,"-nostdin","-v","error","-n","-f","concat","-safe","1","-i",str(manifest),
            "-i",str(folder/"mix.m4a"),"-map","0:v:0","-map","1:a:0","-c","copy",
            "-video_track_timescale","24000","-movie_timescale","48000","-movflags","+faststart",str(final)],check=True)
    if probe(final,fp)!=(N,FPS,W,H):
        raise ValueError("Check output PTS")


def remix(a):
    import shutil
    half=a.length//2
    if a.length<0 or a.length%2 or not FIRST<=a.center-half<=a.center+half<=END:
        raise ValueError("Use a nonnegative even duration and fit the overlap inside [246,282)")
    d=a.output
    with np.load(a.lab/"layers.npz",allow_pickle=False) as layers:
        first,last=layers["sand"],layers["lagoon"]
    for data in (first,last):
        if data.shape!=(36,1080,1280) or data.dtype!=np.uint8:
            raise ValueError("Expected 36 processed YUV420p frames per layer")
    d.mkdir(parents=True,exist_ok=False)
    for name in ("start.mp4","end.mp4"):
        shutil.copyfile(a.lab/name,d/name)
    encode(d/"middle.mp4",a.ffmpeg,(dissolve(p,q,weight(n,a.center,a.length))
           for n,(p,q) in enumerate(zip(first,last),FIRST)))
    splice(d,"custom",a.ffmpeg,a.probe,a.lab,"middle.mp4")
    plan=dict(fps=str(FPS),width=W,height=H,frames=N,cues=[],impacts=[],
              cuts=[] if a.length else [a.center],center_boundary=a.center,
              overlap=[a.center-half,a.center+half])
    (d/"custom.json").write_text(json.dumps(plan,indent=2),encoding="utf8")
    print("Custom edit",plan["overlap"])


def build(a):
    ff,fp,d=a.ffmpeg,a.probe,a.output
    for name,digest in SOURCES.items():
        with getattr(a,name).open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=digest:
                raise ValueError(f"Expected the referenced study version of {name}")
    if probe(a.sand,fp)!=(288,FPS,W,H) or probe(a.inlet,fp)!=(401,FPS,W,H):
        raise ValueError("Check media size, duration and clock")
    d.mkdir(parents=True,exist_ok=False)
    sound(a.mix,d/"mix.wav")
    base=[ff,"-nostdin","-v","error","-n"]
    sp.run(base+["-i",str(d/"mix.wav"),"-c:a","aac","-b:a","192k",str(d/"mix.m4a")],check=True)
    first=list(read(a.sand,FIRST,END,ff))
    raw=list(read(a.inlet,0,END-FIRST,ff))
    last=[lagoon(pic,i) for i,pic in enumerate(raw)]
    if a.lab:
        np.savez_compressed(d/"layers.npz",sand=np.stack(first),lagoon=np.stack(last))
    with (d/"overlap.csv").open("x",encoding="utf8",newline="") as f:
        rows=csv.writer(f)
        rows.writerow(["N","F","A_x","raw_B_x","B_x","A_Y","raw_B_Y","B_Y",*MODES])
        for i,group in enumerate(zip(first,raw,last)):
            scores=[aim(p[:H],390,556,145) for p in group]
            n=FIRST+i
            rows.writerow([n,i,*[x["center_x"] for x in scores],*[x["full_y"] for x in scores],
                           *[round(weight(n,MID,k),7) for k in MODES.values()]])
    encode(d/"start.mp4",ff,read(a.sand,0,FIRST,ff))
    encode(d/"end.mp4",ff,(lagoon(pic,f) for f,pic in enumerate(
           read(a.inlet,END-FIRST,N-FIRST,ff),END-FIRST)))
    for key,k in MODES.items():
        encode(d/(key+"-bridge.mp4"),ff,(dissolve(p,q,weight(n,MID,k))
                for n,(p,q) in enumerate(zip(first,last),FIRST)))
        splice(d,key,ff,fp,d,key+"-bridge.mp4")
        plan=dict(fps=str(FPS),width=W,height=H,frames=N,cues=[],impacts=[],cuts=[] if k else [MID],
                  center_boundary=MID,overlap=[MID-k//2,MID+k//2],
                  markers=[dict(frame=i,name=name) for i,name in
                    [(42,"收笔"),(96,"半淹"),(143,"沟沿清空"),(248,"空沙"),(264,"转场中心"),(396,"完整取景")]])
        (d/(key+".json")).write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding="utf8")
        print(key,plan["overlap"],flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(required=True,dest="task")
    b=sub.add_parser("build")
    for key in (*SOURCES,"output"):
        b.add_argument(key,type=Path)
    b.add_argument("--lab",action="store_true",help="Save both processed overlap layers for remix")
    m=sub.add_parser("remix")
    m.add_argument("lab",type=Path)
    m.add_argument("output",type=Path)
    m.add_argument("--center",type=int,default=MID)
    m.add_argument("--length",type=int,default=12)
    q=sub.add_parser("measure")
    q.add_argument("video",type=Path)
    q.add_argument("output",type=Path)
    q.add_argument("--frames",nargs=2,type=int,required=True,metavar=("FIRST","STOP"))
    q.add_argument("--rows",nargs=2,type=int,required=True,metavar=("TOP","BOTTOM"))
    q.add_argument("--threshold",type=int,default=145)
    for x in [b,q,m]:
        x.add_argument("--ffmpeg",default="ffmpeg")
        x.add_argument("--probe",default="ffprobe")
    a=p.parse_args()
    cv2.setNumThreads(1)
    if a.task=="build":
        build(a)
    elif a.task=="remix":
        remix(a)
    else:
        inspect(a.video,a.output,a.ffmpeg,a.probe,*a.frames,*a.rows,a.threshold)


if __name__=="__main__":
    main()
