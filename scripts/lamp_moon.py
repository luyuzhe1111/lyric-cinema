"""A local practical dims in a bedroom, then the other lamp cuts to a moving winter moon."""
import argparse,csv,hashlib,json
from pathlib import Path
import cv2
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter,sosfilt
from sea_picture import read,writer,STEP,FPS,W,H,probe
from light_match import bright,plan,release

CUT=432
LENGTH=192
FIRST=18
LAST=CUT+LENGTH
LAMP=(680,210,840,338)
MOON=(760,245,1080,440)
SHA=['859c0bcbc5c5d2b0db4fed04b4972d18eb47cf96c470f0d20b2d7020b5728e19',
     '8b236dcced0e6736d1d42456c3d32a14800d29389a7d3ef19c9a30200ec206da',
     'a8ee9c0c8c0812e1a134c6d5c40110e057ffe3abd8ee817b6d6d9530ad427d4e']


def smooth(a):
    a=np.clip(a,0,1)
    return a*a*(3-2*a)


def relight(rgb,n):
    if n<354:
        return rgb
    # Separate the left bedside pool from the indirect light reaching the rest of the bed.
    t=(0,.57,.81,.94,.985,1)[min(5,n-354)]
    y,x=np.ogrid[:H,:W]
    reach=smooth((680.-x)/555)
    beam=np.exp(-((x-38)/151)**2-((y-246)/148)**2)
    zone=np.maximum(reach,beam).astype('float32')
    v=rgb.astype('float32')
    light=.78*zone+.075*beam.astype('float32')
    gain=1-(light[:,:,None]*np.float32([1.,.976,.94])+.048)*t
    cold=np.mean(v,axis=2,keepdims=True)*np.float32([.66,.87,1.16])
    v=(v+(cold-v)*(.73*t*zone[:,:,None]))*gain
    return np.rint(v).clip(0,255).astype('uint8')


def dusk(rgb,center):
    # Monotone luma mapping plus a restrained strip of fading light over the ridge.
    a=rgb.astype('float32')
    y=cv2.cvtColor(a,cv2.COLOR_RGB2GRAY)
    base=np.interp(y,[0,15,45,90,120,155,175,215,255],[5,9,18,30,40,54,70,96,125]).astype('float32')
    h=np.arange(H,dtype='float32')[:,None]
    dawn=np.exp(-((h-534)/106)**2)*smooth((y-80)/80)
    cool=np.empty_like(a)
    cool[:,:,0]=base*.51+2+32*dawn+(a[:,:,0]-y)*.084
    cool[:,:,1]=base*.98+2+7*dawn
    cool[:,:,2]=base*1.45+8-5*dawn+(a[:,:,2]-y)*.096
    # Restrict the high-key selection to the moving moon, keeping texture at the edges.
    x0,y0=np.rint(center).astype(int)
    ys,xs=slice(y0-110,y0+110),slice(x0-110,x0+110)
    u,v=np.ogrid[y0-110:y0+110,x0-110:x0+110]
    dist=np.hypot(v-center[0],u-center[1]).astype('float32')
    crop=a[ys,xs]
    inner=smooth((crop[:,:,0]-172)/48)*smooth((26-dist)/5)
    inner=cv2.GaussianBlur(inner,(5,5),.75)
    bloom=np.exp(-.5*(dist/31)**2)*13
    sky=cool[ys,xs]
    sky+=bloom[:,:,None]*np.float32([1.5,1.35,1])
    disc=216+(y[ys,xs]-199)*1.28
    sky+=inner[:,:,None]*(disc[:,:,None]+np.float32([8,3,-7])-sky)
    # Sub-code monochrome texture helps avoid quantization bands on the smooth sky.
    cool+=DITHER[:,:,None]
    return np.rint(cool).clip(0,255).astype('uint8')


DITHER=np.random.default_rng(419).uniform(-.65,.65,(H,W)).astype('float32')


def show(frame,matrix):
    return cv2.warpAffine(frame,matrix,(W,H),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)


