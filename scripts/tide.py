"""Local, top-down surf occlusion study. Input is a measured BT.709 SDR CFR plate."""
import argparse
import csv
import hashlib
import json
import subprocess as sp
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np



def water(bgr, f, p, times, values):
    h, w = bgr.shape[:2]
    xs = np.asarray(p["x"], int)
    x = np.arange(xs[0], xs[-1]+1)
    y = np.interp(x, xs, [np.interp(f, times, col) for col in values.T])
    r = p["radius"]
    if r:
        # Find the bright-to-dark transition only inside the manually bounded strip.
        roi = bgr[:, x[0]:x[-1]+1]
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY).astype(np.float32)
        gray = cv2.GaussianBlur(gray, (7, 5), 1.2)
        delta = np.arange(-r, r+1)[:, None]
        j = np.rint(y).astype(int)[None, :] + delta
        i = np.arange(len(x))
        score = gray[j-2, i] - gray[j+2, i] - 1.8*np.abs(delta)
        best = score.argmax(axis=0)
        shift = np.where(score[best, i] > 22, best-r, 0).astype(np.float32)
        local = cv2.medianBlur(shift[None, :], 5)
        y += cv2.GaussianBlur(local, (19, 1), 3.2).ravel().clip(-4, 4)
    # White = restore foreground water, black = leave the writing.
    v = np.clip(.5+(y-np.arange(h)[:, None])/p["soft_px"], 0, 1)
    mask = np.zeros((h, w), np.uint8)
    mask[:, x] = np.rint(255*v*v*(3-2*v)).astype(np.uint8)
    return mask


def encode(lin):
    return np.where(lin < .018, 4.5*lin, 1.099*lin**.45-.099)


def over(bgr, rgba, mask):
    a = rgba[:, :, 3]
    if not np.isfinite(rgba).all() or a.min() < 0 or a.max() > 1:
        raise ValueError("Invalid EXR samples")
    k = 1-mask.astype(np.float32)/255
    use = (a > 0) & (k > 0)
    result = bgr.copy()
    base = bgr[use].astype(np.float32)/255
    lin = np.where(base < .081, base/4.5, ((base+.099)/1.099)**(1/.45))
    rgb = rgba[use, :3][:, ::-1]  # premultiplied, linear
    mixed = lin*(1-(a*k)[use, None]) + rgb*k[use, None]
    result[use] = np.rint(encode(mixed.clip(0, 1))*255).astype(np.uint8)
    return result, float(a.sum()), float((a*k).sum())


