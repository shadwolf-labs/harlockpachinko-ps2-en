"""
Read-only access to PS2 disc images: the image file itself and the ISO9660
file system on it. Game-independent, so future PS2 ports can reuse it.

Supported dump formats:
  * .iso                     plain 2048-byte sectors
  * .bin (+ .cue)            raw 2352-byte sectors (CD Mode 1 or Mode 2 Form 1)
                             or plain 2048-byte sectors under another name
CHD and other compressed formats come later (docs/SPEC.md).

Images are only ever opened for reading.
"""
import os
import re
import struct
from dataclasses import dataclass

SECTOR = 2048

# (bytes per sector on the image, where the 2048 data bytes start in it)
SECTOR_LAYOUTS = [
    (2048, 0),    # plain ISO
    (2352, 16),   # raw CD sector, Mode 1
    (2352, 24),   # raw CD sector, Mode 2 Form 1 (PS2 CDs)
]


@dataclass
class Entry:
    path: str        # "/IRX/PADMAN.IRX" (version suffix ";1" removed)
    size: int        # bytes
    lba: int         # first sector (logical block address)
    is_dir: bool


def resolve_cue(path):
    """For a .cue sheet, return the data file it names (first FILE line)."""
    with open(path, "r", encoding="latin-1") as f:
        for line in f:
            m = re.match(r'\s*FILE\s+"?(.+?)"?\s+\w+\s*$', line, re.I)
            if m:
                return os.path.join(os.path.dirname(path), m.group(1))
    raise ValueError(f"{path}: no FILE line in the cue sheet")


class DiscImage:
    """A disc image opened read-only, presented as 2048-byte sectors."""

    def __init__(self, path):
        self.path = path
        if path.lower().endswith(".cue"):
            self.data_path = resolve_cue(path)
        else:
            self.data_path = path
        self.f = open(self.data_path, "rb")  # read-only, never written
        self.image_size = os.path.getsize(self.data_path)
        self.raw_size, self.data_offset = self._detect_layout()
        self.sector_count = self.image_size // self.raw_size

    def close(self):
        self.f.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    @property
    def layout_name(self):
        if self.raw_size == 2048:
            return "2048-byte sectors (plain ISO)"
        mode = "Mode 1" if self.data_offset == 16 else "Mode 2 Form 1"
        return f"2352-byte raw sectors ({mode})"

    def _detect_layout(self):
        """Find the sector layout by looking for the ISO9660 volume
        descriptor ("CD001") in sector 16."""
        for raw, off in SECTOR_LAYOUTS:
            pos = 16 * raw + off
            if pos + 6 > self.image_size:
                continue
            self.f.seek(pos)
            pvd = self.f.read(6)
            if pvd[0] == 1 and pvd[1:6] == b"CD001":
                return raw, off
        raise ValueError(f"{self.path}: no ISO9660 file system found "
                         "(not a PS2 disc image, or a format not supported yet)")

    def read_sectors(self, lba, count):
        if self.raw_size == 2048:
            self.f.seek(lba * SECTOR)
            return self.f.read(count * SECTOR)
        out = bytearray()
        self.f.seek(lba * self.raw_size)
        raw = self.f.read(count * self.raw_size)
        for i in range(0, len(raw), self.raw_size):
            out += raw[i + self.data_offset: i + self.data_offset + SECTOR]
        return bytes(out)

    def read(self, entry, offset=0, size=None):
        """Read part (default: all) of a file."""
        if size is None:
            size = entry.size - offset
        size = max(0, min(size, entry.size - offset))
        if size == 0:
            return b""
        first = entry.lba + offset // SECTOR
        skip = offset % SECTOR
        count = (skip + size + SECTOR - 1) // SECTOR
        return self.read_sectors(first, count)[skip: skip + size]

    def iter_chunks(self, entry, chunk=4 << 20):
        """Yield a file's bytes in pieces (for hashing big files)."""
        pos = 0
        while pos < entry.size:
            data = self.read(entry, pos, chunk)
            if not data:
                break
            yield data
            pos += len(data)

    # ------------------------------------------------------------ ISO9660

    def volume_info(self):
        pvd = self.read_sectors(16, 1)
        return {
            "system_id": pvd[8:40].decode("latin-1").strip(),
            "volume_id": pvd[40:72].decode("latin-1").strip(),
            "volume_sectors": struct.unpack_from("<I", pvd, 80)[0],
            "created": pvd[813:829].decode("latin-1").strip(),
        }

    def walk(self):
        """Every file and folder on the disc, depth first."""
        pvd = self.read_sectors(16, 1)
        root_lba = struct.unpack_from("<I", pvd, 156 + 2)[0]
        root_size = struct.unpack_from("<I", pvd, 156 + 10)[0]
        out = []
        seen = set()

        def walk_dir(lba, size, prefix, depth):
            if depth > 32 or lba in seen:
                return
            seen.add(lba)
            data = self.read_sectors(lba, (size + SECTOR - 1) // SECTOR)
            pos = 0
            while pos < len(data):
                rlen = data[pos]
                if rlen == 0:  # rest of this sector is empty
                    pos = (pos // SECTOR + 1) * SECTOR
                    continue
                elba = struct.unpack_from("<I", data, pos + 2)[0]
                esize = struct.unpack_from("<I", data, pos + 10)[0]
                flags = data[pos + 25]
                nlen = data[pos + 32]
                raw = data[pos + 33: pos + 33 + nlen]
                pos += rlen
                if raw in (b"\x00", b"\x01"):  # "this folder" / "parent folder"
                    continue
                name = raw.decode("latin-1").split(";")[0]
                path = prefix + "/" + name
                is_dir = bool(flags & 0x02)
                out.append(Entry(path, esize, elba, is_dir))
                if is_dir:
                    walk_dir(elba, esize, path, depth + 1)

        walk_dir(root_lba, root_size, "", 0)
        return out


# ---------------------------------------------------------------- helpers

def parse_system_cnf(text):
    """SYSTEM.CNF holds the boot settings: BOOT2 (the program to start),
    VER (disc version) and VMODE (NTSC or PAL)."""
    out = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip().upper()] = v.strip()
    boot = out.get("BOOT2", "")
    m = re.match(r"cdrom0:\\?(.+?)(;\d+)?$", boot, re.I)
    out["BOOT_FILE"] = "/" + m.group(1).replace("\\", "/") if m else ""
    return out


def pcsx2_crc(data):
    """The 'CRC' PCSX2 uses to recognise a game (and to pick community
    patches): all 32-bit little-endian words of the program XORed together."""
    n = len(data) // 4
    crc = 0
    for (w,) in struct.iter_unpack("<I", data[: n * 4]):
        crc ^= w
    return crc
