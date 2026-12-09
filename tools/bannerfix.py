"""Big Japanese banners burned into the movies (確率変動突入, チャンスタイム100回, アルカディアモード突入/継続,
ボタンで撃て): English in their place, re-encoded like tools/moviefix.py.

script/banners.json: {"MVCH1003": {"type": "plate", "box": [x0, y0, x1, y1], "lines": [["KAKUHEN", "fire"], ...]},
                       "MVCH2100": {"type": "band", "box": [...], "text": "PRESS TO FIRE!", "size": 30}}
  band:  a flat dark band; the letters (bright pixels) are refilled with the band's colour in each row and the
         English drawn (white, soft dark edge), in every picture where the band shows the letters.
  plate: lettering over moving art; the box is covered with a soft darkened, blurred plate and English 3D
         lettering drawn on it, faded in with the Japanese (by how close each picture's box is to the last one;
         "from": first picture to treat, "to": last).

  python -X utf8 tools/bannerfix.py preview CLIP OUTDIR [quick]
"""
import json
import os
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import moviefix  # noqa: E402
from game import ROOT  # noqa: E402

SPEC = os.path.join(ROOT, "script", "banners.json")
FONTS = os.path.join(HERE, "from_ps1", "fonts")
STYLES = {   # face top, face bottom, extrusion, rim
    "fire": ((255, 246, 150), (255, 110, 0), (110, 20, 0), (255, 210, 90)),
    "silver": ((245, 235, 255), (170, 140, 200), (90, 30, 20), (255, 210, 90)),
}


def grow(m, n):
    g = m.copy()
    for d in range(1, n + 1):
        g[d:] |= m[:-d]; g[:-d] |= m[d:]; g[:, d:] |= m[:, :-d]; g[:, :-d] |= m[:, d:]
    return g


