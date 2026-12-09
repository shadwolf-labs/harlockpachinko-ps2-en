"""Raw CD sectors (2352 bytes) for Mode 2 Form 1 (PS1/PS2 CDs): rebuild the error detection (EDC) and
correction (ECC) bytes after the 2048 data bytes change, so a burned disc reads cleanly on a real console.
Game-independent. Layout: sync 12 | header 4 (MSF, mode 2) | subheader 8 | data 2048 | EDC 4 | ECC 276.
Check: `python -I cdsector.py IMAGE.bin [N]` recomputes N sectors of an image and compares them."""
import sys

RAW = 2352
DATA = 24          # data offset in a Mode 2 Form 1 sector

_edc = []
for i in range(256):
    e = i
    for _ in range(8):
        e = (e >> 1) ^ (0xD8018001 if e & 1 else 0)
    _edc.append(e)

_f = [0] * 256     # GF(2^8) multiply-by-2
_b = [0] * 256
for i in range(256):
    j = (i << 1) ^ (0x11D if i & 0x80 else 0)
    _f[i] = j
    _b[i ^ j] = i


def edc(data):
    e = 0
    for x in data:
        e = (e >> 8) ^ _edc[(e ^ x) & 0xFF]
    return e


def _ecc_block(src, major_count, minor_count, major_mult, minor_inc, dest, dest_off):
    size = major_count * minor_count
    for major in range(major_count):
        index = (major >> 1) * major_mult + (major & 1)
        a = b = 0
        for _ in range(minor_count):
            t = src[index]
            index += minor_inc
            if index >= size:
                index -= size
            a ^= t
            b ^= t
            a = _f[a]
        a = _b[_f[a] ^ b]
        dest[dest_off + major] = a
        dest[dest_off + major + major_count] = a ^ b


def fix(sector):
    """Recompute EDC and ECC of a Mode 2 Form 1 raw sector (bytearray of 2352), in place."""
    e = edc(sector[16:2072])
    sector[2072:2076] = e.to_bytes(4, "little")
    # ECC is computed with the 4 header bytes taken as zero (Mode 2)
    tmp = bytearray(sector[12:2076 + 276])
    tmp[0:4] = b"\0\0\0\0"
    p = bytearray(172)
    _ecc_block(tmp, 86, 24, 2, 86, p, 0)
    tmp[2064:2064 + 172] = p
    q = bytearray(104)
    _ecc_block(tmp, 52, 43, 86, 88, q, 0)
    sector[2076:2076 + 172] = p
    sector[2248:2248 + 104] = q
    return sector


if __name__ == "__main__":
    path = sys.argv[1]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
    bad = 0
    with open(path, "rb") as f:
        for i in range(n):
            s = f.read(RAW)
            if len(s) < RAW:
                break
            if s[18] & 0x20:       # Form 2 sector (no ECC): skip
                continue
            if fix(bytearray(s)) != s:
                bad += 1
    print("%d sectors checked, %d differ" % (n, bad))
