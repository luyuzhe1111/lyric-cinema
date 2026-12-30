"""Photograph the cut-outs for 借一点光. Frame numbers start at zero, 24 fps."""
import argparse
import csv

from pathlib import Path
from fractions import Fraction
import math
import wave
import cv2
import numpy as np

from paper_stage import Piece, Sheet, fox, woods, rgb, rotate, W, H, CENTER, DARK, PIN, TAIL, EAR
from wing import encode, probe, save

SIZE=(W,H)
FPS=Fraction(24)
COUNT=288
CUTS=[72,192]
EVENTS=[36,40,128,132,148,160,204]
SWARM=[204,209,215,218,223,227,232,235,238,242,246,250,256,261]


def timing(mode='mixed'):
    if mode not in ('mixed','single','double','triple'):
        raise ValueError('Use mixed, single, double or triple')
    for i in range(COUNT):
        if mode=='single':
            yield i
        elif mode=='triple':
            yield i-i%3
        elif mode=='double':
            yield i-i%2
        elif 136<=i<148:
            yield 136
        elif 116<=i<136 or 148<=i<168:
            yield i
        else:
            yield i-i%2


def ease(t):
    t=min(1,max(0,t))
    return t*t*(3-2*t)


def curve(n,keys):
    if n<=keys[0][0]:
        return np.array(keys[0][1:],float)
    for a,b in zip(keys,keys[1:]):
        if n<=b[0]:
            t=ease((n-a[0])/(b[0]-a[0]))
            return np.array(a[1:])*(1-t)+np.array(b[1:])*t
    return np.array(keys[-1][1:],float)


def camera(n):
    if n<72:
        return (-74+82*ease(n/72),0,1.0)
    if n<192:
        return (4,-39,1.87+.09*ease((n-72)/48))
    t=ease((n-192)/84)
    return (42-70*t,6-26*t,1.18-.18*t)


def project(p,cam,depth=1):
    dx,dy,z=cam
    return CENTER+(np.array(p)-CENTER-np.array([dx,dy])*depth)/(1-(1-1/z)*depth)


def pose(n):
    angle,=curve(n,[(0,13),(32,11),(46,-3),(70,0),(89,-14),(104,0),(119,-8),
                     (128,-11),(132,-8),(136,-10),(148,-10),(160,-12),(184,-21),
                     (206,-15),(236,-3),(262,-13),(287,-16)])
    anchor=rotate([683,348],PIN,angle)
    fly=curve(n,[(0,1310,401),(10,1240,368),(30,1040,326),(43,946,392),
                 (58,856,292),(72,811,335),(86,763,235),(94,822,299),(106,807,352),
                 (116,732,269),(121,688,277)])
    # The bottom of the insect is constrained to the nose, including the head recoil.
    if 121<=n<128:
        fly=anchor+np.array([17.,-38.])*((128-n)/7)**1.34
    elif 128<=n<160:
        fly=anchor.copy()
    elif n>=160:
        fly=curve(n,[(160,anchor[0],anchor[1]-3),(170,714,223),(179,833,199),
                     (192,919,303),(214,1088,363),(244,929,291),(267,783,237),(287,739,176)])
    ear,=curve(n,[(0,-5),(34,-9),(36,12),(40,-12),(44,5),(54,0),(125,0),(134,-12),
                  (148,-12),(159,6),(177,-2),(210,-7),(254,6),(287,0)])
    return dict(n=n,cam=camera(n),angle=angle,ear=ear,tail=-3+5*math.sin((n-34)*.045),
                nose=anchor,fly=fly,closed=132<=n<148)


def glow(im,point,size,color,energy=1):
    x,y=np.rint(point).astype(int)
    r=math.ceil(size*2.75)
    l,t=max(x-r,0),max(y-r,0)
    u,v=min(x+r+1,W),min(y+r+1,H)
    if l>=u or t>=v:
        return
    yy,xx=np.ogrid[t-y:v-y,l-x:u-x]
    light=np.exp(-.5*(xx*xx+yy*yy).astype('float32')/size**2)*energy
    part=im[t:v,l:u]
    part[:]=np.minimum(255,part+light[:,:,None]*np.asarray(color,dtype='float32'))


def circle(im,p,r,c):
    cv2.circle(im,tuple(np.rint(p*8).astype(int)),round(r*8),c,-1,cv2.LINE_AA,3)


