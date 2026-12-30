"""Build the offline listening desk or remux a user-edited timing preset without recoding video."""
import argparse
import base64
import json
import shutil
from pathlib import Path
import subprocess
from clay import FPS, SIZE, plan, meta
from clay_wheel import build as wheel
from atrium import source
from clay_sound import MARKS, STEMS, CUT_IN, CUT_OUT, read, mix, write, synth
from wing import ROOT, probe, save


def build(folder, q):
    template = (ROOT/'assets/clay-sound.html').read_text('utf-8-sig')
    token = '__STUDIO_DATA__'
    if template.count(token)!=1:
        raise ValueError('Need one data slot in the listening desk')
    data = dict(fps=str(FPS),frames=q['frames'],first=CUT_IN,stop=CUT_OUT,
                cuts=[r['n'] for r in q['shots'][1:]]+[CUT_OUT],
                names=[r['name'] for r in q['shots']]+['片尾'],
                marks=[dict(n=n,text=s) for n,s in MARKS],movie='film.mp4',tracks={})
    for k in STEMS:
        file = folder/'sound'/(k+'.wav')
        read(file)
        data['tracks'][k] = base64.b64encode(file.read_bytes()).decode('ascii')
    payload = json.dumps(data,separators=(',',':'),ensure_ascii=False).replace('<',r'\u003c')
    with (folder/'index.html').open('x',encoding='utf8',newline='\n') as f:
        f.write(template.replace(token,payload))


def remix(a, q, size):
    settings = json.loads(a.settings.read_text('utf-8-sig'))
    stream = mix(a.folder/'sound',settings)
    a.out.mkdir(parents=True)
    write(a.out/'mix.wav',stream)
    save(a.out/'settings.json',settings)
    dest = a.out/'film.mp4'
    subprocess.run([a.ffmpeg, '-hide_banner','-loglevel','error','-nostdin','-n',
        '-i',str(a.folder/'film.mp4'),'-i',str(a.out/'mix.wav'),
        '-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','224k',
        '-movflags','+faststart',str(dest)],check=True)
    probe(dest,a.ffprobe,size,q['frames'],FPS)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path,help='Directory containing film.mp4 and sound/')
    p.add_argument('--settings',type=Path,help='Offline desk export with lead, tail and offset')
    p.add_argument('--out',type=Path,help='New directory for remuxed film')
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--ffprobe',default='ffprobe')
    p.add_argument('--example',action='store_true',help='Create a new exercise from the included finished short')
    a = p.parse_args()
    q = plan()
    if a.example:
        if a.settings or a.out:
            p.error('Use a new folder with --example before exporting a preset')
        demo = ROOT/'references/clay.mp4'
        probe(demo,a.ffprobe,(960,540),q['frames'],FPS)
        a.folder.mkdir(parents=True)
        shutil.copyfile(demo,a.folder/'film.mp4')
        synth(a.folder/'sound')
        meta(q,a.folder,(960,540))
        wheel(a.folder/'wheel.html')
    size,rate,n = source(a.folder/'film.mp4',a.ffprobe)
    if size not in (SIZE,(960,540)) or rate!=FPS or n!=q['frames']:
        raise ValueError('Expected a clay exercise at 720p or 540p with matching timebase')
    probe(a.folder/'film.mp4',a.ffprobe,size,n,FPS)
    if a.settings is None and a.out is None:
        build(a.folder,q)
    elif a.settings and a.out:
        remix(a,q,size)
    else:
        p.error('Use both --out and --settings or neither')
