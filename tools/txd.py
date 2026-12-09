#!/usr/bin/env python3
"""
TXD*.DAT picture packs (inside MEDIA.BIN): ready-made PS2 DMA chains that upload textures to the graphics chip.
Each texture = a header (DMA tags + BITBLTBUF for the picture, then for its palette) followed by the upload
blocks (TRXPOS/TRXREG/TRXDIR + IMAGE data) in the same order. Pictures are uploaded disguised as 16-bit
(really 4-bit, 16 colours) or 32-bit (really 8-bit, 256 colours) rectangles of half the width and height, so
they are replayed into a model of GS memory (tools/ps2/gs.py) and read back in their real format.

Usage:
  txd.py list FILE                 one line per texture: index, offset, upload format/size, real size
  txd.py png FILE OUTDIR           every texture as PNG (OUTDIR/NNNN.png)
  txd.py roundtrip FILE            check: decoding and re-encoding every picture gives the same bytes
"""
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "ps2"))
import gs  # noqa: E402


def parse(data):
    """-> list of textures; each a list of uploads (dict: bbl, psm, dbp, dbw, w, h, off, size)."""
    texs, pending, cur = [], [], None
    o, n = 0, len(data)
    while o + 16 <= n:
        lo, hi = struct.unpack_from("<QQ", data, o)
        if hi == 0x50 and lo < (1 << 62):                          # BITBLTBUF (A+D)
            if cur is None or cur["started"]:
                cur = {"uploads": [], "bbl": [], "started": False}
                texs.append(cur)
            cur["bbl"].append(lo)
            o += 16
            continue
        if (lo & 0xFFFFFFFF) == 3 and (lo >> 32) == 0x10000000 and hi == 0xE and cur is not None:
            # GIF tag: 3 x A+D (TRXPOS, TRXREG, TRXDIR), then the IMAGE tag
            trxreg = struct.unpack_from("<Q", data, o + 32)[0]
            img = struct.unpack_from("<Q", data, o + 64)[0]
            nloop = img & 0x7FFF
            w, h = trxreg & 0xFFF, (trxreg >> 32) & 0xFFF
            bb = cur["bbl"][len(cur["uploads"])] if len(cur["uploads"]) < len(cur["bbl"]) else cur["bbl"][-1]
            cur["started"] = True
            cur["uploads"].append({"dbp": (bb >> 32) & 0x3FFF, "dbw": (bb >> 48) & 0x3F, "psm": (bb >> 56) & 0x3F,
                                   "w": w, "h": h, "off": o + 80, "size": nloop * 16})
            o += 80 + nloop * 16
            continue
        o += 16
    return [t["uploads"] for t in texs if t["uploads"]]


def decode(data, ups):
    """-> RGBA numpy array of the picture (upload 0) with its palette (upload 1, if any), plus a description."""
    g = gs.GsMem()
    im = ups[0]
    g.write(im["dbp"], im["dbw"], im["psm"], im["w"], im["h"], data[im["off"]:im["off"] + im["size"]])
    if len(ups) < 2:                                   # no palette: a direct-colour picture
        v = g.read(im["dbp"], im["dbw"], im["psm"], im["w"], im["h"])
        rgba = gs.ct32_to_rgba(v) if im["psm"] == 0 else gs.ct16_to_rgba(v)
        return rgba, "direct %02x %dx%d" % (im["psm"], im["w"], im["h"])
    cl = ups[1]
    real = 0x13 if im["psm"] == 0x00 else 0x14         # 32-bit upload = 8-bit picture, 16-bit = 4-bit
    w, h = im["w"] * 2, im["h"] * 2
    idx = g.read(im["dbp"], im["dbw"] * 2, real, w, h)
    ncol = 256 if real == 0x13 else 16
    # the palette's upload address is relative (it can overlap the picture's): read it in upload order
    pal = np.frombuffer(data[cl["off"]:cl["off"] + cl["w"] * cl["h"] * (4 if cl["psm"] == 0 else 2)],
                        dtype="<u4" if cl["psm"] == 0 else "<u2")
    if pal.size < ncol:
        pal = np.concatenate([pal, np.zeros(ncol - pal.size, pal.dtype)])
    pal = pal[:ncol][gs.csm1_order(ncol)]
    prgba = gs.ct32_to_rgba(pal) if cl["psm"] == 0 else gs.ct16_to_rgba(pal)
    return prgba[idx], "%s %dx%d" % ("8bit" if real == 0x13 else "4bit", w, h)


