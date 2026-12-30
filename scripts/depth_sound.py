"""Original, non-musical stereo water and bubble foley for 光从哪边来.

python -B scripts/depth_sound.py soundlab
Requires NumPy and SciPy. All pictures are silent. This renders no field
recordings, animal calls, music or measured acoustics. The two observed
points mark where bright bubbles appear, not measured breath timings.
Use mix.wav OR the four stems at unity gain from N0. Frame numbers start at 0.
"""
import argparse
import csv
import json
from pathlib import Path
import wave

import numpy as np
from scipy.signal import butter, sosfilt

RATE, FPS, FRAMES = 48000, 30, 690
SPF = RATE // FPS
TOTAL = FRAMES * SPF
BUS = ('current', 'distant', 'close', 'surface')


def ramp(x, start, end):
    u = np.clip((x - start)/(end - start), 0, 1)
    return u*u*(3 - 2*u)


def band(rng, length, low, high):
    # Prime the filter so that the first few milliseconds aren't a transient.
    sos = butter(3, (low, high), fs=RATE, btype='bandpass', output='sos')
    lead = int(RATE * 3 / low)
    y = sosfilt(sos, rng.standard_normal(length + lead))[lead:]
    return y / np.std(y)


def wander(rng, length, changes):
    n = np.arange(length) * (changes / RATE)
    i = n.astype(int)
    values = rng.uniform(-1, 1, i[-1]+2)
    return values[i] + (values[i+1]-values[i])*ramp(n-i, 0, 1)


def pan(x, where):
    angle = (np.asarray(where)+1)*(np.pi/4)
    return x[:, None] * np.stack((np.cos(angle), np.sin(angle)), axis=-1)


def field(rng, length, bands):
    """Shared lower layer and independent ripples. Keep the centre in mono."""
    out = np.zeros((length, 2))
    for low, high, gain, width, rate in bands:
        common = band(rng, length, low, high)
        drift = gain * (1 + .41*wander(rng, length, rate))
        for channel in (0, 1):
            x = np.sqrt(1-width**2)*common + width*band(rng, length, low, high)
            out[:,channel] += drift * x * (1 + .22*wander(rng, length, rate*2.8))
    return out


def bubbles(rng, length, count, style, start_pan, end_pan):
    """A cloud of short, irregularly damped pressure transients plus spray."""
    far = style == 'distant'
    surface = style == 'surface'
    u = np.arange(length) / (length-1)
    rate = 14 if far else 24
    flow = .82 + .34*wander(rng, length, rate) + .20*wander(rng, length, rate*3)
    line = start_pan + u*(end_pan-start_pan)
    spray = (.68*band(rng,length,138,482) + .34*band(rng,length,398,1510)
             + (.14 if far else .29)*band(rng,length,1150,3800))
    out = pan(.22*spray*flow, line)
    # One leading irregular puff defines the cue. Remaining bubbles vary in
    # frequency, onset, radius proxy, decay and lateral position.
    for j in range(count):
        i = int(rng.integers(0,length)) if j else 0
        fine = rng.random() < (.8 if surface else .64) if j else False
        lo,hi = (850,3950) if fine else (115,730)
        freq = np.exp(rng.uniform(np.log(lo),np.log(hi)))
        tau = rng.uniform(3.2,7.2)/freq
        n = min(length-i, int(RATE*4.8*tau))
        t = np.arange(n)/RATE
        angular = 2*np.pi*freq*t*(1 + rng.uniform(-.19,.65)*t/(tau+t))
        envelope = (1-np.exp(-t/(.095*tau)))*np.exp(-t/tau)
        transient = envelope*(np.sin(angular) + .11*rng.standard_normal(n))
        level = rng.uniform(.23,1.) * (.37 if fine else .92) if j else 1.25
        side = np.clip(line[i] + rng.normal(0, .18 if far else .29), -.9, .9)
        out[i:i+n] += pan(level*transient*flow[i],side)
    cutoff = 1580 if far else 5100 if surface else 3960
    out = sosfilt(butter(3, (71,cutoff), fs=RATE, btype='bandpass', output='sos'),out,axis=0)
    return np.tanh(out*.92)


