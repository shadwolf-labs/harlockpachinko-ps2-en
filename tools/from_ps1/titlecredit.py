"""'Translation by shadwolf-labs' line on the title screen (below OPTION).

The title has no free picture for it, so the program draws one extra textured quad: exepatch.CREDIT_ASM hooks
the add-to-drawing-list call of the game's sprite routine ($80157C08); when the command being added is the
first slice of the logo subtitle (texture u=4, v=228, palette $39D1: only on the title screen) it uploads our
4-bit bitmap + palette to free video memory (x=768, y=480/490) and adds the quad.
  bitmap() -> (pixels 4-bit packed, palette 16 x u16, width, height)
  python tools/titlecredit.py captures/x.png    preview (x4)
"""
import os
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
TTF = os.path.join(HERE, "fonts", "DejaVuSans-Bold.ttf")
TEXT = "Translation by shadwolf-labs"
W, H = 208, 12
VX, VY, CY = 768, 480, 496      # video memory: bitmap at (VX, VY), palette at (VX, CY)
SX, SY = (320 - W) // 2, 207     # screen position
PAL = [0x0000, 0x7BDE, 0x8000] + [0] * 13   # transparent, near-white, opaque black (outline)


def render():
    from PIL import Image, ImageDraw, ImageFont
    size = 12
    while True:
        f = ImageFont.truetype(TTF, size)
        m = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(m)
        tw = d.textlength(TEXT, font=f)
        bb = d.textbbox((0, 0), TEXT, font=f)
        if tw <= W - 2 and bb[3] - bb[1] <= H - 2:
            break
        size -= 1
    d.text(((W - tw) / 2, 1 - bb[1]), TEXT, font=f, fill=255)
    p = m.load()
    ink = [[p[x, y] >= 120 for x in range(W)] for y in range(H)]
    px = []
    for y in range(H):
        for x in range(W):
            if ink[y][x]:
                px.append(1)
            elif any(0 <= x + a < W and 0 <= y + b < H and ink[y + b][x + a] for a in (-1, 0, 1) for b in (-1, 0, 1)):
                px.append(2)
            else:
                px.append(0)
    return px


BIN = os.path.join(HERE, "fonts", "titlecredit.bin")


def bitmap():
    if os.path.exists(BIN):
        packed = open(BIN, "rb").read()
    else:
        px = render()
        packed = bytes(px[i] | px[i + 1] << 4 for i in range(0, len(px), 2))
    return packed, struct.pack("<16H", *PAL), W, H


if __name__ == "__main__":
    import sys
    from PIL import Image
    if os.path.exists(BIN):
        os.remove(BIN)
    px = render()
    open(BIN, "wb").write(bytes(px[i] | px[i + 1] << 4 for i in range(0, len(px), 2)))
    im = Image.new("RGB", (W, H))
    col = {0: (40, 40, 90), 1: (240, 240, 240), 2: (0, 0, 0)}
    for i, v in enumerate(px):
        im.putpixel((i % W, i // W), col[v])
    im.resize((W * 4, H * 4), Image.NEAREST).save(sys.argv[1])
