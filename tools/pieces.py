"""Word pieces: which rectangles the game cuts out of each word-atlas picture.

The program holds tables of piece rectangles (x, y, width, height as 16-bit numbers) at $385E00-$388800
(see NOTES.md). A table rectangle belongs to a picture when it fits it exactly: content inside, near its left and
right edges, and fully transparent columns just outside it (pieces are packed with 1-pixel gaps).

  python -X utf8 tools/pieces.py scan          -> work/pieces.json {"TXD00004.DAT/14": [[table address,x,y,w,h], ...]}
  python -X utf8 tools/pieces.py show TXD N    -> work/pieces/TXDxxxxx_NNN.png (rectangles drawn, numbered)
"""
import json
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import txd  # noqa: E402
from game import ROOT, local_path, BOOT, LOAD  # noqa: E402

TABLES = (0x385E00, 0x388800)
OUT = os.path.join(ROOT, "work", "pieces.json")


def table_entries():
    """every 8-byte entry of the table area in order: (address, (x, y, w, h)) or (address, None)."""
    d = open(local_path(BOOT), "rb").read()
    out = []
    for a in range(TABLES[0], TABLES[1], 8):
        o = a - LOAD + 0x80
        u, v, w, h = struct.unpack("<4h", d[o:o + 8])
        ok = u >= 0 and v >= 0 and 3 <= w <= 512 and 6 <= h <= 64
        out.append((a, (u, v, w, h) if ok else None))
    return out


def loose(a, q):
    u, v, w, h = q
    H, W = a.shape
    if u + w > W or v + h > H:
        return False
    r = a[v:v + h, u:u + w]
    return r.mean() >= 0.05 and r[:, :4].any() and r[:, -4:].any()


def fits(a, q):
    u, v, w, h = q
    H, W = a.shape
    if u + w > W or v + h > H:
        return False
    r = a[v:v + h, u:u + w]
    if r.mean() < 0.05 or not r[:, :3].any() or not r[:, -3:].any() or not r[:3].any() or not r[-4:].any():
        return False
    if u > 0 and a[v:v + h, u - 1].any():
        return False
    if u + w < W and a[v:v + h, u + w].any():
        return False
    return True


# texture ID -> table start, from the program's lookup function FUN_00259880; IDs $E6A.. = TXD00001 #0..,
# then TXD00002 (5), TXD00003 (11), TXD00004 (25) in order
LOOKUP = {0xE6B: 0x385F70, 0xE86: 0x3866D0, 0xE87: 0x386720, 0xE88: 0x386740, 0xE89: 0x386780, 0xE8A: 0x3867D0,
          0xE8B: 0x386960, 0xE8C: 0x386F30, 0xE8D: 0x386FE0, 0xE7B: 0x3871B0, 0xE8E: 0x387210, 0xE8F: 0x387280,
          0xE90: 0x387380, 0xE91: 0x387430, 0xE92: 0x3874D0, 0xE93: 0x387580, 0xE6C: 0x387670, 0xE6D: 0x387720,
          0xE6E: 0x3878E0, 0xE94: 0x387930, 0xE95: 0x387960, 0xE96: 0x387990, 0xE97: 0x3879A0, 0xE98: 0x3879C0,
          0xE7C: 0x3879D0, 0xE6F: 0x387A40, 0xE7F: 0x387AB0, 0xE80: 0x387BB0, 0xE81: 0x387CE0, 0xE9B: 0x388410,
          0xE70: 0x3885C0}
# other tables in the area (found by address in the code), owner found by fit
OTHER = (0x385EA8, 0x386010, 0x386040, 0x386070, 0x386080, 0x3860A0, 0x3860D0)
ENDS = sorted(set(LOOKUP.values()) | set(OTHER) | {0x385F18, 0x3860E0, 0x388600})


def tex_of_id(i):
    n = i - 0xE6A
    for name, cnt in (("TXD00001.DAT", 12), ("TXD00002.DAT", 5), ("TXD00003.DAT", 11), ("TXD00004.DAT", 25)):
        if n < cnt:
            return name, n
        n -= cnt
    return None


