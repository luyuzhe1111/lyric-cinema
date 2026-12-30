"""Build the 12-second non-musical soundtrack for 借一点光. Python 3.10+, NumPy, SciPy.

Run python -B scripts/paper_sound.py folder. Use the four stems at unity starting
at zero, OR the stereo mix. All gestures are invented foley, including the flight
path in stereo. No field recording, measured acoustics or musical samples.
"""
import argparse
import csv
import json
from pathlib import Path
import wave

import numpy as np
from scipy.signal import butter, sosfilt

RATE, FPS, FRAMES = 48000, 24, 288
SPF = RATE // FPS
SIZE = SPF * FRAMES


def noise(rng, length, low, high):
    """Broad spectrum friction. Roll the filter for a few cycles before use."""
    filt = butter(3, (low, high), btype='bandpass', fs=RATE, output='sos')
    roll = int(4 * RATE / low)
    y = sosfilt(filt, rng.standard_normal(length + roll))[roll:]
    return y / np.std(y)


def fade(x, start, stop):
    u = np.clip((x - start) / (stop - start), 0, 1)
    return u*u*(3 - 2*u)


def spread(x, pan):
    """Constant-power mono placement, -1 left, +1 right."""
    angle = (np.asarray(pan) + 1) * np.pi/4
    return x[:, None] * np.stack((np.cos(angle), np.sin(angle)), axis=-1)


def night(rng):
    n = np.arange(SIZE) / SPF
    f = lambda start, end: fade(n, start, end)
    # Breathe through cuts at 72 and 192. Thin the background as the nose
    # approaches, keep air moving through the 12 held picture frames.
    room = 1 - .28*(f(63, 81)-f(186, 208)) - .32*(f(119, 136)-f(147, 160))
    air = np.zeros((SIZE, 2))
    for lo, hi, gain, drift in [(87,306,.067,1.4), (315,950,.032,2.7), (1100,4500,.009,5.0)]:
        common = noise(rng, SIZE, lo, hi)
        for channel in range(2):
            swell = 1 + .21 * np.tanh(noise(rng, SIZE, .6, drift))
            wavelet = .72*common + .69*noise(rng, SIZE, lo, hi)
            air[:,channel] += gain * swell * wavelet
    # Broken insect textures heard in the distance, partly obscured by leaves.
    for start, pan in [(5,-.5),(29,.66),(53,-.61),(99,-.4),(173,.64),(193,-.31),(259,.52)]:
        width = int(rng.uniform(.33,.76)*RATE)
        t = np.arange(width)/RATE
        rough = noise(rng, width, 3050, 3890)
        pulse = .08 + .92*np.sin(np.cumsum(rng.uniform(20,27)*np.pi/RATE *
                                                (1 + .05*noise(rng,width,4,18))))**6
        cut = .012*rough*pulse*np.sin(np.pi*t/t[-1])**2
        air[start*SPF:start*SPF+width] += spread(cut, pan)
    # Two short swells sweep across the canopy, well below the paper hits.
    for start,end,left,right in [(7,53,.6,-.3),(186,224,-.8,.6)]:
        length = (end-start)*SPF
        t = np.linspace(0,1,length)
        x = .028*noise(rng,length,170,650)+.008*noise(rng,length,890,2560)
        x *= np.sin(np.pi*t)**2*(1+.27*np.tanh(noise(rng,length,4,13)))
        air[start*SPF:end*SPF] += spread(x,left+(right-left)*t)
    return air * room[:,None]


def paper(rng, length, kind):
    """Stiff fibres crease quickly. The softer touch has a short, padded body."""
    t = np.arange(length)/RATE
    touch = kind == 'nose'
    body = noise(rng, length, 130 if touch else 380, 390 if touch else 1020)
    rub = noise(rng, length, 810, 2350)
    grain = noise(rng, length, 1900, 6300)
    snap = np.zeros(length)
    for _ in range(20):
        p = int(rng.uniform(0,length*.67))
        snap[p] = rng.uniform(.2,1)
    snap = sosfilt([[1,0,0,1,-.992,0]], snap)
    if touch:
        x = (body*.85 + .21*rub + .055*grain)*fade(t,0,.0035)*np.exp(-t/.021)
        x += .09*rub*fade(t,.016,.030)*np.exp(-t/.066)
    else:
        x = (.43*body + .52*rub + .29*grain*(.45+2*snap))
        x *= fade(t,0,.003)*np.exp(-t/(.030 if kind == 'ear' else .017))
        x += .17*grain*fade(t,.018,.048)*np.exp(-t/.071)
    x *= 1-fade(t,.67*t[-1],t[-1])
    return x / np.max(np.abs(x))


def flutter(rng, length, speed):
    """Irregular wing strokes and softer return strokes through moving air."""
    rate = speed*(1 + .12*np.tanh(noise(rng,length,1.9,8)))
    cycle = np.cumsum(rate)/RATE
    pulse = .15 + np.maximum(0,np.cos(2*np.pi*cycle))**3
    pulse += .41*np.maximum(0,np.cos(2*np.pi*(cycle+.42)))**4
    pressure = .62*noise(rng,length,220,580) + .47*noise(rng,length,740,1810)
    brush = .19*noise(rng,length,2080,5200)
    return pulse * (pressure+brush) * (.87+.18*np.tanh(noise(rng,length,3,13)))


