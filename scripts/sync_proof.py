"""Render the saved Sync Desk A/B choices with the same PCM slice on both passes."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess as sp

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.io import wavfile
from sync_desk import STEP,RATE,FPS,LABELS,probe

BLOCK=72
LEAD=36
DEFAULT_FONT='C:/Windows/Fonts/msyh.ttc'


def load_choices(root, table, sound, fp):
    with table.open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f))
    if not rows or len(rows)>8:
        raise ValueError('Use a CSV saved by the audition desk with 1-8 selections')
    mode=rows[0]['version']
    if mode not in ('short','long'):
        raise ValueError('Unknown picture version')
    folder=root/mode
    video=folder/'beach.mp4'
    count=288 if mode=='short' else 480
    if probe(video,fp)!=(count,FPS,1280,720):
        raise ValueError('Check image size and cadence')
    track=sound or folder/'mix.wav'
    digest=hashlib.sha256(track.read_bytes()).hexdigest()
    rate,audio=wavfile.read(track)
    if rate!=RATE or audio.dtype!=np.int16 or audio.ndim not in [1,2] or (audio.ndim==2 and audio.shape[1] not in [1,2]):
        raise ValueError('Use the 48 kHz PCM16 WAV from the audition')
    if audio.ndim==1:
        audio=np.repeat(audio[:,None],2,axis=1)
    if audio.shape[1]==1:
        audio=np.repeat(audio,2,axis=1)
    timeline=json.loads((folder/'timeline.json').read_text(encoding='utf8'))
    events={r['name']:r['frame'] for r in timeline['markers']}
    events['gone']=84
    if mode=='short':
        events['cut']=96
    seen=set()
    start=int(rows[0]['clip_start_sample'])
    if start<0 or start+count*STEP>len(audio):
        raise ValueError('Insufficient audio at selected offset')
    picks=[]
    for row in rows:
        key=row['event']
        n=int(row['N'])
        shift=int(row['frame_shift'])
        s=int(row['sound_clip_sample'])
        orig=n+(192 if mode=='short' and n>=96 else 0)
        if (row['version']!=mode or int(row['F'])!=orig or row['source_sha256']!=digest
                or int(row['clip_start_sample'])!=start or int(row['sound_source_sample'])!=s+start
                or events.get(key)!=n or key in seen or not -6<=shift<=6
                or int(row['review_N'])!=n+shift or not 0<=s<count*STEP
                or not abs(s-n*STEP)<LEAD*STEP):
            raise ValueError('Check source WAV, event mapping and selection within 36 frames of the event')
        seen.add(key)
        picks.append((key,n,s,shift))
    return video,audio[start:start+count*STEP],picks


def pair_audio(d,audio,picks):
    tracks=[]
    for _,n,_,_ in picks:
        a=(n-LEAD)*STEP
        pcm=audio[a:a+BLOCK*STEP].astype(np.float64)
        fade=np.sin(np.linspace(0,np.pi/2,480))[:,None]**2
        pcm[:480]*=fade
        pcm[-480:]*=fade[::-1]
        tracks.extend([pcm,pcm])
    wavfile.write(d/'reference.wav',RATE,np.rint(np.concatenate(tracks)).astype(np.int16))


def run(root,table,d,sound,ff,fp,font):
    video,audio,picks=load_choices(root,table,sound,fp)
    f1,f2,f3=[ImageFont.truetype(str(font),q) for q in [31,21,18]]
    d.mkdir(parents=True,exist_ok=False)
    pair_audio(d,audio,picks)
    args=[ff,'-nostdin','-v','error','-n','-f','rawvideo','-pix_fmt','rgb24','-s','1280x720',
          '-r',str(FPS),'-i','pipe:0','-i',str(d/'reference.wav'),'-vf',
          'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-colorspace','bt709',
          '-color_range','tv','-color_primaries','bt709','-color_trc','bt709','-c:v','libx264',
          '-crf','16','-preset','fast','-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709',
          '-c:a','aac','-b:a','192k','-movie_timescale','48000',
          '-video_track_timescale','24000','-movflags','+faststart',str(d/'proof.mp4')]
    proc=sp.Popen(args,stdin=sp.PIPE)
    log=[]
    try:
        for j,(key,n,s,offset) in enumerate(picks):
            # Decode only a tight crop of the actual 720p render, not the browser JPEG.
            low=n-LEAD-max(0,offset)
            high=n-LEAD+BLOCK-min(0,offset)
            vf=f'trim=start_frame={low}:end_frame={high},crop=1280:480:0:188,scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24'
            raw=sp.check_output([ff,'-nostdin','-v','error','-i',str(video),'-an','-vf',vf,
                                 '-fps_mode','passthrough','-f','rawvideo','pipe:1'])
            pics=np.frombuffer(raw,np.uint8).reshape(high-low,480,1280,3)
            for version,off in [('A',0),('B',offset)]:
                for i in range(BLOCK):
                    t=n-LEAD+i
                    idx=t-off
                    diff=(s-(n+off)*STEP)/48
                    img=Image.new('RGB',(1280,720),'#10252a')
                    draw=ImageDraw.Draw(img)
                    mint='#a4e4cb'
                    amber='#ffc18a'
                    paper='#faf0e0'
                    color=mint if version=='A' else amber
                    def write(x,y,txt,f=f2,c=paper):
                        assert x+f.getlength(txt)<1266
                        draw.text((x,y),txt,font=f,fill=c,anchor='lt')
                    label='原位' if off==0 else ('画面晚' if off>0 else '画面早')+str(abs(off))+'帧'
                    write(36,25,f'{version}    {LABELS[key]}   /   {label}',f1,color)
                    write(835,30,f'画面 N{idx:03}　　试听 {t*STEP/RATE:.3f} 秒',f2)
                    img.paste(Image.fromarray(pics[idx-low]),(0,82))
                    write(38,588,'绿线  画面动作',f2,mint)
                    write(252,588,'橙线  所选声音',f2,amber)
                    state=('声音晚' if diff>0 else '声音早')+f' {abs(diff):.1f} ms' if diff else '同一时刻'
                    write(968,588,state,f2,amber)
                    def pos(q):return int(40+q*1200/BLOCK)
                    draw.line((40,652,1240,652),fill='#658284',width=3)
                    for m in range(0,BLOCK+1,6):
                        x=pos(m)
                        draw.line((x,646,x,660),fill='#658284',width=2)
                    m1=pos(LEAD+off)
                    m2=pos(LEAD+s/STEP-n)
                    draw.rectangle((m1-3,624,m1+3,651),fill=mint)
                    draw.rectangle((m2-3,653,m2+3,680),fill=amber)
                    xx=pos(i+.5)
                    draw.polygon([(xx-7,629),(xx+7,629),(xx,641)],fill=paper)
                    draw.line((xx,641,xx,673),fill='#ffffff',width=2)
                    write(40,681,'同一段声音，连续听两遍',f3,'#bed3d0')
                    write(1006,681,f'第 {j+1} 组   /   共 {len(picks)} 组',f3,'#bed3d0')
                    if i==LEAD:
                        img.save(d/f'{key}-{version}.jpg',quality=94,subsampling=0)
                    log.append([len(log),key,version,idx,t,t*STEP,off,round(diff,4)])
                    proc.stdin.write(img.tobytes())
    finally:
        proc.stdin.close()
        status=proc.wait()
    if status:
        raise ValueError('Encode failed')
    with (d/'frames.csv').open('x',encoding='utf8',newline='') as f:
        w=csv.writer(f)
        w.writerow(['output','event','pass','picture_N','clip_N','clip_sample','shift','residual_ms'])
        w.writerows(log)
    plan=dict(width=1280,height=720,fps=str(FPS),frames=len(log),cuts=list(range(BLOCK,len(log),BLOCK)),cues=[],impacts=[])
    (d/'timeline.json').write_text(json.dumps(plan,indent=2),encoding='utf8')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('two_waves',type=Path)
    p.add_argument('csv',type=Path)
    p.add_argument('dest',type=Path)
    p.add_argument('--wav',type=Path,help='The exact WAV used for manual selection, else the built-in surf')
    p.add_argument('--font',type=Path,default=Path(DEFAULT_FONT))
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    a=p.parse_args()
    run(a.two_waves,a.csv,a.dest,a.wav,a.ffmpeg,a.probe,a.font)
