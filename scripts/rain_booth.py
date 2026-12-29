"""Build a three-shot rainy phone booth study from the specified 720p stock video files."""
import argparse
import hashlib
import json
import subprocess as sp
from fractions import Fraction
from pathlib import Path
import numpy as np
from scipy import signal
from scipy.io import wavfile
from coast_cut import probe,frames

EDL=[
    ("99839",242,314,"8ac8d3e31d327d9f7e10c07304f7cca55138962813c7ff2eb98bf71c80e77515"),
    ("100868",24,132,"ccb0f102f1a3362c1fe400fb59cd8e0be22a692300b9c1eaba5bb7930ef84dae"),
    ("100869",127,235,"d11a15166920de52289eb08f7b2ac24675ac8472e7112ba88985b488a9731231"),
]
RATE=48000
STEP=2002
TOTAL=288*STEP


def make_sound(d):
    rng=np.random.default_rng(100869)
    t=np.arange(TOTAL)/RATE
    f=np.arange(TOTAL)/STEP
    def band(lo,hi,src=None):
        noise=rng.normal(size=TOTAL) if src is None else src
        sos=signal.butter(3,[lo,hi],fs=RATE,btype="bandpass",output="sos")
        x=signal.sosfilt(sos,noise)
        return x/max(x.std(),1e-9)
    def ramp(a,b):
        u=np.clip((f-a)/(b-a),0,1)
        return u*u*(3-2*u)
    def drops(count,lo,hi,tail):
        impulses=np.zeros(TOTAL)
        idx=rng.integers(0,TOTAL,count)
        np.add.at(impulses,idx,rng.uniform(-1,1,count)**3)
        env=signal.lfilter([1],[1,-np.exp(-1/(RATE*tail))],np.abs(impulses))
        return band(lo,hi,rng.normal(size=TOTAL)*env)
    fade=ramp(0,6)*(1-ramp(261,287.99))
    lanes=[]
    for side in (-1,1):
        rain=(.014*band(460,2700)+.008*band(2600,8900)+.004*drops(2800,1700,6700,.008))
        rain*=np.clip(1+.09*band(.6,4),.62,1.3)
        glass=(.011*band(260,770)+.008*drops(630,690,2550,.017))
        # A small, isolated roof impact. No dial tones, call or answer.
        p=t-(64.4*STEP/RATE+.00028*side)
        glass+=.026*band(800,2200)*np.exp(-np.maximum(0,p)/.032)*(p>=0)
        road=.014*band(150,650)+.008*band(630,1550)
        move=np.exp(-.5*((t-2.14-.12*side)/.69)**2)
        distant=np.exp(-.5*((t-8.84+.18*side)/.99)**2)
        street=road*(.26+1.55*move+.82*distant)
        lanes.append(np.column_stack([
            rain*(.78-.24*ramp(60,86)+.48*ramp(168,190)),
            glass*ramp(60,70)*(1-ramp(165,188)),street]))
    stems=np.stack(lanes,axis=1)
    stems[:,:,2]+=(.018*band(56,225))[:,None]*(.42+.48*ramp(168,190))[:,None]
    stems*=fade[:,None,None]
    stems*=min(.50/np.max(abs(stems.sum(axis=2))),.44/np.max(abs(stems)))
    pcm=np.rint(stems*32768).astype(np.int16)
    mix=pcm.sum(axis=2,dtype=np.int32)
    if np.max(np.abs(mix))>=32767:
        raise ValueError("Check headroom")
    for i,key in enumerate(("rain","glass","street")):
        wavfile.write(str(d/(key+".wav")),RATE,pcm[:,:,i])
    wavfile.write(str(d/"mix.wav"),RATE,mix.astype(np.int16))


def grade(k):
    anchors=[16,28,48,74,110,160,205,235]
    curves=[[16,29,48,73,106,145,188,224],
            [17,34,61,98,138,178,213,235],
            [17,32,57,91,131,172,210,235]]
    table=np.interp(np.arange(256),anchors,curves[k]).astype(np.float32)
    def render(p):
        dst=p.copy()
        y=p[:720]
        dst[:720]=np.rint(table[y]).astype(np.uint8)
        cbcr=dst[720:].reshape(2,360,640)
        mid=np.clip((y[::2,::2].astype(np.float32)-16)/29,0,1)
        cbcr[0]=np.rint((cbcr[0].astype(float)-128)*[.90,.79,.82][k]+128+[1,4,4][k]*mid).clip(16,240)
        cbcr[1]=np.rint((cbcr[1].astype(float)-128)*[.87,.74,.73][k]+128+[1,1,1][k]*mid).clip(16,240)
        return dst
    return render


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("lights",type=Path)
    p.add_argument("phone",type=Path)
    p.add_argument("booth",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--ffmpeg",default="ffmpeg")
    p.add_argument("--probe",default="ffprobe")
    a=p.parse_args()
    paths=(a.lights,a.phone,a.booth)
    plan=dict(width=1280,height=720,frames=288,fps="24000/1001",cues=[],impacts=[],cuts=[72,180],shots=[])
    cursor=0
    for path,(asset,lo,hi,digest) in zip(paths,EDL):
        with path.open("rb") as stream:
            if hashlib.file_digest(stream,"sha256").hexdigest()!=digest:
                p.error(f"Check HD Ready source {asset} and input order")
        if probe(path,a.probe)!=(1280,720,Fraction(24000,1001)):
            p.error("Expected 720p 24000/1001 TV-range 709")
        plan["shots"].append(dict(id=asset,first=cursor,stop=cursor+hi-lo,source_in=lo,source_out=hi))
        cursor+=hi-lo
    assert cursor==plan["frames"]
    d=a.output
    d.mkdir(parents=True,exist_ok=False)
    make_sound(d)
    (d/"timeline.json").write_text(json.dumps(plan,indent=2),encoding="utf8")
    tags=["-color_range","tv","-colorspace","bt709","-color_trc","bt709","-color_primaries","bt709"]
    cmd=[a.ffmpeg,"-nostdin","-v","error","-n","-f","rawvideo","-video_size","1280x720","-pix_fmt","yuv420p",
         "-framerate","24000/1001",*tags,"-i","pipe:0","-i",str(d/"mix.wav"),"-map","0:v","-map","1:a",
         "-c:v","libx264","-crf","15","-preset","fast","-pix_fmt","yuv420p",*tags,
         "-force_key_frames","expr:eq(n,72)+eq(n,180)","-c:a","aac","-b:a","192k",
         "-video_track_timescale","24000","-movflags","+faststart",str(d/"rain-booth.mp4")]
    with sp.Popen(cmd,stdin=sp.PIPE) as enc:
        try:
            for k,(path,(_,lo,hi,_)) in enumerate(zip(paths,EDL)):
                process=grade(k)
                for img in frames(path,lo,hi,1280,720,a.ffmpeg):
                    enc.stdin.write(process(img).tobytes())
        finally:
            enc.stdin.close()
        if enc.wait():
            raise RuntimeError("Could not encode study")


if __name__=="__main__":
    main()
