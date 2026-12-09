"""
Describe PS2 program files (ELF): the main game program on the Emotion
Engine and the IOP modules (.IRX, the input/output processor's drivers).
Game-independent.
"""
import re
import struct

SHT_SYMTAB = 2


def sections(data):
    """List of (name, type, addr, offset, size); empty if there is no
    section table."""
    if data[:4] != b"\x7fELF" or data[4] != 1:
        return []
    end = "<" if data[5] == 1 else ">"
    shoff = struct.unpack_from(end + "I", data, 0x20)[0]
    shentsize, shnum, shstrndx = struct.unpack_from(end + "HHH", data, 0x2E)
    if shoff == 0 or shnum == 0 or shoff + shnum * shentsize > len(data):
        return []
    raw = [struct.unpack_from(end + "IIIIII", data, shoff + i * shentsize)
           for i in range(shnum)]
    strtab = raw[shstrndx] if shstrndx < shnum else None

    def name(off):
        if not strtab:
            return "?"
        start = strtab[4] + off
        return data[start:data.find(b"\0", start)].decode("latin-1", "replace")

    return [(name(n), t, addr, off, size) for n, t, _fl, addr, off, size in raw]


def entry_point(data):
    end = "<" if data[5] == 1 else ">"
    return struct.unpack_from(end + "I", data, 0x18)[0]


# Source file names left in the program text (from error messages and
# assertions), e.g. "AHFFileSystem.c" or "z:/HeadHunter2/Source/x.cpp".
SOURCE_NAME = re.compile(rb"[A-Za-z0-9_./\\:-]{1,200}\.(?:c|cpp|cc|h|hpp)(?=[\x00\s\"'(:,)])", re.I)


def source_file_names(data):
    found = set()
    for m in SOURCE_NAME.finditer(data):
        s = m.group(0).decode("latin-1")
        if len(s) > 3 and not s.startswith("."):
            found.add(s)
    return sorted(found, key=str.lower)


def irx_module_name(data):
    """IOP modules carry their name in the .iopmod section."""
    for name, _t, _a, off, size in sections(data):
        if name == ".iopmod" and size > 26:
            blob = data[off + 26: off + size]
            return blob.split(b"\0")[0].decode("latin-1", "replace")
    return ""


def describe(data):
    """Plain-text lines for the summary report."""
    secs = sections(data)
    lines = [f"  entry point 0x{entry_point(data):08X}"]
    if not secs:
        lines.append("  no section table (stripped)")
        return lines
    lines.append(f"  {len(secs)} sections:")
    for name, typ, addr, _off, size in secs:
        lines.append(f"    {name or '(null)':<36} addr=0x{addr:08X} size={size}")
    has_symtab = any(t == SHT_SYMTAB for _n, t, *_ in secs)
    has_debug = any(n.startswith((".debug", ".mdebug", ".stab")) for n, *_ in secs)
    lines.append(f"  symbol table (function names): {'YES' if has_symtab else 'no'}")
    lines.append(f"  debug sections: {'YES' if has_debug else 'no'}")
    return lines