def render():
    # Separate random streams allow revising one layer without moving the others.
    currents, distant, close, surface = [np.random.default_rng(s) for s in (818,772,374,106)]
    tracks = {name: np.zeros((TOTAL,2)) for name in BUS}
    events = []

    def add(bus, name, first, end, x, basis, source='', source_f=''):
        if not 0 <= first < end <= FRAMES or x.shape != ((end-first)*SPF, 2):
            raise ValueError('Check cue '+name)
        tracks[bus][first*SPF:end*SPF] += x
        events.append([first,end,first*SPF,bus,name,basis,source,source_f])

    # Wide, continuous undercurrent. Recede slightly under the close bubbles.
    n = np.arange(TOTAL)/SPF
    level = np.interp(n,[0,52,117,214,276,369,393,453,488,559,611,690],
                        [.94,.87,1.,.93,.78,.90,.60,.62,.80,.95,.73,.60])
    bed = field(currents,TOTAL,[(48,165,.064,.21,1.28),(124,330,.039,.38,2.4),
                                (298,940,.013,.61,4.5),(840,1930,.004,.73,6.1)])
    add('current','underwater',0,690,bed*(.74*level[:,None]),'designed bed')

    # Slow changes in the water. These are not voices or animal sounds.
    for name,first,end,a,b,gain in [
        ('cross_current',90,217,-.60,.58,.059),
        ('near_sand',250,369,.35,-.41,.037),
        ('upward_wash',454,571,-.46,.35,.054),
    ]:
        length = (end-first)*SPF
        u = np.arange(length)/(length-1)
        x = (.83*band(currents,length,88,285) + .34*band(currents,length,271,760)
             + .17*band(currents,length,807,1720))
        x *= gain*np.sin(np.pi*u)**2*(1+.34*wander(currents,length,6.3))
        add('current',name,first,end,pan(x,a+(b-a)*u),'designed perspective')

    # N0 already contains a cloud. N44 shows a large bubble high in frame.
    # By N84 the smaller ones partly obscure the diver. Carry their tail
    # beyond N105. Other releases are suggestions, not action timestamps.
    def cloud(bus, rng, name, first, end, keys, a, b, count, basis, src, frame):
        length = (end-first)*SPF
        k,v = zip(*keys)
        frames = first + np.arange(length)/SPF
        gain = np.interp(frames,k,v)
        gain *= ramp(frames,first,first+.11) * (1-ramp(frames,end-1,end))
        x = bubbles(rng,length,count,bus,a,b)
        add(bus,name,first,end,x*gain[:,None],basis,src,frame)

    cloud('distant',distant,'overhead',0,117,
          [(0,.119),(12,.20),(30,.13),(44,.24),(52,.155),(79,.257),
           (92,.23),(104,.158),(117,0)],.06,.24,1220,
          'already visible at cut','4116',26)

    # F35 on the viewer's right of the regulator, F80 below its other edge.
    # The second visible release might be part of the same exhalation.
    cloud('close',close,'mask_right',386,442,
          [(386,.25),(390,.388),(402,.55),(412,.42),(422,.273),(431,.087),(442,0)],
          .17,.41,974,'visible bubble','4092',35)
    cloud('close',close,'mask_lower',431,480,
          [(431,.18),(435,.28),(442,.446),(453,.35),(462,.47),(469,.19),(480,0)],
          .08,.48,836,'visible bubble','4092',80)

    # A pre-lap into the last cut. Stay below the surface to the very end.
    local_n = n[549*SPF:]
    x = field(surface,len(local_n),[(136,570,.060,.48,2.4),(560,1620,.027,.7,4.9),
                                    (1650,4170,.009,.73,7.8)])
    env = np.interp(local_n,[549,563,582,602,639,675,690],[0,.11,.73,1,.58,.85,.5])
    add('surface','ripple_bed',549,690,x*env[:,None],'designed transition')
    cloud('surface',surface,'refraction',573,677,
          [(573,0),(598,.097),(617,.032),(642,.085),(660,.064),(677,0)],
          .68,-.28,298,'designed texture','','')

    fade = (ramp(n,0,4)*(1-ramp(n,662,689.95)))[:,None]
    scale = 10**(-6/20)/np.max(np.abs(sum(tracks.values())*fade))
    return {name: x*fade*scale for name,x in tracks.items()},sorted(events)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder', type=Path, help='New output directory')
    out = cli.parse_args().folder
    out.mkdir(exist_ok=False,parents=True)
    tracks,events = render()
    tracks['mix'] = sum(tracks.values())
    if (np.any(tracks['close'][:386*SPF]) or np.any(tracks['close'][480*SPF:])
            or not np.any(tracks['close'][386*SPF:387*SPF])
            or np.any(tracks['distant'][117*SPF:]) or np.any(tracks['surface'][:549*SPF])):
        raise ValueError('Check timing or stem leakage')
    report = dict(rate=RATE,fps=FPS,frames=FRAMES,samples=TOTAL,samples_per_frame=SPF,
                  events=len(events),tracks={})
    reference = np.zeros((TOTAL,2),dtype=np.int32)
    for name,x in tracks.items():
        if x.shape!=(TOTAL,2) or not np.isfinite(x).all() or np.max(np.abs(x))>=1:
            raise ValueError('Check signal or clipping in '+name)
        pcm = np.rint(x*32767).astype('<i2')
        file = out/(name+'.wav')
        with wave.open(str(file),'wb') as f:
            f.setparams((2,2,RATE,0,'NONE','not compressed'))
            f.writeframes(pcm.tobytes())
        with wave.open(str(file),'rb') as f:
            if f.getparams()[:4]!=(2,2,RATE,TOTAL) or f.readframes(TOTAL)!=pcm.tobytes():
                raise ValueError('Readback failed for '+name)
        report['tracks'][name] = dict(peak_dBFS=round(float(20*np.log10(np.max(np.abs(x)))),3),
                                      rms_dBFS=round(float(10*np.log10(np.mean(x*x))),3))
        if name in BUS:
            reference+=pcm
        else:
            diff = int(np.max(np.abs(reference-pcm)))
            if diff>2:
                raise ValueError('Stem sum mismatch')
            report['sum_error_lsb']=diff
    with (out/'events.csv').open('x',encoding='utf-8-sig',newline='') as f:
        csv.writer(f).writerows([['N_first','N_end_exclusive','sample','bus','event',
                                  'basis','source','source_F'],*events])
    summary = json.dumps(report,indent=2)
    (out/'levels.json').write_text(summary+'\n',encoding='utf8')
    print(summary)


if __name__=='__main__':
    main()
