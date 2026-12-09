"""Survey pages: every texture of a TXD pack at its real size (or scaled by --scale), packed onto pages with
its number, to look for Japanese.

  python -X utf8 tools/sheets.py TXD00000.DAT OUTDIR [--scale 1] [--page 1600x1100]
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import txd  # noqa: E402
from game import ROOT  # noqa: E402


def main(argv):
    name, out = argv[0], argv[1]
    scale = float(argv[argv.index("--scale") + 1]) if "--scale" in argv else 1.0
    pw, ph = (1600, 1100)
    if "--page" in argv:
        pw, ph = map(int, argv[argv.index("--page") + 1].split("x"))
    data = open(os.path.join(ROOT, "work", "media", name), "rb").read()
    texs = txd.parse(data)
    os.makedirs(out, exist_ok=True)
    ims = []
    for i, ups in enumerate(texs):
        rgba, _ = txd.decode(data, ups)
        im = Image.fromarray(rgba, "RGBA")
        if scale != 1:
            im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.LANCZOS)
        ims.append((i, im))
    pages, page, x, y, rowh = [], [], 0, 0, 0
    for i, im in ims:
        w, h = min(im.width, pw), min(im.height, ph - 12)
        if x + w > pw:
            x, y, rowh = 0, y + rowh + 14, 0
        if y + h + 12 > ph:
            pages.append(page); page, x, y, rowh = [], 0, 0, 0
        page.append((i, im, x, y))
        x += w + 4
        rowh = max(rowh, h)
    if page:
        pages.append(page)
    for n, page in enumerate(pages):
        sheet = Image.new("RGBA", (pw, ph), (0, 0, 0, 255))
        d = ImageDraw.Draw(sheet)
        for i, im, x, y in page:
            bg = Image.new("RGBA", im.size, (70, 70, 90, 255))
            bg.alpha_composite(im)
            sheet.paste(bg, (x, y))
            d.text((x + 1, y + im.height), str(i), fill=(255, 255, 0, 255))
        sheet.convert("RGB").save(os.path.join(out, "p%02d_%d-%d.png" % (n, page[0][0], page[-1][0])))
    print(len(pages), "pages")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
