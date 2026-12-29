"""Verify the reaction triptych. Optionally re-cut its all-intra MP4s without re-encoding."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

N = 336
D = 42
SLEEP, WAIT = '睡着啦。', '在等你。'


def call(args):
    return subprocess.check_output([str(x) for x in args], stdin=subprocess.DEVNULL)


def inspect(p, a):
    meta = json.loads(call([a.ffprobe,'-v','error','-select_streams','v:0','-show_entries',
             'stream=codec_name,width,height,time_base,avg_frame_rate:packet=pts,dts,flags','-of','json',p]))
    st = meta['streams'][0]
    if (st['codec_name'], st['width'], st['height'], Fraction(st['avg_frame_rate'])) != ('h264',1280,720,24):
        raise ValueError('Use original 24 fps 1280x720 H.264 edits')
    packets = meta['packets']
    step = Fraction(st['time_base'])*24
    if len(packets)!=N or any('K' not in x['flags'] or int(x['pts'])*step!=i or int(x['dts'])*step!=i
                              for i,x in enumerate(packets)):
        raise ValueError(f'{p.name}: all 336 samples must be key frames with consecutive timestamps')
    base = [a.ffmpeg,'-v','error','-nostdin','-xerror','-i',p]
    digest = call(base+['-map','0:v:0','-an','-fps_mode','passthrough','-f','framehash','-']).splitlines()
    frames = [x.rsplit(b',',1)[-1].strip() for x in digest if not x.startswith(b'#')]
    if len(frames)!=N:
        raise ValueError('Decoded length changed')
    sound = json.loads(call([a.ffprobe,'-v','error','-select_streams','a:0','-show_packets',
        '-show_data_hash','sha256','-show_entries','packet=pts_time,duration_time,data_hash','-of','json',p]))
    if not sound.get('packets'):
        raise ValueError('Missing audio')
    return frames,sound['packets']


def get_cuts(d, a):
    h = {}
    audio = None
    for k in 'ABC':
        h[k],packets = inspect(d/(k+'.mp4'),a)
        if audio is not None and audio!=packets:
            raise ValueError('Audio content or timestamps differ in '+k)
        audio = packets
    counts = {}
    for k,expected in [('B',set(range(136,178))|set(range(184,226))),('C',set(range(136,178)))]:
        diff={i for i in range(N) if h['A'][i]!=h[k][i]}
        if diff!=expected:
            raise ValueError(f'A/{k}: unexpected frame comparison at N{min(diff^expected)}')
        counts['A/'+k]=len(diff)
    if h['A'][136:178]!=h['B'][184:226]:
        raise ValueError('A and B must use exactly the same reply')
    print('Changed frames:',counts,'; identical aligned audio packets:',len(audio))
    return h,audio


def recipe(start, reply):
    if type(start) is not int or not 120<=start<=198 or reply not in (SLEEP,WAIT):
        raise ValueError('Use a valid reaction-edit.json from the viewer')
    # The first 180 frames of B and the last 156 of A contain no received message.
    def base(left,right):
        if left<min(180,right):
            yield 'B',left,min(180,right)
        if max(180,left)<right:
            yield 'A',max(180,left),right
    return [*base(0,start), ('A' if reply==SLEEP else 'C',136,178), *base(start+D,N)]


def rebuild(a, frames, audio):
    if a.out.suffix.lower()!='.mp4' or a.out.exists():
        raise FileExistsError('Use a new MP4 filename')
    edit=json.loads(a.edit.read_text('utf-8-sig'))
    parts=recipe(edit['start'],edit['reply'])
    expected=[v for k,lo,hi in parts for v in frames[k][lo:hi]]
    # Each input packet is independently decodable. Never apply this to a normal long-GOP export.
    with TemporaryDirectory(dir=a.out.parent) as td:
        raw = Path(td)/'video.h264'
        trial = Path(td)/'test.mp4'
        with raw.open('xb') as f:
            for k,lo,hi in parts:
                # The noise bitstream filter's drop expression only discards packets. No amount is specified.
                filt=f"noise=drop='lt(n,{lo})+gte(n,{hi})',h264_mp4toannexb"
                subprocess.run([a.ffmpeg,'-nostdin','-v','error','-i',a.folder/(k+'.mp4'),
                    '-map','0:v:0','-c:v','copy','-bsf:v',filt,'-f','h264','pipe:1'],stdout=f,check=True)
        subprocess.run([a.ffmpeg,'-nostdin','-v','error','-n','-fflags','+genpts','-r','24','-i',raw,
               '-i',a.folder/'A.mp4','-map','0:v:0','-map','1:a:0','-c','copy','-movflags','+faststart',trial],check=True)
        actual,packets=inspect(trial,a)
        if expected!=actual or packets!=audio:
            raise ValueError('Remux altered video frames or audio timing. Use reaction.py with source media.')
        with a.out.open('xb') as f:
            f.write(trial.read_bytes())
    print(f"Saved {a.out}, reply N{edit['start']}–{edit['start']+D-1}, {len(actual)} frames verified")


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path,help='Folder with original A.mp4, B.mp4, C.mp4')
    p.add_argument('--edit',type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    a=p.parse_args()
    if bool(a.edit)!=bool(a.out):
        p.error('Use --edit and --out together')
    h,audio=get_cuts(a.folder,a)
    if a.edit:
        rebuild(a,h,audio)