def sound(wav,d):
    sr,bed=wavfile.read(wav)
    if sr!=48000 or bed.dtype!=np.int16 or bed.shape!=(456*STEP,2):
        raise ValueError('Use the bedroom PCM master')
    rng=np.random.default_rng(3350)
    t=np.arange(LAST*STEP)/STEP
    def band(l,h):
        sig=sosfilt(butter(2,[l,h],fs=sr,output='sos',btype='bandpass'),
                    rng.standard_normal(len(t)))
        return sig/sig.std()
    wind=band(90,285)*.0055+band(310,960)*.0017
    rush=band(510,2700)*.0017
    air=np.stack([wind+k*rush+band(145,540)*.003 for k in [1,.67]],axis=1)
    air*=((1+.24*np.sin((t-396)*.061)+.18*np.sin((t-455)*.108))*
          smooth((t-396)/63)*(1-smooth((t-578)/46)))[:,None]
    click=np.zeros_like(t)
    for f,amp,decay in [(354.85,.053,.0038),(355.16,.031,.007)]:
        z=(t-f)*STEP/sr
        click+=band(700,4500)*amp*np.exp(-np.maximum(0,z)/decay)*(z>=0)
    extra=air+click[:,None]*np.array([1.,.42])
    part=np.rint(extra*32768).astype(np.int32)
    orig=np.zeros_like(part)
    orig[:len(bed)]=bed
    mixed=orig+part
    if max(abs(mixed).max(),abs(part).max())>32767:
        raise ValueError('Overload')
    wavfile.write(d/'air-click.wav',sr,part.astype(np.int16))
    wavfile.write(d/'mix.wav',sr,mixed.astype(np.int16))


def row(n,f,point,matrix,area):
    x,y=point
    a,b=matrix@[x,y,1.]
    scale=matrix[0,0]
    return [n,f,x,y,area,a,b,scale,matrix[0,2],matrix[1,2]]


def build(room,wav,moon,d,ff,fp,plain):
    for f,key in zip([room,wav,moon],SHA):
        if hashlib.sha256(f.read_bytes()).hexdigest()!=key:
            raise ValueError('Unexpected input version: '+str(f))
    if probe(room,fp)!=(456,FPS,W,H) or probe(moon,fp)!=(273,24,W,H):
        raise ValueError('Check source dimensions and timing')
    d.mkdir(exist_ok=False,parents=True)
    sound(wav,d)
    mode='open' if plain else 'match'
    proc=writer(d,mode,ff)
    log=[]
    prev=None
    try:
        for n,a in enumerate(read(room,0,CUT,ff)):
            if n>=306:
                target,area,_=bright(a,LAMP)
                if not 2400<=area<=3600:
                    raise ValueError('Check lamp selection')
                log.append(row(n,n,target,np.eye(2,3),area))
            proc.stdin.write(relight(a,n).tobytes())
        for j,a in enumerate(read(moon,FIRST,FIRST+LENGTH,ff)):
            point,count,_=bright(a,MOON)
            if not 1100<=count<=1450 or (prev and np.linalg.norm(np.subtract(point,prev))>2):
                raise ValueError('Check moon selection')
            prev=point
            if j==0:
                p=plan((W,H),point,target,1.36,1.45)
                p.update(anchor=target,moon=point,source_in=FIRST,cut=CUT,room_area=area,moon_area=count)
            m=np.eye(2,3) if plain else release(p,min(1,j/168))
            rgb=dusk(a,point)
            if m[0,0]>1:
                rgb=show(rgb,m)
            log.append(row(j+CUT,j+FIRST,point,m,count))
            proc.stdin.write(rgb.tobytes())
    finally:
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError('Encode failed')
    with (d/'centers.csv').open('x',encoding='utf8',newline='') as h:
        table=csv.writer(h)
        table.writerow('N,source_frame,raw_x,raw_y,raw_area,output_x,output_y,scale,tx,ty'.split(','))
        table.writerows(np.round(log,7))
    p['applied']=not plain
    (d/'crop.json').write_text(json.dumps(p,indent=2),encoding='utf8')
    markers={58:'touch',84:'dot gone',96:'wide shore',172:'sand clear',196:'pull back',306:'full room',
             355:'switch',396:'air',CUT:'moon',600:'full sky'}
    data=dict(width=W,height=H,fps=str(FPS),frames=LAST,cuts=[96,CUT],cues=[],impacts=[],
              markers=[dict(frame=i,name=t) for i,t in markers.items()])
    (d/(mode+'.json')).write_text(json.dumps(data,indent=2),encoding='utf8')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['room','wav','moon','out']:
        p.add_argument(name,type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    p.add_argument('--wide',action='store_true',help='Use uncropped framing as a control')
    a=p.parse_args()
    build(a.room,a.wav,a.moon,a.out,a.ffmpeg,a.probe,a.wide)
