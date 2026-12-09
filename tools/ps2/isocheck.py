#!/usr/bin/env python3
"""Check a PS2 DVD image: every file's ISO9660 record and UDF File Entry give the same position and size,
UDF descriptor tags are valid (checksum + CRC), no two files overlap, all files inside the volume size,
and a UDF anchor is at sector 256 (and in the last sector if the original had one).
  python -I tools/ps2/isocheck.py IMAGE.iso"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import isopatch  # noqa: E402


def tag_ok(b):
    if sum(b[i] for i in range(16) if i != 4) & 0xFF != b[4]:
        return False
    n = struct.unpack_from("<H", b, 10)[0]
    return isopatch.crc_itu(bytes(b[16:16 + n])) == struct.unpack_from("<H", b, 8)[0]


def main(path):
    img = isopatch.Image.__new__(isopatch.Image)
    img.f = open(path, "rb")
    iso = img.iso_records()
    pstart, udf = img.udf()
    vol = struct.unpack_from("<I", img.read(16), 80)[0]
    problems = []
    spans = []
    for key, (dsec, doff) in iso.items():
        d = img.read(dsec)
        lba, size = struct.unpack_from("<I", d, doff + 2)[0], struct.unpack_from("<I", d, doff + 10)[0]
        spans.append((lba, (size + 2047) // 2048, key))
        if lba + (size + 2047) // 2048 > vol:
            problems.append("%s beyond volume end" % key)
        if key in udf:
            fe = img.read(udf[key])
            if not tag_ok(fe):
                problems.append("%s UDF File Entry tag bad" % key)
            l_ea = struct.unpack_from("<I", fe, 168)[0]
            ln, pos = struct.unpack_from("<II", fe, 176 + l_ea)
            if (ln & 0x3FFFFFFF, pos + pstart, struct.unpack_from("<Q", fe, 56)[0]) != (size, lba, size):
                problems.append("%s UDF and ISO9660 differ" % key)
        else:
            problems.append("%s missing in UDF" % key)
    spans.sort()
    for a, b in zip(spans, spans[1:]):
        if a[0] + a[1] > b[0] and a[1]:
            problems.append("overlap %s %s" % (a[2], b[2]))
    for s in [256] + ([img.sectors() - 1] if struct.unpack_from("<H", img.read(img.sectors() - 1), 0)[0] == 2 else []):
        b = img.read(s)
        if struct.unpack_from("<H", b, 0)[0] != 2 or not tag_ok(b) or struct.unpack_from("<I", b, 12)[0] != s:
            problems.append("UDF anchor at %d bad" % s)
    for s in range(32, 80):
        b = img.read(s)
        if struct.unpack_from("<H", b, 0)[0] in (1, 5, 6, 9) and not tag_ok(b):
            problems.append("descriptor at %d tag bad" % s)
    last = img.sectors() - 1
    print("%s: %d files, volume %d sectors, image %d, last-sector anchor: %s" % (
        path, len(iso), vol, img.sectors(), struct.unpack_from("<H", img.read(last), 0)[0] == 2))
    print("\n".join(problems) if problems else "OK")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