def render():
    night_rng, paper_rng, wings_rng, swarm_rng = [np.random.default_rng(i) for i in (179,49,77,518)]
    buses = dict(night=night(night_rng), paper=np.zeros((SIZE,2)),
                 wings=np.zeros((SIZE,2)), swarm=np.zeros((SIZE,2)))
    events = []

    def cue(name, kind, first, end, samples, pan):
        if not 0 <= first < end <= FRAMES or len(samples) != (end-first)*SPF:
            raise ValueError('Check half-open bounds for '+kind)
        data = spread(samples, pan)
        buses[name][first*SPF:end*SPF] += data
        peak = int(np.argmax(abs(data).max(axis=1)))
        p = np.atleast_1d(pan)
        events.append([first,end,first*SPF,name,kind,round(float(p[0]),3),round(float(p[-1]),3),
                       peak,round(1000*peak/RATE,3)])

    gestures = [
        (36,41,'ear',1.25,-.44), (40,44,'ear_return',.48,-.41),
        (128,132,'nose',2.27,.09), (132,136,'close_eye',.46,-.13),
        (148,152,'open_eye',.51,-.12), (160,165,'release',.57,.10),
    ]
    for first,end,kind,gain,pan in gestures:
        cue('paper',kind,first,end,paper(paper_rng, (end-first)*SPF,kind)*gain,pan)

    # Movement between the keys is an audio suggestion. No wing strikes at rest.
    passes = [
        ('approach',27,[(10,.92,0),(28,.73,.17),(43,.55,.22),(66,.27,.39),
                        (77,.4,.49),(88,.62,.36),(98,.54,.3),(111,.27,.55),
                        (122,.12,.39),(127,.09,.31),(128,.09,0)]),
        ('takeoff',35,[(160,.10,0),(161,.11,.63),(171,.37,.41),(182,.59,.30),
                       (194,.62,.15),(209,.76,0)]),
    ]
    for kind,rate,keys in passes:
        where,azimuth,level = zip(*keys)
        first,end = where[0],where[-1]
        x = np.arange(first*SPF,end*SPF)/SPF
        gain = np.interp(x,where,level)
        gain *= fade(x,first,first+.22)*(1-fade(x,end-.4,end))
        cue('wings',kind, first,end,flutter(wings_rng,len(x),rate)*gain,np.interp(x,where,azimuth))

    # A few offset passes suggest a group without sonifying every point of light.
    starts = [204,209,215,218,223,227,232,235,238,242,246,250,256,261]
    for i,first in enumerate(starts):
        end = min(280, first + int(swarm_rng.integers(18,40)))
        length = (end-first)*SPF
        f = np.linspace(0,1,length)
        envelope = fade(f,0,.32)*(1-fade(f,.33,1))
        shade = swarm_rng.uniform(.135,.295)
        pan0 = swarm_rng.uniform(-.7,.7)
        pan1 = np.clip(pan0 + swarm_rng.uniform(-.36,.36),-.85,.85)
        sound = flutter(swarm_rng,length,swarm_rng.uniform(18,39))
        cue('swarm',f'pass_{i+1:02}',first,end,sound*shade*envelope,pan0+(pan1-pan0)*f)
    n = np.arange(SIZE)/SPF
    envelope = (fade(n,0,6)*(1-fade(n,271,287.95)))[:,None]
    scale = 10**(-4.5/20) / np.max(np.abs(sum(buses.values())*envelope))
    tracks = {k: v*scale*envelope for k,v in buses.items()}
    return tracks,sorted(events)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,help='A new output directory')
    out = parser.parse_args().folder
    out.mkdir(parents=True,exist_ok=False)
    tracks,events = render()
    tracks['mix'] = sum(tracks.values())
    summary = dict(rate=RATE, fps=FPS, frames=FRAMES, samples=SIZE, samples_per_frame=SPF,
                   tracks={}, cues=len(events))
    pcm_sum = np.zeros((SIZE,2),np.int32)
    for name,data in tracks.items():
        if data.shape != (SIZE,2) or not np.isfinite(data).all() or np.max(np.abs(data)) >= 1:
            raise ValueError('Invalid or clipped track '+name)
        pcm = np.rint(data*32767).astype('<i2')
        path = out / (name+'.wav')
        with wave.open(str(path),'wb') as w:
            w.setparams((2,2,RATE,0,'NONE','not compressed'))
            w.writeframes(pcm.tobytes())
        with wave.open(str(path),'rb') as w:
            if w.getparams()[:4] != (2,2,RATE,SIZE) or w.readframes(SIZE) != pcm.tobytes():
                raise ValueError('Incomplete WAV '+name)
        summary['tracks'][name] = dict(peak_dBFS=round(float(20*np.log10(np.max(abs(data)))),3),
                                       rms_dBFS=round(float(10*np.log10(np.mean(data**2))),3))
        if name != 'mix':
            pcm_sum += pcm
        else:
            error = int(abs(pcm_sum-pcm).max())
            if error > 2:
                raise ValueError('Stem sum mismatch')
            summary['sum_error_lsb'] = error
    pause = slice(136*SPF,148*SPF)
    if (np.any(tracks['wings'][128*SPF:160*SPF])
            or not np.array_equal(tracks['mix'][pause],tracks['night'][pause])
            or not np.any(tracks['night'][pause])):
        raise ValueError('Check the quiet hold at N136–147')
    with (out/'events.csv').open('x', encoding='utf-8-sig', newline='') as f:
        csv.writer(f).writerows([['N_first','N_end_exclusive','sample','bus','event','pan_start',
                                  'pan_end','peak_offset_samples','peak_offset_ms'],*events])
    result = json.dumps(summary,indent=2)
    (out/'levels.json').write_text(result+'\n',encoding='utf8')
    print(result)


if __name__ == '__main__':
    main()
