#!/usr/bin/env python3
"""
Read a PS2 DMA chain (as sent to VIF1, the path to vector unit 1 and the
graphics chip) out of a PCSX2 save state, and decode what it carries.
Game-independent.

DMA source chain tags (16 bytes): bits 0-15 QWC (qwords of data), 28-30 ID
(0 refe, 1 cnt, 2 next, 3 ref, 4 refs, 5 call, 6 ret, 7 end), 32-62 ADDR.
With VIF1 the tag's upper 8 bytes are two VIF codes (sent when TTE is on;
games usually put NOPs or real codes there).

VIF codes (32-bit): bits 0-15 IMMEDIATE, 16-23 NUM, 24-30 CMD:
0 NOP, 1 STCYCL, 2 OFFSET, 3 BASE, 4 ITOP, 5 STMOD, 6 MSKPATH3, 7 MARK,
0x10 FLUSHE, 0x11 FLUSH, 0x13 FLUSHA, 0x14 MSCAL, 0x15 MSCALF, 0x17 MSCNT,
0x20 STMASK (+1 word), 0x30 STROW / 0x31 STCOL (+4 words), 0x4A MPG
(NUM x 8 bytes of microcode), 0x50 DIRECT / 0x51 DIRECTHL (IMMEDIATE
qwords of GIF packets for the graphics chip), 0x60-0x7F UNPACK (data into
VU memory; format vn/vl in CMD bits 0-3).

Usage:
  dmachain.py STATE.p2s START_ADDR [--tte] [--max-tags N]
"""
import collections
import struct
import sys
import zipfile

TAG_IDS = {0: "refe", 1: "cnt", 2: "next", 3: "ref", 4: "refs", 5: "call", 6: "ret", 7: "end"}
UNPACK_FORMATS = {0x0: "S-32", 0x1: "S-16", 0x2: "S-8", 0x4: "V2-32", 0x5: "V2-16", 0x6: "V2-8",
                  0x8: "V3-32", 0x9: "V3-16", 0xA: "V3-8", 0xC: "V4-32", 0xD: "V4-16", 0xE: "V4-8",
                  0xF: "V4-5"}
GS_REGS = {0x00: "PRIM", 0x01: "RGBAQ", 0x02: "ST", 0x03: "UV", 0x04: "XYZF2", 0x05: "XYZ2",
           0x06: "TEX0_1", 0x07: "TEX0_2", 0x08: "CLAMP_1", 0x09: "CLAMP_2", 0x0A: "FOG",
           0x0C: "XYZF3", 0x0D: "XYZ3", 0x14: "TEX1_1", 0x15: "TEX1_2", 0x16: "TEX2_1",
           0x18: "XYOFFSET_1", 0x1A: "PRMODECONT", 0x1B: "PRMODE", 0x1C: "TEXCLUT",
           0x22: "SCANMSK", 0x34: "MIPTBP1_1", 0x36: "MIPTBP2_1", 0x3B: "TEXA", 0x3D: "FOGCOL",
           0x3F: "TEXFLUSH", 0x40: "SCISSOR_1", 0x42: "ALPHA_1", 0x43: "ALPHA_2", 0x44: "DIMX",
           0x45: "DTHE", 0x46: "COLCLAMP", 0x47: "TEST_1", 0x48: "TEST_2", 0x49: "PABE",
           0x4A: "FBA_1", 0x4C: "FRAME_1", 0x4E: "ZBUF_1", 0x50: "BITBLTBUF", 0x51: "TRXPOS",
           0x52: "TRXREG", 0x53: "TRXDIR", 0x60: "SIGNAL", 0x61: "FINISH", 0x62: "LABEL"}


class Memory:
    def __init__(self, ee):
        self.ee = ee

    def read(self, addr, n):
        a = addr & 0x01FFFFFF  # main RAM is mirrored (cached / uncached addresses)
        return self.ee[a:a + n]

    def u32(self, addr):
        return struct.unpack("<I", self.read(addr, 4))[0]


def unpack_size(cmd, num, wl_cl=(1, 1)):
    """Bytes of data following an UNPACK code (num vectors)."""
    vn, vl = (cmd >> 2) & 3, cmd & 3
    if vn == 3 and vl == 3:  # V4-5: 16 bits per vector
        bits = 16
    else:
        bits = (32 >> vl) * (vn + 1)
    size = (num * bits + 31) // 32 * 4
    return size


def decode_gif(data, stats):
    """Walk GIF packets (tags of 16 bytes) in DIRECT data; count primitives
    and A+D register writes."""
    p = 0
    while p + 16 <= len(data):
        lo, hi = struct.unpack_from("<QQ", data, p)
        nloop = lo & 0x7FFF
        eop = (lo >> 15) & 1
        pre = (lo >> 46) & 1
        prim = (lo >> 47) & 0x7FF
        flg = (lo >> 58) & 3
        nreg = (lo >> 60) & 0xF or 16
        regs = [(hi >> (4 * i)) & 0xF for i in range(nreg)]
        p += 16
        if flg == 0:   # PACKED
            if regs == [0xE] * nreg:  # A+D: (data, register) pairs
                for i in range(nloop * nreg):
                    value, reg = struct.unpack_from("<QQ", data, p + 16 * i)
                    name = GS_REGS.get(reg & 0xFF, hex(reg & 0xFF))
                    stats["gs_reg"][name] += 1
                    if name in ("ALPHA_1", "TEST_1", "TEX1_1", "CLAMP_1", "ZBUF_1", "FBA_1", "FOGCOL",
                                "PRIM", "PABE", "TEXA", "COLCLAMP", "DTHE", "RGBAQ"):
                        stats["value " + name][value] += 1
            if pre:
                stats["gif_prim"][prim & 7] += 1
            p += 16 * nloop * nreg
        elif flg == 1:  # REGLIST
            p += (8 * nloop * nreg + 15) // 16 * 16
        else:           # IMAGE (texture upload)
            stats["gif_image_qwords"][0] += nloop
            p += 16 * nloop
        stats["gif_tags"][("PACKED", "REGLIST", "IMAGE", "IMAGE")[flg]] += 1
        if eop:
            break


