"""Side-by-side step timing. Four seconds at speed, then a silent sixfold slow replay."""
import argparse
import subprocess as sp
from functools import lru_cache
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from scipy.io import wavfile
import numpy as np
from step_cut import COLOR,CLOCK,SAMPLES

BG="#101d24"
GRAY="#a8bdc3"
WHITE="#faf1e2"
A="#f8c184"
B="#7fdace"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("edit",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--font",default="C:/Windows/Fonts/msyh.ttc")
    p.add_argument("--bold",default="C:/Windows/Fonts/msyhbd.ttc")
    p.add_argument("--ffmpeg",default="ffmpeg")
    a=p.parse_args()
    @lru_cache(None)
    def font(size,bold):
        return ImageFont.truetype(a.bold if bold else a.font,size)
    font(26,True)
    font(26,False)
    d=a.output
    d.mkdir(parents=True,exist_ok=False)
    ff=[a.ffmpeg,"-v","error","-nostdin","-n"]
    clips=[]
    for key in ("A","B"):
        filt="scale=752:423:in_range=tv:out_range=pc:in_color_matrix=bt709:flags=lanczos,format=rgb24"
        buf=sp.check_output(ff+["-i",str(a.edit/(key+".mp4")),"-vf",filt,"-frames:v","96",
                                "-an","-fps_mode","passthrough","-f","rawvideo","pipe:1"])
        clips.append(np.frombuffer(buf,np.uint8).reshape(96,423,752,3))
    hz,step=wavfile.read(str(a.edit/"step.wav"))
    rate,mix=wavfile.read(str(a.edit/"mix.wav"))
    if (hz,rate)!=(48000,48000) or step.shape!=mix.shape or step.shape!=(288*SAMPLES,2):
        p.error("Expected full-length step and mix files")
    sound=mix.copy()
    sound[96*SAMPLES:]=0
    nfade=10*SAMPLES
    tail=slice(96*SAMPLES-nfade,96*SAMPLES)
    sound[tail]=np.rint(sound[tail]*np.cos(np.linspace(0,np.pi/2,nfade))[:,None]**2)
    wavfile.write(str(d/"notes.wav"),hz,sound)
    args=ff+["-f","rawvideo","-pix_fmt","rgb24","-s","1600x900","-framerate",str(CLOCK),"-i","pipe:0",
             "-i",str(d/"notes.wav"),"-map","0:v:0","-map","1:a:0",
             "-vf","scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p",
             "-c:v","libx264","-preset","fast","-crf","16",*COLOR,"-c:a","aac","-b:a","192k",
             "-movie_timescale","48000","-movflags","+faststart",str(d/"notes.mp4")]
    with sp.Popen(args,stdin=sp.PIPE) as proc:
        try:
            for i in range(288):
                slow=i>=96
                n=30+(i-96)//6 if slow else i
                frac=0 if not slow else ((i-96)%6)/6
                pic=Image.new("RGB",(1600,900),BG)
                dr=ImageDraw.Draw(pic)
                def word(x,y,text,size=26,fill=WHITE,bold=False,anchor="la"):
                    dr.text((x,y),text,font=font(size,bold),fill=fill,anchor=anchor)
                word(38,22,"最后一步，落在画面里还是画面外？",39,WHITE,True)
                word(1564,31,("六倍慢放   /   静音" if slow else "原速   /   两版共用声音")+f"      N{n:02d}",25,GRAY,False,"ra")
                for j,(label,c,cut,x) in enumerate([("A    落脚前切",A,42,36),("B    踩实后切",B,53,812)]):
                    word(x,103,label,28,c,True)
                    word(x+750,107,f"切点  N{cut}",23,GRAY,False,"ra")
                    pic.paste(Image.fromarray(clips[j][n]),(x,155))
                    if cut<=n<cut+3:
                        dr.rectangle((x,155,x+751,577),outline=c,width=4)
                if n<6: msg="先听海浪。跟住画面右侧悬着的脚。"
                elif n<18: msg="第一步踩实。记住脚跟和脚掌先后落下的声音。"
                elif n<42: msg="脚又向前迈，下一步还没有落地。"
                elif n<45: msg="A 已经看见“心”。画面先走，声音还没跟上来。"
                elif n<47: msg="脚跟落下。左边听见人，右边还能看见人。"
                elif n<53: msg="脚掌压实。左边的字已经在沙上停了一会儿。"
                elif n<67: msg="两边回到同一帧。最后一点脚步声在 N55 前结束。"
                else: msg="浪开始擦掉字。接下来只留海水和空沙。"
                word(36,600,msg,30,WHITE,True)
                left,right=(30,62) if slow else (0,96)
                def at(v):
                    return round(154+(v-left)/(right-left)*1370)
                word(36,711,"脚步",23,GRAY)
                word(36,781,"画面",23,GRAY)
                x0,x1=at(left),at(right)
                dr.rectangle((x0,694,x1,754),fill="#233741")
                samples=step[left*SAMPLES:right*SAMPLES].astype(np.float32)
                pos=np.linspace(0,len(samples),x1-x0+1).astype(int)
                levels=np.maximum.reduceat(np.max(abs(samples),axis=1),pos[:-1])
                for x,h in enumerate(np.rint(28*np.sqrt(levels/max(1,levels.max()))).astype(int),x0):
                    dr.line((x,724-h,x,724+h),fill="#bed2d4")
                for cut,c,tag in [(42,A,"A 42"),(53,B,"B 53")]:
                    x=at(cut)
                    dr.line((x,692,x,824),fill=c,width=2)
                    word(x,655,tag,21,c,True,"ma")
                for y,cut,c in [(780,42,A),(804,53,B)]:
                    dr.rectangle((x0,y,at(cut)-1,y+15),fill="#425963")
                    dr.rectangle((at(cut),y,x1,y+15),fill=c)
                cursor=at(n+frac)
                dr.line((cursor,687,cursor,830),fill=WHITE,width=4)
                word(154,843,"灰色为脚步镜头，彩色为沙字镜头。上方波形仅显示脚步声。",21,GRAY)
                word(1524,843,f"N{left} – N{right-1}",21,GRAY,False,"ra")
                if i==198:
                    pic.save(d/"board.jpg",quality=95,subsampling=0)
                proc.stdin.write(pic.tobytes())
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Rendering the study failed")


if __name__=="__main__":
    main()
