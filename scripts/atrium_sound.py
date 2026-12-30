"""Original, non-musical foley for the 624-frame cut of 门外的光.

Python 3.10+, NumPy and SciPy. Run: python scripts/atrium_sound.py soundlab
F is the 22724 source frame, N the edit frame. All frame numbers start at zero.
Audio in both door shots follows the SAME clock and room response. The middle
sounds are imagined offscreen activity. None of this is production sound.
"""
import argparse
import csv
import json
from pathlib import Path
import wave

import numpy as np
from scipy.signal import butter, oaconvolve, sosfilt

RATE, FPS, FRAMES = 48000, 24, 624
SPF = RATE // FPS
SIZE = SPF * FRAMES

# Frame, heel or soft sole (timbre only), strength, pan, basis.
# 'edge' means the visible shoe edge approaches its reflection and settles.
# 'overlap' and 'hidden' are quieter guesses, not extra measured contacts.
DOOR = [
    (9, 'soft', .48, -.44, 'hidden'), (16, 'heel', .39, -.40, 'hidden'),
    (25, 'heel', .92, -.23, 'edge'), (34, 'soft', .59, -.33, 'hidden'),
    (45, 'heel', 1.0, -.07, 'edge'), (51, 'soft', .61, -.24, 'hidden'),
    (60, 'heel', .66, -.05, 'overlap'), (68, 'soft', .53, -.18, 'overlap'),
    (78, 'heel', .80, .04, 'edge'), (86, 'soft', .71, -.09, 'edge'),
    (94, 'heel', .36, .06, 'overlap'),
    (164, 'heel', .64, .10, 'edge'), (178, 'soft', .45, .11, 'overlap'),
    (188, 'heel', .27, .15, 'overlap'), (201, 'heel', .61, .20, 'edge'),
    (211, 'soft', .48, .23, 'edge'), (225, 'heel', .37, .28, 'overlap'),
    (236, 'soft', .31, .31, 'overlap'), (246, 'heel', .25, .35, 'hidden'),
    (257, 'soft', .19, .38, 'hidden')
]
# Output frame, timbre, nominal strength, pan, location. Offscreen only.
DISTANT = [
    (124, 'soft', .21, -.26, 'yard'), (143, 'soft', .18, -.34, 'yard'),
    (161, 'soft', .13, -.39, 'yard'),
    (208, 'heel', .24, .27, 'hall'), (226, 'heel', .19, .23, 'hall'),
    (245, 'heel', .16, .20, 'hall'),
    (325, 'soft', .24, -.16, 'hall'), (346, 'soft', .18, -.11, 'hall'),
    (366, 'soft', .12, -.05, 'hall')
]


def noise(rng, length, lo, hi):
    filt = butter(3, (lo, hi), btype='bandpass', fs=RATE, output='sos')
    extra = int(2*RATE/lo)
    x = sosfilt(filt, rng.standard_normal(length + extra))[extra:]
    return x / x.std()


def shoe(rng, hard):
    # Heel, forefoot and a little uneven friction. Vary shape, not just volume.
    t = np.arange(round(.44*RATE))/RATE
    depth = rng.uniform(.89, 1.13) * (1 if hard else .8)
    landing = rng.uniform(.057, .106)
    def burst(start, decay, lo, hi, attack=.0015):
        u = np.maximum(t-start, 0)
        return noise(rng, len(t), lo*depth, hi*depth)*np.exp(-u/decay)*(-np.expm1(-u/attack))
    a = .9*burst(0, .034, 76, 193, .003) + .57*burst(0, .018, 253, 614)
    a += (.45 if hard else .21)*burst(0, .011, 950, 4200, .0005)
    a += .41*burst(landing, .027, 96, 339) + .15*burst(landing, .016, 460, 2120)
    a += .103*burst(.016, .113, 550, 2450, .022)
    for _ in range(6):
        a += rng.uniform(.03, .13)*burst(rng.uniform(.018, .135), .004, 2000, 4500, .0006)
    a *= np.minimum((t[-1]-t)/.025, 1)
    return a / np.max(np.abs(a))


def impulse(rng, rt, early_ms):
    """Unit-energy wet response. The treble tail loses energy faster."""
    t = np.arange(round(RATE * rt))/RATE
    ir = np.zeros_like(t)
    for delay, gain in zip(early_ms, (.50, -.31, .29, -.18, .12)):
        ir[round((delay + rng.uniform(-.9, .9))*RATE/1000)] += gain
    u = np.maximum(t - early_ms[1]/1000, 0)
    for lo, hi, ratio, weight in [(75, 625, 1., .8), (550, 2500, .73, .52),
                                 (2400, 5700, .42, .23)]:
        tail = noise(rng, len(t), lo, hi) * (1-np.exp(-u/.014)) * 10**(-3*u/(rt*ratio))
        ir += weight * tail/np.linalg.norm(tail)
    return ir/np.linalg.norm(ir)


def transition(n, lo, hi):
    return .5 - .5*np.cos(np.pi*np.clip((n-lo)/(hi-lo), 0, 1))


