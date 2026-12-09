"""Picture words: English drawn into the game's pictures (script/pictures/*.json), written back into the TXD
packs in place (same size, same palette). Adapted from Yamato game 4's tools/picedit.py.

A spec file is a JSON list of edits, one per picture:
  {"txd": "TXD00001.DAT", "tex": 2, "note": "...", "ops": [OP, ...]}
OPs (coordinates in the picture, x0,y0,x1,y1 with x1/y1 exclusive):
  {"fill": [x0,y0,x1,y1], "color": [r,g,b] | "index": N | "from": [sx,sy]}   paint over (from = copy the block
        whose top-left is sx,sy; color = nearest palette colour; default: the picture's colour at x0-1,y0)
  {"erase": [x0,y0,x1,y1], "match": [[r,g,b], ...], "tol": 60, "grow": 1}   remove old letters by
        refilling them (and grow px around them) from the colours around (for gradients and pictures)
  {"text": "English", "box": [x0,y0,x1,y1], "size": 16, "color": [r,g,b], "outline": [r,g,b], "ow": 1,
   "align": "center"|"left"|"right", "font": "bold"|"mono"|"oblique", "squeeze": true, "angle": degrees,
   "runs": [["part", [r,g,b]], ...]}   runs: the text = these parts, each in its own colour
  {"fill": [...], "clear": true}   make the area fully transparent
  {"image": "script/pictures/X.png", "at": [x, y]}   paste a ready-made picture (palette-matched)
  "glow": [r,g,b,a] on text: a soft ring one pixel outside the outline
        squeeze: narrow the text to the box width when it is wider (never wider than drawn)
        angle: text turned counter-clockwise by that many degrees, centred in the box (no squeeze)
  "darker": N on erase: also every pixel whose mean of r, g, b is below N; "neutral": N keeps only greys among them
  "rbox": [cx, cy, length, width, angle] on erase / text: only pixels inside that turned rectangle change
        smooth (default true): soft edges blended into what is behind (nearest palette colours); false = hard
        Nothing is ever drawn outside the box.
Colours are matched to the picture's own palette (16 or 256 colours; nearest colour and opacity); a colour
may be [r,g,b,a] (a = opacity 0-255) and text is laid "over" what is there (onto transparency too). Pictures with 16 colours have few shades: check the previews.

  python -X utf8 tools/picedit.py preview SPEC.json OUTDIR     before/after PNGs to look at
Used by tools/build.py (apply_all).
"""
import glob
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import txd  # noqa: E402
from game import ROOT  # noqa: E402

FONTS = {"bold": os.path.join(HERE, "from_ps1", "fonts", "DejaVuSans-Bold.ttf"),
         "mono": os.path.join(HERE, "from_ps1", "fonts", "DejaVuSansMono-Bold.ttf"),
         "oblique": os.path.join(HERE, "from_ps1", "fonts", "DejaVuSans-BoldOblique.ttf")}
SPEC_DIR = os.path.join(ROOT, "script", "pictures")
MEDIA_DIR = os.path.join(ROOT, "work", "media")
_texs = {}


def texlist(name, data):
    if name not in _texs:
        _texs[name] = txd.parse(bytes(data))
    return _texs[name]


