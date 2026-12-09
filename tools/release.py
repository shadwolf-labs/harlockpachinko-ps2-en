#!/usr/bin/env python3
"""Release: make the xdelta (VCDIFF) patch from the Redump image to the translated disc, check it by applying
it to the original, and write work/release/ (patch + README.txt with checksums). Adapted from Yamato game 4's
tools/release.py for this 3.9 GB DVD image: everything is read in 1 MiB windows (never the whole disc in RAM).

  python -X utf8 -I tools/release.py VERSION [--disc FILE.iso]      (default disc: test_j.iso)

The build writes every changed file in place (same size image, plain 2048-byte DVD sectors), so the plain
tools/vcdiff.py windows (same range of the original as source) are enough; each window carries xdelta3's
Adler-32, so a wrong source file is refused by xdelta3 / Delta Patcher.
"""
import hashlib
import os
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import game  # noqa: E402
import vcdiff  # noqa: E402
from game import ROOT  # noqa: E402

NAME = "CR Fever Captain Harlock"                       # public name (user, 2026-12-07)
SRC_SIZE = 4088856576                                    # Redump disc 98454, NOTES.md
SRC_MD5 = "537753c85b13e54c8786523731c43609"
SRC_SHA1 = "205ee0f0458133e41b5ccdba605b4b8b876ed282"
HDR = b"\xd6\xc3\xc4\x00\x00"                     # VCDIFF magic, no header extras


class Sums:
    def __init__(self):
        self.n, self.crc, self.md5, self.sha1 = 0, 0, hashlib.md5(), hashlib.sha1()

    def add(self, b):
        self.n += len(b); self.crc = zlib.crc32(b, self.crc); self.md5.update(b); self.sha1.update(b)

    def __str__(self):
        return "%d bytes, CRC32 %08X, MD5 %s, SHA-1 %s" % (self.n, self.crc, self.md5.hexdigest(),
                                                            self.sha1.hexdigest())


def main(argv):
    version = argv[0]
    disc = argv[argv.index("--disc") + 1] if "--disc" in argv else os.path.join(ROOT, "test_j.iso")
    out = os.path.join(ROOT, "work", "release")
    os.makedirs(out, exist_ok=True)
    assert os.path.getsize(game.ORIGINAL) == SRC_SIZE == os.path.getsize(disc)
    pname = "%s.English.%s.xdelta" % (NAME.replace(" ", "."), version)
    ppath = os.path.join(out, pname)
    ss, ts = Sums(), Sums()
    changed = 0
    with open(game.ORIGINAL, "rb") as fs, open(disc, "rb") as ft, open(ppath, "wb") as fp:
        fp.write(HDR)
        for o in range(0, SRC_SIZE, vcdiff.WIN):
            s, t = fs.read(vcdiff.WIN), ft.read(vcdiff.WIN)
            ss.add(s); ts.add(t)
            changed += s != t
            fp.write(vcdiff.window(s, t, o))
    assert ss.md5.hexdigest() == SRC_MD5 and ss.sha1.hexdigest() == SRC_SHA1, "not the Redump image"
    print("original (Redump 98454):", ss)
    print("translated disc:", ts)
    print("patch %s: %.2f MB, %d of %d MiB windows changed" % (pname, os.path.getsize(ppath) / 1e6, changed,
                                                               SRC_SIZE // vcdiff.WIN), flush=True)
    # check: apply the patch to the original, window by window, and compare with the disc
    patch = open(ppath, "rb").read()
    assert patch[:5] == HDR
    p, k = 5, Sums()
    with open(game.ORIGINAL, "rb") as fs, open(disc, "rb") as ft:
        while p < len(patch):
            q = p + 1
            ssz, q = vcdiff.rint(patch, q); spos, q = vcdiff.rint(patch, q); enc, q = vcdiff.rint(patch, q)
            end = q + enc
            fs.seek(spos)
            seg = fs.read(ssz)
            t = apply_window(patch[p:end], seg)
            assert t == ft.read(len(t)), "patch does not reproduce the disc at %d" % spos
            k.add(t)
            p = end
    assert k.md5.hexdigest() == ts.md5.hexdigest()
    print("patch applied to the Redump image gives the translated disc:", k)
    open(os.path.join(out, "README.txt"), "w", encoding="utf-8", newline="\r\n").write(
        "%s (PS2) - English translation %s by shadwolf-labs\n"
        "(original title: Hisshou Pachinko*Pachi-Slot Kouryaku Series Vol. 9: CR Fever Captain Harlock,\n"
        " D3 Publisher 2007, SLPS-25746)\n"
        "\n"
        "Apply \"%s\" with Delta Patcher or another xdelta patcher to the Redump image\n"
        "(redump.org disc 98454):\n"
        "  Hisshou Pachinko Pachi-Slot Kouryoku Series Vol. 9 - CR Fever Captain Harlock (Japan).iso\n"
        "  %s\n\n"
        "Patched image:\n  %s\n" % (NAME, version, pname, ss, k))
    print("->", out)
    return 0


def apply_window(win, seg):
    """one VCDIFF window (as written by vcdiff.window) applied to its source segment."""
    ssz, p = vcdiff.rint(win, 1)
    spos, p = vcdiff.rint(win, p)
    return vcdiff.apply(SegSource(spos, seg), HDR + win)


class SegSource:
    """a stand-in for the whole original: only [spos, spos+len(seg)) is real (all a window may read)."""
    def __init__(self, spos, seg):
        self.spos, self.seg = spos, seg

    def __getitem__(self, sl):
        assert sl.start == self.spos
        return self.seg[:sl.stop - sl.start]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
