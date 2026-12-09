"""Write a patched copy of a raw CD image (.bin, Mode 2 Form 1, 2352-byte sectors) with some files replaced.
Game-independent. The original is only read. Each new file must fit the sectors its old copy owns (up to the
next file on the disc); its size in the ISO9660 directory record is updated; every rewritten sector gets its
EDC/ECC rebuilt (cdsector.fix), so the image burns and reads like a pressed disc.

  patch(original_bin, out_bin, {"SLPS_202.65": bytes, "IMAGE.BIN": bytes, ...})   (also writes out .cue)
"""
import os
import shutil
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdsector  # noqa: E402
import ps2disc  # noqa: E402

RAW = cdsector.RAW


def _dir_records(disc):
    """(path, lba, size, sector of its record, offset in that sector) for every file."""
    out = []

    def walk(lba, size, prefix):
        for s in range((size + 2047) // 2048):
            buf = disc.read_sectors(lba + s, 1)
            i = 0
            while i < 2048:
                ln = buf[i]
                if ln == 0:
                    break
                flags = buf[i + 25]
                nlen = buf[i + 32]
                name = buf[i + 33:i + 33 + nlen]
                elba = struct.unpack_from("<I", buf, i + 2)[0]
                esize = struct.unpack_from("<I", buf, i + 10)[0]
                if name not in (b"\0", b"\1"):
                    n = name.decode("latin-1").split(";")[0]
                    if flags & 2:
                        walk(elba, esize, prefix + n + "/")
                    else:
                        out.append((prefix + n, elba, esize, lba + s, i))
                i += ln
    pvd = disc.read_sectors(16, 1)
    root = pvd[156:190]
    walk(struct.unpack_from("<I", root, 2)[0], struct.unpack_from("<I", root, 10)[0], "")
    return out


def patch(original, out, files, log=print):
    disc = ps2disc.DiscImage(original)
    if disc.raw_size != RAW:
        raise SystemExit("binpatch needs a raw 2352-byte image")
    recs = _dir_records(disc)
    total = disc.sector_count
    starts = sorted({r[1] for r in recs} | {total})
    by_name = {r[0].upper(): r for r in recs}
    disc.close()
    if os.path.abspath(out) != os.path.abspath(original):
        shutil.copyfile(original, out)
    with open(out, "r+b") as f:
        def rewrite(lba, data2048):
            f.seek(lba * RAW)
            s = bytearray(f.read(RAW))
            s[24:24 + 2048] = data2048
            cdsector.fix(s)
            f.seek(lba * RAW)
            f.write(s)

        for name, data in files.items():
            path, lba, size, rsec, roff = by_name[name.upper().lstrip("/")]
            nxt = next(s for s in starts if s > lba)
            have = nxt - lba
            need = (len(data) + 2047) // 2048
            if need > have:
                raise SystemExit("%s: %d sectors needed, only %d before the next file" % (name, need, have))
            for k in range(need):
                chunk = data[k * 2048:(k + 1) * 2048]
                rewrite(lba + k, chunk + b"\0" * (2048 - len(chunk)))
            if len(data) != size:
                f.seek(rsec * RAW + 24)
                rs = bytearray(f.read(2048))
                rs[roff + 10:roff + 18] = struct.pack("<I", len(data)) + struct.pack(">I", len(data))
                rewrite(rsec, rs)
            log("%-16s %10d bytes, %d of %d sectors" % (path, len(data), need, have))
    cue = os.path.splitext(out)[0] + ".cue"
    with open(cue, "w", newline="\r\n") as c:
        c.write('FILE "%s" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n' % os.path.basename(out))
    return out
