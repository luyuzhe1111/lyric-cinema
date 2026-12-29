"""Make an offline, frame-by-frame dissolve comparison from glint.py build outputs."""
import argparse
import base64
import csv
import json
from pathlib import Path
import subprocess as sp
import cv2
import numpy as np
from glint import FIRST,MID,END,MODES


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("edit",type=Path)
    p.add_argument("html",type=Path)
    p.add_argument("--ffmpeg",default="ffmpeg")
    a=p.parse_args()
    with (a.edit/"overlap.csv").open(encoding="utf8",newline="") as f:
        rows=list(csv.DictReader(f))
    if [int(x["N"]) for x in rows]!=list(range(FIRST,END)):
        p.error("Expected the 36 frame glint study")
    obj=dict(first=FIRST,mid=MID,rows=rows,clips={})
    for key in MODES:
        cmd=[a.ffmpeg,"-nostdin","-v","error","-i",str(a.edit/(key+".mp4")),"-an","-vf",
             f"trim=start_frame={FIRST}:end_frame={END},scale=640:360:in_range=tv:in_color_matrix=bt709:out_range=pc:flags=lanczos,format=bgr24",
             "-fps_mode","passthrough","-f","rawvideo","pipe:1"]
        raw=sp.check_output(cmd)
        imgs=np.frombuffer(raw,np.uint8).reshape(END-FIRST,360,640,3)
        preview=[]
        for img in imgs:
            ok,b=cv2.imencode(".jpg",img,[cv2.IMWRITE_JPEG_QUALITY,91])
            if not ok:
                raise OSError("JPEG encode failed")
            preview.append(base64.b64encode(b).decode("ascii"))
        obj["clips"][key]=preview
    payload=json.dumps(obj,ensure_ascii=False,separators=(",",":")).replace("<",r"\u003c")
    with a.html.open("x",encoding="utf8") as f:
        f.write(PAGE.replace("__EXAMPLE__",payload))


