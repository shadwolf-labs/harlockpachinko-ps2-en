"""Word pieces -> picture edits. The menus, data screens and messages are built from word pieces cut out of
atlas pictures (rectangles from the program's tables: tools/pieces.py). script/words/*.json lists, per picture,
each piece with its Japanese and English:

  {"TXD00004.DAT/14": [[[x, y, w, h], "データ", "Data"], ...], ...}
  English null = leave the piece as it is; a piece may also carry options: [[x,y,w,h], "ja", "en", {"size": 12,
  "align": "left", "color": [r,g,b], "outline": [r,g,b]}]

Each translated piece is cleared and the English drawn in the same rectangle, in the original's colours (the
lightest and darkest common opaque colours of the piece), with the game's soft glow, as big as fits (squeezed to
the width down to about 60 %, then smaller), left-aligned; the piece's width in the program's tables is then set
to the English width (script/words_widths.json, applied by tools/patches.py), because the game lays phrases out
piece after piece by those widths (and centres them by their total). Options: "align" (not left: width kept),
"keepwidth": true.

  python -X utf8 tools/wordgen.py            -> script/pictures/words_gen.json (read by picedit / build)
  python -X utf8 tools/wordgen.py preview    -> also work/wordprev/*.png (before above, after below, 2x)
"""
import collections
import glob
import json
import os
import sys

import numpy as np
from PIL import ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import picedit  # noqa: E402
from game import ROOT  # noqa: E402

WORDS = os.path.join(ROOT, "script", "words")
OUT = os.path.join(ROOT, "script", "pictures", "words_gen.json")
PATCH = os.path.join(ROOT, "script", "words_widths.json")     # {table address of a width (hex): new width}
WARN = []


def colours(pic, rect):
    x, y, w, h = rect
    px = pic.prgba[pic.px[y:y + h, x:x + w]].reshape(-1, 4)
    px = px[px[:, 3] > 200]
    if len(px) == 0:
        return [255, 255, 255], [150, 30, 70]
    lum = px[:, :3].astype(int).sum(1)
    c = collections.Counter(map(tuple, px[:, :3].tolist()))
    light = [k for k, _ in c.most_common() if sum(k) >= np.percentile(lum, 70)]
    dark = [k for k, _ in c.most_common() if sum(k) <= np.percentile(lum, 30)]
    return list(light[0] if light else (255, 255, 255)), list(dark[0] if dark else (150, 30, 70))


def fit(text, w, h, font="bold", maxsize=None):
    """font size and squeeze for text in a w x h box with a 1-pixel outline and glow."""
    best = None
    top = maxsize or h
    for s in range(top, 7, -1):
        f = ImageFont.truetype(picedit.FONTS[font], s)
        l, t, r, b = f.getbbox(text)
        _l, t2, _r, b2 = f.getbbox("Ag")      # same size for every word of a row height
        tw, th = r - l + 4, max(b, b2) - min(t, t2) + 4
        if th > h + 1:
            continue
        sq = min(1.0, w / tw)
        if best is None:
            best = (s, sq)
        if sq >= 0.62 or s <= 9:
            return s, sq
    return best or (8, 0.5)


def text_width(en, size, sq, font="bold"):
    f = ImageFont.truetype(picedit.FONTS[font], size)
    l, _t, r, _b = f.getbbox(en)
    return int(round((r - l + 4) * sq))


def ops_for(pic, rect, en, opt):
    """-> (ops, width the English takes)."""
    x, y, w, h = rect
    if en == "":                      # the piece becomes empty
        return [{"fill": [x, y, x + w, y + h], "clear": True}], 1
    fg, ol = colours(pic, rect)
    fg = opt.get("color", fg)
    ol = opt.get("outline", ol)
    ref = "Ag"
    size, sq = (opt["size"], 1.0) if "size" in opt else fit(en, w, h, opt.get("font", "bold"))
    if sq < 0.6:
        WARN.append("%s/%d %r: squeezed to %.2f at size %d" % (pic.name, pic.tex, en, sq, size))
    return [{"fill": [x, y, x + w, y + h], "clear": True},
            {"text": en, "box": [x, y, x + w, y + h], "size": size, "color": fg, "outline": ol, "ow": 1,
             "glow": ol + [110], "align": opt.get("align", "left"), "vref": ref,
             "font": opt.get("font", "bold")}], min(w, text_width(en, size, sq, opt.get("font", "bold")) + 1)


def generate():
    """-> picedit specs; also writes the table width patches (PATCH)."""
    tables = json.load(open(os.path.join(ROOT, "work", "pieces.json")))
    widths = {}
    specs = []
    for path in sorted(glob.glob(os.path.join(WORDS, "*.json"))):
        for key, pieces in json.load(open(path, encoding="utf-8")).items():
            name, tex = key.split("/")
            pic = picedit.Picture(name, int(tex))
            ops = []
            for p in pieces:
                rect, ja, en = p[0], p[1], p[2]
                opt = p[3] if len(p) > 3 else {}
                if en is None:
                    continue
                o, tw = ops_for(pic, rect, en, opt)
                ops += o
                if opt.get("keepwidth") or opt.get("align", "left") != "left":
                    continue
                for addr, *q in tables.get(key, []):      # the game lays phrases out by these widths
                    if q == list(rect):
                        widths["%X" % (addr + 4)] = tw
            if ops:
                specs.append({"txd": name, "tex": int(tex), "note": "word pieces (%s)" % os.path.basename(path),
                              "ops": ops})
    json.dump(specs, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    json.dump(dict(sorted(widths.items())), open(PATCH, "w"), indent=0)
    return specs


def preview(specs):
    from PIL import Image
    out = os.path.join(ROOT, "work", "wordprev")
    os.makedirs(out, exist_ok=True)
    for s in specs:
        pic = picedit.Picture(s["txd"], s["tex"])
        before = pic.rgba()
        pic.apply(s["ops"])
        after = pic.rgba()
        both = Image.new("RGBA", (pic.w, pic.h * 2 + 4), (0, 90, 0, 255))
        for im, yy in ((before, 0), (after, pic.h + 4)):
            bg = Image.new("RGBA", im.size, (30, 30, 70, 255))
            bg.alpha_composite(im)
            both.paste(bg, (0, yy))
        both = both.resize((both.width * 2, both.height * 2), Image.NEAREST)
        both.save(os.path.join(out, "%s_%03d.png" % (s["txd"][:8], s["tex"])))


def main(argv):
    specs = generate()
    if argv and argv[0] == "preview":
        preview(specs)
    for w in WARN:
        print("tight:", w)
    print(len(specs), "pictures")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
