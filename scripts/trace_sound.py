"""Add quiet procedural sand friction to the 288-frame trace study. Preserve the video bitstream."""
import argparse
import csv
import json
from pathlib import Path
import subprocess as sp

import numpy as np
from scipy import signal
from scipy.io import wavfile
from surf import generate


def create(rows, rate):
    frame = 2002
    area = np.array([float(row["ink_area"]) for row in rows])
    if (len(area) != 288 or not np.isfinite(area).all() or area[0] != 0 or
            (np.diff(area)<0).any() or area[42] <= 0 or (area[42:] != area[42]).any()):
        raise ValueError("Expected a growing sand path completed by N42 and held")
    delta = np.diff(area, prepend=0)
    active = np.flatnonzero(delta > 0)
    groups = np.split(active, np.where(np.diff(active) > 1)[0]+1)
    if len(groups) != 4:
        raise ValueError("Expected four separated strokes. Check lift frames")
    rng = np.random.default_rng(192513)
    total = len(rows)*frame
    result = np.zeros((total,2))
    summary = []
    for group, pan in zip(groups,(-.25,-.02,.01,.23)):
        first,stop = int(group[0]), int(group[-1])+1
        count = (stop-first)*frame
        t = np.arange(count)/rate
        weight = np.sqrt(delta[group]/delta.max())
        env = np.interp(np.arange(count)/frame, np.arange(len(group))+.5, weight)
        fade = np.clip(np.minimum(t/.012, (count-1-np.arange(count))/(rate*.022)),0,1)
        env *= np.sin(fade*np.pi/2)**2
        def band(lo,hi,fine=False):
            x = rng.normal(size=count)
            if fine:
                x *= rng.random(count)<.045
            y = signal.sosfilt(signal.butter(3,[lo,hi],btype="bandpass",fs=rate,output="sos"),x)
            return y/y.std()
        rub = (.016*band(310,1350)+.010*band(1700,4650)+.004*band(3600,8200,True))
        rub *= env*np.clip(1+.13*band(17,68),.6,1.4)
        result[first*frame:stop*frame] = rub[:,None]*np.sqrt([1-pan,1+pan])
        summary.append(dict(first=first,stop=stop,strongest_growth=int(group[delta[group].argmax()])))
    return result,summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace",type=Path)
    parser.add_argument("dest",type=Path)
    parser.add_argument("--ffmpeg",default="ffmpeg")
    args = parser.parse_args()
    with (args.trace/"frames.csv").open(encoding="utf8",newline="") as f:
        rows = list(csv.DictReader(f))
    if any(int(row["output"])!=i or int(row["source"])!=52+i for i,row in enumerate(rows)):
        parser.error("Unexpected source range")
    rate,surf = generate()
    rub,summary = create(rows,rate)
    mix = surf.astype(np.float64)/32768 + rub
    if np.abs(mix).max()>.98 or np.abs(rub).max()>.98:
        parser.error("Check peaks before writing")
    d = args.dest
    d.mkdir(parents=True,exist_ok=False)
    for name,data in [("sand",rub),("mix",mix)]:
        wavfile.write(str(d/(name+".wav")),rate,np.rint(data*32768).astype(np.int16))
    wavfile.write(str(d/"sea.wav"),rate,surf)
    timeline = dict(width=1280,height=720,fps="24000/1001",frames=288,cues=[],impacts=[],cuts=[],strokes=summary)
    (d/"timeline.json").write_text(json.dumps(timeline,indent=2),encoding="utf8")
    sp.run([args.ffmpeg,"-nostdin","-n","-v","error","-i",str(args.trace/"tide.mp4"),
            "-i",str(d/"mix.wav"),"-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac",
            "-b:a","192k","-movflags","+faststart",str(d/"trace.mp4")],check=True)
    print(summary)


if __name__=="__main__":
    main()
