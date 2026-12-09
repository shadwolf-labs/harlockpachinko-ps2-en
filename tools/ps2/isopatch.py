#!/usr/bin/env python3
"""
Write a new PS2 DVD image (plain 2048-byte sectors) from an original image plus replacement files.
Game-independent. The original is only read.

PS2 DVDs carry two directories for the same files: ISO9660 (what the PS2 uses) and UDF 1.02 (a "bridge" for
other readers). For each replaced file:
  - if the new data fits in the sectors the file already has, it is written there (rest of the last
    sector zero-filled) and only the size changes;
  - otherwise, if the files after it on the disc are smaller than it, it grows in place and those files
    are shifted up (typical: a big archive near the end of the disc); else it goes after the current end of
    the image and its old sectors are zero-filled. A UDF anchor in the last sector moves to the new end.
Both directories are updated (ISO9660 record: position + size, both byte orders; UDF File Entry:
information length + extent, with the descriptor checksum/CRC recomputed), and the volume size fields
(ISO9660 PVD, UDF partition descriptors and integrity descriptor) cover the new end.
With no replacements the output is byte-identical to the input.

  python -I tools/ps2/isopatch.py ORIGINAL.iso OUT.iso [DISC/PATH=LOCALFILE ...]
"""
import os
import shutil
import struct
import sys

SECTOR = 2048


def crc_itu(data):
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return crc


def fix_tag(buf, off):
    """Recompute a UDF descriptor tag's CRC (over CRC-length bytes after the 16-byte tag) and checksum."""
    crc_len = struct.unpack_from("<H", buf, off + 10)[0]
    struct.pack_into("<H", buf, off + 8, crc_itu(bytes(buf[off + 16:off + 16 + crc_len])))
    buf[off + 4] = 0
    buf[off + 4] = sum(buf[off + i] for i in range(16) if i != 4) & 0xFF


