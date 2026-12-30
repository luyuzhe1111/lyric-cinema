"""Build the offline Dorian map or a silent 34 s portrait from two credited satellite sources."""
import argparse
from bisect import bisect_left
import csv
from datetime import timedelta
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
from urllib.request import urlopen

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from drift_extract import utc, distance
from wing import ROOT, encode, probe, save

REF = ROOT/'references'
SIZE, FPS, COUNT = (1080, 1920), 25, 850
START, STOP, PHOTO = 200, 632, 675
X0, Y0, PX = -78.38, 28., 208.
CX, CY = 540, 480
COS = math.cos(math.radians(27))
INK, SEA, PAPER = '#061623', '#0C3648', '#fff6df'
MINT, GOLD, PALE = '#76e5d0', '#ffb94b', '#a8cacd'
MEDIA = {
    'eye.gif': ('https://www.nesdis.noaa.gov/s3/migrated/dorian_eye_nologo.gif',
                'd636a05903e7e568712a5c4523c9fe5b2bf6a2530da7087251eb056bce227ef6'),
    'modis.jpg': ('https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&REQUEST=GetMap'
                  '&VERSION=1.3.0&LAYERS=MODIS_Terra_CorrectedReflectance_TrueColor&CRS=EPSG:4326'
                  '&BBOX=22.0,-83.7,31.0,-73.7&WIDTH=2000&HEIGHT=1800&FORMAT=image/jpeg&TIME=2019-09-02',
                  '5d102ea1fc5a889822c0a3adb76886fe4632d8ec90b19e64b34e33134a175c9a'),
}


def sources(folder, fetch):
    folder.mkdir(exist_ok=True, parents=True)
    for name, (url, sha) in MEDIA.items():
        p = folder/name
        if not p.exists() and fetch:
            with urlopen(url, timeout=60) as r:
                data = r.read(18_000_000)
            if hashlib.sha256(data).hexdigest() != sha:
                raise ValueError('Source has changed. Check date, sensor, extent and reuse notice: '+url)
            with p.open('xb') as stream:
                stream.write(data)
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != sha:
            raise ValueError('Check the matching file '+str(p)+' or use --fetch in a fresh folder')


class Track:
    def __init__(self):
        with (REF/'drift.csv').open(encoding='utf-8-sig', newline='') as file:
            self.rows = [dict(r, lat=float(r['lat']), lon=float(r['lon']), wind_kt=int(r['wind_kt']),
                              pressure_mb=int(r['pressure_mb'])) for r in csv.DictReader(file)]
        self.begin = utc('2019-09-01T12:00:00Z')
        self.times = [(utc(r['utc'])-self.begin).total_seconds()/60 for r in self.rows]
        if self.times != sorted([280, 855]+list(range(0, 4321, 360))) or [
                i for i, r in enumerate(self.rows) if r['record']=='L'] != [1, 4]:
            raise ValueError('Expected the 15 September fixes of AL052019')
        self.land = json.loads((REF/'drift-land.json').read_text('utf8'))
        self.xy = [(r['lon'], r['lat']) for r in self.rows]
        self.days = [self.rows[self.times.index(m)] for m in range(0,4321,1440)]
        loc = [(r['utc'], r['lat'], r['lon']) for r in self.days]
        self.km = [distance(a, b) for a, b in zip(loc, loc[1:])]
        if [round(x) for x in self.km] != [180,49,288]:
            raise ValueError('Daily displacements disagree with the narration')

    def at(self, minute):
        if not 0 <= minute <= 4320:
            raise ValueError('Time outside the studied interval')
        k = bisect_left(self.times, minute)
        if self.times[k] == minute:
            return self.xy[k]
        w = (minute-self.times[k-1])/(self.times[k]-self.times[k-1])
        return tuple(a+(b-a)*w for a,b in zip(self.xy[k-1], self.xy[k]))

    def page(self, target):
        template = (ROOT/'assets/drift.html').read_text('utf8')
        if template.count('__STUDIO_DATA__') != 1:
            raise ValueError('Use the corresponding drift.html template')
        payload = json.dumps(dict(rows=self.rows,land=self.land),separators=(',',':')).replace('<',r'\u003c')
        with target.open('x',encoding='utf8') as stream:
            stream.write(template.replace('__STUDIO_DATA__',payload))


def project(p):
    lon,lat=p
    return CX+(lon-X0)*PX*COS, CY+(Y0-lat)*PX


def minute_at(n):
    return max(0,min(n,STOP)-START)*10


