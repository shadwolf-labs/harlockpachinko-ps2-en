"""Message fragments the program draws with direct coordinates (not through the piece tables): finds in the
decompiled program (out/ghidra/export/decomp.c) the records "id, u, v, w, h, screen x, y" for a texture id and
groups them by function and branch, to rebuild the sentences.

  python -X utf8 tools/frags.py 0xe99
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from game import ROOT  # noqa: E402

DEC = os.path.join(ROOT, "out", "ghidra", "export", "decomp.c")


def find(tid):
    lines = open(DEC, encoding="utf-8", errors="replace").read().split("\n")
    func, out = None, []
    rec = re.compile(r"\*(\w+) = %s;" % tid)
    call = re.compile(r"FUN_0025a9b0\([^,]+,%s,(.*)\);" % tid)
    for i, l in enumerate(lines):
        if l.startswith("// ==== "):
            func = l.split()[2]
        m = rec.search(l)
        if m:
            v = {}
            for l2 in lines[i + 1:i + 12]:
                m2 = re.search(r"%s\[(\d)\] = (0x[0-9a-f]+|\d+);" % m.group(1), l2)
                if m2:
                    v[int(m2.group(1))] = int(m2.group(2), 0)
            if all(k in v for k in range(2, 8)):
                out.append((func, i + 1, v[2], v[3], v[4], v[5], v[6], v[7]))
        m = call.search(l)
        if m:
            a = [x.strip() for x in m.group(1).split(",")]
            try:
                sx, sy, u, v_, w, h = [int(x, 0) for x in a[:6]]
                out.append((func, i + 1, u, v_, w, h, sx, sy))
            except ValueError:
                out.append((func, i + 1, a))
    return out


if __name__ == "__main__":
    for r in find(sys.argv[1]):
        print(*r)
