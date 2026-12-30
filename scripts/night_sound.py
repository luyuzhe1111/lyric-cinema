"""Local synthetic road ambience for the night edit. No recordings, samples or music."""
import argparse
import csv
from pathlib import Path
import wave

import numpy as np
from scipy.signal import butter, sosfilt


RATE, STEP, FRAMES = 48000, 2002, 600
LENGTH = STEP * FRAMES
NAMES = ('air', 'flow', 'people', 'close')


def build(out: Path):
    """Write new 48 kHz stereo PCM16 stems, their integer sum and an event table."""
    out = Path(out)
    if out.exists():
        raise FileExistsError(out)
    rng = np.random.default_rng(917031)
    stems = {name: np.zeros((LENGTH, 2)) for name in NAMES}
    events = []

    def noise(n, a, b):
        sos = butter(2, (a, b), 'bandpass', fs=RATE, output='sos')
        x = sosfilt(sos, rng.standard_normal(n+6000))[6000:]
        return x / np.std(x)

    def place(name, text, knots, audio):
        # All knot coordinates are absolute frame boundaries. The right edge is exclusive.
        frames, levels, pans = np.asarray(knots).T
        first, stop = int(frames[0]), int(frames[-1])
        idx = np.arange(first*STEP, stop*STEP) / STEP
        amp, pan = np.interp(idx, frames, levels), np.interp(idx, frames, pans)
        x = audio(len(idx), amp / np.max(amp)) * amp
        dst = stems[name][first*STEP:stop*STEP]
        dst[:, 0] += x * np.sqrt(1-pan)
        dst[:, 1] += x * np.sqrt(1+pan)
        events.append((name, text, first, stop, first*STEP, stop*STEP,
                       ' '.join(f'{n}/{p:+.2f}' for n, _, p in knots)))

    # Common low-mid air plus independent, quieter side reflections.
    f = np.arange(LENGTH) / STEP
    profile = np.interp(f, [0,8,38,88,134,204,229,278,318,383,422,521,550,595],
                        [0,.84,.88,.83,1.24,1.28,.99,.97,1.23,1,.9,1,.93,0])
    center = .019*noise(LENGTH,67,225) + .010*noise(LENGTH,240,810)
    for ch in (0,1):
        stems['air'][:,ch] = (center + .009*noise(LENGTH,90,500)
                              + .004*noise(LENGTH,750,3400)) * profile
    events.append(('air','室外底声',0,595,0,595*STEP,'stereo'))

    def tyres(name, label, pts, rpm_band=124, speed=.10, surface=.47):
        def sound(n, amp):
            # Lower the source frequencies as the sound passes the listener.
            t = np.arange(n)/RATE
            u = (np.arange(n)-amp.argmax()) / max(n*.12, .12*RATE)
            ratio = 1.-speed*np.tanh(u)
            playback = np.cumsum(ratio)
            playback -= playback[0]
            m = int(playback[-1])+2
            low = noise(m,rpm_band*.78,rpm_band*1.25)
            low += .42*noise(m,218,470)
            hiss = noise(m,440,1900)+.41*noise(m,1950,5700)
            body = np.interp(playback,np.arange(m),low)
            rough = np.interp(playback,np.arange(m),hiss)
            wobble = 1+.075*noise(n,2,16)+.035*np.sin(2*np.pi*9.4*t)
            return (.75*body + surface*(.27+.73*amp)*rough)*wobble
        place(name,label,pts,sound)

    tyres('flow','街尾远车',[(1,0,.12),(27,.014,.07),(62,.011,-.11),(110,0,-.27)],115,.025,.23)
    tyres('flow','桥面来车声群一',[(107,0,.03),(128,.032,-.08),(150,.043,-.36),
                              (166,.029,-.48),(194,0,-.65)],126,.07,.53)
    tyres('flow','桥面来车声群二',[(140,0,.18),(177,.023,.05),(199,.038,-.18),
                              (211,.031,-.33),(224,0,-.46)],96,.08,.52)
    tyres('flow','俯视互通远声',[(204,0,-.09),(226,.017,-.08),(270,.018,.01),(302,0,.08)],103,.015,.17)
    tyres('flow','靠近来车右侧',[(279,0,.04),(296,.021,.17),(316,.040,.52),(331,0,.74)],110,.10,.55)
    tyres('flow','靠近来车左侧',[(288,0,-.04),(307,.021,-.09),(322,.031,-.25),(337,0,-.4)],132,.115,.61)
    tyres('flow','第二队车灯',[(311,0,.00),(338,.025,.18),(350,.046,.45),
                            (356,.031,.31),(366,.044,.42),(389,0,.53)],135,.09,.57)

    def step(n, amp):
        t = np.arange(n)/RATE
        thud = noise(n,106,315)*np.exp(-t/.033)
        click = .66*noise(n,1060,2950)*np.exp(-t/.012)
        sole = .31*noise(n,370,1350)*np.exp(-abs(t-.056)/.023)
        return (thud+click+sole)*np.minimum(t/.002,1)

    # Estimated landings on the far side of the pavement, not measured sync marks.
    for i, frame in enumerate([69,82,94,106,118,85,99,112]):
        pan = -.67 + (frame-69)*.004
        g = .054 if i < 5 else .035
        place('people','鞋底轻触',[(frame,g,pan),(frame+3,g,pan),(frame+5,0,pan)],step)

    def bike(n, amp):
        ticks = np.zeros(n)
        cursor = 0
        while cursor < n:
            ticks[cursor] = rng.uniform(.4,1)
            cursor += int(rng.uniform(.035,.043)*RATE)
        # One-sided decay from each freewheel tick, kept low under the tyres.
        tail = sosfilt([[1.,0.,0.,1.,-np.exp(-1./(RATE*.002)),0.]],ticks)
        return noise(n,310,950)*.55 + (.17+1.35*tail)*noise(n,2350,6400)

    place('people','单车向右',[(373,0,-.78),(384,.016,-.52),(401,.025,-.05),
                        (420,.018,.48),(441,0,.78)],bike)
    tyres('close','蓝车向左转远',[(420,0,.81),(435,.016,.72),(458,.034,.4),
                            (480,.051,.04),(501,.034,-.3),(534,.010,-.6),(548,0,-.59)],99,.081,.57)
    tyres('close','前景双轮车掠过',[(451,0,.8),(459,.024,.62),(466,.055,.02),
                              (474,.033,-.63),(489,0,-.86)],205,.16,.43)
    tyres('close','橙车掠过后渐远',[(492,0,.84),(506,.019,.69),(519,.042,.33),
                               (526,.060,.01),(537,.041,-.56),(553,.020,-.79),(579,0,-.57)],115,.14,.69)

    # Short, quiet cross-channel reflections come from the same stem as each source.
    for name in ('flow','people','close'):
        stem = stems[name]
        direct = stem.copy()
        for delay, gain in [(684,.095),(1353,.073),(2311,.04),(3660,.026)]:
            stem[delay:] += gain*direct[:-delay,::-1]

    # A common gain keeps stem relationships intact. Check headroom before conversion.
    gain = 1.65
    pcm = {k: np.rint(s*32768*gain).astype(np.int32) for k,s in stems.items()}
    pcm['mix'] = sum(pcm.values())
    if any(np.abs(v).max()>32767 for v in pcm.values()):
        raise ValueError('Reduce the master gain before export')
    out.mkdir(parents=True)
    for k, samples in pcm.items():
        with wave.open(str(out/(k+'.wav')), 'wb') as fp:
            fp.setparams((2,2,RATE,LENGTH,'NONE','not compressed'))
            fp.writeframes(samples.astype('<i2').tobytes())
    with (out/'events.csv').open('x',encoding='utf-8-sig',newline='') as stream:
        rows = csv.writer(stream)
        rows.writerow(['stem','cue','first_N','stop_N_exclusive','first_sample','stop_sample_exclusive',
                       'N/pan_left_-1_right_+1'])
        rows.writerows(sorted(events,key=lambda q:q[2]))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    build(parser.parse_args().out)