def air(rng, n):
    # Outer air leaks across both the courtyard and facade cuts. The opening
    # in the door stays audible underneath the late room sound.
    yard = transition(n, 91, 112) - transition(n, 209, 234)
    hall = transition(n, 207, 229) - transition(n, 407, 428)
    outside = transition(n, 405, 421) - transition(n, 480, 498)
    def drift(spacing):
        x = np.arange(-spacing, FRAMES+spacing, spacing)
        return np.interp(n, x, rng.uniform(.55, 1.2, len(x)))
    def stereo(lo, hi, spread):
        shared = noise(rng, SIZE, lo, hi)
        return np.column_stack([shared + spread*noise(rng, SIZE, lo, hi) for _ in range(2)])
    bed = stereo(52, 168, .41)*((.024 + .012*yard + .024*outside - .006*hall)*drift(31))[:, None]
    bed += stereo(181, 465, .72)*((.011 + .007*yard + .015*outside)*drift(17))[:, None]
    bed += stereo(495, 1470, .88)*((.0048 + .005*yard + .009*outside - .0025*hall)*drift(22))[:, None]
    # A gust passes left to right and falls away behind the cut back to the door.
    for c, peak in enumerate((447, 462)):
        bed[:, c] += .009*noise(rng, SIZE, 970, 3200)*np.exp(-.5*((n-peak)/22)**2)
    return bed*1.25


def events():
    for f, kind, gain, pan, tag in DOOR:
        if not (0 <= f < 100 or 160 <= f <= 295):
            raise ValueError('Door cue outside the selected source intervals')
        yield f if f < 100 else 488+(f-160), f, kind, gain, pan, tag, 'door'
    for n, kind, gain, pan, place in DISTANT:
        yield n, '', kind, round(gain*(1.55 if place == 'hall' else 1), 4), pan, 'offscreen', place


def render():
    rng = np.random.default_rng(22724)
    n = np.arange(SIZE)/SPF
    direct = np.zeros((SIZE, 2))
    wet = np.zeros_like(direct)
    send = {place: np.zeros(SIZE) for place in ('door', 'yard', 'hall')}
    rows = []
    for i, f, kind, gain, pan, basis, place in sorted(events()):
        x = shoe(rng, kind == 'heel') * gain
        if place != 'door':
            x = sosfilt(butter(2, 1340, fs=RATE, output='sos'), x)
        k = i*SPF
        if k < 0 or k+len(x) > SIZE or not -1 <= pan <= 1:
            raise ValueError('Check frame number, tail length or pan at N'+str(i))
        direct[k:k+len(x)] += x[:, None]*np.sqrt([1-pan, 1+pan])
        send[place][k:k+len(x)] += x
        rows.append([i, f, k, basis, place, kind, gain, pan, int(np.argmax(np.abs(x)))])
    # Match the wet/dry energy for each room over the full stereo pair. A unit-energy
    # colored response by itself can over-amplify the same band in the shoe.
    # Delays and decay are design settings, not measurements of the building.
    for place, rt, delays, level in [('door', 1.82, [15, 24, 38, 57, 78], .92),
                                     ('yard', .68, [33, 43, 58, 64, 85], .42),
                                     ('hall', 3.1, [31, 47, 70, 97, 133], 1.78)]:
        room = np.empty_like(wet)
        for c in range(2):
            response = impulse(rng, rt, delays)
            room[:, c] = oaconvolve(send[place], response)[:SIZE]
        wet += room * level * np.sqrt(2*np.sum(send[place]**2)/max(np.sum(room**2), 1e-20))
    stems = {'steps': direct, 'echo': wet, 'air': air(rng, n)}
    envelope = (transition(n, 0, 4) - transition(n, 601, 624))[:, None]
    scale = 10**(-4.5/20) / np.max(np.abs(sum(stems.values())*envelope))
    stems = {k: v*scale*envelope for k, v in stems.items()}
    return {**stems, 'mix': sum(stems.values())}, rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output', type=Path, help='New folder for the soundtrack and dry, wet and room stems')
    out = cli.parse_args().output
    out.mkdir(parents=True, exist_ok=False)
    tracks, rows = render()
    stats = dict(rate=RATE, frames=FRAMES, samples=SIZE, fps=FPS, tracks={})
    for name, x in tracks.items():
        if x.shape != (SIZE, 2) or not np.isfinite(x).all() or np.max(np.abs(x)) >= 1:
            raise ValueError('Invalid or clipped stem ' + name)
        pcm = np.rint(x*32767).astype('<i2').tobytes()
        path = out / (name+'.wav')
        with wave.open(str(path), 'wb') as file:
            file.setparams((2, 2, RATE, 0, 'NONE', 'not compressed'))
            file.writeframes(pcm)
        with wave.open(str(path), 'rb') as file:
            if file.getparams()[:4] != (2, 2, RATE, SIZE) or file.readframes(SIZE) != pcm:
                raise ValueError('Incomplete export ' + name)
        stats['tracks'][name] = dict(peak_dBFS=round(float(20*np.log10(np.max(abs(x)))), 3),
                                     rms_dBFS=round(float(10*np.log10(np.mean(x*x))), 3))
    with (out/'events.csv').open('x', newline='', encoding='utf-8-sig') as file:
        csv.writer(file).writerows([['N', 'F_22724', 'sample', 'basis', 'room', 'timbre', 'gain',
                                    'pan', 'dry_peak_offset_samples'], *rows])
    stats['cues'] = len(rows)
    stats['peak_offset_max_ms'] = round(max(row[-1] for row in rows)*1000/RATE, 3)
    result = json.dumps(stats, indent=2)
    (out/'levels.json').write_text(result+'\n', encoding='utf8')
    print(result)


if __name__ == '__main__':
    main()