class Picture:
    def __init__(self, name, tex, data=None):
        self.name, self.tex = name, tex
        self.data = bytearray(data if data is not None else open(os.path.join(MEDIA_DIR, name), "rb").read())
        self.ups = texlist(name, self.data)[tex]
        r = txd.indexed(bytes(self.data), self.ups)
        if r is None:
            raise ValueError("%s #%d has no palette" % (name, tex))
        self.px, self.prgba = r
        self.h, self.w = self.px.shape
        self.palrgb = self.prgba[:, :3].astype(np.int32)
        self.visible = self.prgba[:, 3] > 0

    def nearest(self, rgb, alpha=255):
        """palette entry closest to colour rgb with opacity alpha (0-255)."""
        d = ((self.palrgb - np.array(rgb[:3])) ** 2).sum(1) * (max(alpha, 1) / 255.0) +             2 * (self.prgba[:, 3].astype(np.int64) - int(alpha)) ** 2
        return int(d.argmin())

    def rgba(self):
        return Image.fromarray(self.prgba[self.px], "RGBA")

    def store(self, data):
        """write the (edited) picture into data (bytearray of the same TXD file)."""
        txd.replace(data, self.ups, self.px)

    # ------------------------------------------------------------ edits
    def fill(self, op):
        x0, y0, x1, y1 = op["fill"]
        if "from" in op:
            sx, sy = op["from"]
            self.px[y0:y1, x0:x1] = self.px[sy:sy + y1 - y0, sx:sx + x1 - x0].copy()
        else:
            if "index" in op:
                i = op["index"]
            elif "color" in op:
                c = op["color"]
                i = self.nearest(c[:3], c[3] if len(c) > 3 else 255)
            elif op.get("clear"):         # fully transparent
                i = int(self.prgba[:, 3].argmin())
            else:
                i = int(self.px[y0, max(0, x0 - 1)])
            self.px[y0:y1, x0:x1] = i

    def rmask(self, op, x0, y0, x1, y1):
        """True where (x, y) of the box lies in op["rbox"] = [cx, cy, length, width, angle] (a turned rectangle;
        angle in degrees counter-clockwise), or everywhere without rbox."""
        ys, xs = np.mgrid[y0:y1, x0:x1]
        if "rbox" not in op:
            return np.ones(xs.shape, bool)
        cx, cy, ln, wd, ang = op["rbox"]
        a = np.radians(ang)
        u = (xs + 0.5 - cx) * np.cos(a) - (ys + 0.5 - cy) * np.sin(a)
        v = (xs + 0.5 - cx) * np.sin(a) + (ys + 0.5 - cy) * np.cos(a)
        return (np.abs(u) <= ln / 2) & (np.abs(v) <= wd / 2)

    def erase(self, op):
        """Remove old letters: pixels within tol of `match` (and `grow` px around them) in the box are
        refilled from the surrounding colours (repeated averaging), then matched to the palette."""
        x0, y0, x1, y1 = op["erase"]
        rgb = self.palrgb[self.px[y0:y1, x0:x1]].astype(float)
        m = np.zeros(rgb.shape[:2], bool)
        for c in op.get("match", [[0, 0, 0]]):
            m |= np.abs(rgb - np.array(c)).max(2) <= op.get("tol", 60)
        if "darker" in op:           # also every pixel darker (mean of r, g, b) than this
            m |= rgb.mean(2) < op["darker"]
        if "neutral" in op:          # only greys: max - min of r, g, b at most this
            m &= (rgb.max(2) - rgb.min(2)) <= op["neutral"]
        m &= self.rmask(op, x0, y0, x1, y1)
        for _ in range(op.get("grow", 1)):
            g = m.copy()
            g[1:] |= m[:-1]; g[:-1] |= m[1:]; g[:, 1:] |= m[:, :-1]; g[:, :-1] |= m[:, 1:]
            m = g & self.rmask(op, x0, y0, x1, y1)
        known = ~m
        for _ in range(200):
            if known.all():
                break
            acc = np.zeros_like(rgb); n = np.zeros(m.shape)
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                sk = np.roll(known, (dy, dx), (0, 1)); sr = np.roll(rgb, (dy, dx), (0, 1))
                acc += sr * sk[..., None]; n += sk
            new = (~known) & (n > 0)
            rgb[new] = acc[new] / n[new][:, None]
            known |= new
        ys, xs = np.nonzero(m)
        for y, x in zip(ys, xs):
            self.px[y0 + y, x0 + x] = self.nearest(rgb[y, x])

    def image(self, op):
        """paste a ready-made picture (path relative to the project) at op["at"] (default 0,0): every pixel
        with some opacity becomes the nearest palette colour; fully transparent pixels leave what is there."""
        im = np.array(Image.open(os.path.join(ROOT, op["image"])).convert("RGBA")).astype(np.int64)
        x0, y0 = op.get("at", [0, 0])
        h, w = min(im.shape[0], self.h - y0), min(im.shape[1], self.w - x0)
        im = im[:h, :w]
        keys = im[..., 0] << 24 | im[..., 1] << 16 | im[..., 2] << 8 | im[..., 3]
        for k in np.unique(keys[im[..., 3] > 0]):
            c = [(k >> 24) & 255, (k >> 16) & 255, (k >> 8) & 255]
            self.px[y0:y0 + h, x0:x0 + w][keys == k] = self.nearest(c, k & 255)

    def text(self, op):
        x0, y0, x1, y1 = op["box"]
        bw, bh = x1 - x0, y1 - y0
        font = ImageFont.truetype(FONTS[op.get("font", "bold")], op.get("size", 16))
        ow = op.get("ow", 1 if "outline" in op else 0)
        gw = ow + 1 if "glow" in op else ow      # glow: a soft outer ring one pixel beyond the outline
        if "halo" in op:                         # halo: [r, g, b, radius] a blurred glow of that radius
            gw = max(gw, ow + int(op["halo"][3]) + 1)
        l, t, r, b = font.getbbox(op["text"])
        if "vref" in op:           # height from a reference string: letters drawn one by one share a baseline
            _l, t2, _r, b2 = font.getbbox(op["vref"])
            t, b = min(t, t2), max(b, b2)
        tw, th = r - l + 2 * gw, b - t + 2 * gw
        scale = 4
        bigo = Image.new("L", (tw * scale, th * scale), 0)
        fbig = ImageFont.truetype(FONTS[op.get("font", "bold")], op.get("size", 16) * scale)
        runs = op.get("runs") or [[op["text"], op.get("color", (255, 255, 255))]]
        bigs, xoff = [], 0.0
        for rt, _rc in runs:         # runs: parts of the text in their own colours
            im = Image.new("L", (tw * scale, th * scale), 0)
            ImageDraw.Draw(im).text(((gw - l) * scale + xoff, (gw - t) * scale), rt, font=fbig, fill=255)
            xoff += fbig.getlength(rt)
            bigs.append(im)
        if ow:
            ImageDraw.Draw(bigo).text(((gw - l) * scale, (gw - t) * scale), op["text"], font=fbig, fill=255,
                                      stroke_width=ow * scale, stroke_fill=255)
        bigg = None
        if "glow" in op:
            bigg = Image.new("L", (tw * scale, th * scale), 0)
            ImageDraw.Draw(bigg).text(((gw - l) * scale, (gw - t) * scale), op["text"], font=fbig, fill=255,
                                      stroke_width=gw * scale, stroke_fill=255)
        bigh = None
        if "halo" in op:
            from PIL import ImageFilter
            bigh = Image.new("L", (tw * scale, th * scale), 0)
            ImageDraw.Draw(bigh).text(((gw - l) * scale, (gw - t) * scale), op["text"], font=fbig, fill=255,
                                      stroke_width=max(1, ow) * scale, stroke_fill=255)
            bigh = bigh.filter(ImageFilter.GaussianBlur(op["halo"][3] * scale / 2))
        w = tw if not (op.get("squeeze", True) and tw > bw and "angle" not in op) else bw
        covs = [np.array(im.resize((w, th), Image.LANCZOS)).astype(float) / 255 for im in bigs]
        ocov = np.array(bigo.resize((w, th), Image.LANCZOS)).astype(float) / 255 if ow else None
        gcov = np.array(bigg.resize((w, th), Image.LANCZOS)).astype(float) / 255 if bigg is not None else None
        if "angle" in op:          # turned (degrees, counter-clockwise) and centred in the box
            def turn(c):
                im = Image.fromarray(np.round(c * 255).astype(np.uint8), "L")
                return np.array(im.rotate(op["angle"], resample=Image.BICUBIC, expand=True)).astype(float) / 255
            covs = [turn(c) for c in covs]
            ocov = turn(ocov) if ow else None
            th, w = covs[0].shape
            op = dict(op, align="center")
        al = op.get("align", "center")
        ox = x0 if al == "left" else x1 - w if al == "right" else x0 + (bw - w) // 2
        oy = y0 + (bh - th) // 2
        smooth = op.get("smooth", True)
        layers = []
        if bigh is not None:
            hcov = np.clip(np.array(bigh.resize((w, th), Image.LANCZOS)).astype(float) / 255 * op.get("halo_gain", 1.6), 0, 1)
            layers.append((hcov, op["halo"][:3]))
        layers += [(gcov, op["glow"])] if gcov is not None else []
        layers += [(ocov, op["outline"])] if ow else []
        layers += [(c, rc) for c, (_rt, rc) in zip(covs, runs)]
        cache = {}
        inside = self.rmask(op, x0, y0, x1, y1)
        for c, col in layers:
            col = list(col) + [255] * (4 - len(col))
            fg, fa = np.array(col[:3], float), col[3] / 255.0
            ys, xs = np.nonzero(c > (0.2 if smooth else 0.43))
            for y, x in zip(ys, xs):
                X, Y = x + ox, y + oy
                if not (x0 <= X < x1 and y0 <= Y < y1 and 0 <= X < self.w and 0 <= Y < self.h) or not inside[Y - y0, X - x0]:
                    continue          # never outside the box (nor its rbox)
                a = (1.0 if (not smooth or c[y, x] > 0.8) else c[y, x]) * fa
                b = self.prgba[self.px[Y, X]].astype(float)
                ba = b[3] / 255.0
                oa = a + ba * (1 - a)              # "over" compositing, also onto transparent pixels
                rgb = (fg * a + b[:3] * ba * (1 - a)) / max(oa, 1e-6)
                key = tuple(np.round(rgb).astype(int)) + (int(round(oa * 255)),)
                if key not in cache:
                    cache[key] = self.nearest(key[:3], key[3])
                self.px[Y, X] = cache[key]

    def apply(self, ops):
        for op in ops:
            if "fill" in op:
                self.fill(op)
            elif "erase" in op:
                self.erase(op)
            elif "text" in op:
                self.text(op)
            elif "image" in op:
                self.image(op)


