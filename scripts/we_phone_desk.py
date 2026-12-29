"""Package frame-accurate phone crop checks without embedding third-party source footage."""
import argparse,base64,csv,json,subprocess
from pathlib import Path
from we_mobile import probe,FPS,GATES,assess


def build(folder,out,ff,fp):
    data={}
    for key in ('standard','tall','echo'):
        d=folder/key
        if not d.exists() and key=='echo':
            continue
        path=d/(key+'.mp4')
        n=384 if key=='echo' else 480
        if probe(path,fp)!=(n,FPS,720,1280):
            raise ValueError('Expected verified mobile edits')
        with (d/'edit.csv').open(encoding='utf8') as f:
            rows=list(csv.DictReader(f))
        if [int(row['N']) for row in rows]!=list(range(n)):
            raise ValueError('Invalid frame index')
        boxes=[[int(row[k]) for k in ('x0','y0','x1','y1')] if row['x0'] else None for row in rows]
        expected=json.loads((d/'gates.json').read_text(encoding='utf8'))
        if expected['tests']!={k:assess(boxes,v) for k,v in GATES.items()}:
            raise ValueError('Unexpected bounds')
        cmd=[ff,'-v','error','-nostdin','-i',str(path),'-map','0:v:0','-an',
             '-vf','scale=270:480:flags=lanczos:in_color_matrix=bt709:out_color_matrix=bt601:in_range=tv:out_range=pc',
             '-fps_mode','passthrough','-c:v','mjpeg','-pix_fmt','yuvj420p','-q:v','5','-f','image2pipe','pipe:1']
        parts=subprocess.check_output(cmd).split(b'\xff\xd9')
        if len(parts)!=n+1 or parts[-1] or any(not p.startswith(b'\xff\xd8') for p in parts[:-1]):
            raise ValueError('Expected one JPEG per frame')
        data[key]=dict(boxes=boxes,
            stills=[base64.b64encode(v+b'\xff\xd9').decode('ascii') for v in parts[:-1]],
            marks=json.loads((d/'timeline.json').read_text(encoding='utf8'))['markers'])
    tpl=Path(__file__).resolve().parents[1]/'assets/we-phone.html'
    with out.open('x',encoding='utf8') as f:
        f.write(tpl.read_text(encoding='utf8').replace('__STUDIO_DATA__',json.dumps(data,separators=(',',':'))))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--ffmpeg',default='ffmpeg')
    p.add_argument('--probe',default='ffprobe')
    a=p.parse_args()
    build(a.folder,a.out,a.ffmpeg,a.probe)
