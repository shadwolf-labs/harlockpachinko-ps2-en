"""English title logo "FEVER / CAPTAIN HARLOCK" in the style of the game's logo (TXD00002 #1, 512x256):
flat yellow letter faces, red block sides going down (darker towards the bottom), black outline.
Writes script/pictures/logo_en.png (pasted into the picture by tools/picedit.py, "image" op).

  python -X utf8 tools/logogen.py
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from game import ROOT  # noqa: E402

OUT = os.path.join(ROOT, "script", "pictures", "logo_en.png")
FONT = "C:/Windows/Fonts/impact.ttf"
W, H = 512, 256
FACE = (255, 189, 16)
SIDE_TOP, SIDE_BOTTOM = (239, 24, 33), (165, 8, 16)
# (text, left, top, face height, width to fit, depth of the block sides)
LINES = [("FEVER", 22, 30, 44, 150, 14),
         ("CAPTAIN HARLOCK", 6, 86, 74, 500, 40)]


SHEAR = 0.18                 # letters lean forward like the original's


def letter_masks(text, height, width):
    """one mask per letter (line-sized, already scaled, leaned) -> list of (H_line, W_line) bool arrays"""
    f = ImageFont.truetype(FONT, height * 2)
    l, t, r, b = f.getbbox(text)
    lw, lh = r - l + 8 + int(SHEAR * (b - t)), b - t + 8
    full = Image.new("L", (lw, lh))
    ImageDraw.Draw(full).text((4 - l, 4 - t), text, font=f, fill=255)
    box = full.getbbox()
    sh = box[3] - box[1]
    w = min(width, round((box[2] - box[0] + SHEAR * sh) * height / sh))
    out = []
    for i, ch in enumerate(text):
        if ch == " ":
            continue
        im = Image.new("L", (lw, lh))
        ImageDraw.Draw(im).text((4 - l + f.getlength(text[:i]), 4 - t), ch, font=f, fill=255)
        im = im.transform(im.size, Image.AFFINE, (1, SHEAR, -SHEAR * box[3], 0, 1, 0), Image.BICUBIC)
        im = im.crop((box[0], box[1], box[0] + int(box[2] - box[0] + SHEAR * sh), box[3]))
        out.append(np.array(im.resize((w, height), Image.LANCZOS)) > 127)
    return out


def grow(m, n):
    for _ in range(n):
        g = m.copy()
        g[1:] |= m[:-1]; g[:-1] |= m[1:]; g[:, 1:] |= m[:, :-1]; g[:, :-1] |= m[:, 1:]
        m = g
    return m


def main():
    rgba = np.zeros((H, W, 4), np.uint8)
    for text, x, y, h, w, depth in LINES:
        for lm in letter_masks(text, h, w):
            face = np.zeros((H, W), bool)
            face[y:y + lm.shape[0], x:x + lm.shape[1]] = lm
            side = np.zeros((H, W), bool)
            shade = np.zeros((H, W), np.float32)            # 0 = top of the sides, 1 = bottom
            for d in range(1, depth + 1):
                s = np.zeros((H, W), bool)
                s[d:] = face[:-d]
                new = s & ~side
                side |= s
                shade[new] = d / depth
            side &= ~face
            body = face | side
            rgba[grow(body, 3) & ~body] = (0, 0, 0, 255)       # outline round the whole block
            t = shade[side][:, None]
            rgba[side, :3] = (np.array(SIDE_TOP) * (1 - t) + np.array(SIDE_BOTTOM) * t).astype(np.uint8)
            rgba[side, 3] = 255
            rgba[face] = FACE + (255,)
            rgba[face & grow(~face, 2)] = (0, 0, 0, 255)       # black line round the face
    Image.fromarray(rgba, "RGBA").save(OUT)
    print("->", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
