"""Build a portable VSE cut from the two finished step edits without downloading source footage."""
import argparse
from pathlib import Path
import shutil
import numpy as np
from scipy.io import wavfile
from tide_grade import probe
from step_cut import CLOCK,SAMPLES,verify,write_json


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("edit",type=Path)
    p.add_argument("dest",type=Path)
    p.add_argument("--cut",type=int,default=46,help="first sand frame (42 through 53 inclusive)")
    p.add_argument("--ffmpeg",default="ffmpeg")
    p.add_argument("--probe",default="ffprobe")
    a=p.parse_args()
    t=a.cut
    if not 42<=t<=53:
        p.error("Only frames 42 through 53 are adjustable")
    if a.dest.exists():
        p.error("Choose a new project folder")
    src=a.edit
    for name in ("A.mp4","B.mp4"):
        if probe(src/name,a.probe)!=(288,CLOCK,1280,720):
            p.error(f"Check {name}")
    waves=[]
    for name in ("sea.wav","step.wav","mix.wav"):
        rate,x=wavfile.read(str(src/name))
        if rate!=48000 or x.shape!=(288*SAMPLES,2) or x.dtype!=np.int16:
            p.error(f"Unexpected WAV format or length: {name}")
        waves.append(x.astype(np.int32))
    if not np.array_equal(waves[0]+waves[1],waves[2]):
        p.error("The reference mix does not match the two stems")
    # The outgoing B file has extra walking frames. The incoming A file has extra sand frames.
    # Content position stays locked in both clips. Slide only their adjoining handles.
    spec=dict(fps=str(CLOCK),width=1280,height=720,frames=288,mode="master",video=[],audio=[],markers=[])
    def item(label,file,lo,hi):
        return {"name":label,"file":file,"start":lo,"end":hi,"in":lo,"out":hi,"length":288}
    spec["video"]=[item("V01 - 脚步","B.mp4",0,t),item("V02 - 沙字","A.mp4",t,288)]
    spec["audio"]=[item("A01 - 海浪","sea.wav",0,288),item("A02 - 脚步","step.wav",0,288)]
    marks={6:"第一步",10:"压实",42:"A 切点",45:"第二步",47:"脚掌",53:"B 切点",
           55:"只剩海浪",67:"浪触字",96:"半淹",123:"字形消失",143:"沟沿清空",248:"空沙"}
    marks[t]=(marks[t]+" · " if t in marks else "")+"当前切点"
    spec["markers"]=[dict(frame=i,name=v) for i,v in sorted(marks.items())]
    d=a.dest
    d.mkdir(parents=True,exist_ok=False)
    for name in ("A.mp4","B.mp4","sea.wav","step.wav","mix.wav"):
        shutil.copyfile(src/name,d/name)
    verify(d,a.ffmpeg)
    write_json(d/"edit.json",spec)
    write_json(d/"timeline.json",dict(fps=str(CLOCK),width=1280,height=720,frames=288,cues=[],
                                      impacts=[],cuts=[t],markers=spec["markers"]))
    print("First sand frame",t,"Blender frame",t+1,"Run bridge_vse.py next")


if __name__=="__main__":
    main()
