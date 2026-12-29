"""Build offline sand-writing workspace with time ellipses under 10, 12 and 15 seconds."""
import argparse,hashlib,json,subprocess as sp,csv
from pathlib import Path
import cv2
import numpy as np
from scipy.io import wavfile
from wait_studio import build,assemble,b64,probe,frames,W,H,FPS

STEP=2002
RUSHES={
    'sand':dict(code='50152',count=154,sha='f53a589f4bea4eff31c82df23d0aebd6aeb31f035f877964a73bff90ab71a676',
                start=46,left=360),
    'rock':dict(code='50271',count=383,sha='edacf4753d4b9aeedae27be503393be7d631e4bd459ee0cce55cf2facfddda15',
                start=174,left=643)
}
# first excluded shore frame, insert duration, first returning shore frame, exclusive end
PLANS={'10':(110,22,290,397),'12':(120,32,277,412),'15':(136,44,265,444)}

def view(pic,kind,left):
    y=pic[:H,left:left+405]
    u,v=[(cv2.resize(p.astype('float32'),(W,H))[:,left:left+405]-128) for p in pic[H:].reshape(2,H//2,W//2)]
    if kind=='rock':
        lut=[17,36,76,131,171,198,224]
        u=.68*u+4
        v=.63*v-2
    else:
        lut=[17,36,65,111,143,186,222]
        u=.78*u-3
        v=.74*v+2
    table=np.interp(np.arange(256),[16,48,88,135,168,199,235],lut).astype('float32')
    l=(cv2.LUT(y,table)-16)/219
    u,v=u/224,v/224
    a=np.stack([l+1.8556*u,l-.187324*u-.468124*v,l+1.5748*v],axis=2)
    ok,buf=cv2.imencode('.jpg',np.rint(a.clip(0,1)*255).astype('uint8'),[cv2.IMWRITE_JPEG_QUALITY,94])
    if not ok:raise ValueError('Insert JPEG encoding failed')
    return b64(buf)

def picture_list(code,style):
    leave,span,back,end=PLANS[code]
    first=RUSHES.get(style,{}).get('start',0)+(44-span)//2
    seq=[]
    for n in range(leave+span+end-back):
        if n<leave:seq.append(('1931',n,1))
        elif n<leave+span and style in RUSHES:
            seq.append((RUSHES[style]['code'],first+n-leave,1))
        else:seq.append(('1931',back+n-leave-span,1.32 if style=='close' else 1))
    return seq

def audio(mix,code,d,ff,fp):
    leave,span,back,end=PLANS[code]
    total=leave+span+end-back
    if total!=int(code)*24-1 or leave<101 or back>=306 or end>480:
        raise ValueError('Check cut timing')
    # An 18-frame equal-power overlap, centered in the inserted shot.
    a=(leave+span//2-9)*STEP
    b=a+18*STEP
    later=(back-leave-span)*STEP
    n=total*STEP
    t=np.arange(n)
    x=np.clip((t-a)/(b-a),0,1)*np.pi/2
    # Close the new tail without changing either wave event.
    fade=np.sin(np.pi/2*np.clip((n-1-t)/(19*STEP),0,1))**2
    early=np.rint(mix[:n].astype(float)*(np.cos(x)*fade)[:,None]).astype('int32')
    late=np.rint(mix[later:later+n].astype(float)*(np.sin(x)*fade)[:,None]).astype('int32')
    d.mkdir()
    for name,data in [('early',early),('late',late),('mix',early+late)]:
        if np.max(abs(data))>32767:raise ValueError('Audio clipping')
        wavfile.write(d/(name+'.wav'),48000,data.astype('int16'))
    audio_file=d/'bed.mp4'
    sp.run([ff,'-v','error','-nostdin','-n','-i',str(d/'mix.wav'),'-map_metadata','-1','-c:a','aac',
            '-b:a','192k','-movie_timescale','48000','-f','mp4',str(audio_file)],check=True)
    stream=json.loads(sp.check_output([fp,'-v','error','-show_streams','-of','json',str(audio_file)]))['streams'][0]
    if int(stream['duration_ts'])!=n or stream['time_base']!='1/48000':
        raise ValueError('Mismatched AAC timeline')
    return b64(audio_file.read_bytes())

def add_edits(data,folder,sources,ff,fp):
    hz,mix=wavfile.read(folder/'mix.wav')
    if hz!=48000 or mix.shape!=(480*STEP,2):raise ValueError('Use the full-length surf mix')
    data['extra']={}
    for k,p in RUSHES.items():
        src=sources[k]
        if hashlib.sha256(src.read_bytes()).hexdigest()!=p['sha'] or probe(src,fp)!=(p['count'],FPS,W,H):
            raise ValueError('Check HD Ready '+p['code'])
        values=[view(pic,k,p['left']) for pic in frames(src,p['start'],p['start']+44,W,H,ff)]
        data['extra'][k]=dict(first=p['start'],images=values)
    data['short']={}
    for k,(leave,span,back,end) in PLANS.items():
        d=folder/k
        bed=audio(mix,k,d,ff,fp)
        styles={}
        for style in ['sand','rock','close','jump']:
            seq=picture_list(k,style)
            styles[style]=seq
            with (d/(style+'.csv')).open('x',encoding='utf8',newline='') as file:
                tab=csv.writer(file)
                tab.writerow(['N','source','F','zoom','start_sample','end_sample_exclusive'])
                for n,row in enumerate(seq):tab.writerow([n,*row,n*STEP,(n+1)*STEP])
            spec=dict(width=720,height=1280,frames=len(seq),fps=str(FPS),cuts=[leave]+([leave+span] if style in RUSHES else []),cues=[],impacts=[])
            (d/(style+'.json')).write_text(json.dumps(spec,indent=2),encoding='utf8')
        data['short'][k]=dict(leave=leave,span=span,back=back,end=end,audio=bed,styles=styles)
    (folder/'short.html').write_text(assemble(data),encoding='utf8')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('shore',type=Path,help='Mixkit 1931')
    p.add_argument('sand',type=Path,help='Mixkit 50152')
    p.add_argument('rock',type=Path,help='Mixkit 50271')
    p.add_argument('out',type=Path,help='New directory')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    a=p.parse_args()
    data=build(a.shore,a.out,a.ffmpeg,a.probe)
    add_edits(data,a.out,dict(sand=a.sand,rock=a.rock),a.ffmpeg,a.probe)
