"""RenderWare PS2 texture dictionaries (MODELS/MDATA.PGP: CH_3D\\3D.TXD = the 3D pachinko machine's textures).

Each texture's pixels and palette are GS upload packets (TRXPOS/TRXREG/TRXDIR + IMAGE), disguised the same way
as the TXD packs (tools/txd.py): an 8-bit picture uploaded as 32-bit of half width and height, a 4-bit one as
16-bit. Decoded through tools/txd.py's GS memory model.

  python -X utf8 tools/rwtxd.py pgp MDATA.PGP OUTDIR     extract the PGP's files (names, sizes)
  python -X utf8 tools/rwtxd.py png FILE.TXD OUTDIR       every texture as OUTDIR/NNN_name.png
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import txd  # noqa: E402


def pgp_entries(d):
    out, i = [], 0
    n = struct.unpack_from("<I", d, 0)[0]
    while len(out) < n:
        i = d.find(b"CH_3D\\", i, 0x40000)
        if i < 0:
            break
        name = d[i:d.find(b"\0", i)].decode("latin-1")
        size, off = struct.unpack_from("<II", d, i - 8)
        out.append((name, off, size))
        i += 1
    return out


def chunks(b, o, end):
    while o + 12 <= end:
        cid, size, _ver = struct.unpack_from("<III", b, o)
        yield cid, o + 12, size
        o += 12 + size


def uploads(b, o, end):
    """GIF upload packets in b[o:end]: list of dict(off, size, w, h)."""
    out = []
    while o + 80 <= end:
        lo, hi = struct.unpack_from("<QQ", b, o)
        if (lo & 0x7FFF) == 3 and (lo >> 60) == 1 and hi == 0xE and struct.unpack_from("<Q", b, o + 24)[0] == 0x51:
            trxreg = struct.unpack_from("<Q", b, o + 32)[0]
            img = struct.unpack_from("<Q", b, o + 64)[0]
            nloop = img & 0x7FFF
            out.append({"off": o + 80, "size": nloop * 16, "w": trxreg & 0xFFF, "h": (trxreg >> 32) & 0xFFF})
            o += 80 + nloop * 16
            continue
        o += 16
    return out


def textures(d):
    """-> list of (name, real w, h, depth, ups) where ups is a txd.decode upload list."""
    res = []
    cid, o, size = next(chunks(d, 0, len(d)))
    for c, o2, s2 in chunks(d, o, o + size):
        if c != 0x15:
            continue
        parts = list(chunks(d, o2, o2 + s2))
        names = [d[p[1]:p[1] + p[2]].split(b"\0")[0].decode("latin-1") for p in parts if p[0] == 2]
        rs = [p for p in parts if p[0] == 1][1]
        inner = list(chunks(d, rs[1], rs[1] + rs[2]))
        w, h, dep = struct.unpack_from("<III", d, inner[0][1])
        ups = uploads(d, inner[1][1], inner[1][1] + inner[1][2])
        if not ups:
            res.append((names[0], w, h, dep, None))
            continue
        pic = ups[0]
        nbytes = pic["size"]
        if pic["w"] == w and pic["h"] == h:            # uploaded in its real format
            psm = 0x13 if dep == 8 else 0x14
        else:
            psm = 0x00 if dep == 8 else 0x02
        u0 = dict(pic, psm=psm, dbp=0, dbw=max(1, (pic["w"] + 63) // 64))
        pal = ups[-1] if len(ups) > 1 else None
        u = [u0]
        if pal is not None:
            ppsm = 0x00 if pal["w"] * pal["h"] * 4 <= pal["size"] and pal["w"] * pal["h"] * 4 > pal["size"] - 16 else 0x02
            u.append(dict(pal, psm=ppsm, dbp=0, dbw=1))
        res.append((names[0], w, h, dep, u))
    return res


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    d = open(argv[1], "rb").read()
    os.makedirs(argv[2], exist_ok=True)
    if argv[0] == "pgp":
        for name, off, size in pgp_entries(d):
            p = os.path.join(argv[2], name.replace("\\", "_"))
            open(p, "wb").write(d[off:off + size])
        return 0
    if argv[0] == "png":
        from PIL import Image
        for i, (name, w, h, dep, ups) in enumerate(textures(d)):
            if ups is None:
                print("no upload:", name)
                continue
            try:
                if ups[0]["psm"] in (0x13, 0x14):        # direct: decode as indexed in real format
                    import numpy as np
                    g = txd.gs.GsMem()
                    im = ups[0]
                    g.write(0, im["dbw"], im["psm"], w, h, d[im["off"]:im["off"] + im["size"]])
                    idx = g.read(0, im["dbw"], im["psm"], w, h)
                    cl = ups[1]
                    ncol = 256 if dep == 8 else 16
                    pal = np.frombuffer(d[cl["off"]:cl["off"] + ncol * 4], "<u4")
                    pal = pal[txd.gs.csm1_order(ncol)]
                    rgba = txd.gs.ct32_to_rgba(pal)[idx]
                else:
                    rgba, _ = txd.decode(d, ups)
                Image.fromarray(rgba, "RGBA").save(os.path.join(argv[2], "%03d_%s.png" % (i, name)))
            except Exception as e:          # noqa: BLE001
                print("failed:", i, name, e)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
