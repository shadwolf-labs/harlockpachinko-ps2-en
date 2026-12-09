"""Save a TXD texture on a dark background, enlarged, with a grid every 16 px: python tools/look.py TXD N OUT [scale] [h]"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import picedit
from PIL import Image, ImageDraw
name, tex, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
sc = int(sys.argv[4]) if len(sys.argv) > 4 else 2
p = picedit.Picture(name, tex); im = p.rgba()
if len(sys.argv) > 5: im = im.crop((0, 0, im.width, int(sys.argv[5])))
bg = Image.new("RGBA", im.size, (20, 40, 20, 255)); bg.alpha_composite(im)
bg = bg.resize((bg.width * sc, bg.height * sc), Image.NEAREST)
d = ImageDraw.Draw(bg)
for x in range(0, bg.width, 16 * sc): d.line([(x, 0), (x, 3)], fill=(255, 255, 0, 255))
for y in range(0, bg.height, 16 * sc): d.line([(0, y), (3, y)], fill=(255, 255, 0, 255))
bg.convert("RGB").save(out)
