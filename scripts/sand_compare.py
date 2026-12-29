"""Create a self-contained light comparison for the 1925 sand study. No network or server."""
import argparse
import base64
import copy
import hashlib
import json
from pathlib import Path
import subprocess as sp
import cv2
import numpy as np
import OpenEXR
from sand import relief,apply_sand

FRAMES=[18,42,66,96,123]
CHOICES=[("原版",None),("低角度侧光",{}),("偏右来光",dict(azimuth=292)),
         ("抬高光源",dict(elevation=40)),("柔和阴影",dict(ambient=.59)),
         ("关闭亮斑",dict(sheen=0)),("窄亮斑",dict(roughness=.12)),("宽亮斑",dict(roughness=.46))]


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    for arg in ("config","plate","ink","render","output"):
        cli.add_argument(arg,type=Path)
    cli.add_argument("--ffmpeg",default="ffmpeg")
    a=cli.parse_args()
    c=json.loads(a.config.read_text(encoding="utf-8-sig"))
    with a.plate.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=c["sha256"]:
            cli.error("Incorrect source. Use the matching plate.")
    if (c["size"],c["start"],c["hold"],c["stop"])!=([1280,720],52,43,196):
        cli.error("Use wet-sand.json and matching masks")
    configs=[]
    for _,changes in CHOICES:
        obj=copy.deepcopy(c)
        opts=obj["sand"]["relief"]
        if changes is None:
            opts.pop("wet")
        else:
            opts["wet"].update(changes)
        configs.append(obj)
    a.output.mkdir(exist_ok=False,parents=True)
    expr="+".join(f"eq(n,{n+52})" for n in FRAMES)
    raw=sp.check_output([a.ffmpeg,"-v","error","-nostdin","-i",str(a.plate),"-map","0:v:0","-an",
            "-vf",f"select='{expr}',scale=in_color_matrix=bt709:in_range=tv:out_range=pc",
            "-fps_mode","passthrough","-pix_fmt","bgr24","-f","rawvideo","pipe:1"])
    plates=np.frombuffer(raw,np.uint8).reshape(len(FRAMES),720,1280,3)
    data=[]
    stats=[]
    for n,plate in zip(FRAMES,plates):
        b=min(n+1,43)
        with OpenEXR.File(str(a.ink/f"ink_{b:04}.exr")) as exr:
            alpha=exr.channels()["RGBA"].pixels[:,:,3].astype(np.float32)
        erased=cv2.imread(str(a.render/f"matte/erase_{n+1:04}.png"),0)
        if erased is None or erased.shape!=alpha.shape:
            raise ValueError("Missing or mismatched erosion frame")
        if n==18 or n==42:
            lights=[relief(alpha,**obj["sand"]["relief"])[0] for obj in configs]
        row=[]
        for i,gain in enumerate(lights):
            img=apply_sand(plate,gain,erased)
            if not np.array_equal(img[erased==255],plate[erased==255]):
                raise ValueError("Foreground mismatch")
            changed=(img!=plate).any(axis=2)
            crop=img[345:585,440:840]
            ok,png=cv2.imencode(".png",crop)
            if not ok:
                raise OSError("PNG encoding failed")
            row.append(base64.b64encode(png).decode("ascii"))
            if i==1:
                test=a.render/f"F{n+52}.png"
                if test.exists() and not np.array_equal(img,cv2.imread(str(test))):
                    raise ValueError("Check reference render, lighting preset and ink")
            rec=dict(frame=n,index=i,changed=int(changed.sum()),clipped=int((img[changed]==255).any(axis=1).sum()))
            if n==42:
                rec["inside_gain_p05_p50_p95"]=np.percentile(gain[alpha>.38],[5,50,95]).round(4).tolist()
                rec["max_gain"]=round(float(gain.max()),4)
                rec["bright_pixels"]=int((gain>=1.7).sum())
            stats.append(rec)
        data.append(row)
    output=dict(choices=[k for k,v in CHOICES],configs=configs,frames=FRAMES,images=data)
    js=json.dumps(output,ensure_ascii=False,separators=(",",":"),allow_nan=False).replace("<",r"\u003c")
    (a.output/"compare.html").write_text(PAGE.replace("DATA_HERE",js),encoding="utf8")
    (a.output/"measure.json").write_text(json.dumps(stats,indent=2),encoding="utf8")