def decode_vif(mem, data, stats, tte_codes=()):
    p = 0
    codes = list(tte_codes)
    while True:
        if codes:
            code = codes.pop(0)
        else:
            if p + 4 > len(data):
                break
            code = struct.unpack_from("<I", data, p)[0]
            p += 4
        cmd = (code >> 24) & 0x7F
        num = (code >> 16) & 0xFF
        imm = code & 0xFFFF
        if cmd & 0x60 == 0x60:
            fmt = UNPACK_FORMATS.get(cmd & 0xF, hex(cmd & 0xF))
            n = num or 256
            stats["unpack"][fmt] += 1
            p += unpack_size(cmd & 0xF, n)
            continue
        name = {0: "NOP", 1: "STCYCL", 2: "OFFSET", 3: "BASE", 4: "ITOP", 5: "STMOD", 6: "MSKPATH3",
                7: "MARK", 0x10: "FLUSHE", 0x11: "FLUSH", 0x13: "FLUSHA", 0x14: "MSCAL",
                0x15: "MSCALF", 0x17: "MSCNT", 0x20: "STMASK", 0x30: "STROW", 0x31: "STCOL",
                0x4A: "MPG", 0x50: "DIRECT", 0x51: "DIRECTHL"}.get(cmd, f"?{cmd:02x}")
        stats["vif"][name] += 1
        if cmd in (0x14, 0x15):
            stats["mscal_addr"][imm] += 1
        elif cmd == 0x20:
            p += 4
        elif cmd in (0x30, 0x31):
            p += 16
        elif cmd == 0x4A:
            stats["mpg"][(imm, num or 256)] += 1
            p += (num or 256) * 8
        elif cmd in (0x50, 0x51):
            q = (p + 15) // 16 * 16 if False else p
            n = (imm or 65536) * 16
            decode_gif(data[q:q + n], stats)
            p = q + n


def walk(mem, start, tte, max_tags, stats):
    addr, stack = start, []
    tags = 0
    while tags < max_tags:
        lo, hi = struct.unpack("<QQ", mem.read(addr, 16))
        qwc = lo & 0xFFFF
        tid = (lo >> 28) & 7
        taddr = (lo >> 32) & 0x7FFFFFFF
        stats["tag"][TAG_IDS[tid]] += 1
        tags += 1
        codes = [hi & 0xFFFFFFFF, hi >> 32] if tte else []
        if tid == 1:          # cnt: data follows the tag
            decode_vif(mem, mem.read(addr + 16, qwc * 16), stats, codes)
            addr = addr + 16 + qwc * 16
        elif tid == 2:        # next: data follows, then go to ADDR
            decode_vif(mem, mem.read(addr + 16, qwc * 16), stats, codes)
            addr = taddr
        elif tid in (3, 4):   # ref/refs: data at ADDR, continue after tag
            decode_vif(mem, mem.read(taddr, qwc * 16), stats, codes)
            addr += 16
        elif tid == 0:        # refe: data at ADDR, then end
            decode_vif(mem, mem.read(taddr, qwc * 16), stats, codes)
            break
        elif tid == 5:        # call
            decode_vif(mem, mem.read(addr + 16, qwc * 16), stats, codes)
            stack.append(addr + 16 + qwc * 16)
            addr = taddr
        elif tid == 6:        # ret
            decode_vif(mem, mem.read(addr + 16, qwc * 16), stats, codes)
            if not stack:
                break
            addr = stack.pop()
        else:                 # end
            decode_vif(mem, mem.read(addr + 16, qwc * 16), stats, codes)
            break
    return tags


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2:
        print(__doc__)
        return 2
    z = zipfile.ZipFile(argv[0])
    mem = Memory(z.read("eeMemory.bin"))
    start = int(argv[1], 16)
    max_tags = int(argv[argv.index("--max-tags") + 1]) if "--max-tags" in argv else 200000
    stats = collections.defaultdict(collections.Counter)
    n = walk(mem, start, "--tte" in argv, max_tags, stats)
    print(f"{n} DMA tags from 0x{start:X}")
    for key in ("tag", "vif", "unpack", "mscal_addr", "mpg", "gif_tags", "gif_prim", "gs_reg", "gif_image_qwords"):
        if stats[key]:
            print(f"{key}: {dict(stats[key].most_common(30))}")
    for key in sorted(k for k in stats if k.startswith("value ")):
        print(f"{key}: " + ", ".join(f"{v:#x} x{n}" for v, n in stats[key].most_common(12)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