PAGE="""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>水光相接 · 三种剪法</title>
<style>
*{box-sizing:border-box}body{background:#10191f;color:#f9f1e6;font:16px/1.55 system-ui,"Microsoft YaHei",sans-serif;margin:0}
main{max-width:1440px;padding:22px 3.5vw;margin:auto}small{color:#e5bb8a;letter-spacing:2px}h1{margin:.18em 0;font-size:clamp(24px,3vw,39px)}
p{color:#b7c6ca;margin:6px 0 14px}button{border:1px solid #426172;color:#e0eaed;background:#1d303c;cursor:pointer;padding:6px 15px;border-radius:6px;font:inherit}
button[aria-pressed=true]{background:#ffcf93;color:#172027;border-color:#ffcf93}button:focus-visible,input:focus-visible{outline:3px solid #87e0cc}
nav,header,footer{display:flex;align-items:center;gap:9px;flex-wrap:wrap}header,footer{justify-content:space-between}section{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:16px 0}
figure{margin:0}figcaption{display:flex;align-items:center;justify-content:space-between;margin:0 0 7px;gap:5px}strong{font-weight:600;color:#f4c587}
img{display:block;width:100%;aspect-ratio:16/9;border-radius:5px}div.pic{position:relative}
i{position:absolute;bottom:22.8%;height:23%;width:2px;box-shadow:0 0 2px black}i.sand{background:#ffbf70}i.water{background:#48eacf}
input{display:block;width:100%;margin:18px 0;accent-color:#eebe87}.hi{color:#8be7d6}.warm{color:#ffbf70}
#n{font-size:21px;font-variant-numeric:tabular-nums}#info{margin-top:18px;padding:12px 16px;background:#1b2a32;border-radius:6px}
#explain{color:#edf2ef}#note{font-size:14px}
@media(max-width:800px){section{grid-template-columns:1fr;max-width:580px;margin:auto}figure{display:none}figure.active{display:block}nav{margin-bottom:12px}}
@media(min-width:801px){figure.active img{outline:2px solid #ffcf93;outline-offset:2px}section.single{display:block;max-width:900px;margin:auto}section.single figure:not(.active){display:none}}
</style>
<main><small>歌词映像　 /　 运镜与转场</small><h1>水光相接</h1>
<p>在同一帧比较三种剪法。先看 N260 的浪花，再看 N267 的水纹。三版使用同一条声音，这里只看画面。</p>
<header><nav id="pick"></nav><nav><button id="lines" aria-pressed="false">显示亮带位置</button><button id="solo" aria-pressed="false">单幅放大</button></nav></header>
<section id="group"></section>
<footer><span id="n"></span><nav><button id="prev">前一帧</button><button id="center">回到 N264</button><button id="next">后一帧</button></nav></footer>
<input type="range" min="246" max="281" value="260" id="range" aria-label="转场帧号">
<footer><span>N246 · 长叠化开始</span><span>N258–269 · 短叠化</span><span>N281 · 长叠化结束</span></footer>
<div id="info"><p id="explain"></p><div><span class="warm">湿沙</span>　<span class="hi">潟湖</span>　<span id="measure"></span></div>
<p id="note">竖线表示混合前两个图层在第 390 至 555 行的亮带横向中心。只测亮度，不能当成人眼注视点。百分数为潟湖画面的混合权重。</p></div>
<p>滑块可用方向键逐帧调整。画面由成片缩小为 640 × 360 并转为 JPEG。判断色阶和锐度请回看原视频。</p></main>
<script>
const obj=__EXAMPLE__;
const get=k=>document.getElementById(k);
const names={cut:'硬切',short:'12 帧叠化',long:'36 帧叠化'};
let selected='short',show=false,solo=false;
const views={};
for(const key of Object.keys(names)){
 const fig=document.createElement('figure'),btn=document.createElement('button');
 btn.textContent=names[key];get('pick').appendChild(btn);
 fig.innerHTML='<figcaption><b>'+names[key]+'</b><strong></strong></figcaption><div class="pic"><img alt="'+names[key]+'"><i class="sand"></i><i class="water"></i></div>';
 get('group').appendChild(fig);views[key]={fig,btn};
 btn.onclick=()=>{selected=key;draw()};
}
function draw(){
 const n=Number(get('range').value),i=n-obj.first,row=obj.rows[i];
 get('group').className=solo?'single':'';
 for(const k in views){
  const v=views[k],f=v.fig;
  f.className=k===selected?'active':'';
  v.btn.setAttribute('aria-pressed',String(k===selected));
  f.querySelector('img').src='data:image/jpeg;base64,'+obj.clips[k][i];
  f.querySelector('strong').textContent=(Number(row[k])*100).toFixed(1)+'%';
  for(const [sel,col] of [['.sand','A_x'],['.water','B_x']]){
   const el=f.querySelector(sel);el.hidden=!show;el.style.left=(Number(row[col])/12.8)+'%';
  }
 }
 get('lines').setAttribute('aria-pressed',String(show));
 get('solo').setAttribute('aria-pressed',String(solo));
 get('n').textContent='N'+n+'   /   '+(n*1001/24000).toFixed(3)+' 秒';
 get('prev').disabled=n===246;get('next').disabled=n===281;
 const dist=x=>Math.abs(Number(row.A_x)-Number(row[x])).toFixed(1);
 get('measure').textContent='两条亮带的水平距离，原片 '+dist('raw_B_x')+' px，调整后 '+dist('B_x')+' px。';
 get('explain').textContent=n<258?'短版和硬切仍保留完整海滩。长版的细水纹已经开始进入沙面。':
 n<264?'硬切还没发生。观察浪花上是否已经出现一条竖向的亮带。':
 n<270?'硬切已经到了远处。长版里岸边的浪花还挂在水上，短版正在放走它。':
 '短版和硬切都已只剩潟湖。把长版往回拖几帧，观察岸线最后在哪里消失。';
}
function jump(n){get('range').value=Math.max(246,Math.min(281,n));draw()}
get('prev').onclick=()=>jump(Number(get('range').value)-1);
get('next').onclick=()=>jump(Number(get('range').value)+1);
get('center').onclick=()=>jump(obj.mid);
get('lines').onclick=()=>{show=!show;draw()};
get('solo').onclick=()=>{solo=!solo;draw()};
get('range').oninput=draw;draw();
</script></html>"""

if __name__=="__main__":
    main()
