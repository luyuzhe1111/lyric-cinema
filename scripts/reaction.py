"""Render a controlled three-way reaction edit from two local, licensed silent shots."""
import argparse
import base64
import csv
from fractions import Fraction
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import subprocess
import wave

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.signal import butter, sosfilt

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT/'references/reaction.json'
W, H, FPS, TOTAL, SPAN, RATE = 1280, 720, 24, 336, 42, 48000
FACE, SEND = 96, 48
SANS = Path('C:/Windows/Fonts/NotoSansSC-VF.ttf')
SERIF = Path('C:/Windows/Fonts/NotoSerifSC-VF.ttf')


def read(p):
    return json.loads(p.read_text('utf-8-sig'))


def save(p, doc):
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=2)+'\n', 'utf8')


def validate_edit(edit):
    start = edit.get('start')
    if type(start) is not int or not 120 <= start <= 198:
        raise ValueError('Reply start must be an integer from 120 to 198 inclusive')
    if edit.get('reply') not in ('睡着啦。', '在等你。'):
        raise ValueError('Choose one of the two scripted replies')
    return dict(start=start, reply=edit['reply'])


def probe(p, ffprobe):
    cmd = [ffprobe, '-v','error','-select_streams','v:0','-show_entries',
           'stream=width,height,sample_aspect_ratio,time_base,avg_frame_rate:packet=pts',
           '-of','json',str(p)]
    data = json.loads(subprocess.check_output(cmd))
    v = data['streams'][0]
    pts = sorted(int(p['pts']) for p in data['packets'])
    if (v['width'],v['height'],v['sample_aspect_ratio']) != (W,H,'1:1'):
        raise ValueError('Use the 1280x720 square-pixel source for '+p.name)
    if Fraction(v['avg_frame_rate']) != FPS or not pts or any(t*Fraction(v['time_base'])*FPS != n for n,t in enumerate(pts)):
        raise ValueError('Expected CFR 24, timestamps starting at zero for '+p.name)
    return len(pts)


def get_sources(folder, ffprobe='ffprobe'):
    plan = read(PLAN)
    for s in plan['shots']:
        p = folder/s['file']
        if not p.is_file():
            raise FileNotFoundError(f"Supply local file {p}. Source and license: {s['url']}")
        if hashlib.sha256(p.read_bytes()).hexdigest() != s['sha256']:
            raise ValueError(f'{p.name} differs from the source in the lesson. Recheck the in and out frames.')
        if probe(p,ffprobe) < s['first']+s['frames']:
            raise ValueError('Not enough source frames')
    return plan


def grade(img):
    # Restrained, fixed curve. Same mapping for every shot in every edit.
    black = np.array([13, 7, 6])
    gain = np.array([.96, .96, .99])
    lut = np.clip(np.arange(256)[:,None]*gain+black,0,255).astype('uint8')
    return cv2.LUT(img,lut.reshape(256,1,3))


def source(folder, s):
    c = cv2.VideoCapture(str(folder/s['file']))
    try:
        # Short clips. Decode from frame zero to avoid different seek rounding on long GOPs.
        for f in range(s['first']+s['frames']):
            ok, img = c.read()
            if not ok:
                raise ValueError(f"Cannot read {s['file']} F{f}")
            if f >= s['first']:
                yield grade(img)
    finally:
        c.release()


@lru_cache(maxsize=12)
def face(path, size, weight):
    f = ImageFont.truetype(str(path), size)
    try:
        axes = f.get_variation_axes()
        if len(axes) == 1 and axes[0]['name'].lower()==b'weight':
            f.set_variation_by_axes([min(axes[0]['maximum'],max(axes[0]['minimum'],weight))])
    except OSError:
        pass
    return f