class Image:
    def __init__(self, path):
        self.f = open(path, "r+b")

    def read(self, sector, count=1):
        self.f.seek(sector * SECTOR)
        return bytearray(self.f.read(count * SECTOR))

    def write(self, sector, data):
        self.f.seek(sector * SECTOR)
        self.f.write(data)

    def sectors(self):
        self.f.seek(0, 2)
        return self.f.tell() // SECTOR

    # ---------------------------------------------------------------- ISO9660
    def iso_records(self):
        """{path: (directory sector, offset in it)} for every file record."""
        pvd = self.read(16)
        root = pvd[156:156 + 34]
        out = {}

        def walk(lba, size, prefix):
            data = self.read(lba, (size + SECTOR - 1) // SECTOR)
            pos = 0
            while pos < size:
                n = data[pos]
                if n == 0:
                    pos = (pos // SECTOR + 1) * SECTOR
                    continue
                elba, esize = struct.unpack_from("<I", data, pos + 2)[0], struct.unpack_from("<I", data, pos + 10)[0]
                flags, nl = data[pos + 25], data[pos + 32]
                name = data[pos + 33:pos + 33 + nl].decode("latin-1")
                if name not in ("\0", "\1"):
                    path = prefix + "/" + name.split(";")[0]
                    if flags & 2:
                        walk(elba, esize, path)
                    else:
                        out[path.upper()] = (lba + pos // SECTOR, pos % SECTOR)
                pos += n
        walk(struct.unpack_from("<I", root, 2)[0], struct.unpack_from("<I", root, 10)[0], "")
        return out

    # ---------------------------------------------------------------- UDF
    def udf(self):
        """(partition start sector, {path: File Entry sector})."""
        pd = None
        for s in range(32, 64):
            b = self.read(s)
            if struct.unpack_from("<H", b, 0)[0] == 5:
                pd = b
                break
        if pd is None:
            return None, {}
        pstart = struct.unpack_from("<I", pd, 188)[0]
        lvd = next(self.read(s) for s in range(32, 64) if struct.unpack_from("<H", self.read(s), 0)[0] == 6)
        fsd_lbn = struct.unpack_from("<I", lvd, 252)[0]
        fsd = self.read(pstart + fsd_lbn)
        root_icb = struct.unpack_from("<I", fsd, 404)[0]
        out = {}

        def fe_extent(fe_sector):
            fe = self.read(fe_sector)
            l_ea, l_ad = struct.unpack_from("<II", fe, 168)
            length, pos = struct.unpack_from("<II", fe, 176 + l_ea)
            return pos, length & 0x3FFFFFFF

        def walk(icb, prefix):
            pos, length = fe_extent(pstart + icb)
            data = self.read(pstart + pos, (length + SECTOR - 1) // SECTOR)
            p = 0
            while p + 38 <= length:
                if struct.unpack_from("<H", data, p)[0] != 257:
                    break
                chars, lfi = data[p + 18], data[p + 19]
                icb_lbn = struct.unpack_from("<I", data, p + 24)[0]
                l_iu = struct.unpack_from("<H", data, p + 36)[0]
                raw = data[p + 38 + l_iu:p + 38 + l_iu + lfi]
                name = ""
                if lfi:
                    name = raw[1:].decode("latin-1") if raw[0] == 8 else raw[1:].decode("utf-16-be")
                if not (chars & 8):  # not the parent entry
                    path = prefix + "/" + name
                    if chars & 2:
                        walk(icb_lbn, path)
                    else:
                        out[path.upper()] = pstart + icb_lbn
                p += (38 + l_iu + lfi + 3) & ~3
        walk(root_icb, "")
        return pstart, out


def _file_table(img, iso, udf):
    """[(lba, size, key)] for every file, from the ISO9660 records."""
    out = []
    for key, (dsec, doff) in iso.items():
        d = img.read(dsec)
        out.append((struct.unpack_from("<I", d, doff + 2)[0], struct.unpack_from("<I", d, doff + 10)[0], key))
    return sorted(out)


def _set_place(img, iso, udf, pstart, key, lba, size):
    dsec, doff = iso[key]
    d = img.read(dsec)
    struct.pack_into("<I", d, doff + 2, lba)
    struct.pack_into(">I", d, doff + 6, lba)
    struct.pack_into("<I", d, doff + 10, size)
    struct.pack_into(">I", d, doff + 14, size)
    img.write(dsec, d)
    if key in udf:
        fs = udf[key]
        fe = img.read(fs)
        struct.pack_into("<Q", fe, 56, size)
        l_ea = struct.unpack_from("<I", fe, 168)[0]
        ln = struct.unpack_from("<I", fe, 176 + l_ea)[0]
        struct.pack_into("<II", fe, 176 + l_ea, (ln & 0xC0000000) | size, lba - pstart)
        fix_tag(fe, 0)
        img.write(fs, fe)


def build(original, out, replacements, blank_old=True, pad=None):
    """A replaced file that fits is written in place. One that grows stays where it is and the files after it
    on the disc are shifted up to make room, if they are smaller than it (a big archive near the end of the
    disc); otherwise it goes to the end of the image and its old sectors are zeroed. A UDF anchor in the
    last sector is kept in the (new) last sector.
    PAD names a filler file no program reads (e.g. /KAME.INF on a full DVD): a file that must move goes
    into sectors taken from the end of the filler instead, which shrinks; the image keeps its size."""
    shutil.copyfile(original, out)
    img = Image(out)
    first_end = img.sectors()
    iso = img.iso_records()
    pstart, udf = img.udf()
    avdp_tail = None
    tail = img.read(first_end - 1)
    if struct.unpack_from("<H", tail, 0)[0] == 2:     # UDF anchor in the last sector: keep one at the end
        avdp_tail = tail
    files_end = max(lba + (size + SECTOR - 1) // SECTOR for lba, size, _ in _file_table(img, iso, udf))
    end = max(files_end, first_end - (1 if avdp_tail else 0))
    start = {k: l for l, _, k in _file_table(img, iso, udf)}
    order = sorted(replacements, key=lambda p: -start["/" + p.strip("/").upper()])
    if pad is not None:
        _build_pad(img, iso, udf, pstart, replacements, pad, blank_old)
        order = []
    for path in order:   # last on the disc first, so shifting never moves a file still to be written
        data = replacements[path]
        key = "/" + path.strip("/").upper()
        table = _file_table(img, iso, udf)
        lba, size = next((l, z) for l, z, k in table if k == key)
        have = (size + SECTOR - 1) // SECTOR
        need = (len(data) + SECTOR - 1) // SECTOR
        note = ""
        if need <= have:
            img.write(lba, data + bytes(have * SECTOR - len(data)))
            new_lba = lba
        elif pad is not None:
            pkey = "/" + pad.strip("/").upper()
            plba, psize = next((l, z) for l, z, k in _file_table(img, iso, udf) if k == pkey)
            pkeep = (psize + SECTOR - 1) // SECTOR - need
            if pkeep < 1:
                raise ValueError("filler %s too small for %s" % (pad, path))
            new_lba = plba + pkeep
            _set_place(img, iso, udf, pstart, pkey, plba, pkeep * SECTOR)
            img.write(new_lba, data + bytes(need * SECTOR - len(data)))
            if blank_old:
                for s in range(lba, lba + have, 4096):
                    img.write(s, bytes(min(4096, lba + have - s) * SECTOR))
            note = " (moved into %s's space; it keeps %d sectors)" % (pad, pkeep)
        else:
            after = [(l, z, k) for l, z, k in table if l > lba]
            moved = sum((z + SECTOR - 1) // SECTOR for l, z, k in after)
            if moved <= have:   # shifting the later files costs less than moving this one
                delta = need - have
                for l, z, k in sorted(after, reverse=True):
                    _move(img, l, l + delta, (z + SECTOR - 1) // SECTOR)
                    _set_place(img, iso, udf, pstart, k, l + delta, z)
                end += delta
                img.write(lba, data + bytes(need * SECTOR - len(data)))
                new_lba = lba
                note = " (grown in place, %d later file(s) shifted)" % len(after)
            else:
                new_lba = end
                img.write(end, data + bytes(need * SECTOR - len(data)))
                end += need
                if blank_old:  # zero the old copy, so nothing can still read it by sector number
                    for s in range(lba, lba + have, 4096):
                        img.write(s, bytes(min(4096, lba + have - s) * SECTOR))
                note = " (moved)"
        _set_place(img, iso, udf, pstart, key, new_lba, len(data))
        print("%-24s %10d bytes  sector %d%s" % (path, len(data), new_lba, note))
    total = max(end + (1 if avdp_tail else 0), first_end)
    if total > first_end:
        if avdp_tail is not None:
            struct.pack_into("<I", avdp_tail, 12, total - 1)     # tag location = its own sector
            fix_tag(avdp_tail, 0)
            img.write(total - 1, avdp_tail)
        pvd = img.read(16)
        struct.pack_into("<I", pvd, 80, total)
        struct.pack_into(">I", pvd, 84, total)
        img.write(16, pvd)
        for s in range(32, 80):   # UDF partition descriptors (main + reserve) and integrity descriptor
            b = img.read(s)
            tag = struct.unpack_from("<H", b, 0)[0]
            if tag == 5:
                struct.pack_into("<I", b, 192, total - pstart)
                fix_tag(b, 0)
                img.write(s, b)
            elif tag == 9:
                n_parts = struct.unpack_from("<I", b, 72)[0]
                for k in range(n_parts):  # size table follows the free space table
                    struct.pack_into("<I", b, 80 + 4 * n_parts + 4 * k, total - pstart)
                fix_tag(b, 0)
                img.write(s, b)
    img.f.close()
    return total


def _build_pad(img, iso, udf, pstart, replacements, pad, blank_old):
    """PAD mode (a full disc with a filler file): files that fit are written in place. The others, biggest
    first, go into a hole left by a file already moved (smallest hole that fits), else into sectors taken
    from the end of the filler, which shrinks. Each moved file's old sectors (zeroed) become a hole. The
    image keeps its size; files are found by name, so their order on the disc doesn't matter."""
    pkey = "/" + pad.strip("/").upper()
    movers, holes = [], []
    for path, data in replacements.items():
        key = "/" + path.strip("/").upper()
        lba, size = next((l, z) for l, z, k in _file_table(img, iso, udf) if k == key)
        have, need = (size + SECTOR - 1) // SECTOR, (len(data) + SECTOR - 1) // SECTOR
        if need <= have:
            img.write(lba, data + bytes(have * SECTOR - len(data)))
            _set_place(img, iso, udf, pstart, key, lba, len(data))
            print("%-24s %10d bytes  sector %d" % (path, len(data), lba))
        else:
            movers.append((need, path, key, lba, have))
    for need, path, key, lba, have in sorted(movers, reverse=True):
        data = replacements[path]
        fit = sorted((n, h) for h, (hs, n) in enumerate(holes) if n >= need)
        if fit:
            n, h = fit[0]
            new_lba = holes[h][0]
            holes[h] = (new_lba + need, n - need)
            note = " (moved into an earlier file's old space)"
        else:
            plba, psize = next((l, z) for l, z, k in _file_table(img, iso, udf) if k == pkey)
            pkeep = (psize + SECTOR - 1) // SECTOR - need
            if pkeep < 1:
                raise ValueError("filler %s too small for %s" % (pad, path))
            new_lba = plba + pkeep
            _set_place(img, iso, udf, pstart, pkey, plba, pkeep * SECTOR)
            note = " (moved into %s's space; it keeps %d sectors)" % (pad, pkeep)
        if blank_old:   # zero the old copy, so nothing can still read it by sector number
            for s in range(lba, lba + have, 4096):
                img.write(s, bytes(min(4096, lba + have - s) * SECTOR))
        img.write(new_lba, data + bytes(need * SECTOR - len(data)))
        _set_place(img, iso, udf, pstart, key, new_lba, len(data))
        holes.append((lba, have))
        print("%-24s %10d bytes  sector %d%s" % (path, len(data), new_lba, note))


def _move(img, src, dst, count):
    """Copy COUNT sectors from SRC to DST (DST > SRC: copy from the end backwards)."""
    step = 4096
    s = count
    while s > 0:
        n = min(step, s)
        s -= n
        img.write(dst + s, img.read(src + s, n))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    reps = {}
    for a in argv[2:]:
        p, _, local = a.partition("=")
        reps[p] = open(local, "rb").read()
    n = build(argv[0], argv[1], reps)
    print(argv[1], n, "sectors")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