def indexed(data, ups):
    """-> (index array h x w, palette RGBA (n x 4), palette entry order) for a paletted picture, else None."""
    if len(ups) < 2:
        return None
    im, cl = ups[0], ups[1]
    g = gs.GsMem()
    g.write(im["dbp"], im["dbw"], im["psm"], im["w"], im["h"], data[im["off"]:im["off"] + im["size"]])
    real = 0x13 if im["psm"] == 0x00 else 0x14
    idx = g.read(im["dbp"], im["dbw"] * 2, real, im["w"] * 2, im["h"] * 2).copy()
    ncol = 256 if real == 0x13 else 16
    pal = np.frombuffer(data[cl["off"]:cl["off"] + cl["w"] * cl["h"] * (4 if cl["psm"] == 0 else 2)],
                        dtype="<u4" if cl["psm"] == 0 else "<u2")
    if pal.size < ncol:
        pal = np.concatenate([pal, np.zeros(ncol - pal.size, pal.dtype)])
    pal = pal[:ncol][gs.csm1_order(ncol)]
    prgba = gs.ct32_to_rgba(pal) if cl["psm"] == 0 else gs.ct16_to_rgba(pal)
    return idx, prgba


def encode(data, ups, idx):
    """New bytes of the picture's upload block (same size) holding index array idx (h x w)."""
    im = ups[0]
    g = gs.GsMem()
    old = data[im["off"]:im["off"] + im["size"]]
    g.write(im["dbp"], im["dbw"], im["psm"], im["w"], im["h"], old)
    real = 0x13 if im["psm"] == 0x00 else 0x14
    g.write_array(im["dbp"], im["dbw"] * 2, real, im["w"] * 2, im["h"] * 2, idx)
    v = g.read(im["dbp"], im["dbw"], im["psm"], im["w"], im["h"])
    new = v.astype("<u4" if im["psm"] == 0 else "<u2").tobytes()
    return new + old[len(new):]


def replace(data, ups, idx):
    """data (bytearray) with the picture of texture ups replaced by idx, in place."""
    im = ups[0]
    data[im["off"]:im["off"] + im["size"]] = encode(bytes(data), ups, idx)
    return data


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    data = open(argv[1], "rb").read()
    texs = parse(data)
    if argv[0] == "list":
        for i, ups in enumerate(texs):
            print(i, " | ".join("%x psm%02x bp%x bw%d %dx%d" % (u["off"], u["psm"], u["dbp"], u["dbw"], u["w"], u["h"])
                                for u in ups))
        return 0
    if argv[0] == "roundtrip":                         # decode + encode every picture: must give the same bytes
        bad = 0
        for i, ups in enumerate(texs):
            r = indexed(data, ups)
            if r is None:
                continue
            im = ups[0]
            if encode(data, ups, r[0]) != data[im["off"]:im["off"] + im["size"]]:
                bad += 1
                print("differs:", i)
        print(len(texs), "textures,", bad, "differ")
        return 1 if bad else 0
    if argv[0] == "png":
        from PIL import Image
        os.makedirs(argv[2], exist_ok=True)
        for i, ups in enumerate(texs):
            rgba, desc = decode(data, ups)
            Image.fromarray(rgba, "RGBA").save(os.path.join(argv[2], "%04d.png" % i))
        print(len(texs), "textures")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
