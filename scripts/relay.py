"""Render the sports montage from separately acquired silent stock. Use a new output directory."""
import argparse
from pathlib import Path
from fractions import Fraction
import hashlib
import json
import subprocess as sp
import csv
import numpy as np
import cv2
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

PLAN = Path(__file__).resolve().parents[1] / "references/relay.json"
RATE, STEP = 48000, 2002


def validate(plan, root, probe):
    if (plan["width"], plan["height"], plan["fps"], plan["frames"]) != (1280,720,"24000/1001",408):
        raise ValueError("This exercise uses a fixed 408-frame sound design")
    counts = {}
    for key, spec in plan["sources"].items():
        if not key.isdigit():
            raise ValueError("Use numeric clip IDs")
        path = root / (key+".mp4")
        if hashlib.sha256(path.read_bytes()).hexdigest() != spec["sha256"]:
            raise ValueError(f"Check 720 version of {spec['page']}")
        info = json.loads(sp.check_output([probe,"-v","error","-select_streams","v:0","-show_streams","-of","json",str(path)]))["streams"][0]
        dims = (720,1280) if spec["portrait"] else (1280,720)
        if (info["width"], info["height"]) != dims or Fraction(info["avg_frame_rate"]) != Fraction(spec["fps"]):
            raise ValueError(f"Source mismatch {key}")
        counts[key] = int(info["nb_frames"])
    last = 0
    for shot in plan["shots"]:
        a,b = shot["start"],shot["stop"]
        if a != last or b <= a or len(shot["layers"]) not in [1,3]:
            raise ValueError("Check gaps, durations and layers")
        for layer in shot["layers"]:
            key = layer["id"]
            if plan["sources"][key]["portrait"] != (len(shot["layers"])==3):
                raise ValueError("The triptych takes three upright sources")
            if not 0 <= layer["first"] <= counts[key]-(b-a):
                raise ValueError(f"Source bounds {key}")
        last = b
    if last != plan["frames"] or plan["cuts"] != [s["start"] for s in plan["shots"][1:]]:
        raise ValueError("Update durations and cuts together")


def read_clip(root, layer, length, ff):
    # Normalize the tagged limited-range BT.709 sources before applying the display curve.
    key, first = layer["id"],layer["first"]
    portrait = key in ("40276","2285","3628")
    h,w = (1280,720) if portrait else (720,1280)
    vf = f"trim=start_frame={first}:end_frame={first+length},scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=bgr24"
    cmd = [ff,"-nostdin","-v","error","-xerror","-i",str(root/(key+".mp4")),"-vf",vf,"-an","-fps_mode","passthrough","-pix_fmt","bgr24","-f","rawvideo","-"]
    with sp.Popen(cmd,stdout=sp.PIPE) as proc:
        for _ in range(length):
            buf = proc.stdout.read(h*w*3)
            if len(buf)!=h*w*3:
                raise ValueError(f"Missing frames in {key}")
            yield np.frombuffer(buf,np.uint8).reshape(h,w,3)
        if proc.wait():
            raise ValueError(f"Decode failed {key}")


def grade(key, im):
    mids = {"1368":1.03,"1367":1.12,"2285":1.22,"40276":1.01,"3628":1.1,"44455":1.01,"2275":1.04,"452":.98,"444":.99}.get(key,1.06)
    # Slightly cooler shadow toe, warmer highlights. BGR order.
    curves = []
    for black,white in [(10,241),(7,246),(5,250)]:
        curves.append(np.interp(np.arange(256),[0,22,90,166,233,255],[black,23,90*mids,166+(mids-1)*52,231,white]))
    lut = np.rint(np.stack(curves,axis=-1)).astype(np.uint8).reshape(256,1,3)
    return cv2.LUT(im,lut)


def frames(plan,root,ff):
    for shot in plan["shots"]:
        length = shot["stop"]-shot["start"]
        layers = shot["layers"]
        streams = [read_clip(root,l,length,ff) for l in layers]
        for i,images in enumerate(zip(*streams,strict=True)):
            graded = [grade(l["id"],p) for p,l in zip(images,layers)]
            if len(graded)==3:
                # 3 x 424 + 2 x 4 = 1280. Scale uniformly, then remove 17 rows from top/bottom.
                frame = np.full((720,1280,3),8,np.uint8)
                for j,p in enumerate(graded):
                    frame[:,428*j:428*j+424] = cv2.resize(p,(424,754),interpolation=cv2.INTER_AREA)[17:737]
            else:
                frame = graded[0]
                if layers[0]["id"]=="2275":
                    u=i/(length-1)
                    z=1+.18*(1-u*u*(3-2*u))
                    frame=cv2.warpAffine(frame,np.float32([[z,0,0],[0,z,0]]),(1280,720),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)
                if layers[0]["id"]=="444":
                    u = min(1,i/78)
                    z = 1+.10*(1-u*u*(3-2*u))
                    if z>1:
                        frame=cv2.warpAffine(frame,np.float32([[z,0,0],[0,z,0]]),(1280,720),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)
            yield shot["start"]+i,frame,[(l["id"],l["first"]+i) for l in layers]


