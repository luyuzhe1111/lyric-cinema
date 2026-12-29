"""Measure the three Blender renders, generate a two-up viewer and export the finished spot."""
import argparse
import base64
import csv
import json
import math
from pathlib import Path
import subprocess
import wave
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.signal import butter, sosfilt

ROOT = Path(__file__).resolve().parents[1]
W,H,FPS = 1280,720,24
TICKS = list(range(12,240,24))
SR = 48000
LOGO = (570,230,680,301)


def read_file(path):
    im=cv2.imread(str(path),cv2.IMREAD_COLOR)
    if im is None or im.shape!=(H,W,3):
        raise ValueError(f'{path}: expected full 1280x720 PNG')
    return im


def image(folder,n):
    return read_file(folder/'frames'/f'{n+1:04}.png')


def meta(folder,count):
    data=json.loads((folder/'camera.json').read_text('utf8'))
    if len(data)!=count or any(item['n']!=i for i,item in enumerate(data)):
        raise ValueError('Missing poses in '+str(folder))
    return data


def light_reading(im,row):
    gray=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)
    ref=np.rint(row['rim']).astype(int)
    if ref.shape!=(720,2) or not ((ref>=0)&(ref<[W,H])).all():
        raise ValueError('Rim leaves the test frame')
    smooth=cv2.GaussianBlur(gray,(7,7),1.4)
    track=smooth[ref[:,1],ref[:,0]].reshape(2,360)
    scores=np.mean([np.roll(track,k,axis=1) for k in range(-4,5)],axis=(0,1))
    x,y,xx,yy=LOGO
    patch=gray[y:yy,x:xx]
    return scores,patch.mean(),patch.std()


def measure(folder):
    rows=meta(folder,72)
    data=[]
    for n,row in enumerate(rows):
        im=image(folder,n)
        scores,mean,sd=light_reading(im,row)
        ok,jpeg=cv2.imencode('.jpg',cv2.resize(im,(640,360),interpolation=cv2.INTER_AREA),
                             [cv2.IMWRITE_JPEG_QUALITY,92])
        if not ok:
            raise ValueError('Viewer thumbnail encoding failed')
        marks=np.array(row['marks'])
        data.append(dict(n=n,marks=row['marks'],camera=row['camera'],light=row['light'],
             span=round(float(np.linalg.norm(marks[2]-marks[0])),3),scores=scores,
             patch_mean=round(float(mean),3),patch_sd=round(float(sd),3),
             jpg=base64.b64encode(jpeg).decode('ascii')))
    # Three-frame median at each angular sample suppresses isolated sparkling pixels.
    values=np.array([r.pop('scores') for r in data])
    for n,r in enumerate(data):
        i=int(np.median(values[[max(0,n-1),n,min(71,n+1)]],axis=0).argmax())
        r.update(sector=i,peak=rows[n]['rim'][i],luma=round(float(values[n,i]),3))
    return data


def viewer(folder,out):
    data={'fps':FPS}
    for k in 'AB':
        data[k]=measure(folder/k)
    page=(ROOT/'assets/dial.html').read_text('utf8')
    if page.count('__STUDIO_DATA__')!=1:
        raise ValueError('Check viewer template')
    (out/'dial.html').write_text(page.replace('__STUDIO_DATA__',json.dumps(data,separators=(',',':'))),'utf8')
    with (out/'measurements.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['take','N','camera_deg','strip_deg','span_px','peak_x','peak_y','sector_deg',
                    'sector_gray','patch_mean','patch_sd','x9','y9','x12','y12','x3','y3'])
        for k in 'AB':
            for r in data[k]:
                w.writerow([k,r['n'],r['camera'],r['light'],r['span'],*r['peak'],r['sector'],
                         r['luma'],r['patch_mean'],r['patch_sd'],*sum(r['marks'],[])])
    return data


def font(path,size,weight):
    ft=ImageFont.truetype(str(path),size)
    try:
        axes=ft.get_variation_axes()
        if len(axes)==1 and axes[0]['name'].lower()==b'weight':
            ft.set_variation_by_axes([min(axes[0]['maximum'],max(weight,axes[0]['minimum']))])
    except OSError:
        pass
    return ft


def title(serif,sans):
    layer=Image.new('RGBA',(W,H))
    d=ImageDraw.Draw(layer)
    ivory='#f8efd6'
    gold='#f1b476'
    def txt(x,y,msg,f,col):
        l,t,r,b=d.textbbox((0,0),msg,font=f)
        if x+r-l>522:
            raise ValueError('Check typeface and title clearance')
        d.text((x-l,y-t),msg,fill=col,font=f)
    for i,h in enumerate([19,37,19]):
        x=119+i*13
        d.line((x,246,x+3,246-h),fill=gold,width=5)
    txt(170,225,'I N D E X',font(sans,22,470),ivory)
    txt(112,283,'刻度',font(serif,103,600),ivory)
    txt(360,304,'01',font(serif,91,350),gold)
    d.line((116,421,475,421),fill='#c6aa7f',width=1)
    txt(118,457,'桌面座钟     /     独立小秒盘',font(sans,25,430),ivory)
    return layer