class Stage:
    def __init__(self):
        self.sheets=list(woods())
        self.parts={name:Piece(sheet,j+48) for j,(name,sheet) in enumerate(fox())}
        self.wings=[]
        for deg in (18,36,61,84):
            wing=Sheet()
            for x,d in ((-4,-1),(3,1)):
                wing.leaf(x,-15,d*deg,23,11,'#fff2ad','#dfaa55')
            self.wings.append(Piece(wing,262,scale=3,shade=.3))
        self.insect=Piece(Sheet().dot(0,-11,9,'#ff9c30',11,-18).dot(-5,-18,5,DARK)
                          .dot(-7,-19,1.25,'#fff1bf').dot(2,-9,7,'#fff78c',8),42,3,shade=.2)
        self.ground=Piece(Sheet().dot(426,590,163,'#092333',18),35,1,shade=0)
        rng=np.random.default_rng(822)
        self.seedlings=[]
        for i,t in enumerate(SWARM):
            endx=[670,801,1078,857,572,158,785,1042,785,359,742,939,1064,585][i]
            startx=[596,714,891,926,749,265,756,807,746,402,999,929,995,553][i]
            self.seedlings.append((t,startx,endx,rng.uniform(104,440),rng.uniform(3.6,8.4)))
        y,x=np.mgrid[:H,:W].astype('float32')
        self.sky=np.clip(rgb('#101832')+y[:,:,None]/392*rgb('#166778')+
                         rng.standard_normal((H,W,1),dtype='float32')*2,0,255).astype('uint8')
        self.vignette=np.clip(1.095-.165*((x/640-1)**2+(y/360-1)**2),.62,1)
        self.vignette=np.uint8(self.vignette*225)

    def draw(self,n):
        q=pose(n)
        cam,angle=q['cam'],q['angle']
        zoom=cam[2]
        im=self.sky.copy()
        glow(im,project((960,171),cam,.14),133,(82,92,64),.75)
        for s in self.sheets[:5]:
            s.print(im,cam)
        self.ground.print(im,cam)
        for name in ('tail','far','body','leg','rear','ear','head'):
            if name=='tail':
                self.parts[name].print(im,cam,q['tail'],TAIL)
            elif name=='ear':
                self.parts[name].print(im,cam,angle+q['ear'],EAR,rotate(EAR,PIN,angle)-EAR)
            elif name in ('head','rear'):
                self.parts[name].print(im,cam,angle,PIN)
            else:
                self.parts[name].print(im,cam)
        eye=project(rotate([570,333],PIN,angle),cam)
        fly=project(q['fly'],cam)
        if q['closed']:
            cv2.ellipse(im,tuple(np.rint(eye).astype(int)),(round(12*zoom),round(6*zoom)),
                        angle,6,174,(46,29,39),round(3.7*zoom),cv2.LINE_AA)
        else:
            v=fly-eye
            center=eye+v*zoom*2.5/max(np.linalg.norm(v),1)
            circle(im,center,11*zoom,(39,25,40))
            circle(im,center+[-3.2*zoom,-4*zoom],3.7*zoom,(255,250,220))
            circle(im,center+[3*zoom,3.8*zoom],1.6*zoom,(254,171,77))
        for s in self.sheets[5:]:
            s.print(im,cam)
        for j,(when,start,end,elev,radius) in enumerate(self.seedlings):
            if n<when:continue
            k=ease((n-when)/(35+j%4*4))
            p=project([start+(end-start)*k+19*math.sin((n+j*14)/10),
                       530+(elev-530)*k+14*math.sin(n/9+j)],cam)
            fac=(.77+.23*math.sin(n*.19+j))*min(1,(n-when+2)/9)
            r=radius*fac
            glow(im,p,r*4.8,(122,77,7),fac)
            circle(im,p,r,(255,194,58))
            circle(im,p,r*.63,(255,255,174))
        folded=128<=n<160
        pulse=.91+.09*math.sin(n*.39)
        pos=fly+[2*zoom,-10*zoom]
        glow(im,pos,43*zoom,(78,52,3),pulse)
        glow(im,pos,18*zoom,(128,95,0),pulse)
        self.wings[0 if folded else [1,2,3,2,1,0][n%6]].print(im,cam,shift=q['fly'])
        self.insect.print(im,cam,shift=q['fly'])
        glow(im,pos,9*zoom,(82,63,9),pulse)
        return cv2.multiply(im,cv2.cvtColor(self.vignette,cv2.COLOR_GRAY2RGB),scale=1/225)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--sound',type=Path,help='Matching 12 second WAV, 48 kHz 16-bit stereo')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    p.add_argument('--stills',action='store_true',help='Only render key frames')
    opt=p.parse_args()
    cv2.setNumThreads(3)
    if opt.sound:
        with wave.open(str(opt.sound),'rb') as f:
            if f.getparams()[:4]!=(2,2,48000,576000) or opt.sound.suffix.lower()!='.wav':
                p.error('Expected 576000 stereo samples in a 16-bit WAV')
    opt.out.mkdir(parents=True)
    stage=Stage()
    if opt.stills:
        for n in [0,36,70,72,94,116,128,136,160,190,192,242,280]:
            if not cv2.imwrite(str(opt.out/f'{n:03}.jpg'),stage.draw(n)[:,:,::-1],[1,94]):
                raise IOError('Still write failed')
        return
    def animation(mapping,record=None):
        prev=None
        for n,j in enumerate(mapping):
            if j!=prev:
                im=stage.draw(j)
                prev=j
                if record is not None:
                    record.append(dict(n=j,hold=mapping.count(j),start=n))
                raw=im.tobytes()
            yield raw
    poses=[]
    mapping=list(timing())
    dst=opt.out/'film.mp4'
    encode(dst,animation(mapping,poses),SIZE,opt.sound,opt.ffmpeg,rgb=True,crf=14,fps=FPS,count=COUNT)
    probe(dst,opt.ffprobe,SIZE,COUNT,FPS)
    with (opt.out/'exposures.csv').open('x',encoding='utf-8-sig',newline='') as file:
        w=csv.writer(file)
        w.writerow(['N_first','N_last','pose','hold','head_deg','ear_deg','nose_x','nose_y','bug_x','bug_y','gap_px','eye'])
        for item in poses:
            n,j,k=item['start'],item['n'],item['hold']
            q=pose(j)
            nose,bug=(project(q[key],q['cam']) for key in ('nose','fly'))
            w.writerow([n,n+k-1,j,k,*np.round([q['angle'],q['ear'],*nose,*bug,np.linalg.norm(nose-bug)],3),
                        'closed' if q['closed'] else 'open'])
    save(opt.out/'timeline.json',dict(width=W,height=H,frames=COUNT,fps=24,cuts=CUTS,
         impacts=[dict(resolve_offset=n,blender_frame=n+1) for n in EVENTS],
         cues=[dict(first=a+1,last=b) for a,b in zip([0]+CUTS,CUTS+[COUNT])]))
    print(len(poses),'exposures in',COUNT,'frames')


if __name__=='__main__':
    main()
