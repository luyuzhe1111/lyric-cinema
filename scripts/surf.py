"""Original, quiet stereo surf for the 288-frame sand study. No sampled recordings."""
from pathlib import Path
import argparse
import numpy as np
from scipy import signal
from scipy.io import wavfile
from scipy.interpolate import PchipInterpolator


def generate():
    rate = 48000
    n = 288*2002
    t = np.arange(n)/rate
    rng = np.random.default_rng(1925)
    def band(low,high):
        sos = signal.butter(3,(low,high),fs=rate,output="sos",btype="bandpass")
        z = signal.sosfilt(sos,rng.normal(size=n))
        return z/z.std()
    frames = [52,75,94,110,123,145,170,199,230,255,276,296,319,340]
    def env(y):
        return PchipInterpolator(frames,y)(52+t*24000/1001)
    swell = env([.34,.43,.53,.86,1,.87,.67,.4,.32,.46,.62,.71,.48,.28])
    spray = env([.04,.11,.33,.76,1,.94,.78,.47,.31,.19,.15,.31,.28,.1])
    wash = env([.12,.11,.11,.25,.33,.50,.69,.64,.54,.58,.50,.29,.15,.07])
    bed = band(52,220)*(.17+.52*swell) + band(185,740)*swell*.34
    shared = band(380,1800)*spray*.22
    channels = []
    for pan in (-1,1):
        rush = np.interp(t+.053*pan,t,spray)
        jitter = np.clip(1+.12*band(.7,3.5)+.065*band(4,13),.52,1.5)
        air = .09*band(95,450) + .043*band(360,1080)
        fine = rush*(.24*band(560,2300)+.115*band(1650,5400)+.043*band(5000,9600))
        retreat = wash*(.14*band(800,3000)+.075*band(3800,8200))
        channels.append(bed+shared+air+(fine+retreat)*jitter)
    mix = np.stack(channels,axis=1)
    fade = np.minimum(t/.18,(n/rate-t)/.85).clip(0,1)
    mix *= np.sin(fade[:,None]*np.pi/2)**2
    mix *= .42/abs(mix).max()
    return rate,np.rint(mix*32767).astype(np.int16)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    args = p.parse_args()
    rate,mix = generate()
    with args.output.open("xb") as file:
        wavfile.write(file,rate,mix)