def overlay(im,n,layer):
    u=min(1,max(0,(n-151)/18))
    if u==0:
        return im
    u=u*u*(3-2*u)
    a=np.array(layer)
    mask=a[:,:,3:4].astype('float32')*(u/255)
    out=im*(1-mask)+a[:,:,2::-1]*mask
    return np.rint(out).astype('uint8')


def sound(path):
    rng=np.random.default_rng(37)
    noise=lambda size:rng.standard_normal(size)
    def band(arr,low,high):
        filtered=sosfilt(butter(3,[low,high],btype='bandpass',fs=SR,output='sos'),arr)
        return filtered/filtered.std()
    total=SR*10
    seconds=np.arange(total)/SR
    base=band(noise(total),95,470)*.007+band(noise(total),510,4400)*.0015
    base*=np.clip(np.minimum(seconds/.20,(10-seconds)/.43),0,1)
    for at in [3,6]:
        base+=band(noise(total),180,920)*np.exp(-.5*((seconds-at+.04)/.135)**2)*.022
    mix=base.copy()
    t=np.arange(int(.19*SR))/SR
    for j,n in enumerate(TICKS):
        start=n*(SR//FPS)
        snap=band(noise(len(t)),1600,7700)*np.exp(-t/.0048)
        body=band(noise(len(t)),420,1180)*np.exp(-t/.013)
        latch=band(noise(len(t)),2100,5600)*np.exp(-t/.006)
        pulse=snap*.25+body*.21+np.roll(latch,int(.013*SR))*.085
        pulse*=np.clip(t/.00045,0,1)
        mix[start:start+len(t)]+=pulse*(1 if j<3 else .84 if j<6 else .70)
    mix*=.72/np.max(np.abs(mix))
    with wave.open(str(path),'wb') as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes(np.rint(mix*32767).astype('<i2').tobytes())


def encode(target,seq,ffmpeg,wav=None):
    cmd=[ffmpeg,'-nostdin','-v','error','-n','-f','rawvideo','-pix_fmt','bgr24','-s','1280x720',
           '-r','24','-i','pipe:0']
    cmd+=['-i',str(wav),'-map','0:v:0','-map','1:a:0','-c:a','aac','-b:a','128k'] if wav else ['-an']
    cmd+=['-vf','scale=in_range=pc:out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1,'
           'setparams=range=limited:color_primaries=bt709:color_trc=iec61966-2-1:colorspace=bt709',
           '-c:v','libx264','-preset','fast','-crf','15','-threads','5','-movflags','+faststart',str(target)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        try:
            for im in seq:
                proc.stdin.write(memoryview(im))
        finally:
            proc.stdin.close()
        if proc.wait():
            raise ValueError('Cannot encode '+str(target))


def finish(a):
    out=a.out
    out.mkdir(exist_ok=False,parents=True)
    viewer(a.folder,out)
    for k in 'AB':
        encode(out/(k+'.mp4'),(image(a.folder/k,n) for n in range(72)),a.ffmpeg)
    layer=title(a.serif,a.sans)
    layer.save(out/'title.png')
    hero=a.folder/'hero'
    poses=meta(hero,240)
    if [n for n in range(1,240) if poses[n]['seconds']!=poses[n-1]['seconds']]!=TICKS:
        raise ValueError('Seconds and Foley need retiming')
    sound(out/'tick.wav')
    timeline=dict(fps=FPS,frames=240,width=W,height=H,cuts=[72,144],
        cues=[dict(first=1,last=72),dict(first=73,last=144),dict(first=145,last=240)],
        impacts=[dict(name='tick',resolve_offset=n,blender_frame=n+1) for n in TICKS])
    (out/'timeline.json').write_text(json.dumps(timeline,indent=2),'utf8')
    def with_titles():
        for n in range(240):
            im=overlay(image(hero,n),n,layer)
            if n in (0,71,72,143,144,169,224,239):
                cv2.imwrite(str(out/f'N{n:03}.jpg'),im,[cv2.IMWRITE_JPEG_QUALITY,96])
            yield im
    encode(out/'index-01.mp4',with_titles(),a.ffmpeg,out/'tick.wav')
    print('Saved videos, title, measurements, audio and comparison to',out)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--serif',type=Path,default=Path('C:/Windows/Fonts/NotoSerifSC-VF.ttf'))
    p.add_argument('--sans',type=Path,default=Path('C:/Windows/Fonts/NotoSansSC-VF.ttf'))
    p.add_argument('--ffmpeg',default='ffmpeg')
    finish(p.parse_args())