PAGE="""<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>留在沙上的光 · 沙字打光对照</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#141d24;color:#f7e9d3;font:16px/1.6 system-ui,'Microsoft YaHei',sans-serif}
main{max-width:910px;margin:3vh auto;padding:0 18px}h1{font-size:clamp(24px,4vw,36px);margin:6px 0}
p,small{color:#b8c6ce;margin:6px 0}small{letter-spacing:2px}img{display:block;width:100%}
figure{margin:10px 0;position:relative;cursor:ew-resize;touch-action:pan-y;overflow:hidden;border-radius:8px}
#left,#seam{position:absolute;top:0;left:0}#seam{width:2px;background:#ffda98;height:100%;pointer-events:none}
input{display:block;width:100%;margin:12px 0;accent-color:#ffd08a}
button,a{font:inherit;text-decoration:none;cursor:pointer;padding:5px 12px;color:#ecddc9;background:#263541;border:1px solid #425463;border-radius:6px}
button[aria-pressed=true],a{color:#192837;background:#ffd39c;border-color:#ffd39c}
nav,footer,header{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0;align-items:center}footer,header{justify-content:space-between}
#values{font-size:14px;font-variant-numeric:tabular-nums;max-width:620px}header{color:#ffd39c}
</style>
<main><small>歌词映像　 /　 01　湿沙光线练习</small><h1>留在沙上的光</h1>
<p>拖动竖线比较同一帧。左边保留原版，右边只换光线。选一处看完，再切到浪来的时候。</p>
<nav id="choices" aria-label="光线"></nav>
<header><span>原版</span><span id="name"></span></header>
<figure id="scene"><img id="right" alt="所选光线"><img id="left" alt="原版"><i id="seam"></i></figure>
<input id="bar" type="range" min="0" max="100" value="42" aria-label="原版占画面百分比">
<nav id="frames" aria-label="时间点"></nav>
<footer><p id="values"></p><a id="save">保存所选配置</a></footer>
<p>图像取自合成前后核对用的无损局部，原始裁区 400 × 240。下载 JSON 后可配合 tide.py 重新渲染。底片素材来自 Mixkit 1925，换素材时需要重新测浪线。</p></main>
<script>
const data=DATA_HERE;
const id=s=>document.getElementById(s);
let pick=1,frame=1,link;
function buttons(group,labels,onpick){
 labels.forEach((text,i)=>{const b=document.createElement('button');b.textContent=text;b.onclick=()=>{onpick(i);draw()};id(group).appendChild(b)});
}
function split(){let x=id('bar').value;id('seam').style.left=x+'%';id('left').style.clipPath='inset(0 '+(100-x)+'% 0 0)'}
function draw(){
 let row=data.images[frame],conf=data.configs[pick],w=conf.sand.relief.wet;
 id('left').src='data:image/png;base64,'+row[0];id('right').src='data:image/png;base64,'+row[pick];
 id('name').textContent=data.choices[pick];
 for(const [group,j] of [['choices',pick],['frames',frame]])Array.from(id(group).children).forEach((b,i)=>b.setAttribute('aria-pressed',String(i===j)));
 id('values').textContent=w?'方位 '+w.azimuth+'°　仰角 '+w.elevation+'°　粗糙度 '+w.roughness+'　亮斑 '+w.sheen+'　环境光 '+w.ambient:'原版固定光向，沿用原增益算法';
 if(link)URL.revokeObjectURL(link);
 link=URL.createObjectURL(new Blob([JSON.stringify(conf,null,2)],{type:'application/json'}));
 id('save').href=link;id('save').download='sand-light-'+pick+'.json';split();
}
buttons('choices',data.choices,i=>pick=i);
buttons('frames',data.frames.map((n,i)=>'N'+n+' '+['卧钩','收笔','浪前','半淹','冲过'][i]),i=>frame=i);
id('bar').oninput=split;
const scene=id('scene');
function drag(e){const b=scene.getBoundingClientRect();id('bar').value=Math.max(0,Math.min(100,Math.round(100*(e.clientX-b.left)/b.width)));split()}
scene.onpointerdown=e=>{scene.setPointerCapture(e.pointerId);drag(e)};
scene.onpointermove=e=>{if(scene.hasPointerCapture(e.pointerId))drag(e)};draw();
</script></html>"""

if __name__=="__main__":
    main()