def text(d,xy,msg,font,fill):
    x,y=xy
    left,top,right,bottom=d.textbbox((0,0),msg,font=font)
    d.text((x-(left+right)//2,y-(top+bottom)//2),msg,font=font,fill=fill)


def background():
    # Soft, unfocused pools of light, drawn once at low resolution.
    y,x = np.mgrid[0:180,0:320]
    bg = np.zeros((180,320,3),np.float32)+[15,19,38]
    for xc,yc,sx,sy,color in [(25,9,80,68,(21,49,75)),(315,185,72,75,(57,32,33)),(197,79,94,60,(16,19,40))]:
        bg += np.exp(-((x-xc)/sx)**2-((y-yc)/sy)**2)[...,None]*color
    a=cv2.resize(bg,(W,H),interpolation=cv2.INTER_CUBIC)
    a+=np.random.default_rng(2348).normal(0,1.1,(H,W,1))
    return Image.fromarray(a.clip(0,255).astype(np.uint8))


def message(reply, t, fonts=(SANS,SERIF)):
    sans,serif=fonts
    panel=background().convert('RGBA')
    art=Image.new('RGBA',panel.size)
    d=ImageDraw.Draw(art)
    text(d,(640,125),'23 : 48',face(serif,34,520),'#d7ddea')
    d.line((426,125,530,125),fill='#65738a',width=2)
    d.line((750,125,854,125),fill='#65738a',width=2)
    # An outgoing line stays at the same screen position in both inserts.
    dy=0 if reply else round(14*(max(0,1-t/6)**3))
    d.rounded_rectangle((541,207+dy,1047,347+dy),radius=55,fill='#c8d9fc')
    d.rounded_rectangle((972,283+dy,1047,347+dy),radius=13,fill='#c8d9fc')
    text(d,(802,277+dy),'爸，睡了吗？',face(sans,63,580),'#1e2a45')
    if reply:
        dy=round(13*(max(0,1-t/6)**3))
        d.rounded_rectangle((229,402+dy,606,542+dy),radius=55,fill='#ffe2b9')
        d.rounded_rectangle((229,478+dy,317,542+dy),radius=13,fill='#ffe2b9')
        text(d,(426,472+dy),reply,face(sans,63,580),'#37283a')
    else:
        for j in range(3):
            offset=abs(t-(16+5*j))
            r=8+max(0,5-offset)
            cx=261+j*39
            d.ellipse((cx-r,470-r,cx+r,470+r),fill='#f2d9b7' if offset<6 else '#8990a2')
    blend=Image.alpha_composite(panel,art)
    # A tiny forward move joins the hold to the next shot. Never apply to the actor.
    z=1+.018*(t/(SPAN-1 if reply else SEND-1))
    return cv2.warpAffine(np.asarray(blend.convert('RGB'))[:,:,::-1],
         cv2.getRotationMatrix2D((W/2,H/2),0,z),(W,H),flags=cv2.INTER_CUBIC)


def sound(out):
    rng=np.random.default_rng(98164)
    n=RATE*TOTAL//FPS
    t=np.arange(n)/RATE
    def noise(lo,hi):
        coeff=butter(3,[lo,hi],fs=RATE,btype='bandpass',output='sos')
        x=sosfilt(coeff,rng.normal(size=n))
        return x/x.std()
    def swell(center,spread):
        return np.exp(-.5*((t-center)/spread)**2)
    def tap(frame):
        a=t-frame/FPS
        pulse=np.maximum(a,0)
        return np.where(a>=0,(1-np.exp(-pulse/.001))*np.exp(-pulse/.023),0)
    # Nonmusical air, distant passing vehicle, soft fingertip and fabric transients.
    room=noise(76,510)*.105 + noise(580,5100)*.021
    room+=noise(52,230)*swell(5.4,1.75)*.110
    room+=noise(250,1300)*swell(6.2,1.10)*.048
    finger=(noise(200,530)+.21*noise(1700,5200))*(tap(22)*.42+tap(35)*.29+tap(47)*.58)
    cloth=noise(250,3600)*(.055*swell(9.72,.11)+.078*swell(10.05,.13)+.061*swell(12.23,.16))
    cloth*=.86+.14*np.sin(31*t)
    mix=room+finger+cloth
    ramp=np.clip(np.minimum(t/.2,(TOTAL/FPS-t)/.55),0,1)
    mix*=.60*ramp/np.abs(mix).max()
    with wave.open(str(out),'wb') as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(np.rint(mix*32767).astype('<i2').tobytes())


def thumb(img):
    ok, jpg=cv2.imencode('.jpg',cv2.resize(img,(640,360),interpolation=cv2.INTER_AREA),[cv2.IMWRITE_JPEG_QUALITY,83])
    if not ok:
        raise RuntimeError('Failed to encode preview')
    return base64.b64encode(jpg).decode('ascii')


def decision(plan, edit, n):
    if n < SEND:
        return plan['shots'][0]['file'],n+plan['shots'][0]['first'],''
    if n < FACE:
        return 'outgoing',n-SEND,''
    f=n-FACE+plan['shots'][1]['first']
    if edit['start']<=n<edit['start']+SPAN:
        return edit['reply'],n-edit['start'],f
    return plan['shots'][1]['file'],f,f


def command(ffmpeg, out, name):
    return [ffmpeg,'-v','error','-n','-nostdin','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}',
        '-r',str(FPS),'-i','pipe:0','-i',str(out/'room.wav'),'-map','0:v','-map','1:a',
        '-vf','scale=in_range=pc:out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1,'
              'setparams=range=limited:color_primaries=bt709:color_trc=iec61966-2-1:colorspace=bt709',
        '-c:v','libx264','-threads','4','-preset','veryfast','-qp','18','-g','1','-c:a','aac','-b:a','128k',
        '-movflags','+faststart',str(out/(name+'.mp4'))]


def write_plan(out, name, plan, edit):
    label=edit['start']
    cuts=[SEND, FACE, label, label+SPAN]
    times=dict(fps=FPS,frames=TOTAL,width=W,height=H,cuts=cuts,edit=edit,
               cues=[dict(first=a+1,last=b) for a,b in zip([0]+cuts,cuts+[TOTAL])])
    save(out/(name+'.json'),times)
    with (out/(name+'.csv')).open('x',newline='',encoding='utf-8-sig') as f:
        c=csv.writer(f)
        c.writerow(['N','display','source_frame_or_local_frame','underlying_39789_F'])
        for n in range(TOTAL):
            c.writerow([n,*decision(plan,edit,n)])


def render(a):
    plan=get_sources(a.media,a.ffprobe)
    edits={k:validate_edit(v) for k,v in plan['presets'].items()}
    if a.edit:
        edits={'custom':validate_edit(read(a.edit))}
    a.out.mkdir(parents=True,exist_ok=False)
    fonts=(a.sans,a.serif)
    sound(a.out/'room.wav')
    screens={line:[message(line,t,fonts) for t in range(SPAN)]
             for line in sorted({e['reply'] for e in edits.values()})}
    previews=[]
    def base():
        yield from source(a.media,plan['shots'][0])
        for j in range(SEND):
            yield message(None,j,fonts)
        yield from source(a.media,plan['shots'][1])
    jobs={}
    try:
        for k in edits:
            jobs[k]=subprocess.Popen(command(a.ffmpeg,a.out,k),stdin=subprocess.PIPE)
        for n,img in enumerate(base()):
            if not a.edit and not a.no_desk:
                previews.append(thumb(img))
            for k,edit in edits.items():
                j=n-edit['start']
                pic=screens[edit['reply']][j] if 0<=j<SPAN else img
                jobs[k].stdin.write(memoryview(pic))
    finally:
        for job in jobs.values():
            try:
                job.stdin.close()
            except BrokenPipeError:
                pass
        failures=[k for k,p in jobs.items() if p.wait()]
        if failures:
            raise RuntimeError('Export failed for '+str(failures))
    for k,e in edits.items():
        write_plan(a.out,k,plan,e)
    if previews:
        page=(ROOT/'assets/reaction.html').read_text('utf8')
        if page.count('__STUDIO_DATA__')!=1:
            raise ValueError('Invalid viewer template')
        replies=[dict(id=k,text=edits[k]['reply'],frames=list(map(thumb,screens[edits[k]['reply']]))) for k in ['A','C']]
        data=dict(base=previews,reply=replies,rate=FPS,wav=base64.b64encode((a.out/'room.wav').read_bytes()).decode('ascii'))
        (a.out/'reaction.html').write_text(page.replace('__STUDIO_DATA__',json.dumps(data,ensure_ascii=False)),'utf8')
    print(a.out,', '.join(edits))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('media',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    p.add_argument('--sans',type=Path,default=SANS)
    p.add_argument('--serif',type=Path,default=SERIF)
    p.add_argument('--no-desk',action='store_true')
    p.add_argument('--edit',type=Path,help='Render one custom edit exported by the viewer')
    render(p.parse_args())
