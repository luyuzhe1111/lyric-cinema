"""Designed sound for the six woodland cycling shots. No recording, music or dialogue.

All controls refer to source frames. Landings are editorial choices, not evidence
of the instant of contact. Change the picture map to re-time the cues, not the pitch.
"""
from pathlib import Path
import wave

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.signal import butter, sosfilt

RATE = 48000
STEP = 2002
FRAMES = 456
SIZE = FRAMES * STEP
SOURCES = ('44337', '44346', '44330', '44332', '44343', '44328')
# source frame, cue, physical texture, relative gain, pan
CUES = (
    [(56, '推车轻响', 'chain', .37, .15)],
    [(125, '前轮过石', 'rock', .50, .43), (140, '碎石擦过', 'rock', .76, .04),
     (149, '后轮颠动', 'chain', .53, -.47)],
    [(10, '第一辆上木台', 'wood', .74, -.48), (16, '第一辆后轮', 'wood', .53, -.21),
     (47, '第二辆上木台', 'wood', .82, -.51), (53, '第二辆后轮', 'wood', .68, -.25)],
    [(63, '轮胎压木板', 'wood', .44, -.53), (78, '木台边沿', 'wood', .62, -.63),
     (104, '侧面落地拟音', 'land', .97, .27)],
    [(27, '头顶车架轻响', 'chain', .50, .09), (43, '背面落地拟音', 'land', .79, .05)],
    [(412, '远处细石', 'rock', .17, -.16)],
)


def nearest(row, f):
    """Local output index. On a tie the earlier displayed frame wins."""
    return int(np.abs(np.asarray(row, dtype=np.int64) - f).argmin())


def _validate(shots, maps):
    if len(shots) != 6 or len(maps) != 6:
        raise ValueError('Expected six Ramp shots')
    n = 0
    for src, shot, seq in zip(SOURCES, shots, maps):
        row = np.asarray(seq)
        if (str(shot['src']) != src or shot['n'] != n or row.ndim != 1 or len(row) < 2
                or len(row) != shot['count'] or row.dtype.kind not in 'iu'
                or (row[0], row[-1]) != (shot['f'], shot['last']) or np.any(row[1:] <= row[:-1])):
            raise ValueError('Check Ramp order and timing at source ' + src)
        n += len(row)
    if n != FRAMES:
        raise ValueError('Expected 456 frames')


def cue_frames(shots, maps):
    _validate(shots, maps)
    return [dict(src=src, f=f, n=int(shot['n']) + nearest(row, f), name=label)
            for src, shot, row, cues in zip(SOURCES, shots, maps, CUES)
            for f, label, *_ in cues]


def _band(rng, length, lo, hi):
    sos = butter(3, (lo, hi), btype='bandpass', fs=RATE, output='sos')
    skip = int(2 * RATE / lo)
    x = sosfilt(sos, rng.standard_normal(length + skip))[skip:]
    return x / x.std()


def _place(track, x, pos, pan):
    n = min(len(x), SIZE - pos)
    if n > 0:
        p = np.asarray(pan)[:n] if np.ndim(pan) else pan
        track[pos:pos+n, 0] += x[:n] * np.sqrt(1-p)
        track[pos:pos+n, 1] += x[:n] * np.sqrt(1+p)


def _body(rng, kind):
    # Impulsive contact, damped body and a little mechanical recovery.
    t = np.arange(int(.34*RATE))/RATE
    def tap(lo, hi, decay):
        return _band(rng, len(t), lo, hi) * np.exp(-t/decay)
    def ring(freq, decay):
        return np.sin(2*np.pi*t*freq) * np.exp(-t/decay)
    if kind == 'chain':
        sig = .058*tap(2200, 9800, .012) + .032*ring(2810, .017) + .041*tap(350, 870, .018)
        sig += np.roll(sig, 860)*.42 + np.roll(sig, 1680)*.21
    elif kind == 'wood':
        sig = (.165*ring(139, .047) + .10*ring(325, .028) + .057*ring(682, .019)
               + .087*tap(550, 3900, .008) + .060*tap(98, 285, .025))
    elif kind == 'land':
        bend = np.sin(2*np.pi*(51*t + 1.27*(1-np.exp(-t/.024))))
        sig = (.278*bend*np.exp(-t/.065) + .090*tap(69, 198, .043) + .092*tap(280, 1080, .027)
               + .066*tap(1200, 7900, .011) + .026*np.roll(tap(500, 4900, .044), 3300))
        sig += .44*np.roll(sig, 2210)
    else:
        sig = .144*tap(90, 276, .021) + .097*tap(610, 2700, .009) + .047*tap(2500, 9450, .014)
    return sig * np.minimum(t/.0007, 1) * np.minimum((t[-1]-t)/.02, 1)


