"""The English font: 8x15 one-bit glyphs ' '..'~' rendered from DejaVu Sans Mono Bold (tools/fonts).

  python tools/font8.py captures/font8.png     re-render tools/fonts/font8.bin + preview sheet (needs Pillow, no -I)
font_bytes() -> 95 glyphs x 15 bytes (one byte per row, bit 7 = leftmost pixel).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TTF = os.path.join(HERE, "fonts", "DejaVuSansMono-Bold.ttf")
CHARS = [chr(c) for c in range(0x20, 0x7F)]
ROWS = 15


def render(size=13, yoff=-2):
    from PIL import Image, ImageDraw, ImageFont
    f = ImageFont.truetype(TTF, size)
    out = {}
    for c in CHARS:
        im = Image.new("1", (8, 16), 0)
        d = ImageDraw.Draw(im)
        d.fontmode = "1"
        w = d.textlength(c, font=f)
        d.text(((8 - w) / 2, yoff), c, font=f, fill=1)
        rows = [sum((1 << (7 - x)) for x in range(8) if im.getpixel((x, y))) for y in range(16)]
        out[c] = rows
    return out


BIN = os.path.join(HERE, "fonts", "font8.bin")   # cached result, so tools run with python -I need no Pillow


def font_bytes():
    if os.path.exists(BIN):
        return open(BIN, "rb").read()
    g = render()
    out = bytearray()
    for c in CHARS:
        rows = g[c]
        assert not rows[15], "glyph %r uses row 15" % c
        out += bytes(rows[:ROWS])
    return bytes(out)


if __name__ == "__main__":
    from PIL import Image
    if os.path.exists(BIN):
        os.remove(BIN)
    fb = font_bytes()
    open(BIN, "wb").write(fb)
    sc = 4
    im = Image.new("RGB", (16 * 9 * sc, 6 * 16 * sc), (40, 40, 60))
    for i in range(95):
        gx, gy = (i % 16) * 9 * sc, (i // 16) * 16 * sc
        for y in range(ROWS):
            v = fb[i * ROWS + y]
            for x in range(8):
                if v & (0x80 >> x):
                    for a in range(sc):
                        for b in range(sc):
                            im.putpixel((gx + x * sc + a, gy + y * sc + b), (255, 255, 255))
    im.save(sys.argv[1])
