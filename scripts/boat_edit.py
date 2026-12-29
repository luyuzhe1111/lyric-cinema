"""Cut an original Blender paper boat to the 432-frame coast study. Write to a new folder."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess as sp

import cv2 as cv
import numpy as np
from scipy import signal
from scipy.io import wavfile


def mix(path,output):
    rate,pcm=wavfile.read(str(path))
    cut=60*2002
    if rate!=48000 or pcm.shape!=(432*2002,2) or pcm.dtype!=np.int16:
        raise ValueError("Expected stereo 48 kHz PCM16 coast.wav with 864864 samples")
    # Quiet water sound design. The only overlapping samples are in the first 12 sea frames.
    n=cut+12*2002
    t=np.arange(n)/rate
    rng=np.random.default_rng(178)
    def noise(lo,hi):
        filt=signal.butter(3,[lo,hi],fs=rate,btype="bandpass",output="sos")
        a=signal.sosfilt(filt,rng.normal(size=n))
        return a/a.std()
    def pulse(at,width):
        return np.exp(-.5*((t-at)/width)**2)
    bed=.019*noise(64,340)+.008*noise(320,1150)
    wash=.16+.53*pulse(.42,.19)+.32*pulse(1.44,.23)+.79*pulse(2.31,.35)
    close=np.column_stack([bed+wash*(.019*noise(250,1550)+.008*noise(1700,4800)) for _ in (0,1)])
    fade=np.minimum(np.clip(t/.14,0,1),np.clip((n-1-np.arange(n))/(12*2002),0,1))
    close*=np.sin(fade[:,None]*np.pi/2)**2
    result=np.pad(pcm.astype(float)/32768,((cut,0),(0,0)))
    result[:n]+=close
    if np.abs(result).max()>.98:
        raise ValueError("Check headroom before mixing")
    final=np.rint(result*32768).astype(np.int16)
    assert np.array_equal(final[n:],pcm[n-cut:])
    wavfile.write(str(output),rate,final)


def measure(video,d):
    cap=cv.VideoCapture(str(video))
    rows=[]
    for n in range(61):
        ok,img=cap.read()
        if not ok:
            raise ValueError(f"Short delivery at {n}")
        if n==60:
            break
        # Only this exercise has a red heart against cream paper.
        roi=img[340:550,300:760]
        b,g,r=cv.split(roi.astype(np.int16))
        mask=((r-g>63)&(r-b>80)&(g<105)&(r>100)).astype(np.uint8)
        num,_,stats,centers=cv.connectedComponentsWithStats(mask,8)
        cand=[i for i in range(1,num) if stats[i,cv.CC_STAT_HEIGHT]>18 and
              .5<stats[i,cv.CC_STAT_WIDTH]/stats[i,cv.CC_STAT_HEIGHT]<1.8]
        if not cand:
            raise ValueError(f"Check red stamp at N{n}")
        i=max(cand,key=lambda j: stats[j,cv.CC_STAT_AREA])
        cx,cy=centers[i]+[300,340]
        rows.append([n,n+1,round(cx,3),round(cy,3),int(stats[i,cv.CC_STAT_AREA]),
                     round(float(np.hypot(cx-636.5,cy-466.5)),3)])
    cap.release()
    with (d/"stamp.csv").open("x",encoding="utf8",newline="") as file:
        out=csv.writer(file)
        out.writerow(["N","B","red_x","red_y","area_px","distance_to_sand_box_center_px"])
        out.writerows(rows)
    print("Last red centroid and distance to measured sand box",rows[-1])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("frames","sea","wav","output"):
        p.add_argument(name,type=Path)
    p.add_argument("--ffmpeg",default="ffmpeg")
    a=p.parse_args()
    d=a.output
    for path,expected in [(a.sea,"753b0a05b70e9b74b44fa7e8e24081b33361275ad9217e3903118d5f76d12153"),
                          (a.wav,"16c426fa6f15441eed6b08b872bb1f51ce42b810dcb070ffc5fa88c2f18f1269")]:
        with path.open("rb") as file:
            if hashlib.file_digest(file,"sha256").hexdigest()!=expected:
                p.error(f"Different source: {path.name}. Use the packaged coast pair.")
    for i in range(1,61):
        f=a.frames/f"boat_{i:04}.png"
        if not f.is_file():
            p.error(f"Missing {f}")
    d.mkdir(parents=True,exist_ok=False)
    mix(a.wav,d/"boat.wav")
    dest=d/"boat.mp4"
    vf=("[0:v]trim=end_frame=60,setpts=PTS-STARTPTS,scale=1280:720:flags=lanczos:"
        "in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p,setsar=1,"
        "setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709[paper];"
        "[1:v:0]trim=end_frame=432,setpts=PTS-STARTPTS,setsar=1[sea];"
        "[paper][sea]concat=n=2:v=1:a=0,setsar=1[video]")
    sp.run([a.ffmpeg,"-nostdin","-n","-loglevel","error","-framerate","24000/1001","-start_number","1",
            "-i",str(a.frames/"boat_%04d.png"),"-i",str(a.sea),"-i",str(d/"boat.wav"),
            "-filter_complex",vf,"-map","[video]","-map","2:a:0","-r","24000/1001","-fps_mode","cfr",
            "-c:v","libx264","-preset","fast","-crf","15","-pix_fmt","yuv420p",
            "-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709","-color_range","tv",
            "-x264-params","colorprim=bt709:transfer=bt709:colormatrix=bt709",
            "-c:a","aac","-b:a","192k","-movflags","+faststart",str(dest)],check=True)
    timeline=dict(width=1280,height=720,fps="24000/1001",frames=492,cues=[],impacts=[],cuts=[60,324])
    (d/"timeline.json").write_text(json.dumps(timeline,indent=2),encoding="utf8")
    measure(dest,d)


if __name__=="__main__":
    main()
