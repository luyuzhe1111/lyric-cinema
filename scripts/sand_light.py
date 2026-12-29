"""Art-directed low-angle light for a fixed, screen-space sand height field."""
import math
import cv2
import numpy as np


def wet_gain(z, support, *, azimuth=242, elevation=24, roughness=.24,
             sheen=.72, ambient=.4, view_elevation=41):
    # x points right, y down, z up. Angles clockwise from screen right.
    for name,val,lo,hi in (("azimuth",azimuth,0,360),("elevation",elevation,10,75),
                            ("roughness",roughness,.09,.65),("sheen",sheen,0,1.6),
                            ("ambient",ambient,.18,.85),("view_elevation",view_elevation,15,90)):
        if not lo<=val<=hi:
            raise ValueError(f"Check {name}, expected {lo} to {hi}")
    if z.ndim!=2 or z.shape!=support.shape or not np.isfinite(z).all():
        raise ValueError("Check height field")
    result=np.ones_like(z,dtype=np.float32)
    ys,xs=np.where(support)
    if not len(xs):
        return result
    # Extend well past the local shadow ray. Do not wrap opposite image edges.
    y0,y1=max(ys.min()-42,0),ys.max()+43
    x0,x1=max(xs.min()-42,0),xs.max()+43
    region=np.s_[y0:y1,x0:x1]
    h=z[region].astype(np.float32)
    def unit(az,el):
        a,b=map(math.radians,(az,el))
        return np.array([math.cos(a)*math.cos(b),math.sin(a)*math.cos(b),math.sin(b)],np.float32)
    L=unit(azimuth,elevation)
    V=unit(90,view_elevation)
    H=L+V
    H/=np.linalg.norm(H)
    def blur(a,r):
        return cv2.GaussianBlur(a,(0,0),r)
    dy,dx=np.gradient(blur(h,.50))
    norm=np.sqrt(1+dx*dx+dy*dy)
    def dot(q):
        return np.clip((q[2]-dx*q[0]-dy*q[1])/norm,0,1)
    nl,nv,nh=map(dot,(L,V,H))
    # Trace an occlusion horizon toward the assumed source in image units.
    y,x=np.indices(h.shape,dtype=np.float32)
    distance=np.hypot(L[0],L[1])
    obstruction=np.zeros_like(h)
    for i in range(1,33):
        other=cv2.remap(h,x+i*L[0]/distance,y+i*L[1]/distance,
                        cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
        np.maximum(obstruction,other-h-i*L[2]/distance,out=obstruction)
    vis=np.exp(-.46*blur(obstruction,.87))
    # A shallow, partially compacted basin. Keep the original grain in the plate.
    basin=np.clip(-h/5.4,0,1)
    form=ambient+(1-ambient)*nl*vis/L[2]
    matte=form*(1-.24*basin)
    # Normalized isotropic GGX shape D(n.h)/D(1), not a full BRDF.
    a2=roughness**2
    lobe=(a2/(1-(1-a2)*nh**2))**2
    smooth=np.clip(h/1.50,0,1)
    flank=np.clip(np.hypot(dx,dy)*2.0,0,1)
    glint=lobe*vis*np.sqrt(nl*nv)*np.maximum(smooth,flank)
    # Flat sand already reflects the sky in the photograph. No whole-plate tint.
    affected=blur(np.clip(abs(h)*2+flank,0,1),.68)
    gain=1+(matte-1)*affected+sheen*glint
    result[region]=np.where(support[region],gain.clip(.12,3.4),1)
    return result