def table_at(ents, start):
    end = min(e for e in ENDS if e > start)
    return [(a, q) for a, q in ents if start <= a < end and q is not None]


def scan():
    ents = table_entries()
    masks = {}
    for t in (1, 2, 3, 4):
        name = "TXD%05d.DAT" % t
        data = open(os.path.join(ROOT, "work", "media", name), "rb").read()
        for k, ups in enumerate(txd.parse(data)):
            rgba, _ = txd.decode(data, ups)
            masks["%s/%d" % (name, k)] = rgba[..., 3] > 0
    res = {}
    for i, start in LOOKUP.items():
        name, k = tex_of_id(i)
        res.setdefault("%s/%d" % (name, k), []).extend([[a] + list(q) for a, q in table_at(ents, start)])
    for start in OTHER:
        tab = table_at(ents, start)
        best = max(masks, key=lambda key: (sum(fits(masks[key], q) for _, q in tab), sum(loose(masks[key], q) for _, q in tab)))
        res.setdefault(best, []).extend([[a] + list(q) for a, q in tab])
        print("table %X -> %s" % (start, best))
    json.dump(res, open(OUT, "w"), indent=0)
    for k, v in res.items():
        bad = sum(not loose(masks[k], q[1:]) for q in v)
        print(k, len(v), "pieces", ("%d look empty/out of range" % bad) if bad else "")


def scan_by_fit():
    ents = table_entries()
    res = {}
    for t in range(11):
        name = "TXD%05d.DAT" % t
        data = open(os.path.join(ROOT, "work", "media", name), "rb").read()
        for k, ups in enumerate(txd.parse(data)):
            rgba, _ = txd.decode(data, ups)
            a = rgba[..., 3] > 0
            if a.mean() > 0.8:
                continue
            # runs of consecutive table entries that fit loosely, kept when at least half fit strictly
            got, run = [], []
            for addr, q in ents + [(0, None)]:
                if q is not None and loose(a, q):
                    run.append((addr, q))
                    continue
                if len(run) >= 2 and sum(fits(a, x[1]) for x in run) * 2 >= len(run):
                    got += run
                run = []
            if got:
                res["%s/%d" % (name, k)] = [[x[0]] + list(x[1]) for x in got]
    json.dump(res, open(OUT, "w"), indent=0)
    for k, v in res.items():
        print(k, len(v))


def unique(lst):
    out = []
    for x in lst:
        q = tuple(x[1:])
        if q not in out:
            out.append(q)
    return out


def skeleton(name, k):
    """the piece list of one picture as a words-file entry to fill in."""
    res = json.load(open(OUT))
    return [[list(q), "", None] for q in unique(res.get("%s/%d" % (name, k), []))]


def show(name, k):
    from PIL import Image, ImageDraw
    res = json.load(open(OUT))
    data = open(os.path.join(ROOT, "work", "media", name), "rb").read()
    rgba, _ = txd.decode(data, txd.parse(data)[k])
    im = Image.fromarray(rgba, "RGBA")
    bg = Image.new("RGBA", im.size, (0, 70, 0, 255))
    bg.alpha_composite(im)
    s = 3
    bg = bg.resize((im.width * s, im.height * s), Image.NEAREST)
    d = ImageDraw.Draw(bg)
    for i, (u, v, w, h) in enumerate(unique(res.get("%s/%d" % (name, k), []))):
        c = [(255, 255, 0), (0, 255, 255), (255, 128, 0), (255, 255, 255)][i % 4]
        d.rectangle([u * s, v * s, (u + w) * s - 1, (v + h) * s - 1], outline=c)
        d.text((u * s + 2, v * s + 1), str(i), fill=c)
    os.makedirs(os.path.join(ROOT, "work", "pieces"), exist_ok=True)
    p = os.path.join(ROOT, "work", "pieces", "%s_%03d.png" % (name[:8], k))
    bg.save(p)
    print(p)


if __name__ == "__main__":
    if sys.argv[1] == "scan":
        scan()
    else:
        show(sys.argv[2], int(sys.argv[3]))
