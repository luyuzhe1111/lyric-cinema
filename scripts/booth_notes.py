"""Render the annotated viewing copy of the rain-booth edit. Requires Pillow and Chinese fonts."""
import argparse
import csv
import json
from functools import lru_cache
from pathlib import Path
import subprocess as sp
from PIL import Image,ImageDraw,ImageFont

bg="#0a1519"
white="#f6f1e7"
gray="#aac2c1"
gold="#ffc279"
teal="#78e2ce"
dim="#233a40"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path)
    p.add_argument("focus",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--font",default="C:/Windows/Fonts/msyh.ttc")
    p.add_argument("--bold",default="C:/Windows/Fonts/msyhbd.ttc")
    p.add_argument("--ffmpeg",default="ffmpeg")
    a=p.parse_args()
    @lru_cache(None)
    def font(size,bold):
        return ImageFont.truetype(a.bold if bold else a.font,size)
    font(24,False)
    font(24,True)
    with a.focus.open(encoding="utf8",newline="") as f:
        data={int(v["N"]):v for v in csv.DictReader(f)}
    if sorted(data)!=list(range(72,180)):
        p.error("Expected aligned focus.csv for N72..179")
    d=a.output
    d.mkdir(parents=True,exist_ok=False)
    ff=[a.ffmpeg,"-nostdin","-n","-v","error"]
    read=ff+["-i",str(a.video),"-map","0:v:0","-an","-vf","scale=in_range=tv:in_color_matrix=bt709:out_range=pc,format=rgb24",
             "-fps_mode","passthrough","-f","rawvideo","pipe:1"]
    write=ff+["-f","rawvideo","-s","1600x900","-pix_fmt","rgb24","-framerate","24000/1001","-i","pipe:0",
              "-i",str(a.video),"-map","0:v:0","-map","1:a:0","-vf",
              "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
              "-c:v","libx264","-crf","16","-preset","fast","-color_primaries","bt709","-colorspace","bt709",
              "-color_trc","bt709","-color_range","tv","-c:a","copy","-movflags","+faststart",str(d/"notes.mp4")]
    with sp.Popen(read,stdout=sp.PIPE) as src,sp.Popen(write,stdin=sp.PIPE) as dst:
        try:
            for n in range(288):
                buf=src.stdout.read(1280*720*3)
                if len(buf)!=1280*720*3:
                    raise ValueError("Short study video")
                original=Image.frombytes("RGB",(1280,720),buf)
                canvas=Image.new("RGB",(1600,900),bg)
                draw=ImageDraw.Draw(canvas)
                def text(x,y,msg,size=22,c=white,b=False):
                    draw.text((x,y),msg,fill=c,font=font(size,b),anchor="lt")
                k=0 if n<72 else (1 if n<180 else 2)
                f=n+[242,-48,-53][k]
                text(32,24,"没有拨出的电话",35,white,True)
                text(352,34,["01    雨窗与灯","02    从雨滴移焦到按键","03    切到亭外"][k],24,teal,True)
                text(935,35,f"源 F{f:03d}    /    成片 N{n:03d}",21,gray)
                text(1370,30,f"{n*1001/24000:06.3f} 秒",28,gold,True)
                canvas.paste(original.resize((1120,630),Image.Resampling.LANCZOS),(32,90))
                if k==1:
                    for box,col in [((145,76,365,304),gold),((600,300,720,454),teal)]:
                        x,y,u,v=box
                        draw.rectangle((32+round(x*.875),90+round(y*.875),32+round(u*.875),90+round(v*.875)),outline=col,width=2)
                    for idx,(box,key,legend,col) in enumerate([((145,140,365,250),"near_loss","雨滴边缘变软",gold),
                                                           ((548,302,772,414),"far_arrival","按键纹理接近末帧",teal)]):
                        top=94+idx*298
                        val=max(0.,min(1.,float(data[n][key])))
                        text(1192,top,legend,23,col,True)
                        text(1470,top,f"{val*100:4.0f}%",22,white,True)
                        canvas.paste(original.crop(box).resize((368,184),Image.Resampling.LANCZOS),(1192,top+43))
                        draw.rectangle((1192,top+243,1559,top+251),fill=dim)
                        if val>0:
                            draw.rectangle((1192,top+243,1192+round(367*val),top+251),fill=col)
                    text(1192,683,"进度按首尾画面估计，非焦距。",21,gray)
                else:
                    info=[("先听，再看",["灯穿过玻璃时，","让雨滴留在焦内。","","N060    玻璃雨声渐入","N072    画面切进电话亭","","听觉比画面早半秒。"]),
                          ("再等一会儿",["按键已经看清，","听筒还挂在原处。","","N168    外面的雨声变大","N180    切到更宽的景别","","不加铃声，留住空亭。"])][k//2]
                    text(1192,112,info[0],32,teal,True)
                    for j,line in enumerate(info[1]):
                        if line:
                            text(1192,197+j*54,line,23,gold if j in (3,4) else white)
                    text(1192,647,"末镜不出现人物或歌词。" if k==2 else "看橙色灯斑移到画面中间。",21,gray)
                text(32,751,"画面",20,gray)
                text(32,810,"声音",20,gray)
                x=lambda i:126+5*i
                for lo,hi,tag in [(0,72,"车灯"),(72,180,"雨滴  →  电话"),(180,288,"空亭")]:
                    draw.rectangle((x(lo),743,x(hi)-4,783),fill="#27504e" if lo<=n<hi else dim)
                    text(x(lo)+13,751,tag,20)
                for lo,hi,tag in [(0,60,"雨和车流"),(60,168,"近处的玻璃雨声"),(168,288,"街道声重新靠近")]:
                    draw.rectangle((x(lo),802,x(hi)-4,842),fill="#755438" if lo<=n<hi else dim)
                    text(x(lo)+13,810,tag,20)
                draw.line((x(n),734,x(n),850),fill=white,width=3)
                for i in [0,60,72,144,168,180,264]:
                    text(x(i)-10,862,str(i),16,gray)
                dst.stdin.write(canvas.tobytes())
            if src.stdout.read(1):
                raise ValueError("Expected 288 frames")
        finally:
            src.stdout.close()
            dst.stdin.close()
        if src.wait() or dst.wait():
            raise RuntimeError("FFmpeg failed")
    plan=dict(width=1600,height=900,frames=288,fps="24000/1001",cues=[],impacts=[],cuts=[72,180])
    (d/"timeline.json").write_text(json.dumps(plan,indent=2),encoding="utf8")


if __name__=="__main__":
    main()