def style(path):
    @lru_cache(None)
    def font(size, weight):
        font = ImageFont.truetype(str(path),size)
        try:
            axes = font.get_variation_axes()
        except (AttributeError,OSError):
            axes = []
        if len(axes)==1 and axes[0]['minimum']<=weight<=axes[0]['maximum']:
            font.set_variation_by_axes([weight])
        return font

    def write(draw, x, y, string, size, color=PAPER, weight=600, anchor='lm', stroke=0):
        draw.text((x,y),string,font=font(size,weight),fill=color,anchor=anchor,
                  stroke_fill=INK,stroke_width=stroke)
    return write


def coast(q, text):
    # Orthogonal map grid with a standard parallel of 27 N. Texture is illustrative.
    w,h = 1080,960
    mask = np.zeros((h,w),np.uint8)
    outlines = [np.rint(np.array([project(p) for p in ring])*16).astype('int32') for ring in q.land]
    for ring in outlines:
        cv2.fillPoly(mask,[ring],255,cv2.LINE_AA,shift=4)
    dist = cv2.distanceTransform((mask<128).astype('uint8'),cv2.DIST_L2,5)
    y,x = np.indices((h,w),np.float32)
    ocean = (np.exp(-dist/82)*.7 + np.exp(-dist/12)*.3)[:,:,None]*[3,45,45]
    ocean += np.clip(1-((x-610)/850)**2-((y-500)/830)**2,0,1)[:,:,None]*[4,17,20]+[7,34,51]
    land = np.array([34,103,99])+((y+x)%14<1)[:,:,None]*[7,16,15]
    a=mask[:,:,None].astype(float)/255
    img = (ocean*(1-a)+land*a + np.random.default_rng(19).normal(0,1.45,(h,w,1))).clip(0,255).astype('uint8')
    cv2.polylines(img,outlines,True,(111,190,169),2,cv2.LINE_AA,shift=4)
    im=Image.fromarray(img)
    d=ImageDraw.Draw(im,'RGBA')
    for lat in range(26,31):
        y=round(project([X0,lat])[1])
        d.line((0,y,w,y),(182,235,240,40))
        if lat%2==0 and lat!=26:
            text(d,24,y+18,f'{lat}°N',22,'#82b1bd',450)
    for lon in range(-81,-75):
        x=round(project([lon,28])[0])
        d.line((x,0,x,h),(182,235,240,40))
        if not lon%2 and x<940:
            text(d,x,28,f'{-lon}°W',22,'#82b1bd',450,'mm')
    text(d,104,405,'佛罗里达',31,'#c4edda',650,'mm',2)
    text(d,733,275,'大   西   洋',43,'#6597a6',500,'mm')
    text(d,395,872,'大巴哈马岛',31,'#d0f1e7',680,'mm',2)
    d.line((460,850,482,767),'#bbd9d3',2)
    text(d,900,893,'大阿巴科岛',30,'#d0f1e7',680,'mm',2)
    d.line((854,870,785,817),'#bbd9d3',2)
    text(d,1001,57,'N',26,PAPER,700,'mm')
    d.polygon([(1001,82),(984,126),(1001,116),(1018,126)],PAPER)
    length=round(100*PX/(6371*math.pi/180))
    d.line((39,900,39,914,39+length,914,39+length,900),PAPER,3)
    text(d,39+length/2,879,'约 100 km',26,PAPER,600,'mm')
    return im


def ring(d,x,y,r,fill,outline=None,w=1):
    d.ellipse((x-r,y-r,x+r,y+r),fill=fill,outline=outline,width=w)


def moving_map(back, q, m, n):
    im=back.copy()
    d=ImageDraw.Draw(im,'RGBA')
    pts=[project(p) for p in q.xy]
    x,y=project(q.at(m))
    past=[p for p,t in zip(pts,q.times) if t<m]+[(x,y)]
    if len(past)>1:
        d.line(past,INK,14,'curve')
        d.line(past,GOLD,8,'curve')
    for p,t in zip(pts,q.times):
        if t>m:
            break
        if t%1440==0:
            ring(d,*p,11,INK,PAPER,4)
        elif t%360==0:
            ring(d,*p,7,INK,GOLD,3)
        else:
            u,v=p
            d.polygon([(u,v-10),(u-10,v),(u,v+10),(u+10,v)],MINT,outline=INK,width=2)
    # Screen marker is a location symbol. Pulse is unrelated to intensity.
    w=(n%36)/36
    ring(d,x,y,28+w*27,None,(255,201,107,int(220*(1-w))),3)
    ring(d,x,y,23,INK,GOLD,3)
    ring(d,x,y,13,GOLD)
    return im