def lettering(size_wh, box, lines, oblique=True):
    """RGBA picture (W x H) of 3D lettering filling box: lines = [[text, style], ...]."""
    W, H = size_wh
    S = 3
    x0, y0, x1, y1 = [v * S for v in box]
    font_path = os.path.join(FONTS, "DejaVuSans-BoldOblique.ttf" if oblique else "DejaVuSans-Bold.ttf")
    n = len(lines)
    lh = (y1 - y0) / n
    def fit(t):
        size = int(lh * 0.8)
        while size > 10 and ImageFont.truetype(font_path, size).getlength(t) > (x1 - x0) * 0.94:
            size -= 2
        return size
    sizes = [fit(t) for t, _ in lines]
    out = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    for k, (text, style) in enumerate(lines):
        size = sizes[k]
        f = ImageFont.truetype(font_path, size)
        depth = max(3, size // 14)
        top, bot, ext, rim = STYLES[style]
        cx, cy = (x0 + x1) / 2, y0 + lh * (k + 0.5)
        # extrusion (down-right), black outline around it all
        ex = Image.new("L", out.size, 0)
        de = ImageDraw.Draw(ex)
        for d in range(depth + 1):
            de.text((cx + d * 0.6, cy + d), text, font=f, anchor="mm", fill=255, stroke_width=S * 2, stroke_fill=255)
        black = Image.new("RGBA", out.size, (0, 0, 0, 255))
        out.paste(black, (0, 0), ex.filter(ImageFilter.MaxFilter(3)))
        ex2 = Image.new("L", out.size, 0)
        de2 = ImageDraw.Draw(ex2)
        for d in range(1, depth + 1):
            de2.text((cx + d * 0.6, cy + d), text, font=f, anchor="mm", fill=255)
        out.paste(Image.new("RGBA", out.size, ext + (255,)), (0, 0), ex2)
        # rim and face (vertical gradient)
        rm = Image.new("L", out.size, 0)
        ImageDraw.Draw(rm).text((cx, cy), text, font=f, anchor="mm", fill=255, stroke_width=S, stroke_fill=255)
        out.paste(Image.new("RGBA", out.size, rim + (255,)), (0, 0), rm)
        fm = Image.new("L", out.size, 0)
        ImageDraw.Draw(fm).text((cx, cy), text, font=f, anchor="mm", fill=255)
        l, t, r, b = fm.getbbox() or (0, 0, 1, 1)
        g = np.zeros((out.size[1], out.size[0], 4), np.uint8)
        yy = np.clip((np.arange(out.size[1]) - t) / max(1, b - t), 0, 1)[:, None]
        for c in range(3):
            g[..., c] = (top[c] * (1 - yy) + bot[c] * yy).astype(np.uint8)
        g[..., 3] = 255
        out.paste(Image.fromarray(g, "RGBA"), (0, 0), fm)
    return out.resize((W, H), Image.LANCZOS)


def plate_alpha(W, H, box, feather):
    a = Image.new("L", (W, H), 0)
    x0, y0, x1, y1 = box
    ImageDraw.Draw(a).rounded_rectangle((x0, y0, x1, y1), radius=feather, fill=255)
    return np.array(a.filter(ImageFilter.GaussianBlur(feather / 2))).astype(np.float32) / 255


def edit_plate(frames, spec):
    n, H, W = frames.shape[:3]
    box = spec["box"]
    x0, y0, x1, y1 = box
    last = frames[spec.get("ref", n - 1)].astype(np.float32)
    lay = lettering((W, H), box, spec["lines"], spec.get("oblique", True))
    la = np.array(lay).astype(np.float32)
    la_a = la[..., 3:4] / 255
    pa = plate_alpha(W, H, [x0 - 8, y0 - 8, x1 + 8, y1 + 8], 16)[..., None]
    a, b = spec.get("from", 0), spec.get("to", n - 1)
    out = frames.copy()
    L = last.astype(np.int16)
    edge = (L[..., 0] > 170) & (L[..., 1] < 150) & (L[..., 2] < 90)      # orange rims of the letters
    edge[:y0] = False; edge[y1:] = False; edge[:, :x0] = False; edge[:, x1:] = False
    kmax = 0.0
    for i in range(a, b + 1):
        if "fade" in spec:                                # explicit fade-in length from "from"
            k = min(1.0, (i - a + 1) / spec["fade"])
        else:                                             # with the Japanese: how much of its rim is in place
            sim = float((np.abs(frames[i].astype(np.int16) - L).max(2) < 50)[edge].mean())
            kmax = max(kmax, float(np.clip((sim - 0.12) / 0.2, 0, 1)))
            k = kmax
        if k <= 0:
            continue
        f = Image.fromarray(frames[i])
        bl = np.array(f.filter(ImageFilter.GaussianBlur(14))).astype(np.float32) * spec.get("dim", 0.22)
        g = frames[i].astype(np.float32)
        g = g * (1 - pa * k) + bl * pa * k
        g = g * (1 - la_a * k) + la[..., :3] * la_a * k
        out[i] = g.clip(0, 255).astype(np.uint8)
    return out


def edit_band(frames, spec):
    n, H, W = frames.shape[:3]
    x0, y0, x1, y1 = spec["box"]
    last = frames[spec.get("ref", n - 1)]
    lum_last = last[y0:y1, x0:x1].mean(2)
    letters_last = lum_last > spec.get("bright", 120)
    nl = max(1, letters_last.sum())
    # English layer
    S = 4
    im = Image.new("L", (W * S, H * S), 0)
    ed = Image.new("L", (W * S, H * S), 0)
    font = ImageFont.truetype(os.path.join(FONTS, "DejaVuSans-Bold.ttf"), spec.get("size", 28) * S)
    c = ((x0 + x1) / 2 * S, (y0 + y1) / 2 * S)
    ImageDraw.Draw(im).text(c, spec["text"], font=font, anchor="mm", fill=255)
    ImageDraw.Draw(ed).text(c, spec["text"], font=font, anchor="mm", fill=255, stroke_width=S * 2, stroke_fill=255)
    ta = np.array(im.resize((W, H), Image.LANCZOS)).astype(np.float32)[..., None] / 255
    te = np.array(ed.resize((W, H), Image.LANCZOS)).astype(np.float32)[..., None] / 255
    col = np.array(spec.get("color", [250, 250, 250]), np.float32)
    out = frames.copy()
    for i in range(spec.get("from", 0), spec.get("to", n - 1) + 1):
        reg = frames[i, y0:y1, x0:x1]
        lum = reg.mean(2)
        bright = lum > spec.get("bright", 120)
        if "delta" in spec:                                # faint letters: above their row's background
            bright |= lum - np.median(lum, 1, keepdims=True) > spec["delta"]
        same = (np.abs(reg.astype(np.int16) - last[y0:y1, x0:x1]).max(2) < 60) & letters_last
        if bright.sum() < 0.08 * nl:
            continue
        bad = grow(bright, 2)
        g = out[i]
        for yy in range(y1 - y0):                         # each row: the band's own colour there
            ok = ~bad[yy]
            if ok.sum() >= 4:
                g[y0 + yy, x0:x1][bad[yy]] = np.median(reg[yy][ok], 0).astype(np.uint8)
            else:
                g[y0 + yy, x0:x1][bad[yy]] = np.median(reg[yy], 0).astype(np.uint8)
        if same.sum() >= 0.5 * nl or bright.sum() >= 0.3 * nl:
            gg = g.astype(np.float32)
            gg = gg * (1 - te * 0.8)
            gg = gg * (1 - ta) + col * ta
            out[i] = gg.clip(0, 255).astype(np.uint8)
    return out


def edit(frames, spec):
    for part in spec.get("parts", [spec]):
        frames = (edit_band if part["type"] == "band" else edit_plate)(frames, part)
    return frames


def new_clip(clip, spec):
    sfd = moviefix.original(clip)
    with tempfile.TemporaryDirectory() as tmp:
        frames = moviefix.decode(sfd, tmp)
        edited = edit(frames, spec)
        room = sum(b - a for a, b in moviefix.video_packets(sfd))
        kbps = int(room * 8 / (len(frames) / 30) / 1000 * 0.93)
        for _ in range(8):
            es = moviefix.encode(edited, tmp, kbps, moviefix.limits(sfd))
            if len(es) <= room:
                break
            kbps = int(kbps * 0.92)
        new = moviefix.rebuild(sfd, es)
        if len(moviefix.decode(new, tmp)) != len(frames):
            raise AssertionError("%s: picture count changed" % clip)
    return new, kbps


def spec_for(clip):
    """this clip's banner spec, or None."""
    if not os.path.exists(SPEC):
        return None
    return json.load(open(SPEC, encoding="utf-8")).get(clip)


def files(log=print, only=None):
    import hashlib
    if not os.path.exists(SPEC):
        return {}
    os.makedirs(moviefix.CACHE, exist_ok=True)
    me = open(os.path.abspath(__file__), "rb").read() + open(moviefix.__file__, "rb").read()
    skip = set(json.load(open(moviefix.SPEC, encoding="utf-8"))) if os.path.exists(moviefix.SPEC) else set()
    out = {}      # clips with subtitles too are done by tools/moviefix.py (which calls edit() here)
    for clip, spec in json.load(open(SPEC, encoding="utf-8")).items():
        if clip.startswith("_") or (only and clip not in only) or clip in skip:
            continue
        key = hashlib.sha1(me + json.dumps(spec, sort_keys=True).encode()).hexdigest()[:16]
        path = os.path.join(moviefix.CACHE, "%s_%s.SFD" % (clip, key))
        if not os.path.exists(path):
            for old in os.listdir(moviefix.CACHE):
                if old.startswith(clip + "_"):
                    os.remove(os.path.join(moviefix.CACHE, old))
            new, kbps = new_clip(clip, spec)
            open(path, "wb").write(new)
            log("banner: %s re-encoded at %d kbit/s" % (clip, kbps))
        out[clip + ".SFD"] = open(path, "rb").read()
    return out


def main(argv):
    if argv and argv[0] == "preview":
        clip, outdir = argv[1], argv[2]
        os.makedirs(outdir, exist_ok=True)
        spec = json.load(open(SPEC, encoding="utf-8"))[clip]
        with tempfile.TemporaryDirectory() as tmp:
            fr = moviefix.decode(moviefix.original(clip), tmp)
            if len(argv) > 3:
                ed = edit(fr, spec)
            else:
                ed = moviefix.decode(new_clip(clip, spec)[0], tmp)
        n, H, W = ed.shape[:3]
        picks = list(range(0, n, max(1, n // 12)))[:12] + [n - 1]
        sheet = Image.new("RGB", (W * 3 // 2 * 3, H * 3 // 2 * ((len(picks) + 2) // 3)))
        for k, i in enumerate(picks):
            sheet.paste(Image.fromarray(ed[i]).resize((W * 3 // 2, H * 3 // 2)),
                        ((k % 3) * W * 3 // 2, (k // 3) * H * 3 // 2))
        sheet = sheet.resize((sheet.width * 2 // 3, sheet.height * 2 // 3))
        sheet.save(os.path.join(outdir, clip + ".png"))
        Image.fromarray(ed[-1]).save(os.path.join(outdir, clip + "_last.png"))
        print(n, "pictures ->", outdir)
    else:
        print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
