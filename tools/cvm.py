#!/usr/bin/env python3
"""
CRI CVM archive (BIN/MEDIA.BIN): an ISO9660 image behind a 0x1800-byte header (CVMH, ZONE, ...), whose
directory sectors (volume descriptors, path tables, directory records) are scrambled by CRI's "RSU"
routine; file data is plain. See NOTES.md "MEDIA.BIN (CVM)".

The key comes from the mount password the game passes (a string in the program, read from there); the
header-derived key (flag 0x10) is what CRI uses when no password is given.
The scramble (game program SLPS_257.46, ROFS 1.77 / RSU 1.10): for sector number S (counted from the ISO
start, i.e. CVM sector - 3) and each 8-byte block, a seed v -> hash -> one of nine byte-mixing functions of
the 8-byte key -> 8 XOR bytes; v for the next block = (choice + block offset) * product of the XOR bytes.
The hash tables ($39CEB0..) and the nine functions ($1FBA08 ...) are read from the program itself (the
functions are run by a tiny interpreter), so this file holds no game data. XOR: the same call unscrambles
and scrambles.

Usage:
  cvm.py list   CVM [ELF]            list every file (path, CVM sector, size)
  cvm.py extract CVM OUTDIR [ELF] [PATH ...]   copy files out (no PATH = all)
  cvm.py check  CVM [ELF]            unscramble the descriptor sector and test it
CVM can be the extracted MEDIA.BIN or the disc .iso (then MEDIA.BIN is found inside).
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "ps2"))
from game import ORIGINAL, local_path, BOOT, LOAD, MEDIA  # noqa: E402

SECT = 2048
HDR_SECTORS = 3          # CVMH, ZONE, the ISO starts at CVM sector 3
TBL_EXP, TBL_LOG = 0x39CEB0, 0x39CFB0
SEEDS = (0x39D0B0, 0x39D2B0, 0x39D4B0)
FUNC_TABLE = 0x37DDA0    # 9 pointers to the byte-mixing functions
PASSWORD_AT = 0x3A62D0   # the mount password the game passes for media.bin (FUN_002015d0)


def s16(x):
    x &= 0xFFFF
    return x - 0x10000 if x & 0x8000 else x


def s32(x):
    x &= 0xFFFFFFFF
    return x - 0x100000000 if x & 0x80000000 else x


def cdiv(a, b):          # C division (towards zero)
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


class Elf:
    def __init__(self, path):
        self.d = open(path, "rb").read()

    def at(self, addr, n):
        o = addr - LOAD + 0x80
        return self.d[o:o + n]

    def h(self, addr):
        return struct.unpack("<h", self.at(addr, 2))[0]

    def w(self, addr):
        return struct.unpack("<I", self.at(addr, 4))[0]


class Rsu:
    def __init__(self, elf):
        self.e = elf
        self.seeds = [elf.h(a) for a in SEEDS]
        self.funcs = [self._load_func(elf.w(FUNC_TABLE + 4 * i)) for i in range(9)]

    def _load_func(self, addr):
        """Turn one mixing function (lbu, xor/addu, sb, then jr ra) into a list of (out byte, expression):
        an expression is ('k', i) = key byte, ('b', i) = byte of the 4-byte block, or (op, expr, expr)."""
        ops, regs = [], {}
        a = addr
        while True:
            w = self.e.w(a)
            op, rs, rt, rd, imm = w >> 26, (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31, w & 0xFFFF
            if op == 0x24:                                     # lbu rt, imm(rs)   a0 = key, a1 = block
                regs[rt] = ("k" if rs == 4 else "b", imm)
            elif op == 0 and (w & 0x3F) in (0x26, 0x21):       # xor / addu rd, rs, rt
                regs[rd] = ("^" if (w & 0x3F) == 0x26 else "+", regs[rs], regs[rt])
            elif op == 0x28:                                   # sb rt, imm(rs)    a2 = out
                assert rs == 6
                ops.append((imm, regs[rt]))
            elif op == 0 and (w & 0x3F) == 0x08:               # jr ra: one more (delay slot)
                end = a + 4
            elif w == 0:
                pass
            else:
                raise ValueError(f"unexpected instruction {w:08x} at {a:x}")
            if "end" in locals() and a == end:
                break
            a += 4
        assert sorted(o for o, _ in ops) == list(range(8)), hex(addr)
        return ops

    def hash3(self, data):
        out = []
        for seed in self.seeds:
            s = seed
            for c in data:
                c = c - 256 if c >= 128 else c                     # lb: signed byte
                x = s * self.e.h(TBL_LOG + 2 * c)
                x = s32(x)
                r = x - cdiv(x, 1024) * 1024
                s = self.e.h(TBL_EXP + 2 * r)
            out.append(s)
        return out

    def key_from_password(self, pw):
        """The 8-byte key from a mount password (RSU $1FB410)."""
        p = [c - 256 if c >= 128 else c for c in pw]
        v = 0
        for i in range(len(p)):
            v = s32((v + p[i]) * p[i])
            for j in range(i + 1, len(p)):
                v = s32(v + p[j])
        t = struct.pack(">I", (v * 0x100001) & 0xFFFFFFFF)
        k = bytearray(8)
        for i in range(0, 8, 2):
            k[i], k[i + 1] = t[i // 2], t[3 - i // 2]
        for i in range(0, 8, 2):
            k[i:i + 2] = struct.pack(">H", self.hash3(k[i:i + 2])[0] & 0xFFFF)
        return bytes(k)

    def key_from_header(self, hdr):
        """The 8-byte key from the CVM header (flags at 0x30 & 0x10: bytes 0x20.. and 0x25..)."""
        flags = struct.unpack(">I", hdr[0x30:0x34])[0]
        if not flags & 0x10:
            return bytes(8)
        k = bytearray(8)
        for i in range(4):
            k[2 * i], k[2 * i + 1] = hdr[0x25 + i], hdr[0x20 + i]
        for i in range(0, 8, 2):
            a = self.hash3(k[i:i + 2])[0]
            k[i:i + 2] = struct.pack(">H", a & 0xFFFF)
        return bytes(k)

    @classmethod
    def _eval(cls, ex, key, four):
        if ex[0] == "k":
            return key[ex[1]]
        if ex[0] == "b":
            return four[ex[1]]
        a, b = cls._eval(ex[1], key, four), cls._eval(ex[2], key, four)
        return a ^ b if ex[0] == "^" else a + b

    def xor_sector(self, buf, sector, key):
        """Unscramble (or scramble) one 2048-byte sector numbered from the ISO start."""
        if not any(key):
            return bytes(buf)
        b = bytearray(buf)
        v = key[5]
        for blk in range(0, SECT, 8):
            seed = struct.pack(">I", (s32(v * sector) * 0x100001) & 0xFFFFFFFF)
            h0, h1, h2 = self.hash3(seed)
            choice = h0 - cdiv(h0, 9) * 9
            four = struct.pack(">HH", h1 & 0xFFFF, h2 & 0xFFFF)
            x = bytearray(8)
            for o, ex in self.funcs[choice]:
                x[o] = self._eval(ex, key, four) & 0xFF
            v = (choice + blk) & 0xFFFFFFFF
            for i in range(8):
                v = (v * x[i]) & 0xFFFFFFFF
                b[blk + i] ^= x[i]
        return bytes(b)


class Cvm:
    """Read access to a CVM, given as MEDIA.BIN or as the disc image that holds it."""

    def __init__(self, path, elf_path=None):
        self.f = open(path, "rb")
        self.base = 0
        if not self.f.read(4) == b"CVMH":
            import ps2disc
            with ps2disc.DiscImage(path) as disc:
                e = [e for e in disc.walk() if e.path.upper() == "/" + MEDIA.upper()][0]
                self.base = e.lba * SECT
        elf = Elf(elf_path or local_path(BOOT))
        self.rsu = Rsu(elf)
        self.hdr = self.raw(0)
        self.password = elf.at(PASSWORD_AT, 32).split(bytes(1))[0]
        self.key = self.rsu.key_from_password(self.password)

    def raw(self, cvm_sector, n=1):
        self.f.seek(self.base + cvm_sector * SECT)
        return self.f.read(n * SECT)

    def iso_sector(self, s):
        """Unscrambled ISO sector s (directory data)."""
        return self.rsu.xor_sector(self.raw(s + HDR_SECTORS), s, self.key)

    def walk(self):
        pvd = self.iso_sector(16)
        if pvd[1:6] != b"CD001":
            raise ValueError("volume descriptor did not unscramble")
        root = pvd[156:156 + 34]
        yield from self._dir("", struct.unpack_from("<I", root, 2)[0], struct.unpack_from("<I", root, 10)[0])

    def _dir(self, path, lba, size):
        for s in range(lba, lba + (size + SECT - 1) // SECT):
            d = self.iso_sector(s)
            o = 0
            while o < SECT and d[o]:
                n = d[o]
                ext, ln, fl, nl = (struct.unpack_from("<I", d, o + 2)[0], struct.unpack_from("<I", d, o + 10)[0],
                                   d[o + 25], d[o + 32])
                name = d[o + 33:o + 33 + nl]
                if name not in (b"\0", b"\1"):
                    nm = name.decode("ascii", "replace").split(";")[0]
                    p = f"{path}/{nm}"
                    if fl & 2:
                        yield (p + "/", ext, ln, True, s, o)
                        yield from self._dir(p, ext, ln)
                    else:
                        yield (p, ext, ln, False, s, o)
                o += n

    def read_file(self, lba, size):
        """File data is plain: ISO sector lba = CVM sector lba + 3."""
        self.f.seek(self.base + (lba + HDR_SECTORS) * SECT)
        return self.f.read(size)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd, path = argv[0], argv[1]
    rest = argv[2:]
    if cmd == "check":
        c = Cvm(path, rest[0] if rest else None)
        print("key", c.key.hex())
        print(c.iso_sector(16)[:16])
        return 0
    if cmd == "list":
        c = Cvm(path, rest[0] if rest else None)
        for p, lba, size, isdir, _, _ in c.walk():
            if not isdir:
                print(f"{p}\t{lba + HDR_SECTORS}\t{size}")
        return 0
    if cmd == "extract":
        out = rest[0]
        elf = rest[1] if len(rest) > 1 and not rest[1].startswith("/") and os.path.isfile(rest[1]) else None
        want = {("/" + p.lstrip("/")).upper() for p in rest[(2 if elf else 1):]}
        c = Cvm(path, elf)
        for p, lba, size, isdir, _, _ in c.walk():
            if isdir or (want and p.upper() not in want):
                continue
            dest = os.path.join(out, *p.strip("/").split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(c.read_file(lba, size))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
