"""Assemble the offline lunar exhibit. Optional deterministic 1080p export with Chromium."""
import argparse
import base64
import csv
import hashlib
import json
import math
from pathlib import Path
import subprocess as sp
from urllib.request import urlopen

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
URL = "https://assets.science.nasa.gov/content/dam/science/cds/svs/a000000/a004700/a004720/"
MAPS = {
    "lroc_color_2k.jpg": "f7130a1822681fa7512d7dcfd40db8c10b9ba4f06777910348698260ed7a2170",
    "ldem_4.tif": "330afa2556a86fd05ac6ba2f912f246600fdade35de2a0d90593d50d07b01b65",
}
SIZE = 640
COUNT = 480
FPS = 24
DAYS = 29.53


def maps(folder, fetch):
    folder.mkdir(exist_ok=True, parents=True)
    for key, digest in MAPS.items():
        p = folder / key
        if not p.exists() and fetch:
            with urlopen(URL + key, timeout=40) as response:
                raw = response.read(8_000_000)
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError("NASA map version changed. Check its projection and units before updating " + key)
            with p.open("xb") as f:
                f.write(raw)
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != digest:
            raise ValueError("Missing or different map. Use --fetch with a fresh --maps folder or supply " + key)


def project(folder):
    # Orthographic disk, zero longitude at center, north at top. TIFF elevations are km.
    u = (np.arange(SIZE, dtype=np.float32) + .5) * (2/SIZE) - 1
    x, y = np.meshgrid(u, -u)
    inside = x*x + y*y < 1
    z = np.sqrt(np.maximum(0, 1-x*x-y*y))
    lon, lat = np.arctan2(x, z), np.arcsin(y)

    def sample(a):
        h, w = a.shape[:2]
        return cv2.remap(a, (.5+lon/(2*np.pi))*w-.5, (.5-lat/np.pi)*h-.5,
                         cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    with Image.open(folder/"lroc_color_2k.jpg") as im:
        albedo = sample(np.array(im.convert("L"), dtype=np.float32))
    with Image.open(folder/"ldem_4.tif") as im:
        h = np.asarray(im, dtype=np.float32)
    if h.shape != (720,1440) or not np.isfinite(h).all() or h.min() < -15 or h.max() > 15:
        raise ValueError("Use the 4 pixels/degree floating-point DEM in km")
    v, u = np.gradient(h)
    unit = 1737.4 * np.pi / 720
    east = sample(u) / (unit * np.maximum(.18, np.cos(lat)))
    north = -sample(v) / unit
    # Spherical normal minus slopes in the local east and north directions.
    nx = x-east*np.cos(lon)+north*np.sin(lat)*np.sin(lon)
    nz = z+east*np.sin(lon)+north*np.sin(lat)*np.cos(lon)
    length = np.sqrt(1 + east**2 + north**2)
    packed = np.stack([albedo,127.5+127.5*nx/length,127.5+127.5*nz/length],axis=-1)
    packed[~inside]=0
    rgb = np.rint(np.clip(packed,0,255)).astype("uint8")
    ok,png = cv2.imencode(".png",rgb[:,:,::-1])
    if not ok:
        raise ValueError("Could not encode atlas")
    return base64.b64encode(png).decode("ascii")


def prepare(out,folder,fetch):
    maps(folder,fetch)
    template=(ROOT/"assets/lunar.html").read_text("utf8")
    if template.count("__STUDIO_DATA__")!=1:
        raise ValueError("Check lunar template")
    lines=json.loads((ROOT/"references/lunar-lines.json").read_text("utf8"))
    if not lines or lines[0][0]!=0 or any(not isinstance(n,int) or not 0<=n<COUNT or not isinstance(v,str) or len(v)>38 for n,v in lines) or any(a[0]>=b[0] for a,b in zip(lines,lines[1:])):
        raise ValueError("Check the ordered caption frame list")
    data=dict(atlas=project(folder),size=SIZE,frames=COUNT,fps=FPS,days=DAYS,lines=lines)
    out.mkdir(parents=True,exist_ok=False)
    (out/"lunar.html").write_text(template.replace("__STUDIO_DATA__",json.dumps(data,separators=(",",":")).replace("<",r"\u003c")),"utf8")
    timeline=dict(width=1920,height=1080,frames=COUNT,fps=FPS,cuts=[],impacts=[],cues=[])
    (out/"timeline.json").write_text(json.dumps(timeline,indent=2),"utf8")
    with (out/"phase.csv").open("x",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["N","second","synodic_day","angle_deg","visible_lit_percent"])
        for n in range(COUNT):
            writer.writerow([n,round(n/FPS,6),round(DAYS*n/COUNT,5),360*n/COUNT,
                             round(50*(1-math.cos(n*2*math.pi/COUNT)),5)])


def movie(out,ff,chrome):
    from playwright.sync_api import sync_playwright
    target=out/"lunar.mp4"
    if target.exists():
        raise FileExistsError(target)
    cmd=[ff,"-nostdin","-n","-v","error","-f","image2pipe","-framerate",str(FPS),"-vcodec","png","-i","pipe:0",
         "-an","-vf","scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p,setparams=range=limited:color_primaries=bt709:color_trc=iec61966-2-1:colorspace=bt709",
         "-c:v","libx264","-crf","15","-preset","fast","-color_range","tv","-colorspace","bt709",
         "-color_primaries","bt709","-color_trc","iec61966-2-1","-movflags","+faststart",str(target)]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,**({"executable_path":str(chrome)} if chrome else {}))
        tab=browser.new_page()
        tab.goto((out/"lunar.html").resolve().as_uri())
        tab.wait_for_function("window.moonReady===true")
        checks=[]
        with sp.Popen(cmd,stdin=sp.PIPE) as enc:
            for n in range(COUNT):
                result=tab.evaluate("n=>window.snapshotMoon(n)",n)
                if result["n"]!=n:
                    raise ValueError("Wrong frame")
                raw=base64.b64decode(result.pop("image"),validate=True)
                if n%60==0:
                    (out/f"N{n:03}.png").write_bytes(raw)
                    checks.append(result)
                enc.stdin.write(raw)
            enc.stdin.close()
            if enc.wait():
                raise ValueError("FFmpeg failed")
        browser.close()
    (out/"render.json").write_text(json.dumps(checks,indent=2),"utf8")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("--maps",type=Path,default=Path("lunar-maps"))
    p.add_argument("--fetch",action="store_true",help="Retrieve the two checked public NASA maps when absent")
    p.add_argument("--video",action="store_true")
    p.add_argument("--chrome",type=Path,help="Optional Chrome executable for Playwright")
    p.add_argument("--ffmpeg",default="ffmpeg")
    a=p.parse_args()
    prepare(a.out,a.maps,a.fetch)
    if a.video:
        movie(a.out,a.ffmpeg,a.chrome)
