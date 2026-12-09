"""Release: build the disc without test hooks, make the xdelta (VCDIFF) patch against the original Redump .bin,
check it by applying it to the original, and write work/release/.

  python -X utf8 -I tools/release.py [VERSION]

The patch is made with tools/vcdiff.py windows (xdelta3-compatible, checks the source file). Moved files sit
elsewhere on the patched disc, so each 64-sector window takes its source from wherever the same data was on the
original disc (found by the 2048 data bytes of each sector); only sector headers/ECC and new data are stored.
"""
import hashlib
import zlib
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build
import paths
import vcdiff

SECTOR = 2352
WSEC = 16


def data_key(b, off):
    return hashlib.md5(b[off + 24:off + 24 + 2048]).digest()


def make(src, tgt, log=print):
    index = {}
    for s in range(len(src) // SECTOR):
        index.setdefault(data_key(src, s * SECTOR), s)
    zero = bytes(2048)
    zrun, z0 = 0, None          # first WSEC sectors in a row with all-zero data on the original (for blanked areas)
    for s in range(len(src) // SECTOR):
        zrun = zrun + 1 if src[s * SECTOR + 24:s * SECTOR + 2072] == zero else 0
        if zrun == WSEC:
            z0 = s - WSEC + 1
            break
    out = bytearray(b"\xd6\xc3\xc4\x00\x00")
    nsec = len(tgt) // SECTOR
    moved = 0
    for t0 in range(0, nsec, WSEC):
        n = min(WSEC, nsec - t0)
        tw = tgt[t0 * SECTOR:(t0 + n) * SECTOR]
        s0 = t0
        if src[t0 * SECTOR:(t0 + n) * SECTOR] != tw:
            # same place first; otherwise where this window's data came from
            same = sum(src[(t0 + k) * SECTOR + 24:(t0 + k) * SECTOR + 2072] == tgt[(t0 + k) * SECTOR + 24:(t0 + k) * SECTOR + 2072]
                       for k in range(0, n, 8))
            if same < (n + 7) // 8:
                votes = {}
                for k in range(0, n, 4):
                    s = index.get(data_key(tgt, (t0 + k) * SECTOR))
                    if s is not None and any(tgt[(t0 + k) * SECTOR + 24:(t0 + k) * SECTOR + 2072]):
                        votes[s - k] = votes.get(s - k, 0) + 1
                if not votes and z0 is not None and all(tgt[(t0 + k) * SECTOR + 24:(t0 + k) * SECTOR + 2072] == zero for k in range(n)):
                    s0 = z0
                    moved += 1
                elif votes:
                    best = max(votes, key=votes.get)
                    if votes[best] > same * 2 and 0 <= best and best + n <= len(src) // SECTOR:
                        s0 = best
                        moved += 1
        out += vcdiff.window(src[s0 * SECTOR:(s0 + n) * SECTOR], tw, s0 * SECTOR)
    log("%d windows, %d taken from another place on the original" % ((nsec + WSEC - 1) // WSEC, moved))
    return bytes(out)


# Redump source of each version (checked against Redump's PlayStation DAT, 2026-11-28). Each version is built
# from its own disc: run once per version (YM_VER=rev0 / rev1).
SOURCES = {
    "rev0": ("Uchuu Senkan Yamato - Haruka naru Hoshi Iscandar (Japan)", "946e26166319fe14db27ac784ebba119"),
    "rev1": ("Uchuu Senkan Yamato - Haruka naru Hoshi Iscandar (Japan) (Rev 1)", "6a90f1721c6176d42c6a3ac35f5d538d"),
}


def main():
    version = sys.argv[1] if len(sys.argv) > 1 else "test"
    title, md5 = SOURCES[paths.VER]
    src = open(paths.BIN, "rb").read()
    assert hashlib.md5(src).hexdigest() == md5, "not the Redump dump: " + paths.BIN
    cue = build.build("release_" + paths.VER, release=True)
    tgt = open(cue[:-4] + ".bin", "rb").read()
    out = os.path.join(paths.ROOT, "work", "release")
    os.makedirs(out, exist_ok=True)
    print("%s translated disc: %d bytes, crc32 %08X, md5 %s, sha1 %s" % (paths.VER, len(tgt), zlib.crc32(tgt),
          hashlib.md5(tgt).hexdigest(), hashlib.sha1(tgt).hexdigest()))
    patch = make(src, tgt)
    assert vcdiff.apply(src, patch) == tgt, "patch does not reproduce the disc"
    name = "%s [English %s].xdelta" % (title, version)
    open(os.path.join(out, name), "wb").write(patch)
    print("patch %s: %.1f MB; applied to the Redump dump it gives the translated disc" % (name, len(patch) / 1e6))
    shutil.copyfile(cue[:-4] + ".bin", os.path.join(out, "check_%s.bin" % paths.VER))   # for testing in patchers
    shutil.rmtree(os.path.dirname(cue))


if __name__ == "__main__":
    main()
