"""Burned-in subtitles in the Sofdec movies: finds every stretch of frames with subtitle text on the dark strip
at the bottom of the picture (white letters, rows SY0-SY1), and saves one crop per subtitle to read.

Reads each SFD straight from the .iso and decodes it with ffmpeg at FPS frames a second.

  python -X utf8 tools/subdetect.py OUTDIR [NAMEFILTER]
  -> OUTDIR/subs.json {clip: [[t0, t1, x0, x1], ...]} (seconds, text extent), OUTDIR/crops/CLIP_NN.png,
     OUTDIR/sheets/NNN.png (all crops, numbered, to read)
"""
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "ps2"))
import cvm  # noqa: E402
from game import ORIGINAL  # noqa: E402

W, H = 432, 320
SY0, SY1 = 284, 318          # subtitle strip rows
FPS = 6
MIN_WHITE = 25               # white pixels in the strip for a frame to count


def frames(data):
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "mpeg", "-i", "pipe:0", "-vf", "fps=%d" % FPS,
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], input=data, capture_output=True).stdout
    n = len(raw) // (W * H)
    return np.frombuffer(raw[:n * W * H], np.uint8).reshape(n, H, W)


def text_mask(f):
    band = f[SY0:SY1].astype(int)
    white = band > 215
    # letters: white pixels with a dark pixel (the strip) within 3 px left/right or above/below
    dark = band < 90
    near = np.zeros_like(dark)
    for d in (1, 2, 3):
        near[:, d:] |= dark[:, :-d]; near[:, :-d] |= dark[:, d:]
        near[d:] |= dark[:-d]; near[:-d] |= dark[d:]
    return white & near


def events(fr):
    out, cur = [], None
    masks = [text_mask(f) for f in fr]
    darkfrac = [((f[SY0 + 8:SY1 - 6] < 90) | (f[SY0 + 8:SY1 - 6] > 215)).mean() for f in fr]
    for i, m in enumerate(masks):
        on = m.sum() >= MIN_WHITE and darkfrac[i] >= 0.8      # letters on the dark subtitle strip
        if on and cur is not None:
            prev = masks[i - 1]
            inter = (m & prev).sum()
            union = (m | prev).sum()
            if union and inter / union < 0.35:     # text changed: a new subtitle
                out.append(cur)
                cur = None
        if on:
            if cur is None:
                cur = [i, i]
            cur[1] = i
        elif cur is not None:
            out.append(cur)
            cur = None
    if cur is not None:
        out.append(cur)
    res = []
    for a, b in out:
        if b - a < 1:           # one frame only: probably a flash, not a subtitle
            continue
        mid = (a + b) // 2
        xs = np.nonzero(masks[mid].any(0))[0]
        res.append((a, b, mid, int(xs.min()), int(xs.max())))
    return res


def main(argv):
    from PIL import Image, ImageDraw
    out = argv[0]
    filt = argv[1].upper() if len(argv) > 1 else ""
    os.makedirs(os.path.join(out, "crops"), exist_ok=True)
    jpath = os.path.join(out, "subs.json")
    res = json.load(open(jpath)) if os.path.exists(jpath) else {}
    c = cvm.Cvm(ORIGINAL)
    for p, lba, size, isdir, _, _ in c.walk():
        if isdir or not p.upper().endswith(".SFD") or filt not in p.upper():
            continue
        name = p.strip("/").rsplit(".", 1)[0]
        if name in res:
            continue
        data = c.read_file(lba, size)
        raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "mpeg", "-i", "pipe:0", "-vf", "fps=%d" % FPS,
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], input=data, capture_output=True).stdout
        n = len(raw) // (W * H * 3)
        if n == 0:
            res[name] = "undecodable"
            continue
        rgb = np.frombuffer(raw[:n * W * H * 3], np.uint8).reshape(n, H, W, 3)
        gray = rgb.mean(3)
        ev = events(gray)
        res[name] = [[a / FPS, (b + 1) / FPS, x0, x1] for a, b, mid, x0, x1 in ev]
        for k, (a, b, mid, x0, x1) in enumerate(ev):
            Image.fromarray(rgb[mid, SY0 - 4:SY1 + 2]).save(os.path.join(out, "crops", "%s_%02d.png" % (name, k)))
        print(name, len(ev), flush=True)
        json.dump(res, open(jpath, "w"), indent=0)
    # sheets of all crops, 12 per sheet, numbered
    crops = sorted(os.listdir(os.path.join(out, "crops")))
    os.makedirs(os.path.join(out, "sheets"), exist_ok=True)
    for s in range(0, len(crops), 12):
        part = crops[s:s + 12]
        sheet = Image.new("RGB", (W * 2, 42 * len(part)), (30, 30, 30))
        d = ImageDraw.Draw(sheet)
        for k, f in enumerate(part):
            im = Image.open(os.path.join(out, "crops", f)).convert("RGB")
            sheet.paste(im.resize((im.width * 3 // 2, im.height * 3 // 2)), (180, k * 42 + 6))
            d.text((2, k * 42 + 14), f[:-4], fill=(255, 255, 0))
        sheet.save(os.path.join(out, "sheets", "%03d.png" % (s // 12)))
    print(len(crops), "subtitles")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
