"""Join the rain shot to the full sand handwriting clip. Keep the picture streams intact."""
import argparse,json,subprocess as sp
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from cab_rain import FPS,W,H,COUNT,mux,probe
from edit_bridge import build


def pcm(path):
    rate,a=wavfile.read(path)
    if rate!=48000 or a.shape!=(COUNT*2002,2) or a.dtype!=np.int16:
        raise ValueError(f'Expected 288 frames of stereo PCM16 at 48 kHz: {path}')
    return a.astype(np.float64)


def ramp(t,a,b):
    return .5-.5*np.cos(np.pi*np.clip((t-a)/(b-a),0,1))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('car',type=Path,help='Output from cab_rain.py')
    p.add_argument('sand',type=Path,help='Sand project media containing v01.mp4, a01.wav and a02.wav')
    p.add_argument('output',type=Path)
    p.add_argument('--cut',type=int,default=183)
    p.add_argument('--lead',type=int,default=26,help='Frames before the cut where sea sound fades in')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    a=p.parse_args()
    cut=a.cut
    if not 48<=cut<=COUNT-16 or not 1<=a.lead<=min(48,cut):
        p.error('Choose cut in 48..272 and lead in 1..48')
    d=a.output
    sources=[a.car/'picture.mp4',a.sand/'v01.mp4']
    if any(probe(v,a.probe)!=(COUNT,FPS,W,H) for v in sources):
        raise ValueError('Expected two matching 288 frame pictures')
    info=json.loads(sp.check_output([a.probe,'-v','error','-select_streams','v:0','-show_entries',
        'stream=has_b_frames,time_base,codec_name','-of','json',str(sources[0])]))['streams'][0]
    if info['has_b_frames'] or info['time_base']!='1/24000' or info['codec_name']!='h264':
        raise ValueError('Use the closed GOP picture without B frames from cab_rain.py')
    base=Path(__file__).resolve().parents[1]/'references'
    sand=json.loads((base/'sand-edit.json').read_text(encoding='utf8'))
    night=json.loads((a.car/'timeline.json').read_text(encoding='utf8'))
    total=cut+COUNT
    marks=[m for m in night['markers'] if m['frame']<cut]+[dict(frame=cut-a.lead,name='先听海')]
    marks+=[dict(frame=m['frame']+cut,name=m['name']) for m in sand['markers']]
    plan=dict(width=W,height=H,frames=total,fps=str(FPS),cuts=[cut],cues=[],impacts=[],
        names={'1':'雨夜空座','2':'心被浪冲掉'},markers=sorted(marks,key=lambda m:m['frame']),
        shots=[dict(first=0,stop=cut,source_in=0,source_out=cut),
               dict(first=cut,stop=total,source_in=0,source_out=COUNT)])
    d.mkdir(exist_ok=False,parents=True)
    (d/'timeline.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf8')
    time=np.arange(total*2002)/2002-cut
    stems=[]
    mix=np.zeros((len(time),2),np.int32)
    def save(name,v):
        samples=np.rint(v).astype(np.int32)
        if abs(samples).max()>=32767:
            raise ValueError('Clip risk in '+name)
        mix[:]+=samples
        stems.append(d/(name+'.wav'))
        wavfile.write(stems[-1],48000,samples.astype(np.int16))
    for name,lo,hi in [('road',-15,7),('rain',-5,12),('pass',-3,9)]:
        v=np.pad(pcm(a.car/(name+'.wav')),((0,cut*2002),(0,0)))
        save(name,v*(1-ramp(time,lo,hi))[:,None])
    # Borrow a quiet wash from the same ambience and ease onto the original waveform.
    surf=pcm(a.sand/'a01.wav')
    sea=np.pad(surf,((cut*2002,0),(0,0)))
    pre=(time>=-a.lead)&(time<6)
    sea[pre]+=surf[155*2002:155*2002+pre.sum()]*(.83*ramp(time[pre],-a.lead,0)*(1-ramp(time[pre],0,6)))[:,None]
    save('sea',sea)
    save('writing',np.pad(pcm(a.sand/'a02.wav'),((cut*2002,0),(0,0))))
    if abs(mix).max()>=32767:
        raise ValueError('Reduce levels before output')
    wavfile.write(d/'mix.wav',48000,mix.astype(np.int16))
    build(argparse.Namespace(plan=d/'timeline.json',dest=d/'project',master=None,
                             sources=sources,stems=stems,ffmpeg=a.ffmpeg,probe=a.probe))
    seconds=float(cut/FPS)
    (d/'join.ffconcat').write_text(f'ffconcat version 1.0\nfile project/media/v01.mp4\noutpoint {seconds:.9f}\nduration {seconds:.9f}\nfile project/media/v02.mp4\n',encoding='ascii')
    sp.run([a.ffmpeg,'-nostdin','-v','error','-n','-f','concat','-safe','1','-i',str(d/'join.ffconcat'),
            '-map','0:v:0','-an','-c:v','copy','-bsf:v','setts=pts=PTS:dts=N*1001-2002',
            '-video_track_timescale','24000',str(d/'joined.mp4')],check=True)
    mux(d,d/'joined.mp4','memory.mp4',a.ffmpeg)
    if probe(d/'memory.mp4',a.probe)!=(total,FPS,W,H):
        raise ValueError('Check the cut for B frames or timestamp drift')


if __name__=='__main__':
    main()
