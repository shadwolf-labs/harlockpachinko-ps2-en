"""Minimal VCDIFF (RFC 3284) writer/reader, xdelta3-compatible: no secondary compression, default code table,
one window per 1 MiB of target with the same range of the source as its source segment, ADD / COPY (mode 0)
instructions only, and xdelta3's Adler-32 of each target window (Win_Indicator bit 0x04), so xdelta3 and the
patchers built on it (Delta Patcher, xdeltaUI, Rom Patcher JS) reject a wrong source file.
usage: vcdiff.py make <source> <target> <patch> | apply <source> <patch> <out>"""
import sys, zlib
WIN = 1 << 20

def vint(n):
    b = [n & 0x7F]; n >>= 7
    while n: b.append(0x80 | (n & 0x7F)); n >>= 7
    return bytes(reversed(b))

def rint(buf, p):
    n = 0
    while True:
        c = buf[p]; p += 1; n = (n << 7) | (c & 0x7F)
        if not c & 0x80: return n, p

def window(src, tgt, s0):
    data, inst, addr = bytearray(), bytearray(), bytearray()
    i, n = 0, len(tgt)
    if bytes(src[:n]) == bytes(tgt):                      # unchanged block: one COPY, no byte-by-byte scan
        inst += bytes([19]) + vint(n); addr += vint(0); i = n
    while i < n:
        j = i
        while j < n and j < len(src) and src[j] == tgt[j]: j += 1
        if j - i >= 8 or (j == n and j > i):              # COPY from the source segment (mode 0: absolute address)
            inst += bytes([19]) + vint(j - i); addr += vint(i); i = j; continue
        k = i                                             # ADD until 8 equal bytes in a row (or the end)
        while k < n:
            if k < len(src) and src[k:k + 8] == tgt[k:k + 8] and k + 8 <= min(n, len(src)): break
            k += 1
        inst += bytes([1]) + vint(k - i); data += tgt[i:k]; i = k
    body = vint(len(tgt)) + b'\x00' + vint(len(data)) + vint(len(inst)) + vint(len(addr)) + \
           zlib.adler32(tgt).to_bytes(4, 'big') + data + inst + addr
    return bytes([0x01 | 0x04]) + vint(len(src)) + vint(s0) + vint(len(body)) + body

def make(src, tgt):
    out = bytearray(b'\xd6\xc3\xc4\x00\x00')
    for o in range(0, len(tgt), WIN):
        out += window(src[o:o + WIN], tgt[o:o + WIN], o)
    return bytes(out)

def apply(src, patch):
    assert patch[:4] == b'\xd6\xc3\xc4\x00' and patch[4] == 0
    p = 5; out = bytearray()
    while p < len(patch):
        wi = patch[p]; p += 1
        assert wi in (0x01, 0x05)
        ssz, p = rint(patch, p); spos, p = rint(patch, p); seg = src[spos:spos + ssz]
        enc, p = rint(patch, p); end = p + enc
        tsz, p = rint(patch, p); assert patch[p] == 0; p += 1
        dl, p = rint(patch, p); il, p = rint(patch, p); al, p = rint(patch, p)
        ck = None
        if wi & 4: ck = int.from_bytes(patch[p:p + 4], 'big'); p += 4
        data = patch[p:p + dl]; p += dl; ins = patch[p:p + il]; p += il; ad = patch[p:p + al]; p += al
        assert p == end
        t = bytearray(); dp = ip = ap = 0
        while ip < len(ins):
            c = ins[ip]; ip += 1; sz, ip = rint(ins, ip)
            if c == 1: t += data[dp:dp + sz]; dp += sz
            elif c == 19:
                a, ap = rint(ad, ap)
                t += seg[a:a + sz] if a + sz <= len(seg) else bytes((seg + t)[a + k] for k in range(sz))
            else: raise ValueError('code %d' % c)
        assert len(t) == tsz
        if ck is not None and zlib.adler32(bytes(t)) != ck: raise ValueError('wrong source file (checksum)')
        out += t
    return bytes(out)

if __name__ == '__main__':
    cmd, a, b, c = sys.argv[1:5]
    if cmd == 'make': open(c, 'wb').write(make(open(a, 'rb').read(), open(b, 'rb').read()))
    else: open(c, 'wb').write(apply(open(a, 'rb').read(), open(b, 'rb').read()))
