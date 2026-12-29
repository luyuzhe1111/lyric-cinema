"""Show four starts of the teaching edit together, holding the first images for 36 frames."""
import argparse
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont

from slice import FPS, LENGTH, load, probe

WIDTH, HEIGHT = 1440, 1080
W, H = 656, 369
PAPER, INK, RED, GREEN, RULE = '#faf4e6', '#2d281f', '#b7321b', '#22563f', '#d8c9ae'
PRESETS = [('整盘', 0), ('伸手', 48), ('提起', 80), ('缺口', 104)]
HOLD, RUN = 36, 144


def build(a):
    q = load()
    probe(a.master, LENGTH, a.ffprobe)
    if a.out.exists():
        raise FileExistsError(a.out)
    def font(size, weight, path=a.font):
        f = ImageFont.truetype(str(path), size)
        try:
            axes = f.get_variation_axes()
        except (OSError, AttributeError):
            axes = []
        if len(axes) == 1 and axes[0]['minimum'] <= weight <= axes[0]['maximum']:
            f.set_variation_by_axes([weight])
        return f
    title = font(55, 780, a.serif or a.font)
    small, medium, bold = font(23, 520), font(26, 630), font(31, 750)
    # Preserve BT.709 matrices at both conversion steps. Limit decoding to one master.
    filt = f'scale={W}:{H}:flags=lanczos:in_color_matrix=bt709:in_range=tv:out_range=pc'
    source = [a.ffmpeg, '-v', 'error', '-nostdin', '-i', str(a.master), '-an',
              '-vf', filt, '-pix_fmt', 'rgb24', '-f', 'rawvideo', 'pipe:1']
    keep = {(q['serve'] + f + n) % LENGTH for _, f in PRESETS for n in range(RUN)}
    frames = {}
    with subprocess.Popen(source, stdout=subprocess.PIPE) as pipe:
        for i in range(LENGTH):
            buf = pipe.stdout.read(W * H * 3)
            if len(buf) != W * H * 3:
                raise ValueError('Truncated video')
            if i in keep:
                frames[i] = Image.frombytes('RGB', (W, H), buf)
        if pipe.stdout.read(1) or pipe.wait():
            raise ValueError('Unexpected frame count or decoder failure')
    base = Image.new('RGB', (WIDTH, HEIGHT), PAPER)
    d = ImageDraw.Draw(base)
    def label(x, y, s, face, color=INK, anchor='lm'):
        d.text((x, y), s, fill=color, font=face, anchor=anchor)
    for x in range(0, WIDTH, 36):
        d.rectangle((x, 0, x+17, 12), fill=RED)
    label(48, 69, '少了一角', title, RED)
    label(326, 74, '同一盘披萨，四种开头', bold, GREEN)
    d.line((48, 119, 1392, 119), INK, 2)
    cards = []
    for i, (name, f) in enumerate(PRESETS):
        x, y = 48 + 688 * (i % 2), 185 + 449 * (i // 2)
        cut = LENGTH - q['serve'] - f
        label(x, y-34, name, bold)
        label(x+88, y-32, 'F' + str(f), medium, RED)
        label(x+W, y-33, '切回面团  %.2f 秒' % (cut/float(FPS)), small, GREEN, 'rm')
        d.rectangle((x, y+H+7, x+W-1, y+H+12), fill=RULE)
        cards.append((x, y, cut))
    label(48, 1045, '红线标出切回面团的时刻，绿条表示播放进度。', small)
    label(1392, 1045, 'Mixkit   /   42487     42473     42474     42475', small, GREEN, 'rm')
    target = [a.ffmpeg, '-v', 'error', '-nostdin', '-n', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
              '-s', f'{WIDTH}x{HEIGHT}', '-r', str(FPS), '-i', 'pipe:0', '-an',
              '-vf', 'scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p',
              '-colorspace', 'bt709', '-color_trc', 'bt709', '-color_primaries', 'bt709',
              '-c:v', 'libx264', '-threads', '5', '-crf', '16', '-preset', 'fast',
              '-movflags', '+faststart', str(a.out)]
    with subprocess.Popen(target, stdin=subprocess.PIPE) as encoder:
        try:
            for n in range(-HOLD, RUN):
                im = base.copy()
                d = ImageDraw.Draw(im)
                caption = '起始静帧' if n < 0 else f'同步播放     {n / float(FPS):.2f} 秒'
                label(1392, 73, caption, medium, RED if n < 0 else GREEN, 'rm')
                for x, y, cut in cards:
                    im.paste(frames[(max(0, n) - cut) % LENGTH], (x, y))
                    tick = x + round(W * cut / RUN)
                    line = y + H + 7
                    if n > 0:
                        d.rectangle((x, line, x+round(n*W/RUN)-1, line+5), fill=GREEN)
                    d.rectangle((tick-2, line-5, tick+2, line+10), fill=RED)
                encoder.stdin.write(im.tobytes())
        finally:
            encoder.stdin.close()
        if encoder.wait():
            raise ValueError('Encode failed')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('master', type=Path, help='Chronological A.mp4')
    p.add_argument('out', type=Path, help='New silent MP4')
    p.add_argument('--font', required=True, help='Chinese sans font such as NotoSansSC-VF.ttf')
    p.add_argument('--serif', help='Optional Chinese title font')
    p.add_argument('--ffmpeg', default='ffmpeg')
    p.add_argument('--ffprobe', default='ffprobe')
    build(p.parse_args())
