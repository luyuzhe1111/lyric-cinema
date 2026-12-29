"""Build a self-contained, silent frame comparison from the finished montage, not the stock clips."""
from pathlib import Path
import argparse
import base64
import json
import cv2


def build(src,out):
    plan=json.loads(Path(__file__).resolve().parents[1].joinpath('references/relay.json').read_text('utf8'))
    def jpeg(im):
        ok,buf=cv2.imencode('.jpg',im,[cv2.IMWRITE_JPEG_QUALITY,88])
        if not ok:raise ValueError("JPEG failure")
        return 'data:image/jpeg;base64,'+base64.b64encode(buf).decode('ascii')
    frames={}
    cap=cv2.VideoCapture(str(src))
    if abs(cap.get(cv2.CAP_PROP_FPS)-24000/1001)>.0001:
        raise ValueError("Use the 24000/1001 master")
    for n in range(408):
        ok,img=cap.read()
        if not ok or img.shape[:2]!=(720,1280):
            raise ValueError("Use the 1280x720 master")
        if 98<=n<=143 or any(c-12<=n<c+12 for c in [57,181,212,282]):
            frames[n]=jpeg(cv2.resize(img,(960,540),interpolation=cv2.INTER_AREA))
    if cap.read()[0]:raise ValueError("Expected 408 frames")
    cap.release()
    data=json.dumps(dict(frames=frames,shots=plan['shots']),separators=(',',':'))
    template=Path(__file__).resolve().parents[1].joinpath('assets/relay-lab.html').read_text('utf8')
    with out.open('x',encoding='utf8') as f:f.write(template.replace('__STUDIO_DATA__',data))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('master',type=Path)
    p.add_argument('page',type=Path)
    args=p.parse_args()
    build(args.master,args.page)