def foley(count):
    # Synthetic room air, wheel noise and individual contacts. No music or source audio.
    rng=np.random.default_rng(139)
    bus=np.zeros((count*STEP,2))
    def noise(n,lo,hi):
        y=sosfilt(butter(2,[lo,hi],btype='bandpass',fs=RATE,output='sos'),rng.standard_normal(n))
        return y/(y.std()+1e-9)
    def add(at,y,pan=0):
        a=round(at*STEP)
        clip=y[:len(bus)-a,None]*np.sqrt([1-pan,1+pan])
        bus[a:a+len(clip)]+=clip
    def air(a,b,lo,hi,gain,pan=0):
        n=(b-a)*STEP
        add(a,noise(n,lo,hi)*np.sin(np.linspace(0,np.pi,n))**1.6*gain,pan)
    def hit(at,weight,pan=0,ball=False):
        t=np.arange(int(.44*RATE))/RATE
        y=noise(len(t),65,185)*np.exp(-t*24)*.52+noise(len(t),740,6200)*np.exp(-t*103)*.25
        if ball:
            y+=np.sin(2*np.pi*(103*t+1.5*(1-np.exp(-t*73))))*np.exp(-t*23)
        y*=weight*(1-np.exp(-t*2100))
        add(at,y,pan)
        add(at+.84,y*.16,-pan)
        add(at+1.79,y*.08,-pan)
    for c in range(2):
        bus[:,c]=noise(len(bus),120,2100)*.005+noise(len(bus),45,230)*.008
    air(0,49,220,3700,.009)
    air(25,38,130,1350,.04)
    hit(39,.31,-.12,True)
    air(42,57,1300,5800,.024,-.36)
    for a,b,p in [(52,87,-.49),(70,101,.50)]:
        n=(b-a)*STEP
        t=np.arange(n)/RATE
        add(a,noise(n,160,2350)*np.sin(np.linspace(0,np.pi,n))**1.2*(.03+.009*np.sin(2*np.pi*(18*t+3*t*t))),p)
    air(79,100,55,610,.047,.42)
    hit(101,.16,0,True)
    air(109,117,130,980,.06,-.5)
    hit(116,.32,-.6)
    hit(116,.26,0,True)
    hit(116,.11,.66)
    hit(131,.17,0,True)
    hit(136,.17,-.6)
    air(141,158,1400,5550,.016,.34)
    hit(146,.11,.3)
    hit(157,.11,.18)
    hit(163,.135)
    air(166,196,65,560,.045)
    hit(197,.27)
    air(197,219,1220,7600,.026)
    for i in (201,204,208):
        hit(i,.049,.14)
    air(221,242,330,3000,.025)
    hit(231,.16)
    hit(251,.075)
    air(248,282,90,970,.044)
    air(274,304,210,2600,.021)
    air(321,357,160,2100,.022)
    hit(353,.21,.2)
    hit(359,.14,.15)
    air(361,394,210,3100,.019)
    bus[:1200]*=np.linspace(0,1,1200)[:,None]
    bus[-24024:]*=np.linspace(1,0,24024)[:,None]
    bus = np.tanh(bus*2.2)
    return np.rint(bus*(24000/np.max(np.abs(bus)))).astype('<i2')


def render(root,out,ff,fp):
    plan=json.loads(PLAN.read_text(encoding="utf8"))
    validate(plan,root,fp)
    out.mkdir(parents=True,exist_ok=False)
    wav=out/"foley.wav"
    wavfile.write(wav,RATE,foley(plan["frames"]))
    (out/"timeline.json").write_bytes(PLAN.read_bytes())
    cmd=[ff,"-v","error","-n","-nostdin","-f","rawvideo","-pix_fmt","bgr24","-s","1280x720","-r",plan["fps"],"-i","-","-i",str(wav),
         "-vf","scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709","-color_range","tv","-colorspace","bt709","-color_trc","bt709","-color_primaries","bt709",
         "-c:v","libx264","-x264-params","colorprim=bt709:transfer=bt709:colormatrix=bt709","-preset","fast","-crf","16","-c:a","aac","-b:a","192k","-movie_timescale","48000","-movflags","+faststart",str(out/"relay.mp4")]
    with (out/"map.csv").open("x",encoding="utf-8-sig",newline="") as f,sp.Popen(cmd,stdin=sp.PIPE) as proc:
        writer=csv.writer(f)
        writer.writerow(["N","time_s","sample","id_1","F_1","id_2","F_2","id_3","F_3"])
        for n,frame,layers in frames(plan,root,ff):
            writer.writerow([n,round(n*STEP/RATE,6),n*STEP]+[v for pair in layers for v in pair]+[""]*(6-2*len(layers)))
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        if proc.wait():
            raise ValueError("Encode failed")
    print(out/"relay.mp4")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--ffmpeg",default="ffmpeg")
    p.add_argument("--probe",default="ffprobe")
    a=p.parse_args()
    render(a.root,a.out,a.ffmpeg,a.probe)