def timeline(q,lines):
    return dict(title='慢下来的风眼',fps=FPS,frames=COUNT,width=SIZE[0],height=SIZE[1],
                cuts=[START,PHOTO],cues=[dict(first=a+1,last=b,text=words) for a,b,words in lines],
                impacts=[],day_boundaries=[START+144*i for i in range(4)],
                net_km=[round(k,3) for k in q.km],credit='NOAA / GOES-16, NHC HURDAT2, Natural Earth, NASA GIBS / Terra MODIS')


def write_log(out,q,lines):
    save(out/'timeline.json',timeline(q,lines))
    with (out/'frames.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['N','t_s','layer','gif_frame','utc','status','source_or_interpolated_lon','source_or_interpolated_lat','screen_x','screen_y'])
        for n in range(COUNT):
            if not START<=n<PHOTO:
                w.writerow([n,n/FPS,'GOES-16' if n<START else 'Terra MODIS',n if n<START else '','','','','','',''])
                continue
            m=minute_at(n)
            p=q.at(m)
            x,y=project(p)
            status='hold' if n>STOP else ('fix' if m in q.times else 'interpolated')
            w.writerow([n,n/FPS,'map','',(q.begin+timedelta(minutes=m)).isoformat()+'Z',status,
                        round(p[0],6),round(p[1],6),round(x,3),round(y+320,3)])


class Film:
    def __init__(self,q,folder,font):
        self.q=q
        self.t=style(font)
        self.lines=json.loads((REF/'drift-lines.json').read_text('utf8'))
        self.coast=coast(q,self.t)
        self.eye=Image.open(folder/'eye.gif')
        if self.eye.n_frames!=START or self.eye.size!=(573,455):
            raise ValueError('Unexpected GIF')
        self.photo=Image.open(folder/'modis.jpg').convert('RGB')
        w,h=SIZE
        y=np.arange(h,dtype=np.float32)
        self.bg=Image.fromarray(np.broadcast_to(np.interp(y,[0,300,1000,1600,1920],[0,7,2,4,0])[:,None,None]
                                               +[6,22,35],(h,w,3)).astype('uint8'))
        self.mask={}
        self.header()

    def header(self):
        d=ImageDraw.Draw(self.bg)
        t=self.t
        # A small pair of curving tracks, not an agency seal.
        d.arc((67,78,130,141),184,335,fill=MINT,width=8)
        d.arc((67,78,130,141),4,155,fill=MINT,width=8)
        ring(d,98,109,9,GOLD)
        t(d,154,107,'气象档案',34,MINT,730)
        t(d,337,109,'/   DORIAN   2019',30,PALE,530)
        t(d,1009,109,'巴哈马群岛',32,PAPER,560,'rm')
        d.line((68,164,1012,164),'#35505b',2)

    def plate(self,im,pic,y):
        h=pic.height
        if h not in self.mask:
            a=np.interp(np.arange(h),[0,100,h-120,h-1],[0,1,1,0])
            self.mask[h]=Image.fromarray(np.broadcast_to((255*a).astype('uint8')[:,None],(h,1080)))
        im.paste(pic,(0,y),self.mask[h])

    def start(self,im,n):
        t=self.t
        d=ImageDraw.Draw(im)
        self.eye.seek(n)
        if self.eye.info.get('duration')!=(40 if n<199 else 1000):
            raise ValueError('Check GIF presentation timing')
        pic=self.eye.convert('RGB').resize((1080,858),Image.Resampling.LANCZOS)
        self.plate(im,pic,401)
        t(d,64,284,'慢下来的风眼',109,PAPER,870)
        t(d,71,1322,'9 月 1 日',45,GOLD,720)
        t(d,71,1415,'飓风多里安接近大阿巴科岛',58,PAPER,710)
        t(d,73,1506,'观察左侧岛屿白线和风眼之间的距离',36,PALE,500)
        t(d,70,1807,'卫星影像   NOAA / GOES-16',29,PALE,530)
        t(d,1010,1807,'卫星延时',29,PALE,530,'rm')

    def map(self,im,n):
        q,t=self.q,self.t
        m=minute_at(n)
        day=min(m//1440,2)
        dt=q.begin+timedelta(minutes=m)
        d=ImageDraw.Draw(im)
        headline=['向西靠近','缓慢移动','转向北方'][day]
        t(d,66,238,headline,66,PAPER,820)
        t(d,1008,236,dt.strftime('%m/%d   %H:%M')+'   UTC',44,GOLD,700,'rm')
        im.paste(moving_map(self.coast,q,m,n),(0,320))
        d.line((0,1280,1080,1280),'#396275',2)
        if 280<=m<1440:
            event='09/01    16:40' if m<855 else '09/02    02:15'
            d.rounded_rectangle((274,426,679,561),13,'#092635',outline='#2d6070',width=2)
            t(d,300,462,'登陆记录   /   UTC',29,MINT,670)
            t(d,300,515,event,40,PAPER,730)
        t(d,70,1337,'每 24 小时的中心净位移',37,PAPER,650)
        t(d,1009,1337,'约数，单位为公里',30,PALE,530,'rm')
        for j,km in enumerate(q.km):
            x=72+326*j
            active=day==j
            t(d,x,1411,f'9 月 {1+j} 日 — {2+j} 日',31,MINT if active else PALE,630)
            d.rectangle((x,1533,x+257,1541),'#244253')
            if n>=(264,418,556)[j]:
                t(d,x-1,1472,str(round(km)),66,GOLD if active else PAPER,790)
                d.rectangle((x,1533,x+round(257*km/300),1541),GOLD if active else MINT)
            else:
                t(d,x,1472,'—',51,'#54737f',400)
        t(d,70,1790,'NOAA / NHC HURDAT2    ·    Natural Earth',28,PALE,500)
        t(d,70,1841,'历史路径示意，点间按时间插值',28,PALE,500)
        t(d,1008,1841,'非预报',28,PALE,500,'rm')

    def end(self,im,n):
        t=self.t
        d=ImageDraw.Draw(im)
        t(d,66,272,'是什么让它慢下来？',85,PAPER,830)
        # A slow optical-style crop on one dated daily mosaic. No time interpolation.
        f=(n-PHOTO)/(COUNT-1-PHOTO)
        z=1+.115*(f*f*(3-2*f))
        w,h=2000/z,1800/z
        x,y=1050*(1-1/z),850*(1-1/z)
        pic=self.photo.resize((1080,972),Image.Resampling.BICUBIC,box=(x,y,x+w,y+h))
        self.plate(im,pic,352)
        t(d,70,1370,'9 月 2 日   /   卫星日合成图',40,GOLD,650)
        t(d,70,1460,'风暴走得慢，强风仍在。',61,PAPER,780)
        t(d,70,1543,'当日 12 UTC，最大持续风速估计为 135 节',34,PALE,550)
        t(d,70,1788,'影像   NASA GIBS / Terra MODIS',29,PALE,500)
        t(d,70,1840,'资料   NOAA / NHC   AL052019   最终报告',28,PALE,500)

    def frame(self,n):
        im=self.bg.copy()
        if n<START:
            self.start(im,n)
        elif n<PHOTO:
            self.map(im,n)
        else:
            self.end(im,n)
        d=ImageDraw.Draw(im)
        for a,b,line in self.lines:
            if a<=n<b:
                self.t(d,540,1650,line,46,PAPER,580,'mm')
        d.line((70,1734,1010,1734),'#35505b',3)
        d.line((70,1734,70+round(940*(n+1)/COUNT),1734),MINT,4)
        return im


def main(a):
    q=Track()
    if a.action=='desk':
        q.page(a.out)
        return
    sources(a.media,a.fetch)
    if a.action=='fetch':
        return
    film=Film(q,a.media,a.font)
    a.out.mkdir(parents=True,exist_ok=False)
    write_log(a.out,q,film.lines)
    if a.frames:
        for n in sorted(set(a.frames)):
            if not 0<=n<COUNT:
                raise ValueError('Frame outside portrait')
            film.frame(n).save(a.out/f'{n:03}.png')
        return
    movie=a.out/'portrait.mp4'
    encode(movie,(film.frame(i).tobytes() for i in range(COUNT)),SIZE,None,a.ffmpeg,
           rgb=True,crf=16,fps=FPS,count=COUNT)
    probe(movie,a.ffprobe,SIZE,COUNT,FPS)
    print(movie,COUNT,'frames at',FPS,'fps')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='action',required=True)
    desk=sub.add_parser('desk')
    desk.add_argument('out',type=Path)
    fetch=sub.add_parser('fetch')
    fetch.add_argument('media',type=Path)
    fetch.set_defaults(fetch=True)
    film=sub.add_parser('render')
    film.add_argument('media',type=Path)
    film.add_argument('out',type=Path)
    film.add_argument('--font',type=Path,required=True,help='Chinese font, e.g. NotoSansSC-VF.ttf')
    film.add_argument('--frames',type=int,nargs='+',help='Save only these numbered stills instead of the movie')
    film.add_argument('--ffmpeg',default='ffmpeg')
    film.add_argument('--ffprobe',default='ffprobe')
    film.add_argument('--fetch',action='store_true')
    main(p.parse_args())