def main():
    import OpenEXR
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("config", type=Path)
    cli.add_argument("video", type=Path)
    cli.add_argument("ink", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--ffmpeg", default="ffmpeg")
    cli.add_argument("--probe", default="ffprobe")
    cli.add_argument("--sand",action="store_true",help="Static relief, cumulative erosion and clean tail")
    cli.add_argument("--carve",action="store_true",help="With --sand, rebuild relief from each growing stroke until hold")
    cli.add_argument("--inspect", type=int, nargs="+", default=[], help="source frames for crop comparisons")
    o = cli.parse_args()
    if o.carve and not o.sand:
        cli.error("--carve requires --sand")
    p = json.loads(o.config.read_text(encoding="utf-8-sig"))
    with o.video.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != p["sha256"]:
            cli.error("Plate differs. Check frame alignment and remeasure keys before updating sha256.")
    info = json.loads(sp.check_output([o.probe, "-v", "error", "-select_streams", "v:0",
                      "-show_streams", "-of", "json", str(o.video)]))["streams"][0]
    w, h = p["size"]
    start, stop = p["start"], p["stop"]
    if ([info["width"], info["height"]] != [w,h] or
            any(Fraction(info[k]) != Fraction(p["rate"]) for k in ("avg_frame_rate","r_frame_rate")) or
            any(info.get(k) != "bt709" for k in ("color_space","color_transfer","color_primaries"))
            or info.get("color_range") != "tv"):
        cli.error("Check dimensions, frame rate and BT.709 tags")
    x, r = p["x"], p["radius"]
    times = sorted(map(int, p["keys"]))
    values = np.array([p["keys"][str(t)] for t in times], float)
    if not (0 <= times[0] <= start < stop <= times[-1]+1 and 1 <= p["hold"] <= stop-start
            and 0 <= x[0] < x[-1] < w and np.all(np.diff(x)>0)
            and all(type(i) is int for i in x) and type(r) is int and r >= 0
            and values.shape == (len(times),len(x)) and p["soft_px"] > 0
            and values.min() >= r+2 and values.max() < h-r-3):
        cli.error("Check key range, mask bounds, feather and hold")
    d = o.output
    if o.sand:
        from sand import relief, apply_sand
        with OpenEXR.File(str(o.ink/f"ink_{p['hold']:04}.exr")) as exr:
            alpha = exr.channels()["RGBA"].pixels[:,:,3].astype(np.float32)
        if alpha.shape != (h,w) or not alpha.any():
            cli.error("Expected a full, nonempty final stroke frame.")
        light, z = relief(alpha, **p["sand"]["relief"])
        footprint = np.abs(light-1) > .002
        if footprint[:,:x[0]].any() or footprint[:,x[-1]+1:].any():
            cli.error("Extend keys to include displaced sand.")
        removed = np.zeros((h,w), np.uint8)
        if o.carve:
            from trace_layers import carve_layers
            layers = carve_layers(o.ink,p,alpha,light,d)
        stop = p["sand"]["stop"]
        if stop < p["stop"]:
            cli.error("Clean tail cannot end before erosion.")
    d.mkdir(parents=True, exist_ok=False)
    (d/"matte").mkdir()
    if o.sand:
        for name, a in (("gain",light/4),("height",.5+z/20)):
            if not cv2.imwrite(str(d/f"{name}.png"),np.rint(a.clip(0,1)*65535).astype(np.uint16)):
                raise OSError("Relief write failed")
    ff = [o.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-n"]
    read = ff + ["-noautorotate","-i",str(o.video),"-map","0:v:0","-an","-vf",
            f"trim=start_frame={start}:end_frame={stop},scale=in_color_matrix=bt709:in_range=tv:out_range=pc",
            "-fps_mode","passthrough","-f","rawvideo","-pix_fmt","bgr24","pipe:1"]
    write = ff + ["-f","rawvideo","-pix_fmt","bgr24","-video_size",f"{w}x{h}","-framerate",p["rate"],
             "-i","pipe:0","-an","-vf","scale=out_color_matrix=bt709:in_range=pc:out_range=tv,"
             "format=yuv420p,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
             "-pix_fmt","yuv420p","-c:v","libx264","-crf","15","-preset","fast",
             "-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709","-color_range","tv",
             "-x264-params","colorprim=bt709:transfer=bt709:colormatrix=bt709",
             "-movflags","+faststart",str(d/"tide.mp4")]
    with (d/"frames.csv").open("w",newline="",encoding="utf-8") as log, \
            sp.Popen(read,stdout=sp.PIPE) as dec, sp.Popen(write,stdin=sp.PIPE) as enc:
        rows = csv.writer(log)
        rows.writerow(["source","output","B","EXR","ink_area","visible_area","visible_fraction"])
        try:
            for b, f in enumerate(range(start, stop),1):
                raw = dec.stdout.read(h*w*3)
                if len(raw) != h*w*3:
                    raise ValueError(f"Short plate at source frame {f}")
                plate = np.frombuffer(raw,np.uint8).reshape(h,w,3)
                if o.sand:
                    exr_index = p["hold"]
                    if o.carve and b <= p["hold"]:
                        alpha, light = next(layers)
                        exr_index = b
                    if f < p["stop"]:
                        cv2.max(removed,water(plate,f,p,times,values),dst=removed)
                        if o.carve and b <= p["hold"] and removed[footprint].any():
                            raise ValueError("The wave enters the letter before the writing ends. Retime the strokes.")
                        if not cv2.imwrite(str(d/"matte"/f"erase_{b:04}.png"),removed):
                            raise OSError("Mask write failed")
                        out = apply_sand(plate,light,removed)
                        if np.any((out != plate).any(axis=2) & (removed==255)):
                            raise ValueError("The eroded area must match the clean plate.")
                        if f == p["stop"]-1 and np.any(removed[footprint] != 255):
                            raise ValueError("Wave did not clear the relief. Remeasure the last keys.")
                    else:
                        out = plate
                    total = float(alpha.sum())
                    visible = float((alpha*(1-removed.astype(np.float32)/255)).sum())
                    rows.writerow([f,b-1,b,exr_index,round(total,3),round(visible,3),round(visible/total,6) if total else ""])
                    if f in o.inspect and not cv2.imwrite(str(d/f"F{f}.png"),out):
                        raise OSError("Inspection write failed")
                    enc.stdin.write(out.tobytes())
                    continue
                index = min(b,p["hold"])
                if b == index:
                    with OpenEXR.File(str(o.ink/f"ink_{index:04}.exr")) as exr:
                        rgba = exr.channels()["RGBA"].pixels.astype(np.float32)
                    if rgba.shape != (h,w,4) or rgba[:,:x[0],3].any() or rgba[:,x[-1]+1:,3].any():
                        raise ValueError("Ink outside measured strip")
                mask = water(plate,f,p,times,values)
                out, total, visible = over(plate,rgba,mask)
                if not np.array_equal(out[mask==255],plate[mask==255]):
                    raise ValueError("Foreground mismatch")
                if not cv2.imwrite(str(d/"matte"/f"water_{b:04}.png"),mask):
                    raise OSError("Matte write failed")
                if f in o.inspect:
                    clean = over(plate,rgba,np.zeros_like(mask))[0]
                    crop = np.s_[h//2:4*h//5, max(0,x[0]-25):x[-1]+26]
                    panes = [clean[crop],cv2.cvtColor(mask[crop],cv2.COLOR_GRAY2BGR),out[crop]]
                    if not cv2.imwrite(str(d/f"F{f}.png"),np.hstack(panes)):
                        raise OSError("Inspection write failed")
                rows.writerow([f,b-1,b,index,round(total,3),round(visible,3),round(visible/total,6) if total else ""])
                enc.stdin.write(out.tobytes())
        finally:
            dec.stdout.close()
            enc.stdin.close()
        if dec.wait() or enc.wait():
            raise RuntimeError("FFmpeg failed. Discard partial output.")
    print(f"{stop-start} frames at {p['rate']} fps in {d}")


if __name__ == "__main__":
    main()
