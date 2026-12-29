"""Two single-cut edits of the same wet-sand study, with one shared offscreen step."""
import argparse
import hashlib
import json
from pathlib import Path
from fractions import Fraction
import subprocess as sp
import numpy as np
from scipy import signal
from scipy.io import wavfile
from coast_cut import frames, stats
from tide_grade import probe

CLOCK=Fraction(24000,1001)
SAMPLES=2002
FOOT="2f264484abc988247536da7d213ce72335593e353748a42f8bd5c57842ffb5a5"
SAND="683e18cb4d5821db84f69e03d6c1b4aa0a768acaae9df94a0ebc99cb9979f778"
SEA="fcc64059eb61e6590c8499ffec8361627534f52b83fd33fc2ef0025c30bec3a9"
BOX=[450,400,830,570]
COLOR=["-color_range","tv","-colorspace","bt709","-color_trc","bt709","-color_primaries","bt709"]


def require_match(path,digest):
    with path.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=digest:
            raise ValueError(f"{path.name} differs from the measured take. Check the edition and frame mapping.")


def warm(frame):
    """Grade only the first shot. Maintain black and roll off white fabric."""
    out=frame.copy()
    y=frame[:720]
    lut=np.rint(np.interp(np.arange(256),[0,16,38,75,105,160,205,235,255],
                          [16,16,35,68,95,149,201,234,235])).astype(np.uint8)
    out[:720]=lut[y]
    chroma=out[720:].reshape(2,360,640)
    c=chroma.astype(np.float32)-128
    wt=np.interp(y[::2,::2],[16,44,100,165,225],[0,.75,1,.72,0])
    c[0]=1.08*c[0]-3.5*wt
    c[1]=1.05*c[1]+1.8*wt
    chroma[:]=np.rint(c+128).clip(16,240)
    return out


def foley():
    """Short, unpitched impacts, sole pressure and a little wet grit. No samples."""
    rng=np.random.default_rng(10131925)
    result=np.zeros((288*SAMPLES,2),np.float64)
    rate=48000
    for heel,toe,stop,pan,volume in [(6,10,17,.23,1),(45,47,55,.16,.90)]:
        t=np.arange((stop-heel)*SAMPLES)/rate
        u=t-(toe-heel)*SAMPLES/rate
        def pulse(time,attack,decay):
            x=np.maximum(time,0)
            return (1-np.exp(-x/attack))*np.exp(-x/decay)
        def noise(lo,hi):
            sos=signal.butter(3,(lo,hi),btype="bandpass",fs=rate,output="sos")
            z=signal.sosfilt(sos,rng.normal(size=len(t)))
            return z/z.std()
        thud=.092*noise(78,205)*pulse(t,.003,.048)
        sink=.044*noise(160,690)*pulse(t,.006,.087)
        grit=.036*noise(700,2900)*pulse(u,.009,.062)
        rub=.034*noise(135,530)*pulse(u,.012,.091)
        foam=.016*noise(2100,6200)*pulse(u,.014,.079) if heel==45 else 0
        mono=volume*(thud+sink+grit+rub+foam)
        mono*=np.sin(np.clip((t[-1]-t)/.039,0,1)*np.pi/2)**2
        result[heel*SAMPLES:stop*SAMPLES]=mono[:,None]*np.sqrt([1-pan,1+pan])
    if abs(result).max()>=.98:
        raise ValueError("Step clipping")
    return np.rint(result*32768).astype("<i2")


def sound(sea,d):
    hz,surf=wavfile.read(str(sea))
    if hz!=48000 or surf.shape!=(288*SAMPLES,2) or surf.dtype!=np.int16:
        raise ValueError("Use the 12.012 s stereo PCM16 surf stem")
    step=foley()
    mix=step.astype(np.int32)+surf
    if abs(mix).max()>=32000:
        raise ValueError("Lower stem levels")
    for name,x in (("step",step),("sea",surf),("mix",mix)):
        wavfile.write(str(d/(name+".wav")),hz,x.astype("<i2"))


def chunk(a,src,first,stop,target,grade):
    ff=[a.ffmpeg,"-nostdin","-n","-v","error"]
    cmd=ff+["-f","rawvideo","-video_size","1280x720","-pix_fmt","yuv420p",
            "-framerate",str(CLOCK),*COLOR,"-i","pipe:0","-an","-c:v","libx264","-preset","fast",
            "-crf","15","-bf","0","-pix_fmt","yuv420p",*COLOR,
            "-x264-params","open-gop=0:scenecut=0:colorprim=bt709:transfer=bt709:colormatrix=bt709",
            "-video_track_timescale","24000",str(target)]
    with sp.Popen(cmd,stdin=sp.PIPE) as enc:
        try:
            for f in frames(src,first,stop,1280,720,a.ffmpeg):
                enc.stdin.write((warm(f) if grade else f).tobytes())
        finally:
            enc.stdin.close()
        if enc.wait():
            raise RuntimeError("Segment encoding failed")


