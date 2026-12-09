"""Message layout scripts of the program (read by FUN_00264d20): records of 6 shorts
(screen x, y, u, v, w, h) drawing pieces of texture 0xe6d (TXD00001 #3) unless switched by (-5, id);
-1/-2/-3/-6 are control records, -4 ends. Prints each script with the Japanese of its pieces (from the words
files when given) so the sentences can be rebuilt.

  python -X utf8 tools/msgscript.py
"""
import json
import glob
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from game import BOOT, LOAD, ROOT, local_path  # noqa: E402

SCRIPTS = [0x388600, 0x3886C0, 0x388700, 0x388750, 0x3887A0, 0x3887E0, 0x388820, 0x388860, 0x388910, 0x388960,
           0x3889C0, 0x388A20, 0x388A80, 0x388AE0, 0x388B40, 0x388BA0, 0x388C70, 0x388D00, 0x388D80, 0x388E10,
           0x388E50, 0x388EA0, 0x388F00, 0x388F40, 0x388F80, 0x389040]
TEX = {0xE6D: "TXD00001.DAT/3", 0xE6E: "TXD00001.DAT/4", 0xE6C: "TXD00001.DAT/2"}


def read(d, a):
    o = a - LOAD + 0x80
    out, tex = [], 0xE6D
    while True:
        r = struct.unpack_from("<6h", d, o)
        o += 12
        if r[0] == -4:
            return out
        if r[0] == -5:
            tex = r[1] & 0xFFFF
            continue
        if r[0] < 0:
            out.append(("ctl", r[0]))
            continue
        out.append((tex, r))


def words():
    w = {}
    for p in glob.glob(os.path.join(ROOT, "script", "words", "*.json")):
        for k, v in json.load(open(p, encoding="utf-8")).items():
            for x in v:
                w[(k, tuple(x[0]))] = x[1]
    return w


def main():
    d = open(local_path(BOOT), "rb").read()
    w = words()
    for a in SCRIPTS:
        print("== %X" % a)
        for t, r in read(d, a):
            if t == "ctl":
                print("   ctl", r)
                continue
            sx, sy, u, v, ww, h = r
            key = TEX.get(t, "%X" % t)
            print("   %4d,%3d  %s %s  %s" % (sx, sy, key, [u, v, ww, h], w.get((key, (u, v, ww, h)), "?")))


if __name__ == "__main__":
    main()
