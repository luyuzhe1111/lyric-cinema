"""Verify the offline Sand Studio MP4 cadence, track lengths, frames and AAC audio."""
import argparse,json
from fractions import Fraction
from pathlib import Path
import subprocess as sp

def check(src,fp='ffprobe',ff='ffmpeg',count=312):
    duration=count*1001/24000
    args=[fp,'-v','error','-show_streams','-show_packets','-show_entries',
          'stream=index,codec_type,codec_name,width,height,avg_frame_rate,start_time,duration,time_base,sample_rate,channels,pix_fmt,color_space,color_transfer,color_range:packet=stream_index,pts,dts,duration,flags',
          '-of','json',str(src)]
    data=json.loads(sp.check_output(args))
    if len(data['streams'])!=2:
        raise ValueError('Need exactly one video and one audio stream')
    v,a=sorted(data['streams'],key=lambda s:s['codec_type'],reverse=True)
    if (v['codec_name'],v.get('width'),v.get('height'),a['codec_name'],a.get('sample_rate'),a.get('channels'))!=('h264',720,1280,'aac','48000',2):
        raise ValueError('Expected 720x1280 AVC with 48 kHz stereo AAC')
    if Fraction(v['avg_frame_rate'])!=Fraction(24000,1001):
        raise ValueError('Wrong video rate')
    for stream in (v,a):
        if abs(float(stream['start_time']))>1e-5 or abs(float(stream['duration'])-duration)>.0001:
            raise ValueError('Check audio/video starts and duration')
    packets=[p for p in data['packets'] if p['stream_index']==v['index']]
    if len(packets)!=count:
        raise ValueError(f'Expected {count} pictures')
    ticks=Fraction(v['time_base'])
    for i,p in enumerate(packets):
        if (p['pts']!=p['dts'] or p['pts']*ticks!=Fraction(i*1001,24000)
                or p['duration']*ticks!=Fraction(1001,24000)):
            raise ValueError(f'Check DTS, PTS and duration at N{i}')
    keys=[i for i,p in enumerate(packets) if 'K' in p['flags']]
    if not keys or keys[0]!=0:
        raise ValueError('No opening sync sample')
    sp.run([ff,'-v','error','-xerror','-nostdin','-i',str(src),'-map','0:v:0','-map','0:a:0','-f','null','-'],check=True)
    return dict(frames=len(packets),duration_s=duration,keys=keys,
                color={k:v.get(k,'unknown') for k in ['pix_fmt','color_range','color_space','color_transfer']})

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('file',type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    p.add_argument('--frames',type=int,choices=[239,287,288,312,359,480],default=312)
    a=p.parse_args()
    print(json.dumps(check(a.file,a.probe,a.ffmpeg,a.frames),indent=2))