# Knots are F, ground level, freewheel level, air rush and horizontal pan.
# Ground contact drops out around the jump. The rotating hub remains audible.
RIDES = (
    [(8, .16, .21, 0, .1), (56, .36, .45, 0, .24), (104, .37, .53, .1, .38)],
    [(80, .04, .02, .1, .65), (112, .34, .46, .19, .62), (140, 1, .91, .83, .13),
     (149, .82, .71, .98, -.45), (162, .29, .36, .25, -.42), (188, .06, .10, 0, .12)],
    [(3, .36, .55, .21, -.52), (10, .72, .69, .62, -.48), (23, .24, .42, .19, .24),
     (26, 0, .34, .17, .29), (37, 0, .13, .02, .41), (42, .18, .34, .31, -.5),
     (47, .88, .95, .80, -.48), (56, .31, .40, .21, .1), (60, 0, .30, .15, .22),
     (72, 0, .15, .07, .39), (79, .19, .13, .04, .42), (87, .08, .06, 0, .44)],
    [(27, .06, .05, .07, -.63), (52, .33, .27, .21, -.52), (69, .56, .54, .42, -.56),
     (81, .46, .85, .85, -.52), (88, 0, .73, 1.05, -.17), (101, 0, .51, .72, .18),
     (104, .79, .42, .43, .24), (122, .22, .18, .12, .28), (153, .03, .04, .02, .20)],
    [(0, .19, .25, 0, -.19), (12, .29, .34, .33, -.24), (15, 0, .51, .72, -.20),
     (24, 0, .80, 1.30, .06), (35, 0, .43, .40, .12), (41, 0, .24, .23, .08),
     (43, .76, .38, .18, .04), (61, .25, .28, .10, .12), (102, .05, .06, .02, .02)],
    [(340, .42, .45, .23, .31), (374, .30, .34, .18, .21),
     (412, .21, .24, .06, -.11), (451, .13, .12, .04, .09), (499, .05, .06, .03, .03)],
)


def _bike(rng, row, knots, speed, start, air, wheels):
    length = len(row)*STEP
    ticks = np.arange(length)
    controls = {STEP*nearest(row, f): levels for f, *levels in knots}
    ground, hub, wind, pan = PchipInterpolator(list(controls), list(controls.values()))(
        np.minimum(ticks, (len(row)-1)*STEP)).T
    edge = np.minimum(1, np.minimum(ticks, length-1-ticks) / (STEP*1.6))
    envelope = np.sin(edge * np.pi/2)**2
    # Air peaks near a pass, including when tires cannot touch the trail.
    rush = .022*_band(rng, length, 70, 225) + .020*_band(rng, length, 212, 830)
    rush += .009*_band(rng, length, 730, 2700)
    _place(air, wind*rush*envelope, start, pan*.72)
    # Rubber tread plus short, irregularly spaced grains of grit.
    tire = .021*_band(rng, length, 70, 316) + .024*_band(rng, length, 300, 1330)
    tire += .016*_band(rng, length, 1400, 7800)
    tire *= np.clip(1+.44*_band(rng, length, 14, 83), .12, 2.5)
    for _ in range(int(112*length/RATE)):
        k = rng.integers(0, length-1200)
        n = rng.integers(95, 1130)
        t = np.arange(n)/n
        grit = rng.standard_normal(n) * np.sin(np.pi*t**.48)**3
        tire[k:k+n] += grit * rng.uniform(.009, .049)
    # Tiny uneven hub clicks. Keep pitch independent of the editing speed.
    phase = np.cumsum(speed*(.85 + .3*hub + .04*_band(rng, length, 1, 6))/RATE)
    starts = np.flatnonzero(np.diff(np.floor(phase)))
    clicks = np.zeros(length)
    t = np.arange(288)/RATE
    impulse = (_band(rng, len(t), 2200, 9300) + .6*np.sin(2*np.pi*3660*t))*np.exp(-t/.0011)
    for idx, k in enumerate(starts):
        end = min(k+len(t), length)
        clicks[k:end] += impulse[:end-k]*rng.uniform(.014, .045)*(1.3 if idx % 5 == 0 else 1)
    _place(wheels, envelope*(ground*tire+hub*clicks), start, pan)


def build(folder, shots, maps):
    """Write additive PCM16 sound stems and a stereo mix for the selected time map."""
    _validate(shots, maps)
    files = [Path(folder)/(name+'.wav') for name in ('air', 'wheels', 'hits', 'mix')]
    for path in files:
        if path.exists():
            raise FileExistsError(path)
    rng = np.random.default_rng(44332)
    air = np.zeros((SIZE, 2))
    for lo, hi, gain, width in [(73, 265, .008, .20), (240, 1760, .005, .59), (1640, 7500, .003, .76)]:
        amp = gain*np.clip(1+.30*_band(rng, SIZE, .3, 2.4), .24, 1.8)
        mid = amp*_band(rng, SIZE, lo, hi)
        side = amp*width*_band(rng, SIZE, lo, hi)
        air += np.column_stack([mid+side, mid-side])
    hits, wheels = np.zeros_like(air), np.zeros_like(air)
    for i, (s, row) in enumerate(zip(shots, maps)):
        start = STEP*s['n']
        _bike(rng, row, RIDES[i], [17, 86, 73, 89, 82, 43][i], start, air, wheels)
        for f, _, kind, level, pan in CUES[i]:
            pos = start + nearest(row, f)*STEP
            _place(hits, level*_body(rng, kind), pos, pan)
    # Slight diffuse returns off trunks, no pre-echo.
    for bus in (hits, wheels):
        for delay, strength in [(1361, .14), (2269, .087), (3961, .046)]:
            bus[delay:] += strength*bus[:-delay, ::-1]
    t = np.arange(SIZE)
    fade = np.minimum(t/(5*STEP), (SIZE-1-t)/(21*STEP))
    gain = 32767 * 2.0 * np.sin(np.minimum(fade, 1)*np.pi/2)**2
    tracks = [np.rint(track*gain[:, None]).astype(np.int32) for track in (air, wheels, .49*hits)]
    tracks.append(sum(tracks))
    if any(np.abs(x).max() > 32767 for x in tracks):
        raise ValueError('Sound peak exceeds available headroom')
    for path, pcm in zip(files, tracks):
        with path.open('xb') as file, wave.open(file, 'wb') as out:
            out.setnchannels(2)
            out.setsampwidth(2)
            out.setframerate(RATE)
            out.writeframes(pcm.astype('<i2').tobytes())
