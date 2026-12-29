"""Build a fixed sand groove from a stroke silhouette, with a history of erosion."""
import cv2
import numpy as np


def relief(alpha, seed=1925, depth=1.0, wet=None):
    rng = np.random.default_rng(seed)
    h,w = alpha.shape
    def noise(size):
        a = rng.standard_normal((max(2,h//size), max(2,w//size)),dtype=np.float32)
        return cv2.resize(a,(w,h),interpolation=cv2.INTER_CUBIC)
    def blur(z,r):
        return cv2.GaussianBlur(z,(0,0),r)
    # Negative inside, positive outside. The grain stays in sand coordinates.
    u = (alpha > .38).astype(np.uint8)
    sd = cv2.distanceTransform(1-u,2,5)-cv2.distanceTransform(u,2,5)
    sd = blur(sd,.85)-1.35 + .75*noise(8)+.48*noise(3)+.42*noise(1)
    grain = noise(1)
    wall = np.clip(.50-sd/8,0,1)
    wall = wall**2*(3-2*wall)
    ridge = np.exp(-((sd-3.3)/2.65)**2)
    z = -5.4*wall*(.97+.06*noise(9)) + 1.85*ridge*np.clip(1+.32*noise(4)+.38*grain,.1,2.4)
    z += .23*grain*wall
    z = blur(z,.78)*depth
    if wet is not None:
        from sand_light import wet_gain
        return wet_gain(z, sd<12, **wet), z
    dy, dx = np.gradient(z)
    sun = .46*dx+.89*dy
    # Low sun from upper left. Trace toward it for self-shadow on the near wall.
    shadow = np.zeros_like(z)
    for i in range(1,17):
        shadow = np.maximum(shadow,np.roll(z,(i,round(i*.52)),axis=(0,1))-z-.44*i)
    shade = np.exp(-.32*blur(shadow,1.25))
    diffuse = np.clip((.44+sun)/np.sqrt(1+dx*dx+dy*dy),0,1)/.44
    light = (.31+.69*diffuse*shade)*(1-.36*wall)
    light += .48*np.maximum(0,sun)*shade
    light += .13*grain*ridge
    light = np.where(sd<12,light.clip(.12,3.4),1)
    return light, z


def apply_sand(plate, light, removed):
    # Work only where the plate changes. Preserve the original camera texture.
    result = plate.copy()
    k = (1-removed.astype(np.float32)/255)
    take = (abs(light-1)>.002) & (k>0)
    base = plate[take].astype(np.float32)/255
    lin = np.where(base < .081, base/4.5, ((base+.099)/1.099)**(1/.45))
    lin = (lin*(1+(light[take]-1)*k[take])[:,None]).clip(0,1)
    result[take] = np.rint(np.where(lin < .018,4.5*lin,1.099*lin**.45-.099)*255).astype(np.uint8)
    return result
