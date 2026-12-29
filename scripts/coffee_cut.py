"""12 s coffee insert, 24 fps, 720p. Rebuild from the five specified Mixkit clips."""
from pathlib import Path
import argparse,csv,json,subprocess as sp,hashlib
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter,sosfilt
from shot_scan import scan
PLAN=Path(__file__).resolve().parents[1]/'references/coffee.json'


def sound():
    rng=np.random.default_rng(3578)
    bed=np.zeros((576000,2))
    def layer(a,b,lo,hi,peak,attack=.08,pan=0,hit=False):
        n=(b-a)*2000
        t=np.arange(n)/48000
        noise=sosfilt(butter(2,[lo,hi],fs=48000,btype='bandpass',output='sos'),rng.normal(size=n))
        env=np.minimum(1,t/attack)*np.minimum(1,(t[-1]-t)/.16)
        if hit:env*=np.exp(-t*25)
        else:env*=.78+.22*np.sin(2*np.pi*t*1.38)**2
        bed[a*2000:b*2000]+=((noise/noise.std())*peak*env)[:,None]*np.sqrt([1-pan,1+pan])
    layer(0,288,70,610,.012,.5,-.4)
    layer(0,288,120,970,.007,.48,.6)
    layer(4,21,500,3400,.021,.22,-.4)
    layer(13,26,88,340,.155,.002,-.35,True)
    layer(44,67,330,2700,.024,.26,-.36)
    layer(65,128,72,230,.032,.36,.25)
    layer(84,124,1030,4300,.014,.24,.24)
    layer(115,160,1350,7100,.033,.37,-.12)
    layer(123,158,170,800,.027,.29,-.12)
    layer(153,205,450,1950,.014,.2,.2)
    layer(205,216,1200,3300,.016,.004,.1,True)
    layer(217,236,175,1230,.017,.16)
    layer(226,241,390,1800,.083,.001,0,True)
    layer(226,242,1810,2800,.04,.003,.15,True)
    layer(234,262,620,3300,.009,.22,-.3)
    bed=np.tanh(bed*3)
    return np.rint(bed*(22000/np.max(np.abs(bed)))).astype('<i2')


def build(root,out,ff):
    plan=json.loads(PLAN.read_text('utf8'))
    clips=plan['shots']
    files=[];filters=[];rows=[]
    for i,s in enumerate(clips):
        path=root/(s['id']+'.mp4')
        if hashlib.sha256(path.read_bytes()).hexdigest()!=s['sha256']:
            raise ValueError(f"Use the checked 720 version of {s['page']}")
        files+=['-i',str(path)]
        a,b=s['first'],s['first']+s['count']
        if len(rows)!=s['start']:raise ValueError('Check timeline')
        filters.append(f'[{i}:v]trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS,setsar=1[v{i}]')
        rows.extend([[s['start']+j,s['id'],a+j] for j in range(s['count'])])
    if len(rows)!=288:raise ValueError('Expected 288 frames')
    out.mkdir(parents=True,exist_ok=False)
    report=scan(root/'3578.mp4',out/'source-check')
    if not any(s['start']<=199 and s['stop']>=247 and not s['near_black'] for s in report['spans']):
        raise ValueError("Extraction window crosses source boundary")
    (out/'timeline.json').write_bytes(PLAN.read_bytes())
    with (out/'map.csv').open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f);writer.writerow(['N','id','F']);writer.writerows(rows)
    wavfile.write(out/'foley.wav',48000,sound())
    filters.append(''.join(f'[v{i}]' for i in range(len(clips)))+
                   'concat=n=5:v=1:a=0,eq=contrast=1.025:saturation=0.93,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709[v]')
    sp.run([ff,'-v','error','-nostdin','-n',*files,'-i',str(out/'foley.wav'),'-filter_complex',';'.join(filters),
            '-map','[v]','-map','5:a:0','-r','24','-c:v','libx264','-preset','fast','-crf','16','-pix_fmt','yuv420p',
            '-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709','-color_range','tv',
            '-c:a','aac','-b:a','192k','-movflags','+faststart',str(out/'coffee.mp4')],check=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    a=p.parse_args()
    build(a.root,a.out,a.ffmpeg)
