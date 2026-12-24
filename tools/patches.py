"""Program patches (SLPS_257.46), applied by tools/build.py on top of the original program.

- script/words_widths.json: piece widths in the word-piece tables (from tools/wordgen.py).
- script/sounddemo.json: subtitles for the Sound Demo voices (tools/sdsubs.py: code + lines + one hook).
- script/overlay.json + movies/cards/banners.json: English drawn over the movies (tools/overlay.py).
- script/msg_patches.json: message layout records (from tools/msgfix.py): "data" = 16-bit values in the layout
  scripts, "code" = the 16-bit immediate of an instruction (addiu reg, zero, n).
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from game import BOOT, LOAD, ROOT, local_path  # noqa: E402


def va2off(a):
    return a - LOAD + 0x80


def apply(log=print):
    """-> patched program bytes, or None when nothing is patched."""
    d = bytearray(open(local_path(BOOT), "rb").read())
    n = 0
    p = os.path.join(ROOT, "script", "words_widths.json")
    if os.path.exists(p):
        for a, w in json.load(open(p)).items():
            o = va2off(int(a, 16))
            old = struct.unpack_from("<h", d, o)[0]
            if not 0 < w <= old:
                raise ValueError("width at %s: %d -> %d" % (a, old, w))
            struct.pack_into("<h", d, o, w)
            n += 1
    m = 0
    p = os.path.join(ROOT, "script", "msg_patches.json")
    if os.path.exists(p):
        mp = json.load(open(p))
        for a, v in mp["data"].items():
            struct.pack_into("<h", d, va2off(int(a, 16)), v)
            m += 1
        for a, v in mp["code"].items():
            o = va2off(int(a, 16))
            ins = struct.unpack_from("<I", d, o)[0]
            if ins >> 26 != 9 or (ins >> 21) & 31 != 0:
                raise ValueError("not an addiu reg, zero, n at %s" % a)
            struct.pack_into("<I", d, o, (ins & 0xFFFF0000) | (v & 0xFFFF))
            m += 1
    n += m
    import sdsubs
    n += sdsubs.apply(d, va2off, log)
    m0 = n
    import overlay
    n += overlay.apply(d, va2off, log)
    log("program: %d piece widths, %d message values" % (m0 - m, m))
    return bytes(d) if n else None