def write_json(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding="utf8")


def join(a,d):
    prefix=[a.ffmpeg,"-nostdin","-v","error","-n"]
    sp.run(prefix+["-i",str(d/"mix.wav"),"-c:a","aac","-b:a","192k",str(d/"mix.m4a")],check=True)
    for version,cut,middle in [("A",42,"letter"),("B",53,"landing")]:
        timeline=d/(version+".ffconcat")
        timeline.write_bytes(("ffconcat version 1.0\nfile walk.mp4\nduration 1.751750\n"
                              f"file {middle}.mp4\nduration 0.458792\nfile tide.mp4\n").encode("ascii"))
        dest=d/(version+".mp4")
        sp.run(prefix+["-f","concat","-safe","1","-i",str(timeline),"-i",str(d/"mix.m4a"),
                       "-map","0:v:0","-map","1:a:0","-c","copy","-video_track_timescale","24000",
                       "-movie_timescale","48000","-movflags","+faststart",str(dest)],check=True)
        if probe(dest,a.probe)!=(288,CLOCK,1280,720):
            raise ValueError("Conform check failed")
        markers={6:"脚跟",10:"压实",cut:"切到心",45:"第二步",47:"脚掌",55:"只剩海浪",
                 67:"水触笔画",96:"半淹",123:"字形归零",143:"沟沿清空",248:"空沙"}
        write_json(d/(version+".json"),dict(fps=str(CLOCK),frames=288,width=1280,height=720,
                   cuts=[cut],cues=[],impacts=[],names={"1":"走过湿沙","2":"留在原处"},
                   markers=[dict(frame=k,name=v) for k,v in sorted(markers.items())]))


def verify(d,ff):
    # Compare every decoded YUV sample, not only keyframes. Preserve both common ranges.
    def read(name):
        return frames(d/(name+".mp4"),0,288,1280,720,ff)
    change=[]
    levels={}
    for i,(left,right) in enumerate(zip(read("A"),read("B"),strict=True)):
        if not np.array_equal(left,right):
            change.append(i)
    if change!=list(range(42,53)):
        raise ValueError("Only N42 to N52 should differ")
    for name,cut in (("A",42),("B",53)):
        path=d/(name+".mp4")
        levels[name]={}
        for tag,lo in (("out",cut-6),("in",cut)):
            levels[name][tag]=stats(frames(path,lo,lo+6,1280,720,ff),BOX)
    write_json(d/"difference.json",dict(different_frames=change,box=BOX,levels=levels))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--feet",type=Path)
    p.add_argument("--sand",type=Path)
    p.add_argument("--sea",type=Path)
    p.add_argument("--parts",type=Path,help="Reassemble prepared local parts instead of grading source footage")
    p.add_argument("--ffmpeg",default="ffmpeg")
    p.add_argument("--probe",default="ffprobe")
    a=p.parse_args()
    d=a.output
    if a.parts:
        if a.feet or a.sand or a.sea:
            p.error("Choose either --parts or the three sources")
        import shutil
        sea=a.parts/"sea.wav"
        require_match(sea,SEA)
        d.mkdir(exist_ok=False,parents=True)
        for file,n in (("walk",42),("letter",11),("landing",11),("tide",235)):
            src=a.parts/(file+".mp4")
            if probe(src,a.probe)!=(n,CLOCK,1280,720):
                raise ValueError(f"Wrong part {src}")
            shutil.copyfile(src,d/src.name)
    else:
        if not all((a.feet,a.sand,a.sea)):
            p.error("Supply --feet, --sand and --sea, or --parts")
        sea=a.sea
        for source,digest in ((a.feet,FOOT),(a.sand,SAND),(sea,SEA)):
            require_match(source,digest)
        if (probe(a.feet,a.probe)!=(491,Fraction(24),1280,720) or
                probe(a.sand,a.probe)!=(288,CLOCK,1280,720)):
            p.error("Unexpected frame rate, length or size")
        d.mkdir(exist_ok=False,parents=True)
        for src,lo,hi,name in [(a.feet,288,330,"walk"),(a.feet,330,341,"landing"),
                               (a.sand,42,53,"letter"),(a.sand,53,288,"tide")]:
            chunk(a,src,lo,hi,d/(name+".mp4"),src==a.feet)
    sound(sea,d)
    join(a,d)
    verify(d,a.ffmpeg)
    print("A and B differ only on frames 42 through 52")


if __name__=="__main__":
    main()
