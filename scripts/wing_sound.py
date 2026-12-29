"""A synthetic, nonmusical air bed for the three independent bird studies.

No animal calls or synchronous location sound. 480 frames at 24000/1001 fps.
Run with a writable directory, or call build(folder) from the picture renderer.
"""
import argparse
from pathlib import Path
import wave

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.signal import butter, sosfilt

RATE = 48000
STEP = RATE * 1001 // 24000
SIZE = 480 * STEP


def _band(rng, n, low, high):
    """Unit-RMS random band. Discard the filter's settling period."""
    pad = int(5 * RATE / low)
    sos = butter(3, [low, high], fs=RATE, btype='bandpass', output='sos')
    values = sosfilt(sos, rng.standard_normal(n + pad))[pad:]
    return values / values.std()


def _curve(points):
    # Shape-preserving interpolation avoids a swell across deliberately quiet gaps.
    frames, values = zip(*points)
    return PchipInterpolator(frames, values)(np.arange(SIZE) / STEP)


def _flutter(rng, interval, depth):
    """Irregular, smooth modulation on the indicated time scale in seconds."""
    count = int(2 * SIZE / (RATE * interval)) + 4
    knots = np.cumsum(rng.uniform(.55, 1.45, count)) * interval * RATE
    knots -= knots[1]
    gain = rng.uniform(1 - depth, 1 + depth, count)
    return PchipInterpolator(knots, gain)(np.arange(SIZE))


def _field(rng, bands):
    """Diffuse field with most low frequencies near the stereo center."""
    track = np.zeros((SIZE, 2))
    for low, high, level, width, interval, depth in bands:
        mid = _band(rng, SIZE, low, high)
        side = _band(rng, SIZE, low, high) * width
        amp = level * _flutter(rng, interval, depth) / np.sqrt(1 + width**2)
        track[:, 0] += amp * (mid + side)
        track[:, 1] += amp * (mid - side)
    return track


def _leaves(rng):
    # Swarms of short fibers ride the moving canopy. No audio events track beak motion.
    bed = _field(rng, [
        (360, 1360, .012, .46, .17, .48),
        (1040, 3840, .011, .68, .084, .59),
        (3200, 9200, .006, .79, .029, .65),
    ])
    for center, spread, pan, count in [
        (.47, .24, -.56, 43), (1.28, .34, .18, 67), (2.11, .18, .55, 57),
        (2.58, .34, -.37, 49), (3.48, .26, -.09, 51), (4.15, .34, .29, 38),
    ]:
        for _ in range(count):
            first = round(rng.normal(center, spread) * RATE)
            n = round(rng.uniform(.018, .108) * RATE)
            p = np.clip(rng.normal(pan, .18), -.9, .9)
            delay = round(abs(p) * .00045 * RATE)
            if first < 0 or first + n + delay > SIZE:
                continue
            low = rng.uniform(760, 3000)
            grain = _band(rng, n, low, low * rng.uniform(1.7, 3.6))
            t = np.arange(n) / n
            env = np.sin(np.pi * t**rng.uniform(.39, .84))**2
            grain *= env * rng.uniform(.002, .013)
            for ch, direction in enumerate((-1, 1)):
                j = first + (delay if p * direction < 0 else 0)
                bed[j:j+n, ch] += grain * np.sqrt(1 + direction * p)
    return bed * _curve([(0, .38), (13, .86), (23, .48), (34, .80), (50, 1.15),
                         (65, .53), (81, .81), (96, .40), (118, 0), (480, 0)])[:, None]


def _wind(rng):
    # The long swell starts before the cut at 96. Modulate the upper bands faster.
    wind = _field(rng, [
        (56, 158, .023, .18, 1.01, .42),
        (129, 396, .021, .34, .79, .38),
        (334, 915, .016, .50, .34, .33),
        (788, 2410, .009, .59, .23, .41),
        (2100, 5900, .003, .73, .15, .36),
    ])
    return wind * _curve([(0, .34), (57, .48), (76, .34), (113, .98), (148, 1.19),
                          (184, .70), (209, .81), (255, 1.08), (279, .96), (320, .59),
                          (388, .35), (415, .39), (463, .19), (480, .12)])[:, None]


def _distance(rng):
    # The bed widens at the transition to twilight, while the foreground wind recedes.
    horizon = _field(rng, [
        (80, 230, .014, .33, 1.24, .28),
        (190, 640, .017, .60, 1.65, .34),
        (540, 1350, .012, .73, .72, .34),
        (1090, 3300, .005, .82, .51, .36),
    ])
    return horizon * _curve([(0, .37), (82, .31), (137, .13), (201, .28),
                             (284, .18), (336, .94), (369, .77), (407, .99),
                             (458, .64), (480, .49)])[:, None]


def build(folder):
    """Write three additive stereo PCM16 stems and their sample-exact sum."""
    folder = Path(folder)
    if not folder.is_dir():
        raise NotADirectoryError(folder)
    names = ('air-wind', 'air-leaves', 'air-distance', 'air')
    files = [folder / (name + '.wav') for name in names]
    for path in files:
        if path.exists():
            raise FileExistsError(path)
    rng = np.random.default_rng(170651490)
    index = np.arange(SIZE)
    fade = np.minimum(index / (6 * STEP), (SIZE - 1 - index) / (25 * STEP))
    gain = np.sin(np.minimum(1, fade) * np.pi / 2)**2 * 32767 * 1.65
    tracks = []
    for make in (_wind, _leaves, _distance):
        pcm = np.rint(make(rng) * gain[:, None]).astype(np.int32)
        tracks.append(pcm)
    tracks.append(sum(tracks))
    if any(np.abs(t).max() > 32767 for t in tracks):
        raise ValueError('Check wind stem and mix levels')
    for path, track in zip(files, tracks):
        with path.open('xb') as stream, wave.open(stream, 'wb') as f:
            f.setnchannels(2)
            f.setsampwidth(2)
            f.setframerate(RATE)
            f.writeframes(track.astype('<i2').tobytes())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, help='Existing folder without these four WAVs')
    build(parser.parse_args().folder)
