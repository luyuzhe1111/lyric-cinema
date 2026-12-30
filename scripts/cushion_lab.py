"""Build a self-contained offline player from the published study or a fresh render."""
import argparse
import base64
import json
from pathlib import Path
from io import BytesIO
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]


def build(out,folder=None):
    if folder is None:
        folder=ROOT/'references'
        film=folder/'cushion.mp4'
        numbers=folder/'cushion-cuts.json'
    else:
        film=folder/'film.mp4'
        numbers=folder/'cuts.json'
    cuts=json.loads(numbers.read_bytes())
    if [(s['cut'],s['trim']) for s in cuts]!=[(n,q) for n in (234,346) for q in (False,True)]:
        raise ValueError('Use the paired projection data for the two cuts')
    images=[]
    with Image.open(folder/'cushion-strip.jpg') as plate:
        if plate.size!=(1280,1440):raise ValueError('Check paired frames')
        for i in range(8):
            x=i%2*640
            y=i//2*360
            buf=BytesIO()
            plate.crop((x,y,x+640,y+360)).save(buf,'JPEG',quality=95)
            images.append(base64.b64encode(buf.getvalue()).decode())
    data=dict(movie=base64.b64encode(film.read_bytes()).decode(),cuts=cuts,images=images)
    template=(ROOT/'assets/cushion.html').read_text('utf-8-sig')
    if template.count('__STUDIO_DATA__')!=1:raise ValueError('Check template')
    with out.open('x',encoding='utf8') as dst:
        dst.write(template.replace('__STUDIO_DATA__',json.dumps(data).replace('<',r'\u003c')))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path,help='New HTML file')
    parser.add_argument('--folder',type=Path,help='Optional output of cushion_finish.py')
    a=parser.parse_args()
    build(a.out,a.folder)
