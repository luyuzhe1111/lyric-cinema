"""Build four 14.973 s cuts that return to the clean opening plate."""
import argparse,csv,hashlib,json,subprocess as sp
from pathlib import Path
import cv2
import numpy as np
from scipy.io import wavfile
from short_wait import add_edits,view,STEP
from wait_studio import build,assemble,b64,frames,probe,surf,W,H,FPS

SHOTS={'tree':('101494',384,'7f0405b8db35789c81d03e0bf411bd87136b54608cdd87aff8d13d0d325c74c0'),
       'still':('101530',475,'738cbd45b8489c62a121ec4016640ce065d67103f8da4b6597f4d586aede9099')}
START=253
RETURN=323
TOTAL=359

def aperture(key,i):
    if key=='stone':return 360.
    if key=='tree':return 438.
    if key=='still':return 198.
    if key!='drift':raise ValueError('Unknown shot')
    u=np.clip((i-6)/56,0.,1.)
    return float(198+166*u*u*(3-2*u))

def picture(pic,left,key):
    if key=='stone':return view(pic,'sand',360)
    # The fractional crop moves the luma and chroma together, in source coordinates.
    x,y=np.meshgrid(np.arange(405,dtype='float32')+np.float32(left),np.arange(H,dtype='float32'))
    def trim(plane):
        return cv2.remap(plane,x,y,cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE).astype('float32')
    l=trim(pic[:H])
    u,v=[trim(cv2.resize(k,(W,H)))-128 for k in pic[H:].reshape(2,H//2,W//2)]
    knots=[16,48,88,135,168,199,235]
    target=[20,42,72,112,148,177,212] if key=='tree' else [22,58,104,145,174,201,226]
    l=(np.interp(l,knots,target)-16)/219
    u=(u*.60+1)/224
    v=(v*.55+1)/224
    img=np.stack([l+1.8556*u,l-.187324*u-.468124*v,l+1.5748*v],axis=2)
    ok,jpg=cv2.imencode('.jpg',np.rint(img.clip(0,1)*255).astype('uint8'),[cv2.IMWRITE_JPEG_QUALITY,94])
    if not ok:raise ValueError('Frame encoding failed')
    return b64(jpg)

def mixdown(d,ff,fp):
    # Sea bed across the cut, then a low swell, with no new impact.
    hz,previous=wavfile.read(d.parent/'12/mix.wav')
    if hz!=48000 or previous.shape!=(287*STEP,2):raise ValueError('Use the 12-second PCM mix')
    t=np.arange(TOTAL*STEP)/STEP
    surf(d,dict(men_half=52,wo_half=194),TOTAL,False)
    _,room=wavfile.read(d/'mix.wav')
    angle=np.clip((t-256)/21,0,1)*np.pi/2
    first=np.zeros_like(room,dtype='float64')
    first[:len(previous)]=previous
    a=np.rint(first*np.cos(angle)[:,None]).astype('int32')
    b=np.rint(room*(np.sin(angle)*.78)[:,None]).astype('int32')
    b[-1]=0
    for name,arr in [('carry',a),('distance',b),('mix',a+b)]:
        if abs(arr).max()>32767:raise ValueError('PCM clipping')
        wavfile.write(d/(name+'.wav'),48000,arr.astype('int16'))
    dst=d/'sound.m4a'
    sp.run([ff,'-v','error','-n','-nostdin','-i',str(d/'mix.wav'),'-map_metadata','-1',
            '-c:a','aac','-b:a','192k','-movie_timescale','48000','-f','mp4',str(dst)],check=True)
    st=json.loads(sp.check_output([fp,'-v','error','-show_streams','-of','json',str(dst)]))['streams'][0]
    if int(st['duration_ts'])!=TOTAL*STEP or st['time_base']!='1/48000':raise ValueError('AAC length')
    return b64(dst.read_bytes())

def add_returns(data,folder,sources,ff,fp):
    for key,(code,count,digest) in SHOTS.items():
        f=sources[key]
        if hashlib.sha256(f.read_bytes()).hexdigest()!=digest or probe(f,fp)!=(count,FPS,W,H):
            raise ValueError('Check HD Ready '+code)
    timing=json.loads((folder/'ranges.json').read_text(encoding='utf8'))
    if min(lo for lo,hi in timing['right'])<TOTAL-RETURN:
        raise ValueError('End plate reaches the writing area')
    d=folder/'return'
    d.mkdir()
    data['ends']={}
    data['tailAudio']=mixdown(d,ff,fp)
    base=data['short']['12']['styles']['sand'][:START]
    for key in ['stone','tree','still','drift']:
        kind='still' if key=='drift' else key
        code='50152' if key=='stone' else SHOTS[kind][0]
        first=84 if key=='stone' else 108
        group=list(frames(sources[kind],first,first+RETURN-START,W,H,ff))
        windows=[aperture(key,i) for i in range(len(group))]
        pictures=[picture(p,left,key) for p,left in zip(group,windows,strict=True)]
        sequence=base+[(code,first+i,1) for i in range(len(group))]+[('1931-clean',i,1) for i in range(TOTAL-RETURN)]
        if len(sequence)!=TOTAL or sequence[START-1][1]!=377 or sequence[347][1]!=24:
            raise ValueError('Check source time mapping')
        with (d/(key+'.csv')).open('x',encoding='utf8',newline='') as f:
            tab=csv.writer(f)
            tab.writerow(['N','source','F','left','start_sample','stop_sample_exclusive'])
            for n,(id,j,z) in enumerate(sequence):
                crop=windows[n-START] if START<=n<RETURN else 360 if id=='50152' else 344
                tab.writerow([n,id,j,round(crop,5),n*STEP,(n+1)*STEP])
        spec=dict(width=720,height=1280,frames=TOTAL,fps=str(FPS),cuts=[120,152,START,RETURN],impacts=[],cues=[])
        (d/(key+'.json')).write_text(json.dumps(spec,indent=2),encoding='utf8')
        data['ends'][key]=dict(leave=120,span=32,back=277,styles=dict(sand=sequence),first=first,images=pictures)
    (folder/'return.html').write_text(assemble(data),encoding='utf8')

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    for key,code in [('shore',1931),('stone',50152),('rock',50271),('tree',101494),('still',101530)]:
        cli.add_argument(key,type=Path,help='Mixkit HD Ready '+str(code))
    cli.add_argument('out',type=Path,help='New directory')
    cli.add_argument('--ffmpeg',default='ffmpeg')
    cli.add_argument('--probe',default='ffprobe')
    a=cli.parse_args()
    data=build(a.shore,a.out,a.ffmpeg,a.probe)
    add_edits(data,a.out,dict(sand=a.stone,rock=a.rock),a.ffmpeg,a.probe)
    add_returns(data,a.out,vars(a),a.ffmpeg,a.probe)
