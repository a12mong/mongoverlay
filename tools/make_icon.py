"""Draws the program's icon: a price tag with a gleaming orb.   python tools/make_icon.py   (needs Pillow)"""
import pathlib

from PIL import Image, ImageDraw, ImageFilter

OUT = pathlib.Path(__file__).parents[1] / 'mongpoe2assist' / 'assets' / 'icon.ico'
S = 1024


def draw():
    im = Image.new('RGBA', (S, S))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((40, 40, S - 40, S - 40), 190, fill='#1b1712', outline='#d8b365', width=34)
    tag = [(210, 512), (400, 290), (830, 290), (830, 734), (400, 734)]
    d.polygon(tag, fill='#d8b365')
    d.line([*tag, tag[0]], fill='#fff0c0', width=22, joint='curve')
    d.ellipse((318, 470, 402, 554), fill='#1b1712')         # the hole for the string
    glow = Image.new('RGBA', (S, S))
    ImageDraw.Draw(glow).ellipse((440, 340, 784, 684), fill='#fff3c4')
    im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(18)))
    d.ellipse((462, 362, 762, 662), fill='#7a1f16', outline='#3a0d08', width=16)
    d.ellipse((505, 398, 719, 600), fill='#c8402a')
    d.ellipse((550, 420, 650, 496), fill='#ffd9b8')
    return im


if __name__ == '__main__':
    draw().save(OUT, sizes=[(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
    draw().resize((256, 256), Image.LANCZOS).save(OUT.with_suffix('.png'), optimize=True)       # for the head of the window
    print(OUT)
