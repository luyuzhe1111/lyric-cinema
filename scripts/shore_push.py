"""Known digital push and an independent plane-tracking test for the sand study."""
import argparse
import csv
import hashlib
import json
import subprocess as sp
from pathlib import Path

import cv2 as cv
import numpy as np

from plane_track import Plane, map_points, HEADER
from sand import apply_sand


def camera(n, strength=.12):
    # Hold the lower third, ease to rest as the foam approaches.
    t = min(1., max(0., (n-6)/66))
    z = 1 + strength*(t*t*t*(10+t*(-15+6*t)))
    return np.array([[z,0,640*(1-z)],[0,z,462*(1-z)]])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source",type=Path)
    cli.add_argument("layers",type=Path,help="sand directory from tide.py --sand")
    cli.add_argument("wav",type=Path,help="surf.py output")
    cli.add_argument("dest",type=Path)
    cli.add_argument("--ffmpeg",default="ffmpeg")
    cli.add_argument("--strength",type=float,default=.12)
    args = cli.parse_args()
    cfg = json.loads((Path(__file__).resolve().parents[1]/"references/tide.json").read_text(encoding="utf8"))
    with args.source.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=cfg["sha256"]:
            cli.error("Use the measured 1925 HD Ready plate")
    if (cfg["size"],cfg["start"],cfg["stop"],cfg["sand"]["stop"],cfg["rate"])!=([1280,720],52,196,340,"24000/1001"):
        cli.error("This exercise needs the original 288-frame setup")
    if not 0 <= args.strength <= .18:
        cli.error("For this ROI choose 0 to 0.18")
    import wave
    with wave.open(str(args.wav),"rb") as a:
        if (a.getnframes(),a.getframerate(),a.getnchannels())!=(576576,48000,2):
            cli.error("Expect 12.012 seconds, stereo 48 kHz")
    gain=cv.imread(str(args.layers/"gain.png"),-1)
    if gain is None or gain.dtype!=np.uint16 or gain.shape!=(720,1280):
        cli.error("Expected 16-bit single-channel gain.png")
    gain=gain.astype(np.float32)*4/65535
    dest=args.dest
    dest.mkdir(parents=True,exist_ok=False)
    cv.setNumThreads(2)
    cv.setRNGSeed(1925)
    ff=[args.ffmpeg,"-loglevel","error","-nostdin","-n"]
    read=ff+["-i",str(args.source),"-an","-vf","trim=start_frame=52:end_frame=340,"
             "scale=in_color_matrix=bt709:in_range=tv:out_range=pc","-fps_mode","passthrough",
             "-pix_fmt","bgr24","-f","rawvideo","pipe:1"]
    write=ff+["-f","rawvideo","-pix_fmt","bgr24","-s","1280x720","-framerate",cfg["rate"],"-i","pipe:0",
              "-i",str(args.wav),"-map","0:v","-map","1:a","-vf","scale=out_color_matrix=bt709:in_range=pc:out_range=tv,"
              "format=yuv420p,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
              "-c:v","libx264","-preset","fast","-crf","15","-x264-params","colorprim=bt709:transfer=bt709:colormatrix=bt709",
              "-c:a","aac","-b:a","192k","-movflags","+faststart",str(dest/"shore-push.mp4")]
    anchors=np.array([[500,393],[773,393],[500,539],[773,539],[640,462]],float)
    errors=[]
    prev=np.zeros((720,1280),np.uint8)
    with sp.Popen(read,stdout=sp.PIPE) as dec, sp.Popen(write,stdin=sp.PIPE) as enc, \
            (dest/"motion.csv").open("x",encoding="utf8",newline="") as log:
        rows=csv.writer(log)
        rows.writerow(HEADER+["source","exact_scale","max_anchor_px","untracked_px"])
        try:
            for n in range(288):
                data=dec.stdout.read(1280*720*3)
                if len(data)!=1280*720*3:
                    raise ValueError(f"Short input at N{n}")
                plate=np.frombuffer(data,np.uint8).reshape(720,1280,3)
                m=camera(n,args.strength)
                def push(frame):
                    return cv.warpAffine(frame,m,(1280,720),flags=cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
                if n<144:
                    clean=push(plate)
                    if not n:
                        track=Plane(clean,(170,603,1110,665))
                    try:
                        est,stats=track.solve(clean)
                    except ValueError as e:
                        raise ValueError(f"Tracking failed at N{n}: {e}") from e
                    exact=map_points(m,anchors)
                    err=float(np.linalg.norm(map_points(est,anchors)-exact,axis=1).max())
                    slip=float(np.linalg.norm(anchors-exact,axis=1).max())
                    errors.append(err)
                    rows.writerow([n,*stats,*est.ravel(),52+n,m[0,0],err,slip])
                    removed=cv.imread(str(args.layers/"matte"/f"erase_{n+1:04}.png"),-1)
                    if removed is None or removed.dtype!=np.uint8 or removed.shape!=prev.shape or (removed<prev).any():
                        raise ValueError(f"Missing or reversing erosion at N{n}")
                    prev=removed
                    img=apply_sand(plate,gain,removed)
                    if n==143 and not np.array_equal(img,plate):
                        raise ValueError("Unwashed pixels before tail")
                    out=push(img)
                    if n in (0,36,72,96,123,143):
                        # Left shows the mistake of leaving the sand gain fixed on screen.
                        wrong=apply_sand(clean,gain,removed)
                        if not cv.imwrite(str(dest/f"N{n:03}.png"),np.hstack([p[350:570,430:850] for p in (wrong,out)])):
                            raise OSError("Comparison write failed")
                else:
                    out=push(plate)
                    rows.writerow([n]+[""]*10+[52+n,m[0,0],"",""])
                enc.stdin.write(out.tobytes())
        finally:
            dec.stdout.close()
            enc.stdin.close()
        if dec.wait() or enc.wait():
            raise RuntimeError("FFmpeg failed, discard partial output")
    print("Max error per frame over 5 anchors, px (median, p95, worst):",np.percentile(errors,[50,95,100]))


if __name__=="__main__":
    main()
