"""Render the local Dorian desk's two maps in sync with portrait frames 200 through 674."""
import base64
import math
from pathlib import Path
import subprocess

import cv2
import numpy as np
from playwright.sync_api import sync_playwright

from drift import Track, minute_at, START, PHOTO, FPS
from wing import cli, decode, encode, probe, save


SIZE = 1920, 1080
COUNT = PHOTO - START
LAST = 4320
CLOCK = np.s_[24:92, 1450:1880]


def clock(rgb):
    return cv2.cvtColor(rgb[CLOCK], cv2.COLOR_RGB2GRAY)


def render(a, clocks):
    with sync_playwright() as pw:
        options = dict(headless=True)
        if a.browser:
            options['executable_path'] = str(a.browser.resolve())
        browser = pw.chromium.launch(**options)
        try:
            page = browser.new_page(viewport=dict(width=1366, height=768))
            page.context.set_offline(True)
            page.goto(a.html.resolve().as_uri())
            page.wait_for_function('window.driftReady === true', timeout=15000)
            page.evaluate('document.fonts.ready.then(() => true)')
            previous = None
            for n in range(COUNT):
                minute = minute_at(START+n)
                if minute != previous:
                    url = page.evaluate("""m => {
                        if (window.driftSet(m) !== m) throw Error('Wrong map time');
                        return window.driftPng();
                    }""", minute)
                    prefix = 'data:image/png;base64,'
                    if not url.startswith(prefix):
                        raise ValueError('Expected a PNG from driftPng()')
                    binary = np.frombuffer(base64.b64decode(url[len(prefix):], validate=True), np.uint8)
                    bgr = cv2.imdecode(binary, cv2.IMREAD_COLOR)
                    if bgr is None or bgr.shape != (1440, 2560, 3):
                        raise ValueError('Expected the matching 2560 x 1440 Dorian desk')
                    rgb = cv2.cvtColor(cv2.resize(bgr, SIZE, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
                    raw = rgb.tobytes()
                    stamp = clock(rgb)
                    previous = minute
                    if minute % 720 == 0:
                        print('Map minute', minute, 'of', LAST, flush=True)
                clocks.append(stamp)
                yield raw
        finally:
            browser.close()


def expected(track, minute):
    lon, lat = track.at(minute)
    x = 662 + (lon+78.2)*138*math.cos(math.radians(27))
    y = 643 + (28-lat)*138
    return [(u*.75-.5, v*.75-.5) for u, v in ((x, y), (1898, 643))]


def marker_error(rgb, point):
    # Isolate the amber disc inside the dark border, independent of the outer ring.
    x, y = point
    l, t = round(x)-27, round(y)-27
    patch = rgb[t:t+55, l:l+55]
    mask = cv2.inRange(patch, (183, 120, 0), (255, 234, 155))
    _, labels, stats, centers = cv2.connectedComponentsWithStats(mask)
    index = labels[27, 27]
    if not index or not 95 <= stats[index, cv2.CC_STAT_AREA] <= 240:
        raise ValueError(f'Missing centre marker at {point}')
    cx, cy = centers[index]
    return math.hypot(l+cx-x, t+cy-y)


def audit(path, a, track, clocks):
    probe(path, a.ffprobe, size=SIZE, count=COUNT, fps=FPS)
    if subprocess.check_output([a.ffprobe, '-v', 'error', '-select_streams', 'a',
                                '-show_entries', 'stream=index', '-of', 'csv=p=0', str(path)]).strip():
        raise ValueError('Expected silent output')
    if len(clocks) != COUNT:
        raise ValueError('Unexpected frame count')
    vf = 'scale=in_color_matrix=bt709:in_range=tv:out_range=pc'
    frames = decode(path, a.ffmpeg, vf, 'rgb24', SIZE[0]*SIZE[1]*3)
    errors, differences, flagged = [], [], []
    for n, (buf, stamp) in enumerate(zip(frames, clocks, strict=True)):
        rgb = np.frombuffer(buf, np.uint8).reshape(SIZE[1], SIZE[0], 3)
        m = minute_at(START+n)
        errors.append([marker_error(rgb, xy) for xy in expected(track, m)])
        differences.append(float(cv2.absdiff(clock(rgb), stamp).mean()))
        if max(errors[-1]) > 1.25 or differences[-1] > 3.0:
            flagged.append(n)
    fixed, moving = np.max(errors, axis=0).tolist()
    report = dict(frames=COUNT, width=SIZE[0], height=SIZE[1], fps=FPS, duration_s=COUNT/FPS,
                  main_first=START, main_last=PHOTO-1, minutes_per_frame=10, final_minute=LAST,
                  first_final_frame=LAST//10, silent=True, max_marker_error_px=[fixed, moving],
                  max_clock_gray_mae=max(differences), flagged=flagged)
    save(a.out/'report.json', report)
    print(report)
    if flagged:
        raise ValueError('Inspect highlighted frames in report.json')


def main(a):
    if not a.html.is_file():
        raise FileNotFoundError(a.html)
    track = Track()
    if (FPS, START, COUNT) != (25, 200, 475) or any(
            minute_at(START+n) != min(LAST, 10*n) for n in range(COUNT)):
        raise ValueError('Use the matching portrait edit and map schedule')
    a.out.mkdir(parents=True, exist_ok=False)
    movie = a.out/'map.mp4'
    clocks = []
    cv2.setNumThreads(2)
    encode(movie, render(a, clocks), SIZE, None, a.ffmpeg, rgb=True, fps=FPS, count=COUNT, crf=15)
    audit(movie, a, track, clocks)


if __name__ == '__main__':
    p = cli(__doc__)
    p.add_argument('html', type=Path, help='Local index.html generated by drift.py')
    p.add_argument('out', type=Path, help='New folder for map.mp4 and report.json')
    p.add_argument('--browser', type=Path, help='Chrome executable. Defaults to Playwright Chromium.')
    main(p.parse_args())
