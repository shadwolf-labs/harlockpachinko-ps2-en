#!/usr/bin/env python3
"""
Read pictures out of the PS2 graphics chip's memory (GS local memory, 4 MB)
as saved in a PCSX2 save state (GS.bin). Game-independent.

The chip stores pictures in a swizzled order: pages of 2 KB, blocks of 256
bytes inside a page, columns inside a block (the "GS memory" layout from
Sony's GS manual, as implemented by every PS2 emulator). This tool knows
the 32-bit (PSMCT32) and 8-bit palette (PSMT8) layouts and 32-bit palettes
stored in CSM1 order. NOT YET CHECKED against a known picture: PCSX2's
hardware renderer saves only part of the memory (no frame buffer), and
the textures found there in save state 4 had already been replaced by
later uploads in the frame.

Usage:
  gsmem.py STATE.p2s TEX0 OUT.png [--offset N]
    TEX0: the TEX0 register value (hex) the picture was drawn with; the
    tool takes the base, width, format, size and palette from it.
"""
import struct
import sys
import zipfile

BLOCK32 = [0, 1, 4, 5, 16, 17, 20, 21, 2, 3, 6, 7, 18, 19, 22, 23,
           8, 9, 12, 13, 24, 25, 28, 29, 10, 11, 14, 15, 26, 27, 30, 31]
COLUMN_WORD32 = [0, 1, 4, 5, 8, 9, 12, 13, 2, 3, 6, 7, 10, 11, 14, 15]
BLOCK8 = BLOCK32
COLUMN_WORD8 = [
    [0, 1, 4, 5, 8, 9, 12, 13, 0, 1, 4, 5, 8, 9, 12, 13,
     2, 3, 6, 7, 10, 11, 14, 15, 2, 3, 6, 7, 10, 11, 14, 15,
     8, 9, 12, 13, 0, 1, 4, 5, 8, 9, 12, 13, 0, 1, 4, 5,
     10, 11, 14, 15, 2, 3, 6, 7, 10, 11, 14, 15, 2, 3, 6, 7],
    [8, 9, 12, 13, 0, 1, 4, 5, 8, 9, 12, 13, 0, 1, 4, 5,
     10, 11, 14, 15, 2, 3, 6, 7, 10, 11, 14, 15, 2, 3, 6, 7,
     0, 1, 4, 5, 8, 9, 12, 13, 0, 1, 4, 5, 8, 9, 12, 13,
     2, 3, 6, 7, 10, 11, 14, 15, 2, 3, 6, 7, 10, 11, 14, 15],
]
COLUMN_BYTE8 = [0] * 8 + [2] * 8 + [0] * 8 + [2] * 8 + [1] * 8 + [3] * 8 + [1] * 8 + [3] * 8


def addr32(x, y, bp, bw):
    """Word address of pixel (x, y) of a PSMCT32 picture (bp in 64-word
    blocks, bw in 64-pixel units)."""
    page = (x >> 6) + (y >> 5) * bw
    px, py = x & 63, y & 31
    block = BLOCK32[(px >> 3) + (py >> 3) * 8]
    bx, by = px & 7, py & 7
    return page * 2048 + bp * 64 + block * 64 + (by >> 1) * 16 + COLUMN_WORD32[bx + (by & 1) * 8]


def addr8(x, y, bp, bw):
    """Byte address of pixel (x, y) of a PSMT8 picture."""
    page = (x >> 7) + (y >> 6) * (bw >> 1)
    px, py = x & 127, y & 63
    block = BLOCK8[(px >> 4) + (py >> 4) * 8]
    bx, by = px & 15, py & 15
    column = by >> 2
    i = bx + (by & 3) * 16
    word = page * 2048 + bp * 64 + block * 64 + column * 16 + COLUMN_WORD8[column & 1][i]
    return word * 4 + COLUMN_BYTE8[i]


def tex0_fields(v):
    return {"tbp": v & 0x3FFF, "tbw": (v >> 14) & 0x3F, "psm": (v >> 20) & 0x3F, "tw": (v >> 26) & 0xF,
            "th": (v >> 30) & 0xF, "tcc": (v >> 34) & 1, "tfx": (v >> 35) & 3, "cbp": (v >> 37) & 0x3FFF,
            "cpsm": (v >> 51) & 0xF, "csm": (v >> 55) & 1, "csa": (v >> 56) & 0x1F}


def read_picture(vram, tex0):
    """RGBA bytes (alpha as stored: 0x80 = opaque on the PS2) and size."""
    f = tex0_fields(tex0)
    w, h = 1 << f["tw"], 1 << f["th"]
    word = lambda a: struct.unpack_from("<I", vram, (a * 4) % len(vram))[0]
    out = bytearray(w * h * 4)
    if f["psm"] == 0x00:      # PSMCT32
        for y in range(h):
            for x in range(w):
                struct.pack_into("<I", out, 4 * (y * w + x), word(addr32(x, y, f["tbp"], f["tbw"])))
    elif f["psm"] == 0x13:    # PSMT8 with a 32-bit palette
        clut = []
        for i in range(256):
            j = (i & ~0x18) | ((i & 8) << 1) | ((i & 16) >> 1) if f["csm"] == 0 else i
            clut.append(word(addr32(j & 15, j >> 4, f["cbp"], 1)))
        for y in range(h):
            for x in range(w):
                idx = vram[addr8(x, y, f["tbp"], f["tbw"]) % len(vram)]
                struct.pack_into("<I", out, 4 * (y * w + x), clut[idx])
    else:
        raise SystemExit("picture format %#x not handled yet" % f["psm"])
    return bytes(out), w, h


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 3:
        print(__doc__)
        return 2
    gs = zipfile.ZipFile(argv[0]).read("GS.bin")
    off = int(argv[argv.index("--offset") + 1]) if "--offset" in argv else len(gs) - 4 * 1024 * 1024
    vram = gs[off:off + 4 * 1024 * 1024]
    rgba, w, h = read_picture(vram, int(argv[1], 16))
    # PS2 alpha 0x80 = opaque: shown doubled for viewing
    view = bytearray(rgba)
    for i in range(3, len(view), 4):
        view[i] = min(255, view[i] * 2)
    from PIL import Image  # only for writing the picture
    Image.frombytes("RGBA", (w, h), bytes(view)).save(argv[2])
    print("%s: %dx%d, %s" % (argv[2], w, h, tex0_fields(int(argv[1], 16))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
