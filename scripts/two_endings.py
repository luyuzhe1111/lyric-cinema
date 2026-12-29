"""Two matched-length nature endings for the 288-frame dynamic sand study."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess as sp
from fractions import Fraction
import numpy as np
from coast_cut import probe,frames,stats,sound

sources={
    "trace":"c6c5b9200cd8553ecc14c4721271c24a786db75cc493a91336a1063ebc3ae81a",
    "mix":"9253f1a376e2c5009c6beba10419c4331c5ac2a19f28cbbdf537786879ccded8",
    "shore":"bb5cac155c92d1b28b4d2597c0251c36033f1f512a0ec0ad6c32edd0a5f3e277",
    "sea":"f30d05195055581560c9094f279cf927f0b574d624c40ae24247430c78e8f1cf",
}


def grade(name):
    yy,xx=np.ogrid[:720,:1280]
    spot=np.exp(-.5*(((xx-637)/205)**2+((yy-465)/157)**2)).astype(np.float32)
    x=np.arange(256)
    if name=="shore":
        tone=np.interp(x,[0,16,52,94,128,164,212,235,255],[16,16,34,63,93,128,181,220,235])
        amount=16
    else:
        tone=np.interp(x,[0,16,50,86,115,156,215,235,255],[16,16,44,86,121,160,217,235,235])
        amount=27
    tone=tone.astype(np.float32)
    soft=np.interp(x,[0,40,85,120,160,216,255],[0,0,.82,1,.8,0,0]).astype(np.float32)
    def transform(img,n):
        p=img.copy()
        y=img[:720]
        u=min(1,n/60)
        decay=1-u*u*(3-2*u)
        p[:720]=np.rint(tone[y]+amount*decay*spot*soft[y]).clip(16,235).astype(np.uint8)
        uv=p[720:].reshape(2,360,640)
        cf=uv.astype(np.float32)-128
        mid=np.clip((y[::2,::2].astype(np.float32)-20)/68,0,1)*np.clip((235-y[::2,::2].astype(np.float32))/55,0,1)
        if name=="shore":
            cf[0]=cf[0]*.89-2*mid
            cf[1]=cf[1]*.98+4*mid
        else:
            cf[0]=cf[0]*1.06-(5+5*decay)*mid
            cf[1]=cf[1]*1.06+(4+4*decay)*mid
        uv[:]=np.rint(cf+128).clip(16,240).astype(np.uint8)
        return p
    return transform


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in (*sources,"output"):
        p.add_argument(name,type=Path)
    p.add_argument("--ffmpeg",default="ffmpeg")
    p.add_argument("--probe",default="ffprobe")
    a=p.parse_args()
    for name,digest in sources.items():
        path=getattr(a,name)
        with path.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=digest:
                p.error(f"Unexpected {name} file. Use the referenced exercise version.")
        if name!="mix" and probe(path,a.probe)!=(1280,720,Fraction(24000,1001)):
            p.error("Expected 1280x720 24000/1001 SDR input")
    d=a.output
    d.mkdir(parents=True,exist_ok=False)
    wav=d/"shared.wav"
    sound(a.mix,wav)
    plan=dict(fps="24000/1001",frames=432,width=1280,height=720,cues=[],impacts=[],cuts=[264])
    (d/"timeline.json").write_text(json.dumps(plan,indent=2),encoding="utf8")
    ff=a.ffmpeg
    def read(path,lo,hi):
        return frames(path,lo,hi,1280,720,ff)
    box=[480,360,800,560]
    report={"roi":box}
    for name in ("trace","shore","sea"):
        video=d/(name+"-part.mp4")
        source=getattr(a,name)
        cmd=[ff,"-nostdin","-n","-v","error","-f","rawvideo","-video_size","1280x720","-pix_fmt","yuv420p",
             "-framerate","24000/1001","-color_range","tv","-colorspace","bt709","-color_trc","bt709",
             "-color_primaries","bt709","-i","pipe:0","-map","0:v","-an","-c:v","libx264",
             "-preset","fast","-crf","15","-pix_fmt","yuv420p","-color_range","tv","-colorspace","bt709",
             "-color_trc","bt709","-color_primaries","bt709","-x264-params",
             "colorprim=bt709:transfer=bt709:colormatrix=bt709:keyint=264:scenecut=0:open-gop=0",
             "-video_track_timescale","24000",str(video)]
        with sp.Popen(cmd,stdin=sp.PIPE) as proc:
            try:
                if name=="trace":
                    for frame in read(a.trace,0,264):
                        proc.stdin.write(frame.tobytes())
                else:
                    process=grade(name)
                    for i,frame in enumerate(read(source,80,248)):
                        proc.stdin.write(process(frame,i).tobytes())
            finally:
                proc.stdin.close()
            if proc.wait():
                raise RuntimeError("Encoding failed")
        if name=="trace":
            continue
        dest=d/(name+".mp4")
        manifest=d/(name+".ffconcat")
        manifest.write_bytes(("ffconcat version 1.0\nfile trace-part.mp4\nduration 11.011\nfile "+video.name+"\n").encode("ascii"))
        sp.run([ff,"-nostdin","-n","-v","error","-f","concat","-safe","1","-i",str(manifest),"-i",str(wav),
                "-map","0:v","-map","1:a","-c:v","copy","-video_track_timescale","24000",
                "-c:a","aac","-b:a","192k","-movflags","+faststart",str(dest)],check=True)
        report[name]={"out":stats(read(dest,258,264),box),"original":stats(read(source,80,86),box),
                      "in":stats(read(dest,264,270),box),"end":stats(read(dest,426,432),box)}
    (d/"levels.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print("Created shore.mp4 and sea.mp4 with shared.wav in",d)


if __name__=="__main__":
    main()
