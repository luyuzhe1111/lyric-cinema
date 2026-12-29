"""Make the offline sketchpad from the first 70 graded frames and measured shoreline."""
import argparse,base64,json
from pathlib import Path
import numpy as np
import cv2
from slant_tide import verify,scan,frames,START,W,H,FIRST,LAST,grade,stamp

PAGE="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>写给潮水 · 沙字试写</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#0e2128;color:#f9efd9;font:16px/1.55 "Microsoft YaHei",sans-serif}
main{margin:auto;max-width:1120px;padding:32px 4vw 24px}header,.row{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px}
small{color:#9edbd0;letter-spacing:.15em}h1{font-size:clamp(26px,4vw,42px);margin:6px 0 0;font-weight:600}
section{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(255px,1fr);gap:32px;margin:22px 0}
button{cursor:pointer;font:inherit;color:#e3f1e7;border:1px solid #3d6165;background:#15343b;border-radius:9px;padding:8px 14px}
button:hover{border-color:#a3ddce}button:disabled{opacity:.4;cursor:default}
#save,#play{background:#a4e4d1;color:#122f31;font-weight:bold}
canvas{width:100%;display:block;border-radius:12px}#pad{cursor:crosshair;touch-action:none;background:#c9b9a1;margin:12px 0}
#film{max-width:367px;margin:0 auto}p{color:#b9cece;margin:10px 0;font-size:14px}.gold{color:#ffca92}
input{accent-color:#a0ddc7;cursor:pointer}#seek{width:100%;margin:14px 0}label{display:flex;align-items:center;gap:9px}
b{font-weight:500;color:#a6dfcc;font-variant-numeric:tabular-nums}aside{margin-top:16px;border-top:1px solid #355159;padding-top:12px}
@media(max-width:740px){section{grid-template-columns:1fr;gap:20px}main{padding:16px}#film{max-width:285px}button{font-size:14px;padding:7px 12px}label{font-size:14px}}
</style>
<main><header><div><small>LYRIC CINEMA　/　潮水试写</small><h1>把一个字，留给海。</h1></div><button id="save">保存笔迹 PNG</button></header>
<section><div>
<div class="row"><span>01　用鼠标或手指在框里写</span><button id="reset">恢复“心”</button></div>
<canvas id="pad" width="520" height="400" aria-label="沙字手写区"></canvas>
<div class="row"><label>笔宽<input type="range" id="width" min="9" max="30" value="20"><b id="num">20</b></label><div><button id="undo">撤销</button> <button id="clear">清空</button></div></div>
<p>第一次落笔会换掉示例。尽量写大些，笔画之间留出空隙。</p>
<aside><div class="row"><span>02　看浪先碰到哪里</span><b id="frame"></b></div>
<input id="seek" type="range" min="0" max="69" value="0" aria-label="预览帧">
<div class="row"><button id="play">看潮水</button><button id="one">初触</button><button id="half">剩一半</button><button id="end">冲净</button></div>
<p id="status" class="gold"></p>
<p>勾选后可看浪沿经过的位置。青线只在检测区间显示。</p>
<label><input id="line" type="checkbox">显示累计浪线</label></aside>
</div>
<div><canvas id="film" width="324" height="576" aria-label="海水冲字效果预览"></canvas>
<p>无声预览前 70 帧，字槽用简化阴影。保存的是笔迹图，正式合成步骤见练习包教程。</p></div>
</section></main>
<script>
const frames=__PICS__,levels=__LEVELS__,seed='__STAMP__',el=id=>document.getElementById(id);
const canvas=(w,h)=>Object.assign(document.createElement('canvas'),{width:w,height:h});
const mask=canvas(520,700), pen=mask.getContext('2d',{willReadFrequently:true}),pad=el('pad').getContext('2d'),film=el('film').getContext('2d');
const fx=canvas(520,700),light=fx.getContext('2d'),img=new Image(),photos=[];
let historyList=[],example=true,active=null,last,anim=0,profile=[],valid=false;
let guide={first:0,mid:0,last:0};
function blank(){pen.fillStyle='black';pen.fillRect(0,0,520,700)}
function box(){
 pad.fillStyle='#d9c6a6';pad.fillRect(0,0,520,400);
 pad.lineWidth=1.5;pad.setLineDash([6,5]);pad.strokeStyle='#806d53';pad.strokeRect(60,40,420,310);pad.setLineDash([]);
 pad.fillStyle='#a18c6a';pad.font='14px sans-serif';pad.fillText('湿沙   /   单字',17,381);
 pad.globalCompositeOperation='multiply';pad.filter='invert(1) opacity(76%)';pad.drawImage(mask,0,-200);
 pad.filter='none';pad.globalCompositeOperation='source-over';
 el('undo').disabled=historyList.length===0
}
function reset(){stop();blank();pen.drawImage(img,0,0);example=true;historyList=[];el('seek').value=0;refresh()}
function keep(){historyList.push([pen.getImageData(0,0,520,700),example]);if(historyList.length>20)historyList.shift()}
function stop(){cancelAnimationFrame(anim);anim=0;el('play').textContent='看潮水'}
function go(n){stop();el('seek').value=n;show()}
function refresh(){
 box();
 let bytes=pen.getImageData(0,0,520,700).data;
 let minx=520,miny=700,maxx=0,maxy=0,total=0;
 const columns=Array.from({length:260},()=>new Float64Array(351));
 for(let y=0;y<700;y++)for(let x=0;x<520;x++){
  const k=bytes[(y*520+x)*4];
  if(k>96){minx=Math.min(minx,x);miny=Math.min(miny,y);maxx=Math.max(maxx,x);maxy=Math.max(maxy,y)}
  columns[x>>1][(y>>1)+1]+=k;total+=k
 }
 valid=total>0&&maxx-minx>=11&&maxy-miny>=11;
 for(let col of columns)for(let y=1;y<=350;y++)col[y]+=col[y-1];
 profile=levels.map(row=>{
  let sum=0;
  for(let x=0;x<260;x++){
   const p=row[x]-800,base=Math.max(0,Math.floor(p-2.4)),col=columns[x];
   sum+=col[base];
   for(let i=base;i<Math.min(350,p+2.4);i++){
    const t=Math.max(0,Math.min(1,.5+(p-i-.5)/4.8));
    sum+=(col[i+1]-col[i])*t*t*(3-2*t)
   }
  }
  return total?Math.max(0,1-sum/total):0
 });
 guide={first:profile.findIndex(v=>v<.999999999),mid:profile.findIndex(v=>v<=.5),last:profile.findIndex(v=>v<1e-9)};
 el('save').disabled=!valid;
 for(const k of ['one','half','end'])el(k).disabled=!valid;
 light.clearRect(0,0,520,700);
 light.filter='blur(2px)';light.drawImage(mask,0,0);light.filter='none';
 const pixels=light.getImageData(0,0,520,700),b=pixels.data;
 for(let y=0;y<700;y++)for(let x=0;x<520;x++){
  let i=4*(520*y+x),s=bytes[i]/255;
  const diff=((bytes[i-4*1042]||0)-(bytes[i+4*1042]||0))/255;
  let a=.40*s-.57*diff;
  b[i]=a>0?53:255;b[i+1]=a>0?40:240;b[i+2]=a>0?37:207;b[i+3]=Math.min(190,Math.abs(a)*225)
 }
 light.putImageData(pixels,0,0);show()
}
function show(){
 const n=+el('seek').value,row=levels[n],photo=photos[n];
 if(!photo||!photo.complete||!photo.naturalWidth)return;
 film.drawImage(photo,0,0);
 const line=()=>{film.beginPath();film.moveTo(0,row[0]-640.64);for(let x=0;x<260;x++)film.lineTo(x+.5,row[x]-640.64)};
 film.save();line();film.lineTo(260,576);film.lineTo(0,576);film.closePath();film.clip();film.drawImage(fx,0,159.36,260,350);film.restore();
 if(el('line').checked&&n>=21){line();film.strokeStyle='#137975';film.lineWidth=1.4;film.stroke()}
 el('frame').textContent='N'+n+'　'+(n*1001/24000).toFixed(3)+' s';
 el('status').textContent=valid?'估计剩余 '+(profile[n]*100).toFixed(1)+'%　·　初触 N'+guide.first+'　·　冲净 N'+guide.last:'请在虚线内写一个字';
}
function point(e){
 const rect=el('pad').getBoundingClientRect(),r=(+el('width').value)/2+1;
 return [Math.min(480-r,Math.max(60+r,(e.clientX-rect.left)*520/rect.width)),Math.min(550-r,Math.max(240+r,(e.clientY-rect.top)*400/rect.height+200))]
}
function stroke(e){
 let pt=point(e);pen.fillStyle=pen.strokeStyle='white';pen.lineWidth=+el('width').value;pen.lineCap='round';
 pen.beginPath();pen.moveTo(...last);pen.lineTo(...pt);pen.stroke();
 pen.beginPath();pen.arc(...pt,pen.lineWidth/2,0,2*Math.PI);pen.fill();
 last=pt;box()
}
el('pad').onpointerdown=e=>{
 if(active!==null)return;
 stop();keep();if(example)blank();example=false;el('seek').value=0;
 active=e.pointerId;el('pad').setPointerCapture(active);last=point(e);stroke(e)
};
el('pad').onpointermove=e=>{if(e.pointerId===active)stroke(e)};
el('pad').onpointercancel=el('pad').onlostpointercapture=el('pad').onpointerup=e=>{if(e.pointerId===active){active=null;refresh()}};
el('clear').onclick=()=>{stop();keep();blank();example=false;refresh()};
el('undo').onclick=()=>{stop();let back=historyList.pop();if(back){pen.putImageData(back[0],0,0);example=back[1];refresh()}};
el('reset').onclick=reset;
el('width').oninput=()=>el('num').textContent=el('width').value;
el('seek').oninput=()=>go(+el('seek').value);
el('one').onclick=()=>go(guide.first);el('half').onclick=()=>go(guide.mid);el('end').onclick=()=>go(guide.last);
el('line').onchange=show;
el('play').onclick=()=>{
 if(anim){stop();return}const t=performance.now();el('play').textContent='暂停';
 function step(now){const n=Math.min(69,Math.max(0,Math.floor((now-t)*24/1001)));el('seek').value=n;show();if(n<69)anim=requestAnimationFrame(step);else stop()}
 anim=requestAnimationFrame(step)
};
el('save').onclick=()=>{if(!valid)return;const a=document.createElement('a');a.download='my-mark.png';a.href=mask.toDataURL('image/png');a.click()};
for(const [n,data] of frames.entries()){
 let p=new Image();p.onload=()=>{if(+el('seek').value===n&&profile.length)show()};p.src='data:image/jpeg;base64,'+data;photos.push(p)
}
img.onload=reset;img.src='data:image/png;base64,'+seed;
</script></html>"""


def encode(a,extension):
    ok,data=cv2.imencode(extension,a)
    if not ok:
        raise ValueError('Image encoding failed')
    return base64.b64encode(data).decode('ascii')


def build(src,path,ff,fp):
    verify(src,fp)
    _,crest=scan(src,ff)
    data=[]
    levels=[]
    for n,pic in enumerate(frames(src,START,START+70,W,H,ff)):
        g=grade(pic)
        y=(g[:H].astype(np.float32)-16)/219
        u,v=[cv2.resize((c.astype(np.float32)-128)/224,(W,H)) for c in g[H:].reshape(2,H//2,W//2)]
        a=np.stack([y+1.8556*u,y-.187324*u-.468124*v,y+1.5748*v],axis=2).clip(0,1)
        view=cv2.getRectSubPix(a,(324,576),(161.5,640.64+287.5))
        data.append(encode(np.rint(view*255).astype(np.uint8),'.jpg'))
        levels.append(([800]*260 if n+START<FIRST else crest[min(n+START,LAST)-FIRST].round(3).tolist()))
    text=PAGE.replace('__PICS__',json.dumps(data)).replace('__LEVELS__',json.dumps(levels))
    with path.open('x',encoding='utf8',newline='') as output:
        output.write(text.replace('__STAMP__',encode(stamp().max(axis=0),'.png')))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('html',type=Path)
    parser.add_argument('--ffmpeg',default='ffmpeg')
    parser.add_argument('--probe',default='ffprobe')
    a=parser.parse_args()
    build(a.source,a.html,a.ffmpeg,a.probe)
