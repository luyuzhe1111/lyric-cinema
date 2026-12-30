"""Produce four original, non-musical Foley stems and place them at integer video frames."""
from pathlib import Path
import argparse
import wave

import numpy as np
from wing import save

RATE = 48000
STEP = 2002  # 48 kHz at 24000/1001
N = 810 * STEP
STEMS = ('room', 'wheel', 'hands', 'edge')
DEFAULT = dict(lead=12, tail=16, offset=0)
CUT_IN, CUT_OUT = 90, 762
MARKS = [(61, '泥团触桌'), (90, '转入轮旁'), (366, '器口显露'), (473, '靠近筒底'),
         (556, '工具带起余泥'), (663, '泥带分开'), (741, '刀退'), (746, '手退出'), (762, '片尾')]


def write(file, x):
    if not np.isfinite(x).all() or np.abs(x).max() >= 1:
        raise ValueError('Check gain before PCM conversion')
    if file.exists():
        raise FileExistsError(file)
    with wave.open(str(file), 'wb') as w:
        w.setparams((2, 2, RATE, N, 'NONE', 'NONE'))
        w.writeframes(np.rint(32768*x).clip(-32768, 32767).astype('<i2').tobytes())


def read(file):
    with wave.open(str(file), 'rb') as w:
        if w.getparams()[:4] != (2, 2, RATE, N):
            raise ValueError('Need full-length stereo 48 kHz 16-bit PCM stems')
        return np.frombuffer(w.readframes(N), '<i2').reshape(N, 2) / 32768.


def gate(length, ramp):
    if ramp*2 > length:
        raise ValueError('Short envelope')
    w = np.ones(length)
    a = np.arange(ramp) * np.pi / (2*ramp)
    w[:ramp] = np.sin(a)**2
    w[-ramp:] = np.cos(a)**2
    return w


def mix(folder, params):
    if set(params) != set(DEFAULT) or not all(type(a) is int for a in params.values()):
        raise ValueError('Use integer lead, tail and offset')
    j, l, off = (params[k] for k in ('lead', 'tail', 'offset'))
    if not (0 <= j <= 24 and 0 <= l <= 24 and -12 <= off <= 12):
        raise ValueError('Use 0–24 frames for lead and tail, ±12 for offset')
    x = read(folder/'room.wav') + read(folder/'hands.wav')
    lo, hi = (CUT_IN-j)*STEP, (CUT_OUT+l)*STEP
    x[lo:hi] += read(folder/'wheel.wav')[lo:hi] * gate(hi-lo, 6*STEP)[:, None]
    delta = off * STEP
    a, b = max(delta, 0), min(N, N+delta)
    x[a:b] += read(folder/'edge.wav')[a-delta:b-delta]
    return x


def synth(folder):
    from scipy.signal import butter, sosfilt

    rng = np.random.default_rng(9308)

    def band(n, lo, hi):
        sos = butter(2, [lo, hi], btype='bandpass', fs=RATE, output='sos')
        a = sosfilt(sos, rng.standard_normal(n+4800))[4800:]
        return a/np.std(a)

    def pan(x, pos):
        return np.column_stack((x*(1-pos)**.5, x*(1+pos)**.5))

    room = np.column_stack([band(N, 145, 1150) for _ in range(2)])*.0027
    room += pan(band(N, 65, 330)*.004 + band(N, 950, 4600)*.0013, 0)
    room *= gate(N, 15*STEP)[:, None]
    t = np.arange(N)/RATE
    # Narrow bands for the axle and a rough broad band for the rotating table.
    shaft = band(N, 76, 94)*.018 + band(N, 171, 181)*.008 + band(N, 340, 570)*.003
    phase = 2*np.pi*np.cumsum(1.27+.09*np.sin(t*1.27)+.06*np.sin(t*3))/RATE
    turn = pan((shaft + .006*band(N, 490, 2000))*(.92+.14*np.cos(phase)), -.05)
    turn *= np.interp(t*RATE/STEP, [0, 86, 90, 162, 260, 378, 462, 570, 666, 762, 810],
                      [.54, .93, .72, .94, .88, .61, .90, .72, .62, .63, .62])[:, None]
    hands, edge = np.zeros_like(turn), np.zeros_like(turn)

    def brush(stem, start, stop, amp, low, high, pos, width=.09):
        a, b = round(STEP*start), round(STEP*stop)
        n = b-a
        grain = band(n, low, high) + .32*band(n, high, min(15000, high*2))
        rub = np.clip(1+band(n, 5, 33)*.29, .1, 2.)*(1+.18*np.sin(phase[a:b]))
        env = gate(n, min(round(width*RATE), n//3))
        stem[a:b] += pan(grain*rub*amp*env, pos)

    def bump(start, amp, pos, base, seconds):
        a = round(STEP*start)
        n = int(seconds*RATE)
        u = np.arange(n)/RATE
        v = np.sin(2*np.pi*base*(u+.006*(1-np.exp(-u/.014))))
        x = (v+.39*band(n, 91, 530))*np.exp(-6*u/seconds)
        x += .34*band(n, 550, 3900)*np.exp(-25*u/seconds)
        hands[a:a+n] += pan(amp*x*gate(n, 66), pos)

    brush(hands, 0, 13, .024, 190, 1450, -.10)
    brush(hands, 13, 39, .038, 124, 1050, -.13)
    brush(hands, 41, 57, .018, 240, 2300, -.08)
    bump(22, .091, -.06, 89, .23)
    bump(61, .212, -.12, 75, .40)
    brush(hands, 66, 73, .012, 730, 2500, -.07)
    brush(hands, 96, 119, .011, 210, 1440, -.12)
    brush(hands, 119, 143, .017, 480, 3150, -.26)
    brush(hands, 148, 163, .013, 180, 920, -.1)
    # Slurry and palm friction. Positions are editorial cues, not source audio.
    for a,b,g,p in [(162,255,.025,-.09),(258,364,.022,.09),(378,462,.013,.13)]:
        brush(hands, a, b, g, 230, 1040, p)
        brush(hands, a, b, g*.44, 1800, 4600, p)
        for f in np.arange(a+6, b-5, 8):
            u = f+rng.uniform(-3,3)
            brush(hands, u, u+2.7, g*.7, 680, 2900, p, .018)
    brush(hands, 361, 370, .021, 1300, 3700, .03)
    brush(hands, 739, 748, .012, 380, 1500, .14)
    for a,b,p,g,f in [(473,556,-.14,.029,1720), (570,663,.18,.028,2750),
                       (666,741,.06,.025,3660)]:
        brush(edge, a, b, g, 690, f, p, .026)
        brush(edge, a, b, g*.53, 190, 640, p, .03)
        for u in np.arange(a+3,b-2,3.6):
            brush(edge, u, u+1.8, g*rng.uniform(.18,.63), 1800, f+1900, p, .009)
    for stem in (hands, edge):
        # Short early reflections are kept on the same stem as their cause.
        dry = stem.copy()
        for delay, gain in [(431,.11),(877,.08),(1550,.04),(2330,.019)]:
            stem[delay:] += gain*dry[:-delay, ::-1]
    folder.mkdir(parents=True)
    for stem, data in zip(STEMS, [room,turn,hands,edge]):
        write(folder/(stem+'.wav'), data*1.43)
    save(folder/'settings.json', DEFAULT)
    write(folder/'mix.wav', mix(folder, DEFAULT))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out', type=Path)
    args = p.parse_args()
    synth(args.out)
