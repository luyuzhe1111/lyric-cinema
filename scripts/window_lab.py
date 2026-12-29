"""Build the offline 471-frame reframe lab for memory.mp4. No network assets."""
import argparse,base64,json,subprocess as sp
from pathlib import Path
import cv2,numpy as np
from fractions import Fraction
from tide_grade import probe
from window_pan import schedule

PAGE="""<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>取景练习 · 空座到潮水</title>
<style>
*{box-sizing:border-box}body{background:#0c171c;color:#f3efdf;font:15px/1.55 "Microsoft YaHei",sans-serif;margin:0}
main{max-width:1280px;margin:auto;padding:26px 4vw}h1{font-weight:600;font-size:clamp(25px,3vw,36px);margin:0}
small,.muted{color:#a4bbc1}small{letter-spacing:.15em}header,.bar{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
section{display:grid;grid-template-columns:2.58fr 1fr 1fr;gap:18px;align-items:start;margin:22px 0 12px}
canvas{display:block;width:100%;margin-top:9px;background:#172c31;border-radius:5px}#chart{margin:0}section>div{min-width:0}
.mint,output{color:#85e3cf}.gold{color:#f8ca88}.bad{color:#ffa289}input[type=range]{accent-color:#85e3cf;width:100%;margin:9px 0;cursor:pointer}
button{font:inherit;color:inherit;background:#1c333b;border:1px solid #355159;border-radius:7px;padding:7px 13px;cursor:pointer}
button:hover,button.hit{border-color:#85e3cf;color:#85e3cf}button:disabled{opacity:.36;cursor:default}
#save{color:#10282c;background:#8ee1cb;font-weight:600}
#steps,.right{display:flex;gap:7px;flex-wrap:wrap}#steps button{font-size:14px;padding:4px 9px}
aside{border-block:1px solid #2a4148;padding:15px 0;margin:20px 0 12px}.edits{display:grid;grid-template-columns:repeat(5,1fr);gap:22px}
label{display:block}output{float:right;font-variant-numeric:tabular-nums}
#count{font-family:Consolas,monospace;font-size:19px}p{margin:10px 0}.muted{font-size:14px}
@media(max-width:720px){section{grid-template-columns:1fr 1fr;gap:10px}section>div:first-child{grid-column:span 2}.edits{grid-template-columns:1fr 1fr;gap:10px}main{padding:17px}#steps button{padding:5px 8px}}
</style><main>
<header><div><small>LYRIC CINEMA　 /　9∶16</small><h1>从空座，看到潮水</h1></div>
<div class="right"><button id="reset">恢复样片</button><button id="save">导出取景 JSON</button></div></header>
<section><div><div class="bar"><span class="mint">横版底片 · 青框内为竖屏</span><span id="count"></span></div>
<canvas id="orig" width="960" height="540"></canvas><canvas id="chart" width="960" height="96"></canvas>
<div class="bar"><span class="muted">取景左边界随时间变化</span><span id="pos" class="mint"></span></div></div>
<div><span class="muted">一直居中</span><canvas width="405" height="720" id="mid"></canvas></div>
<div><span class="mint">当前取景</span><canvas width="405" height="720" id="crop"></canvas></div></section>
<div class="bar"><span id="note" class="gold"></span><label><input type="checkbox" id="grid" checked> 显示安全区与目标框</label></div>
<input aria-label="逐帧检查" type="range" id="seek" min="0" max="470" value="45">
<div class="bar"><div id="steps"></div><div class="right"><button id="prev">前一帧</button><button id="next">后一帧</button></div></div>
<aside><div class="edits" id="edits"></div>
<div class="bar"><strong id="qc"></strong><button id="locate">定位最紧的一帧</button></div></aside>
<p class="muted">拖动时间条，或按键盘左右键逐帧查看。金框是要保护的区域，虚线是这次预留的边距。全片检查通过后，可在练习包内用 window_pan.py 按导出的配置重新渲染。</p>
<p class="muted">离线预览使用 640 × 360 缩略图，无声。检查沙纹、灯光和声音时请看成片。快速灯光变化集中在夜车段。</p>
</main><script>
const plan=__PLAN__,pictures=__IMAGES__;
const get=id=>document.getElementById(id), knobs=[];
const fields=[['起始左沿',795,875,875],['开始移动',1,65,32],['结束移动',85,175,130],['停在雨窗',245,470,354],['沙滩左沿',405,495,450]];
for(const [i,[label,lo,hi,initial]] of fields.entries()){
 const l=document.createElement('label');
 l.innerHTML=label+'<output></output><input type="range" min="'+lo+'" max="'+hi+'" value="'+initial+'">';
 get('edits').append(l);knobs.push(l.lastChild);l.lastChild.oninput=update;
}
const jumps=[[0,'开场'],[45,'空座'],[81,'窗柱'],[107,'红灯'],[157,'先听海'],[182,'灯带'],[183,'切海边'],[225,'心'],[279,'冲刷'],[470,'退潮']];
for(const [n,title] of jumps){
 let b=document.createElement('button');b.textContent=title;b.onclick=()=>go(n);b.dataset.n=n;get('steps').append(b)
}
function go(n){get('seek').value=Math.min(470,Math.max(0,n));draw()}
function left(n){
 const [a,b,c,d,e]=knobs.map(k=>+k.value);
 if(n>=183)return e;
 const u=Math.max(0,Math.min(1,(n-b)/(c-b)));
 return a+(d-a)*u*u*u*(10-15*u+6*u*u)
}
function zone(n){return plan.shots[+(n>=183)].zones.find(z=>n>=z.span[0]&&n<z.span[1])}
function gap(n){
 const z=zone(n);if(!z)return Infinity;
 const [x,y,r,b]=z.box,k=16/9;
 return Math.min((x-left(n))*k-48,y*k-160,616-(r-left(n))*k,1060-b*k)
}
let worst=0,ticket=0;
function update(){
 const [a,b,c,d,e]=knobs.map(k=>+k.value);
 plan.shots[0].keys=[[0,a],[b,a],[c,d],[182,d]];
 plan.shots[1].keys=[[183,e],[470,e]];
 knobs.forEach((v,i)=>v.previousSibling.textContent=(i===1||i===2?'N':'')+v.value);
 worst=0;let peak=0;
 for(let n=1;n<471;n++){
  if(gap(n)<gap(worst))worst=n;
  if(n!==183)peak=Math.max(peak,Math.abs(left(n)-left(n-1))*16/9)
 }
 const m=gap(worst),ok=m>=-1e-5;
 get('save').disabled=!ok;get('qc').className=ok?'mint':'bad';
 get('qc').textContent=(ok?'通过 · 最小余量 ':'越界 ')+Math.abs(m).toFixed(1)+' px　N'+worst+' '+zone(worst).label+'　｜　最大位移 '+peak.toFixed(1)+' px / 帧';
 draw()
}
function draw(){
 const n=+get('seek').value,x=left(n),z=zone(n),id=++ticket;
 get('count').textContent='N'+n+'  /  '+(n*1001/24000).toFixed(3)+' s';
 get('pos').textContent='x = '+x.toFixed(2)+' px';
 get('note').textContent=z?z.label+'　'+(gap(n)<0?'越界 ':'余量 ')+Math.abs(gap(n)).toFixed(1)+' px':'观察窗柱怎样穿过画面';
 for(const b of get('steps').children)b.className=+b.dataset.n===n?'hit':'';
 get('prev').disabled=n===0;get('next').disabled=n===470;
 const graph=get('chart').getContext('2d');
 graph.clearRect(0,0,960,96);
 for(const [lo,hi,color] of [[0,182,'#83dac7'],[183,470,'#f6c681']]){
  graph.beginPath();graph.strokeStyle=color;graph.lineWidth=3;
  for(let f=lo;f<=hi;f++)graph.lineTo(4+952*f/470,86-76*left(f)/875);
  graph.stroke()
 }
 graph.fillStyle='white';graph.fillRect(3+952*n/470,0,3,96);
 const img=new Image();
 img.onload=()=>{
  if(id!==ticket)return;
  const c=get('orig').getContext('2d');
  c.setTransform(.75,0,0,.75,0,0);c.drawImage(img,0,0,1280,720);c.fillStyle='#07121996';
  c.fillRect(0,0,x,720);c.fillRect(x+405,0,875-x,720);
  c.strokeStyle='#80eed1';c.lineWidth=4;c.strokeRect(x,1,405,718);
  const r=get('crop').getContext('2d'),m=get('mid').getContext('2d');
  m.drawImage(img,437.5/2,0,202.5,360,0,0,405,720);
  r.drawImage(img,x/2,0,202.5,360,0,0,405,720);
  if(get('grid').checked){
   r.setLineDash([7,6]);r.strokeStyle='#fff9';r.lineWidth=1.5;r.strokeRect(27,90,319.5,506.25);r.setLineDash([]);
   if(z){
    const [a,b,d,e]=z.box;
    c.strokeStyle=r.strokeStyle=gap(n)<0?'#ff8065':'#f7c276';
    r.lineWidth=2;c.strokeRect(a,b,d-a,e-b);r.strokeRect(a-x,b,d-a,e-b)
   }
  }
  get('orig').dataset.frame=n
 };
 img.src='data:image/jpeg;base64,'+pictures[n]
}
get('seek').oninput=draw;get('grid').onchange=draw;
get('locate').onclick=()=>go(worst);
get('prev').onclick=()=>go(+get('seek').value-1);get('next').onclick=()=>go(+get('seek').value+1);
document.onkeydown=e=>{if(e.target.type!=='range'&&['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();go(+get('seek').value+(e.key==='ArrowRight'?1:-1))}};
get('reset').onclick=()=>{knobs.forEach((k,i)=>k.value=fields[i][3]);update()};
get('save').onclick=()=>{
 if(get('save').disabled)return;
 const a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([JSON.stringify(plan,null,2)],{type:'application/json'}));
 a.download='my-pan.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
};
update();
</script></html>"""


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('video',type=Path)
    cli.add_argument('html',type=Path)
    cli.add_argument('--ffmpeg',default='ffmpeg')
    cli.add_argument('--probe',default='ffprobe')
    a=cli.parse_args()
    if a.html.exists() or probe(a.video,a.probe)!=(471,Fraction(24000,1001),1280,720):
        cli.error('Use memory.mp4 and a new HTML path')
    p=json.loads((Path(__file__).resolve().parents[1]/'references/window-pan.json').read_text(encoding='utf8'))
    schedule(p)
    args=[a.ffmpeg,'-v','error','-nostdin','-i',str(a.video),'-an','-vf',
          'scale=640:360:in_range=tv:in_color_matrix=bt709:out_range=pc:flags=lanczos,format=bgr24',
          '-fps_mode','passthrough','-f','rawvideo','pipe:1']
    pics=[]
    with sp.Popen(args,stdout=sp.PIPE) as proc:
        for n in range(471):
            pic=np.frombuffer(proc.stdout.read(640*360*3),np.uint8).reshape(360,640,3)
            ok,jpg=cv2.imencode('.jpg',pic,[1,85])
            if not ok:
                raise ValueError(n)
            pics.append(base64.b64encode(jpg).decode('ascii'))
        if proc.stdout.read() or proc.wait():
            raise ValueError('Check video length')
    raw=json.dumps(p,ensure_ascii=False).replace('<','\\u003c')
    with a.html.open('x',encoding='utf8',newline='') as fp:
        fp.write(PAGE.replace('__PLAN__',raw).replace('__IMAGES__',json.dumps(pics)))


if __name__=='__main__':
    main()