def specs():
    out = []
    for p in sorted(glob.glob(os.path.join(SPEC_DIR, "*.json"))):
        out += json.load(open(p, encoding="utf-8"))
    return out


def apply_all(log=print):
    """-> {TXD file name: new bytes} for every TXD file edited by script/pictures/*.json."""
    by = {}
    for s in specs():                 # several spec files may edit one picture: their ops run in file order
        by.setdefault(s["txd"], {}).setdefault(s["tex"], []).extend(s["ops"])
    out = {}
    for name, pics in sorted(by.items()):
        orig = open(os.path.join(MEDIA_DIR, name), "rb").read()
        data = bytearray(orig)
        for tex, ops in sorted(pics.items()):
            pic = Picture(name, tex, orig)
            pic.apply(ops)
            pic.store(data)
        out[name] = bytes(data)
        log("pictures: %s, %d edited" % (name, len(pics)))
    return out


def main(argv):
    if len(argv) < 3 or argv[0] != "preview":
        print(__doc__)
        return 2
    os.makedirs(argv[2], exist_ok=True)
    for s in json.load(open(argv[1], encoding="utf-8")):
        pic = Picture(s["txd"], s["tex"])
        before = pic.rgba()
        pic.apply(s["ops"])
        after = pic.rgba()
        both = Image.new("RGBA", (pic.w, pic.h * 2 + 4), (0, 255, 0, 255))
        both.paste(before, (0, 0))
        both.paste(after, (0, pic.h + 4))
        both.save(os.path.join(argv[2], "%s_%03d.png" % (os.path.splitext(s["txd"])[0], s["tex"])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
