"""Character / ship profile cards in the jackpot-round movies (MVCH1500-1553, blue versions): the Japanese
name in the bar, the description lines and the ship data become English.

The card's text is found in the clip's last picture (white letters with a black edge); its lines are grouped
by rows. Every picture where a line shows (it slides in with the card) gets that line's letters refilled from
around them and the English drawn; re-encoding as tools/moviefix.py does.

Every card has the same layout ("kind": "char" or "ship"): a name bar and a text area (REGIONS). In each
area the letters are the white pixels with a black edge next to them, in the clip's last picture.

script/cards.json: {"MVCH1500": {"kind": "char", "name": "Tadashi Daiba", "text": "Son of ..."}}: "text" is
wrapped to the area; for ships "text" is a list of lines (a line starting with "^" is centred), "rows": [y0, y1]
the rows of the Japanese text, "span": [y, y] the centres of its first and last line.

  python -X utf8 tools/cardfix.py preview CLIP OUTDIR  edited pictures (opening and last)
"""
import json
import os
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import moviefix  # noqa: E402
from game import ROOT  # noqa: E402

SPEC = os.path.join(ROOT, "script", "cards.json")
W, H = moviefix.W, moviefix.H
FONT = moviefix.FONT


def grow(m, n):
    g = m.copy()
    for d in range(1, n + 1):
        g[d:] |= m[:-d]; g[:-d] |= m[d:]; g[:, d:] |= m[:, :-d]; g[:, :-d] |= m[:, d:]
    return g


def text_mask(f):
    lum = f.mean(2)
    white = lum > 150
    dark = lum < 70
    letters = white & grow(dark, 2)
    edge = (lum < 140) & grow(letters, 4)           # the black edge, with its soft rim
    return grow(letters | edge, 1)


REGIONS = {                         # (x0, y0, x1, y1): machine clips 432x320, gallery clips 640x480
    "char": {"name": (57, 168, 247, 190), "text": (24, 199, 296, 262)},     # name: inside the blue bar
    "ship": {"name": (60, 234, 254, 256), "text": (250, 26, 418, 208)},
    "gchar": {"name": (82, 236, 368, 263), "text": (34, 270, 428, 360)},
    "gship": {"name": (86, 326, 384, 353), "text": (392, 40, 636, 300)},
}
SCALE = {"char": 1.0, "ship": 1.0, "gchar": 1.42, "gship": 1.42}     # letter size


def lines_of(m):
    """row groups (y0, y1) of the letters in mask m."""
    on = m.sum(1) >= 2
    out, y = [], 0
    while y < len(on):
        if on[y]:
            y0 = y
            while y < len(on) and on[y]:
                y += 1
            if out and y0 - out[-1][1] <= 2:
                out[-1] = (out[-1][0], y)
            else:
                out.append((y0, y))
        else:
            y += 1
    return [l for l in out if l[1] - l[0] >= 4]


def area_mask(last, box, area="text"):
    """letters of an area: in the text area white with a black edge; in the name bar (light letters with a
    glow, no edge) everything clearly brighter than the bar."""
    x0, y0, x1, y1 = box
    m = np.zeros((H, W), bool)
    if area == "name":
        m[y0:y1, x0:x1] = grow(last[y0:y1, x0:x1].mean(2) > 140, 1)
    else:
        m[y0:y1, x0:x1] = text_mask(last)[y0:y1, x0:x1]
    return m


