"""Interactive-by-script probe of the movie players (invisible PCSX2). A step list like tools/run.py plus
  mov:NAME      state of the 3 movie players and, for one with a picture, its RGB buffer as NAME_pN.png
"""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, "ps2")]
import numpy as np
from PIL import Image

def block(p, a, n):
    return struct.pack("<%dI" % (n // 4), *p.pine.read32_many(list(range(a, a + n, 4))))

def players(p):
    return [p.pine.read32(0x4EA998 + 4 * i) for i in range(3)]

def info(p, q):
    w = struct.unpack("<64I", block(p, q, 256))
    f = w[16:]
    return dict(chain=w[0], handle=w[1], mode=w[0x37], csc=w[0x35], fmt=w[12], buf=f[0], no=f[1], w=f[3], h=f[4],
                fps=f[8], tot=f[9], cc=f[12], fno=f[13], f=list(f[:16]))

def picture(p, i):
    w, h = i["w"], i["h"]
    b16 = i["mode"] == 2
    n = 512 if b16 else 1024
    base = (i["csc"] if b16 else i["buf"]) & 0x1FFFFFF
    raw = block(p, base, (w // 16) * (h // 16) * n)
    im = np.zeros((h, w, 3), np.uint8)
    for k in range((w // 16) * (h // 16)):
        mx, my = k // (h // 16), k % (h // 16)
        if b16:
            m = np.frombuffer(raw, "<u2", 256, k * n).reshape(16, 16)
            t = np.stack([(m & 31) << 3, (m >> 5 & 31) << 3, (m >> 10 & 31) << 3], 2)
        else:
            t = np.frombuffer(raw, np.uint8, 1024, k * n).reshape(16, 16, 4)[:, :, :3]
        im[my * 16:my * 16 + 16, mx * 16:mx * 16 + 16] = t
    return Image.fromarray(im)
