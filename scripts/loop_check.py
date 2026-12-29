"""Inspect a zero-start CFR SDR film across the actual decoded last-to-first boundary."""
import argparse,json,subprocess as sp
from pathlib import Path
from fractions import Fraction
import cv2
import numpy as np
from scipy.io import wavfile
from glint import COLOR
from coast_cut import frames
from tide_grade import probe

def db(x):
    return round(float(20*np.log10(max(1e-8,float(x)))),3)

def rms(a):
    return db(np.mean(a.astype(float)**2)**.5)

def audio(file,count,fps,ff,fp):
    info=json.loads(sp.check_output([fp,'-v','error','-show_streams','-of','json',
                                     '-select_streams','a:0',str(file)]))
    if not info['streams']:raise ValueError('Requires a sound track')
    a=info['streams'][0]
    hz=int(a['sample_rate'])
    if hz!=48000 or int(a['channels'])!=2 or abs(float(a['start_time']))>1/hz:
        raise ValueError('Expected 48 kHz stereo from picture zero')
    n=round(count*hz/fps)
    declared=round(int(a['duration_ts'])*Fraction(a['time_base'])*hz)
    if abs(declared-n)>1:raise ValueError(f'Length mismatch: expected {n} samples but got {declared}')
    buf=sp.check_output([ff,'-nostdin','-v','error','-xerror','-i',str(file),'-map','0:a:0',
                         '-f','f32le','pipe:1'])
    decoded=np.frombuffer(buf,'<f4').reshape(-1,2)
    if not n<=len(decoded)<n+1024 or not np.isfinite(decoded).all():
        raise ValueError('Decoded waveform does not cover one presentation cycle')
    return decoded[:n],len(decoded)-n

def sound_stats(w):
    # w is exactly one cycle. Use the declared duration, not every PCM sample a decoder emits.
    span=4800
    if len(w)<span*2:raise ValueError('Audio too short')
    before,after=w[-span:],w[:span]
    edge=abs(after[0]-before[-1])
    steps=np.concatenate([np.diff(v,axis=0) for v in (before,after)],axis=0)
    p99=np.percentile(abs(steps),99,axis=0)
    return dict(last100_dbfs=rms(before),first100_dbfs=rms(after),last10_dbfs=rms(before[-480:]),
                first10_dbfs=rms(after[:480]),step=edge.round(7).tolist(),nearby_p99=p99.round(7).tolist(),
                step_over_p99=np.round(edge/np.maximum(p99,1.e-8),4).tolist())

def film_stats(y,mid):
    k=min(mid-1,12)
    seq=y[mid-k-1:mid+k+1]
    diff=np.array([cv2.absdiff(a,b).mean() for a,b in zip(seq,seq[1:])])
    others=np.delete(diff,k)
    base=float(np.median(others))
    return dict(seam_mae=round(float(diff[k]),4),near_median=round(base,4),
                ratio=round(float(diff[k])/max(base,1e-6),4),duplicate=bool(diff[k]==0),
                mean_luma_step=round(float(y[mid].mean()-y[mid-1].mean()),4),
                nearby_steps=diff.round(4).tolist())

def inspect(src,d,ff,fp,span=64):
    count,fps,w,h=probe(src,fp)
    if not 14<=span<=min(120,count//2):raise ValueError('Need 14..120 frames per side within one half of the film')
    pcm,extra=audio(src,count,fps,ff,fp)
    cut=round(span*48000/fps)
    clip=np.concatenate([pcm[-cut:],pcm[:cut]])
    d.mkdir(parents=True,exist_ok=False)
    wavfile.write(d/'join.wav',48000,clip)
    args=[ff,'-nostdin','-v','error','-n','-f','rawvideo','-pix_fmt','yuv420p','-s',f'{w}x{h}',
          '-framerate',str(fps),*COLOR,'-i','pipe:0','-i',str(d/'join.wav'),'-map','0:v:0','-map','1:a:0',
          '-c:v','libx264','-crf','14','-preset','fast','-threads','4',*COLOR,
          '-c:a','aac','-b:a','192k','-movie_timescale','48000','-movflags','+faststart',str(d/'join.mp4')]
    proc=sp.Popen(args,stdin=sp.PIPE)
    local=[]
    try:
        for a,b in [(count-span,count),(0,span)]:
            for i,pic in enumerate(frames(src,a,b,w,h,ff)):
                proc.stdin.write(pic.tobytes())
                if span-13<=((span if a==0 else 0)+i)<span+13:
                    local.append(pic[:h].copy())
    finally:
        proc.stdin.close()
        if proc.wait():raise RuntimeError('Review clip encoding failed')
    if probe(d/'join.mp4',fp)!=(span*2,fps,w,h):raise ValueError('Review frame count mismatch')
    v=film_stats(local,13)
    z=sound_stats(pcm)
    notes=[]
    if v['duplicate']:notes.append('Identical first and last luma. Inspect for a one-frame hold.')
    if v['ratio']>2:notes.append('Join moves more than twice the local median. Inspect for an unintended cut.')
    if max(z['step_over_p99'])>1:notes.append('Listen for a click at the join.')
    if min(z['first10_dbfs'],z['last10_dbfs'])< -60:notes.append('Inspect for a fade to silence.')
    if abs(z['first100_dbfs']-z['last100_dbfs'])>3:notes.append('Listen for an abrupt change in ambience.')
    report=dict(source=src.name,frames=count,fps=str(fps),display_samples=len(pcm),
                decoder_tail_samples=extra,join_after_frames=span,join_after_samples=cut,
                video=v,audio=z,inspect=notes)
    (d/'join.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(src.name,v['ratio'],z['first100_dbfs'],z['last100_dbfs'],z['step_over_p99'],extra,notes,flush=True)
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('file',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--span',type=int,default=64,help='Frames before and after the seam')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    a=p.parse_args()
    inspect(a.file,a.output,a.ffmpeg,a.probe,a.span)
