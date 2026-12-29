"""Bundle the measured two-wave placement and the safe offset set in a standalone page."""
import argparse,base64,json
from pathlib import Path
import numpy as np
import cv2
from we_tide import S,safe,support,load_layout

def blob(arr):
    return base64.b64encode(arr.tobytes()).decode('ascii')


def package(directory,dest):
    config=json.loads((directory/'strokes.json').read_text(encoding='utf8'))
    if config!=load_layout(None):
        raise ValueError('Use a default measurement as the origin of the desk')
    with np.load(directory/'placement.npz',allow_pickle=False) as measurement:
        hits=measurement['hits']
        delta=measurement['delta']
    if hits.shape!=(3,S[1],S[0]) or delta.shape!=(2,S[1],S[0]):
        raise ValueError('Unexpected coverage or placement dimensions')
    data=dict(size=S,arrivals=blob(hits[1].astype('<u2')),layers=[])
    for j,g in enumerate(delta):
        mask=support(g).astype(np.uint8)
        x,y,w,h=cv2.boundingRect(mask)
        safe_map=safe(hits,j).astype(np.uint8)
        # Zero outside the measured ROI. Integer overlap counts rounded after correlation.
        padded=np.pad(1-safe_map,100,constant_values=1)
        scores=cv2.matchTemplate(padded,mask[y:y+h,x:x+w],cv2.TM_CCORR)
        window=np.rint(scores[y+65:y+136,x+20:x+161]).astype(np.int32)
        if window.shape!=(71,141) or window[35,80]!=0:
            raise ValueError('Invalid reference position')
        ok=(window==0).astype('uint8')
        sy,sx=np.nonzero(mask)
        index=sy*S[0]+sx
        assert ((sy>=35)&(sy<S[1]-35)&(sx>=80)&(sx<S[0]-60)).all()
        data['layers'].append(dict(index=blob(index.astype('<u4')),gain=blob(g[sy,sx].astype('<f4')),
            allowed=blob(ok),region=blob(safe_map),total=int(ok.sum())))
    template=Path(__file__).resolve().parents[1]/'assets/we-desk.html'
    with dest.open('x',encoding='utf8') as out:
        out.write(template.read_text(encoding='utf8').replace('__STUDIO_DATA__',json.dumps(data,separators=(',',':'))))
    print([layer['total'] for layer in data['layers']])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('analysis',type=Path)
    p.add_argument('dest',type=Path)
    a=p.parse_args()
    package(a.analysis,a.dest)
