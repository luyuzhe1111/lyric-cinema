"""Re-light frame B26 three times and measure the same letter pixels in each image."""
import argparse
import csv
from pathlib import Path
import subprocess
import sys

WATTS = (318, 160, 80)
FRAME = 26


def render(dest):
    import bpy
    scene = bpy.context.scene
    if scene.name != 'INDEX 01 · B' or scene.render.resolution_percentage != 100:
        raise ValueError('Open the full-size B project from dial_stage.py')
    scene.frame_set(FRAME + 1)
    for watts in WATTS:
        bpy.data.objects['Strip · sweep'].data.energy = watts
        scene.render.filepath = str(dest / f'{watts}.png')
        bpy.ops.render.render(write_still=True)


def compare(master, dest):
    import cv2
    import numpy as np
    from dial_finish import image, light_reading, meta, read_file

    def letters(im):
        return cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)[249:280, 577:670]

    folder = master / 'B'
    row = meta(folder, 72)[FRAME]
    ref = letters(image(folder, 0))
    ink = ref > 160
    field = cv2.dilate((ref > 90).astype('uint8'), np.ones((5, 5), np.uint8)) == 0
    if not ink.any() or not field.any():
        raise ValueError('Check the position and the exposure of the B0 signature')
    with (dest / 'powers.csv').open('x', encoding='utf8', newline='') as f:
        w = csv.writer(f)
        w.writerow(['W', 'patch_mean', 'patch_sd', 'rim_0', 'letters', 'field', 'difference'])
        for power in WATTS:
            im = read_file(dest / f'{power}.png')
            scores, mean, sd = light_reading(im, row)
            pixels = letters(im)
            a, b = pixels[ink].mean(), pixels[field].mean()
            values = [mean, sd, scores[0], a, b, a-b]
            w.writerow([power] + [round(float(v), 3) for v in values])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('master', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--blender', default='blender')
    p.add_argument('--measure-only', action='store_true', help='Use three existing renders in out')
    a = p.parse_args()
    if not a.measure_only:
        a.out.mkdir(parents=True, exist_ok=False)
        subprocess.run([a.blender, '-b', str(a.master / 'B/dial.blend'), '-t', '7',
                        '--python-exit-code', '1', '-P', str(Path(__file__).resolve()),
                        '--', 'dial-render-power', str(a.out.resolve())], check=True)
    compare(a.master, a.out)


if __name__ == '__main__':
    if sys.argv[-3:-1] == ['--', 'dial-render-power']:
        render(Path(sys.argv[-1]))
    else:
        main()