def fill(f, bad, box, pad=4):
    """refill pixels `bad` of picture f (inside box) from the pixels around them."""
    x0, y0, x1, y1 = box
    x0, y0, x1, y1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
    reg = f[y0:y1, x0:x1].astype(np.float32)
    known = ~bad[y0:y1, x0:x1]
    for _ in range(80):
        if known.all():
            break
        acc = np.zeros_like(reg)
        n = np.zeros(known.shape, np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            sk = np.roll(known, (dy, dx), (0, 1))
            acc += np.roll(reg, (dy, dx), (0, 1)) * sk[..., None]
            n += sk
        new = (~known) & (n > 0)
        reg[new] = acc[new] / n[new][:, None]
        known |= new
    f[y0:y1, x0:x1] = reg.clip(0, 255).astype(np.uint8)


def bar_fill(f, bad, box):
    """name bar: refill with the bar's own colour in each row (the median of the blue pixels left)."""
    x0, y0, x1, y1 = box
    for y in range(y0, y1):
        row = f[y, x0:x1].astype(int)
        ok = ~bad[y, x0:x1] & (row[:, 2] > row[:, 0] + 20)
        if ok.sum() < 5:
            continue
        col = np.median(row[ok], 0).astype(np.uint8)
        f[y, x0:x1][bad[y, x0:x1]] = col


def wrap(text, font, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if cur and font.getlength(t) > width:
            lines.append(cur)
            cur = w
        else:
            cur = t
    return lines + ([cur] if cur else [])


def layout(kind, name, text, span=None):
    """[(line text, x, y, size, centred)] in picture pixels for the name and the text area."""
    out = []
    reg = REGIONS[kind]
    k = SCALE[kind]
    x0, y0, x1, y1 = reg["name"]
    size = round(15 * k)
    while ImageFont.truetype(FONT, size).getlength(name) > x1 - x0 - 16 * k and size > 9:
        size -= 1
    out.append((name, (x0 + x1) / 2, (y0 + y1) / 2, size, True, "name"))
    x0, y0, x1, y1 = reg["text"]
    if kind.endswith("char"):
        for size in [v * k for v in (12, 11.5, 11, 10.5, 10, 9.5, 9)]:
            ls = wrap(text, ImageFont.truetype(FONT, size), x1 - x0 - 12 * k)
            pitch = size * 1.5
            if len(ls) * pitch <= y1 - y0 + 2:
                break
        top = (y0 + y1) / 2 - pitch * (len(ls) - 1) / 2
        for n, l in enumerate(ls):
            out.append((l, x0 + 6 * k, top + n * pitch, size, False, "text"))
    else:
        size = 9.5 * k
        pitch = 13.5 * k
        top = y0 + 12 * k
        if span:                                   # over the same rows as the Japanese (covers the refill)
            top = span[0]
            pitch = max(pitch, min(19 * k, (span[1] - span[0]) / max(1, len(text) - 1)))
        for n, l in enumerate(text):
            c = l.startswith("^")
            out.append((l.lstrip("^"), (x0 + x1) / 2 if c else x0 + 6 * k, top + n * pitch, size, c, "text"))
    return out


def draw_layer(items):
    """{area: (alpha of letters, alpha of black edge)} at 4x then reduced."""
    S = 4
    res = {}
    for area in ("name", "text"):
        im = Image.new("L", (W * S, H * S), 0)
        ed = Image.new("L", (W * S, H * S), 0)
        di, de = ImageDraw.Draw(im), ImageDraw.Draw(ed)
        for t, x, y, size, centred, a in items:
            if a != area:
                continue
            font = ImageFont.truetype(FONT, int(size * S))
            anchor = "mm" if centred else "lm"
            di.text((x * S, y * S), t, font=font, fill=255, anchor=anchor)
            de.text((x * S, y * S), t, font=font, fill=255, anchor=anchor, stroke_width=int(S * 1.3), stroke_fill=255)
        res[area] = (np.array(im.resize((W, H), Image.LANCZOS)).astype(np.float32) / 255,
                     np.array(ed.resize((W, H), Image.LANCZOS)).astype(np.float32) / 255)
    return res


def card_tiles(f, ref, box, t=12):
    """pixels of box whose t x t tile still looks like the settled card (whole tile, not just the letters)."""
    x0, y0, x1, y1 = box
    out = np.zeros((H, W), bool)
    d = np.abs(f[y0:y1, x0:x1].astype(np.int16) - ref[y0:y1, x0:x1]).mean(2)
    for y in range(0, y1 - y0, t):
        for x in range(0, x1 - x0, t):
            if d[y:y + t, x:x + t].mean() < 18:
                out[y0 + y:y0 + y + t, x0 + x:x0 + x + t] = True
    return out


SLIDE = 8          # pictures before / after the settled card in which its text may be sliding
WIPE = 60          # pictures after it in which parts of it may still show (wiped away)


def edit(frames, spec, ref=None):
    """frames edited; ref = index of a picture with the card settled (default: the last)."""
    global W, H
    H, W = frames.shape[1:3]
    kind = spec.get("kind", "char")
    last = frames[-1 if ref is None else ref]
    span = spec.get("span")             # ships: centres of the first and last Japanese line
    items = layout(kind, spec["name"], spec["text"], span)
    layers = draw_layer(items)
    out = frames.copy()
    lastf = last.astype(np.int16)
    for area in ("name", "text"):
        box = REGIONS[kind][area]
        if area == "text" and "rows" in spec:    # ships: only the rows of the text (not the hull below)
            box = (box[0], spec["rows"][0], box[2], spec["rows"][1])
        m = area_mask(last, box, area)
        mg = grow(m, 1)
        x0, y0, x1, y1 = box
        mg[:y0] = False; mg[y1:] = False; mg[:, :x0] = False; mg[:, x1:] = False
        la, le = layers[area]
        npx = max(1, m.sum())
        sames, shown = [], []
        for i in range(len(frames)):          # how much of the Japanese shows, in place, in each picture
            sm = np.abs(frames[i, y0:y1, x0:x1].astype(np.int16) - lastf[y0:y1, x0:x1]).max(2) < 50
            full = np.zeros((H, W), bool)
            full[y0:y1, x0:x1] = sm
            sames.append(full)
            shown.append((full & m).sum() / npx)
        settled = [i for i, v in enumerate(shown) if v >= 0.55]
        if not settled:
            continue
        first, lastset = settled[0], settled[-1]
        for i in range(max(0, first - SLIDE), min(len(frames), lastset + WIPE + 1)):
            same, sh = sames[i], shown[i]
            g = out[i]
            if i > lastset and sh < 0.55:              # card being wiped away: the parts still in place
                tiles = card_tiles(frames[i], lastf, box)
                local = m & tiles
                if local.sum() < 0.01 * npx:
                    continue
                fill(g, mg & grow(local, 1), box) if area == "text" else bar_fill(g, mg & grow(local, 1), box)
                vis = tiles.astype(np.float32)[..., None]
                gg = g.astype(np.float32)
                gg = gg * (1 - le[..., None] * vis)
                gg = gg * (1 - la[..., None] * vis) + 250 * la[..., None] * vis
                out[i] = gg.clip(0, 255).astype(np.uint8)
                continue
            if i > lastset + SLIDE:
                continue
            if sh < 0.55 and area == "text":            # card sliding in or out: its letters shifted
                own = area_mask(frames[i], box, area)
                if own.sum() > 0.1 * npx:
                    best = max(range(-45, 46), key=lambda dy: (own & np.roll(m, dy, 0)).sum())
                    if (own & np.roll(m, best, 0)).sum() >= 0.5 * own.sum():
                        fill(g, own, box)
                        ys = np.nonzero(own.any(1))[0]
                        keep = np.zeros((H, 1), np.float32)
                        keep[ys.min():ys.max() + 1] = 1
                        sa, se = np.roll(la, best, 0) * keep, np.roll(le, best, 0) * keep
                        gg = g.astype(np.float32)
                        gg = gg * (1 - se[..., None])
                        gg = gg * (1 - sa[..., None]) + 250 * sa[..., None]
                        out[i] = gg.clip(0, 255).astype(np.uint8)
                        continue
            if sh < 0.12:
                continue
            if area == "name":
                bar_fill(g, mg & grow(same & m, 1), box)
            else:
                fill(g, mg & grow(same & m, 1), box)
            if sh >= 0.55:
                gg = g.astype(np.float32)
                gg = gg * (1 - le[..., None])
                gg = gg * (1 - la[..., None]) + 250 * la[..., None]
                out[i] = gg.clip(0, 255).astype(np.uint8)
    return out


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
        n = len(moviefix.decode(new, tmp))
        if n != len(frames):
            raise AssertionError("%s: re-encoded clip has %d pictures, original %d" % (clip, n, len(frames)))
    return new, kbps, edited


def files(log=print):
    """{name.SFD: bytes}, cached in work/movcache like tools/moviefix.py."""
    import hashlib
    if not os.path.exists(SPEC):
        return {}
    os.makedirs(moviefix.CACHE, exist_ok=True)
    me = open(os.path.abspath(__file__), "rb").read() + open(moviefix.__file__, "rb").read()
    out = {}
    for clip, spec in json.load(open(SPEC, encoding="utf-8")).items():
        if clip.startswith("_"):
            continue
        key = hashlib.sha1(me + json.dumps(spec, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]
        path = os.path.join(moviefix.CACHE, "%s_%s.SFD" % (clip, key))
        if not os.path.exists(path):
            for old in os.listdir(moviefix.CACHE):
                if old.startswith(clip + "_"):
                    os.remove(os.path.join(moviefix.CACHE, old))
            new, kbps, _ = new_clip(clip, spec)
            open(path, "wb").write(new)
            log("card: %s re-encoded at %d kbit/s" % (clip, kbps))
        out[clip + ".SFD"] = open(path, "rb").read()
    return out


def main(argv):
    if argv and argv[0] == "preview":
        clip, outdir = argv[1], argv[2]
        os.makedirs(outdir, exist_ok=True)
        spec = json.load(open(SPEC, encoding="utf-8"))[clip]
        if len(argv) > 3:                       # quick: no re-encode
            with tempfile.TemporaryDirectory() as tmp:
                fr = moviefix.decode(moviefix.original(clip), tmp)
            ed = edit(fr, spec)
        else:
            new, kbps, _ = new_clip(clip, spec)
            with tempfile.TemporaryDirectory() as tmp:
                ed = moviefix.decode(new, tmp)
        n = len(ed)
        picks = list(range(max(0, n - 115), n - 95, 2)) + [n - 1]
        sheet = Image.new("RGB", (W * 2, H * ((len(picks) + 1) // 2)))
        for k, i in enumerate(picks):
            sheet.paste(Image.fromarray(ed[i]), ((k % 2) * W, (k // 2) * H))
        sheet.save(os.path.join(outdir, clip + ".png"))
        Image.fromarray(ed[-1]).save(os.path.join(outdir, clip + "_last.png"))
        print(n, "pictures ->", outdir)
    else:
        print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
