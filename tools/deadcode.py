"""Program code nothing can reach (room for our own code): conservative reachability over SLPS_257.46.

Roots: the entry point, every code address found in a data word (any alignment 4), every address built with
lui + addiu/ori/load/store in *any* code (live or dead). From each root the containing function (Ghidra's
functions.tsv, merged with every jal target) is live, and so is everything it calls, jumps or branches to.
What is left has no caller, no pointer and no constructed address.

  python -X utf8 tools/deadcode.py [MIN_BYTES]      runs of dead functions, longest first
"""
import bisect, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from game import BOOT, LOAD, ROOT, local_path

def analyse():
    d = open(local_path(BOOT), "rb").read()[0x80:0x80 + 0x3C3600]
    n = len(d) // 4
    W = struct.unpack("<%dI" % n, d[:n * 4])
    fn = {}
    for l in open(os.path.join(ROOT, "out/ghidra/export/functions.tsv"), encoding="utf-8"):
        p = l.split("\t")
        if p[0] != "address" and p[2].isdigit():
            fn[int(p[0], 16)] = int(p[2])
    starts0 = sorted(a for a in fn if a < 0x300000)
    text_end = max(a + fn[a] for a in starts0)
    ti = (text_end - LOAD) // 4
    starts = set(starts0)
    for i in range(ti):
        w = W[i]
        if w >> 26 == 3:
            t = (w & 0x3FFFFFF) << 2
            if LOAD <= t < text_end: starts.add(t)
    starts = sorted(starts)
    def own(a):
        k = bisect.bisect_right(starts, a) - 1
        return starts[k] if k >= 0 else None
    roots = {own(0x100008)}
    why = {}
    for i in range(ti, n):                     # pointers in data
        w = W[i] & 0x1FFFFFFF
        if LOAD <= w < text_end and not w & 3:
            roots.add(own(w)); why.setdefault(own(w), "data %x" % (LOAD + 4 * i))
    for i in range(ti):                        # built addresses: lui rX,hi then use of rX within 24 instrs
        w = W[i]
        if w >> 26 == 15:
            rt, hi = (w >> 16) & 31, (w & 0xFFFF) << 16
            if not (0x0F0000 <= hi & 0x1FFFFFFF < text_end + 0x10000): continue
            for j in range(i + 1, min(ti, i + 24)):
                v = W[j]; op = v >> 26
                if (v >> 21) & 31 == rt and (op in (9, 13, 24, 25) or op >= 0x20):
                    im = v & 0xFFFF
                    a = (hi | im) if op == 13 else hi + (im - 0x10000 if im & 0x8000 else im)
                    a &= 0x1FFFFFFF
                    if LOAD <= a < text_end:
                        roots.add(own(a)); why.setdefault(own(a), "built at %x" % (LOAD + 4 * j))
    edges = {}
    for i in range(ti):
        w = W[i]; op = w >> 26; a = LOAD + 4 * i; t = None
        if op in (2, 3): t = (w & 0x3FFFFFF) << 2
        elif op in (1, 4, 5, 6, 7, 20, 21, 22, 23) or (op in (16, 17, 18) and (w >> 21) & 31 == 8):
            im = w & 0xFFFF; t = a + 4 + 4 * (im - 0x10000 if im & 0x8000 else im)
        if t is not None and LOAD <= t < text_end:
            s = own(a); u = own(t)
            if s != u: edges.setdefault(s, set()).add(u)
    # fall-through: a function whose last two words don't end in j / jr / b keeps the next one alive
    for k, s in enumerate(starts[:-1]):
        e = starts[k + 1]; i = (e - LOAD) // 4 - 1
        while i > (s - LOAD) // 4 and W[i] == 0: i -= 1
        tail = [W[x] for x in range(max((s - LOAD) // 4, i - 1), i + 1)] + [W[min(i + 1, ti - 1)]]
        if not any(x >> 26 == 2 or (x >> 26 == 0 and x & 63 == 8) or (x >> 16) == 0x1000 for x in tail):
            edges.setdefault(s, set()).add(e)
    live, st = set(), list(roots)
    while st:
        s = st.pop()
        if s in live or s is None: continue
        live.add(s); st.extend(edges.get(s, ()))
    runs, cur = [], None
    for k, s in enumerate(starts):
        e = starts[k + 1] if k + 1 < len(starts) else text_end
        if s in live: cur = None
        elif cur: cur[1] = e
        else: cur = [s, e]; runs.append(cur)
    return runs, live, text_end

if __name__ == "__main__":
    mn = int(sys.argv[1]) if len(sys.argv) > 1 else 2048
    runs, live, te = analyse()
    print("text end %x; dead %d bytes in %d runs" % (te, sum(b - a for a, b in runs), len(runs)))
    for a, b in sorted(runs, key=lambda r: r[0] - r[1]):
        if b - a >= mn: print("%x-%x %d" % (a, b, b - a))
