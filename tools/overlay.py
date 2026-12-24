"""English over the movies, drawn by the game while they play (the movie files stay untouched).

Every movie picture is decoded to RGB in main memory and then uploaded to the graphics chip. Just before the
upload (hook OVHOOK) our code draws into that picture: a plain bar or panel over the burned-in Japanese, and the
English on it. So the English is part of the picture wherever the game shows it (machine screen, gallery), on
exactly the right pictures: the CRI player gives each picture its number inside its file (+0x74) and the number
of the file in the chain (+0x70).
  Which file that is: hook OPENHOOK notes every file the player's link-stream loader opens (FUN_001b3fc0, slot
name) in a ring of 8 per player; hook STARTHOOK empties the ring when a new chain is started (FUN_001d5378).

Pictures: 16x16 blocks, column by column; players 0/1 (machine screen, 432x320) 32-bit, player 2 (gallery and
title, 640x480) 16-bit. The colour conversion is done by the IPU (DMA, players 0 and 2) or the CPU (player 1,
cached writes), so the data cache is written back first (FlushCache(0)) and we then write uncached.
  Player 0 has one picture buffer only and the game gives it back to the decoder at once, which often puts the next
picture there before the chip gets this one (seen: all our drawing lost). So for player 0 we draw nothing into it:
TILES makes the covered 16x16 tiles once per text (plain tile + the rows that have letters) in spare program space,
and PATCH points the upload list's address entries of those tiles there (a plain tile directly, one with letters
through a little sub-list). Boxes of machine clips are therefore whole tiles, and start one picture early because the
buffer may already hold the next picture. No timing changes there.
  The upload is only queued; the graphics chip gets it up to 33 ms later. So that nothing of ours is
overwritten before, MARK queues RenderWare's own "count down" entry behind every upload of a clip we draw on
(type 0x42, run when everything before it has been sent). GETHOOK asks for the next picture only when all marks are
through (waits up to about 2 ms, else tries again next frame). Other clips go through as before.
  Variables, one word per player: SEQ+0 files opened, +24 clip is ours,
+36 marks queued, +48 marks through (counted down from 0 by the queue).

script/overlay.json: which pictures (made by tools/overlay_scan.py), script/movies.json / cards.json /
banners.json / longcards.json: the English. Data (fonts, texts, tables) and code go into program code nothing can
reach (tools/deadcode.py), in pieces; the rest of every piece used is filled with break instructions.

  python -X utf8 tools/overlay.py                          sizes
  python -X utf8 tools/overlay.py sheet CLIP[,CLIP] OUT.png   simulated pictures (reads the same bytes as the game)
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "ps2"))
from game import BOOT, LOAD, ROOT, local_path  # noqa: E402

FONTDIR = os.path.join(HERE, "from_ps1", "fonts")
BOLD, OBLIQUE = "DejaVuSans-Bold.ttf", "DejaVuSans-BoldOblique.ttf"
FONTS = {"S": (BOLD, 10), "M": (BOLD, 13), "L": (BOLD, 15), "N": (BOLD, 20), "X": (OBLIQUE, 30), "Z": (OBLIQUE, 56)}

# ---- what the program looks like where we hook it
OPEN_CALL, OPEN_FN = 0x1B4368, 0x1B3FC0        # link-stream loader opens the next file (a0 = loader); a plain j
START_CALL, START_FN = 0x201B80, 0x1D5378      # start of a chain (a0 = player handle)
UP2_CALL = 0x2011D4                            # the same picture again (gallery, every frame without a new one)
UP_CALL, UP_FN = 0x201124, 0x1650F8            # queue the upload (s1 = player object, s2 = its number, s3 = picture)
GET_CALL, GET_FN = 0x200F74, 0x1CF620          # ask for the next picture (a0 = handle, a1)
PLAYERS = 0x4EA998
FLUSHCACHE = 0x1017A0


def _json(name):
    p = os.path.join(ROOT, "script", name)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


# ------------------------------------------------------------------------------------------------ fonts
class Fonts:
    """Letters as 2-bit pictures (0 none, 1/2/3 = a third, two thirds, full), only the characters used."""

    def __init__(self):
        from PIL import ImageFont
        self.f, self.g = {}, {}
        for k, (name, size) in FONTS.items():
            f = ImageFont.truetype(os.path.join(FONTDIR, name), size)
            asc, desc = f.getmetrics()
            t = min(f.getbbox(c)[1] for c in "ABCHO0l")
            b = max(f.getbbox(c)[3] for c in "gjpqy,QJ") if k in "SMLN" else f.getbbox("H")[3] + 1
            self.f[k] = (f, t, b - t)

    def height(self, k):
        return 2 if k == "R" else self.f[k][2]

    def glyph(self, k, ch):
        if k == "R":
            return 16, b"\xff" * 8
        if (k, ch) not in self.g:
            import numpy as np
            from PIL import Image, ImageDraw
            f, top, h = self.f[k]
            adv = max(1, round(f.getlength(ch)))
            l, _, r, _ = f.getbbox(ch)
            shift = max(0, -l)
            w = max(adv, r + shift) if ch != " " else adv
            im = Image.new("L", (w, h), 0)
            ImageDraw.Draw(im).text((shift, -top), ch, font=f, fill=255)
            a = (np.array(im).astype(int) * 3 + 127) // 255
            rows = b"".join(bytes(sum(int(a[y, x + i]) << (2 * i) for i in range(4) if x + i < w)
                                  for x in range(0, w, 4)) for y in range(h))
            self.g[k, ch] = (w, rows)
        return self.g[k, ch]

    def width(self, k, text):
        return sum(self.glyph(k, c)[0] for c in text)


# ------------------------------------------------------------------------------------------------ styles
BLACK, NAMEBAR, PANEL, PLATE, BAND = "black", "namebar", "panel", "plate", "band"
STYLES = {                       # colour at the top, colour at the bottom of the box
    BLACK: ((0, 0, 0), (0, 0, 0)),
    NAMEBAR: ((10, 60, 225), (24, 110, 250)),
    PANEL: ((22, 52, 140), (34, 84, 176)),
    PLATE: ((44, 4, 4), (44, 4, 4)), "gplate": ((70, 8, 8), (14, 0, 0)),
    "tname": ((16, 84, 236), (16, 84, 236)), "tpanel": ((27, 66, 156), (27, 66, 156)),
    BAND: ((0, 0, 0), (0, 0, 0)),
}
WHITE = ((255, 255, 255), (255, 255, 255))
FACES = {"white": WHITE, "cream": ((255, 250, 225), (255, 250, 225)),
         "gold": ((255, 224, 120), (214, 130, 20)), "fire": ((255, 246, 150), (255, 110, 0)), "silver": ((250, 244, 255), (176, 146, 206))}


def mix(a, b, k):
    return tuple(int(round(a[i] + (b[i] - a[i]) * k)) for i in range(3))


# ------------------------------------------------------------------------------------------------ what to draw
class Item:
    """one box (with text) on pictures f0..f1; x0 moves by dx/16 and y1 by dy/16 pixels a picture."""

    def __init__(self, f0, f1, box, style, lines=(), dx=0, dy=0):
        self.f0, self.f1, self.box, self.style, self.lines, self.dx, self.dy = f0, f1, box, style, tuple(lines), dx, dy


def wrap(fonts, k, text, width):
    out, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if cur and fonts.width(k, t) > width:
            out.append(cur)
            cur = w
        else:
            cur = t
    return out + [cur]


def tiled(box):
    """the box grown to whole 16x16 tiles"""
    return (box[0] & ~15, box[1] & ~15, min(432, box[2] + 15 & ~15), min(320, box[3] + 15 & ~15))


def rule(fonts, x0, x1, y):
    """a gold line, 2 rows"""
    return (x0, y, "R", "-" * ((x1 - x0) // 16), "gold")


def centred(fonts, k, text, x0, x1, y0, y1, face="white", style=BLACK):
    w, h = fonts.width(k, text), cap(fonts, k)
    return (int((x0 + x1 - w) / 2), int((y0 + y1 - h) / 2), k, text, face)


def cap(fonts, k):
    if k == "R":
        return 2
    f, t, _ = fonts.f[k]
    return f.getbbox("H")[3] - t


# geometry of the cards: machine clips (whole 16x16 tiles, see TILES) and gallery clips
GEO = {
    "char": dict(name=(48, 160, 256, 192), text=(16, 192, 288, 272), font="S", nfont="L", lead=15),
    "gchar": dict(name=(82, 236, 370, 264), text=(35, 270, 418, 361), font="M", nfont="N", lead=18),
    "ship": dict(name=(48, 224, 256, 256), text=(240, 16, 432, 208), font="S", nfont="L", lead=14),
    "gship": dict(name=(84, 325, 385, 354), text=(388, 36, 632, 304), font="M", nfont="N", lead=19),
}


def card_items(fonts, spec, land, end, wipe=None):
    """items of a profile card: land = picture where it has settled (None: from the first picture)."""
    kind = spec.get("kind", "char")
    g = GEO[kind]
    out = []
    tiles = not kind.startswith("g")
    NAMEBAR, PANEL = ("tname", "tpanel") if tiles else ("namebar", "panel")
    nx0, ny0, nx1, ny1 = g["name"]
    nf = next(k for k in (g["nfont"], "L", "M") if fonts.width(k, spec["name"]) <= nx1 - nx0 - 6)
    name = [centred(fonts, nf, spec["name"], nx0, nx1, ny0, ny1, style=NAMEBAR)]
    x0, y0, x1, y1 = g["text"]
    h, lead = fonts.height(g["font"]), g["lead"]
    if kind.endswith("char"):
        ls = wrap(fonts, g["font"], spec["text"], x1 - x0 - 12)
        lead = min(lead, (y1 - y0 - 2) // len(ls))
        if len(ls) * lead > y1 - y0:
            raise ValueError("card text too long: " + spec["name"])
        top = y0 + (y1 - y0 - lead * (len(ls) - 1) - cap(fonts, g["font"])) // 2
        text = [(x0 + 6, top + n * lead, g["font"], t, "white") for n, t in enumerate(ls)]
    else:
        r0, r1 = spec["rows"]
        y0, y1 = (r0 - 5, r1 + 5) if not tiles else (r0 - 5 & ~15, r1 + 2 + 15 & ~15)
        ls = spec["text"]
        lead = min(max(lead, (y1 - y0 - 10) // len(ls)), 24)
        while len(ls) * lead > y1 - y0:
            lead -= 1
        top = y0 + (y1 - y0 - lead * (len(ls) - 1) - cap(fonts, g["font"])) // 2
        text = []
        for n, t in enumerate(ls):
            c = t.startswith("^")
            t = t.lstrip("^")
            w = fonts.width(g["font"], t)
            if w > x1 - x0 - 4:
                raise ValueError("ship line too long (%d of %d): %s" % (w, x1 - x0 - 4, t))
            text.append(((x0 + x1 - w) // 2 if c else x0 + min(6, (x1 - x0 - w) // 2), top + n * lead, g["font"], t, "white"))
    if kind == "gchar":
        y0 = ny1 + 1                                    # panel right up to the name bar
    first = 0 if land is None else land
    nlast = end if wipe is None else wipe + 10
    tlast = end if wipe is None else wipe + (14 if kind.endswith("char") else 29)
    if land is not None:
        out.append(Item(land - 4, land - 1, g["name"], NAMEBAR, name))
        if tiles and kind == "char":                    # one more row of tiles every other picture
            for i, y in enumerate(range(y0 + 16, y1, 16)):
                out.append(Item(land - 7 + 2 * i, land - 6 + 2 * i if y + 16 < y1 else land - 1, (x0, y0, x1, y), PANEL, text))
        elif kind.endswith("char"):                       # the text box rolls down in 8 pictures
            n = 8
            out.append(Item(land - n, land - 1, (x0, ny1 + 1, x1, ny1 + 8), PANEL, text, dy=(y1 - ny1 - 8) * 16 // (n - 1)))
    out.append(Item(first, nlast, g["name"], NAMEBAR, name))
    out.append(Item(first, tlast, (x0, y0, x1, y1), PANEL, text))
    if wipe is not None:                                # a ship sweeps the card away from the left
        # (measured: where the last Japanese letters still show, over all 14 cards)
        for a, b, x in ((11, 14, 150), (15, 17, 230), (18, 22, 312)):
            out.append(Item(wipe + a, wipe + b, (x, ny0, nx1, ny1), NAMEBAR, name))
        for a, b, x in (((15, 18, 146), (19, 21, 234), (22, 24, 314), (25, 26, 378)) if kind.endswith("char")
                        else ((30, 34, 468), (35, 39, 548))):
            out.append(Item(wipe + a, wipe + b, (x, y0, x1, y1), PANEL, text))
    return out


def plan(fonts):
    """{(kind, number): [Item]} for every clip; kind 0 = MVCHnnnn, 1 = GALLERYnnnn."""
    scan, movies, cards = _json("overlay.json"), _json("movies.json"), _json("cards.json")
    banners, longs = _json("banners.json"), _json("longcards.json")
    clips = {}

    def add(clip, items):
        clips.setdefault(clip, []).extend(items)

    for clip, spec in movies.items():
        if clip.startswith("_"):
            continue
        ev = scan["subs"][clip]
        if len(ev) != len(spec["subs"]):
            raise ValueError("%s: %d subtitles in overlay.json, %d in movies.json" % (clip, len(ev), len(spec["subs"])))
        its = []
        for (a, b, y0, y1), text in zip(ev, spec["subs"]):
            if text is None:
                continue
            k = "L" if fonts.width("L", text) <= 416 else "M"
            if fonts.width(k, text) > 424:
                raise ValueError("%s: too wide: %s" % (clip, text))
            its.append(Item(a, b, tiled((0, y0, 432, y1)), BLACK, [centred(fonts, k, text, 0, 432, y0, y1)]))
        add(clip, its)
    for clip, spec in cards.items():
        if not clip.startswith("_"):
            n, land = scan["cards"][clip]
            add(clip, card_items(fonts, spec, land, n + 60))
    for clip, spec in longs.items():
        if clip.startswith("_"):
            continue
        for s, (land, wipe) in zip(spec["segments"], scan["long"][clip]):
            add(clip, card_items(fonts, cards[s["card"]], land, None, wipe))
    for clip, spec in banners.items():
        if clip.startswith("_"):
            continue
        f0, f1 = scan["banners"][clip][:2]
        box = tuple(scan["banners"][clip][2])
        if spec["type"] == "band":
            box = tiled(box)
            add(clip, [Item(f0, f1, box, BAND, [centred(fonts, "X", spec["text"], box[0], box[2], box[1], box[3], "cream", BAND)])])
            continue
        k = "Z" if clip.startswith("GALLERY") else "X"
        if k == "X":
            box = tiled(box)
        x0, y0, x1, y1 = box
        n = len(spec["lines"])
        rim = 3 if k == "X" else 4
        ch = cap(fonts, k)
        gap = max(6, ch // 2)
        top = (y0 + y1 - n * ch - (n - 1) * gap) // 2
        ls = []
        for i, (t, face) in enumerate(spec["lines"]):
            w = fonts.width(k, t)
            if w > x1 - x0 - 4 * rim:
                raise ValueError("%s: banner too wide: %s (%d of %d)" % (clip, t, w, x1 - x0 - 4 * rim))
            y = top + i * (ch + gap)
            if k == "X":                                # letters in two rows of tiles, not three (room)
                y = (top + 8 & ~15) + (32 - ch) // 2 + 32 * i
            ls.append(((x0 + x1 - w) // 2, y, k, t, face))
        if k == "X":
            add(clip, [Item(f0, f1, box, PLATE, [rule(fonts, x0, x1, y0), rule(fonts, x0, x1, y1 - 2)] + ls)])
            continue
        add(clip, [Item(f0, f1, b, "rim", ()) for b in ((x0, y0, x1, y0 + rim), (x0, y1 - rim, x1, y1),
                                                          (x0, y0 + rim, x0 + rim, y1 - rim), (x1 - rim, y0 + rim, x1, y1 - rim))] + [
                  Item(f0, f1, (x0 + rim, y0 + rim, x1 - rim, y1 - rim), "gplate", ls)])
    STYLES["rim"] = ((255, 214, 96), (190, 96, 10))
    out = {}
    for clip, its in clips.items():
        kind = 1 if clip.startswith("GALLERY") else 0
        out[kind, int(clip[-4:])] = its
    return out


# ------------------------------------------------------------------------------------------------ memory
class Space:
    """pieces of unreachable program code handed out to our data; reads as one memory for the simulator."""

    def __init__(self, avoid=()):
        import deadcode
        import sdsubs
        runs, _, _ = deadcode.analyse()
        self.free = []
        for a, b in runs:
            a, b = (a + 15) & ~15, b & ~15
            if a < sdsubs.END and b > sdsubs.ORG:
                continue
            if b - a >= 128:
                self.free.append([a, b])
        self.free.sort(key=lambda r: r[0] - r[1])      # longest first
        self.runs = [tuple(r) for r in self.free]
        self.mem, self.shared = {}, {}

    def put(self, data, align=4, share=True):
        data = bytes(data)
        if share and (data, align) in self.shared:
            return self.shared[data, align]
        n = (len(data) + 3) & ~3
        best = None
        for r in self.free:                             # the tightest piece: the long ones stay free for the tiles
            a = (r[0] + align - 1) & ~(align - 1)
            if a + n <= r[1]:
                key = r[1] - a - n
                if best is None or key < best[0]:
                    best = (key, r, a)
        if best is None:
            raise ValueError("no room for %d bytes" % n)
        _, r, a = best
        r[0] = a + n
        self.mem[a] = data
        if share:
            self.shared[data, align] = a
        return a

    def pool(self):
        """what is left, as extents for the tiles (whole cache lines), longest first; they count as used"""
        out = []
        for r in self.free:
            a, b = (r[0] + 63) & ~63, r[1] & ~63
            if b - a >= 256:
                out.append((a, b))
                self.mem[a] = b"\x0d\0\0\0" * ((b - a) // 4)
                r[0] = b
        return sorted(out, key=lambda e: e[0] - e[1])

    def pieces(self):
        """{run start: bytes} for every run used, unused rest = break."""
        out = {}
        for a, b in self.runs:
            mine = {x: d for x, d in self.mem.items() if a <= x < b}
            if mine:
                buf = bytearray(struct.pack("<I", 0x0000000D) * ((b - a) // 4))
                for x, d in mine.items():
                    buf[x - a:x - a + len(d)] = d
                out[a] = bytes(buf)
        return out


def pack(fonts, clips, sp):
    """put everything into sp; returns (address of the clip table, number of clips).
    clip:  u16 number + 10000 * kind, u16 items, u32 address
    item:  u16 f0 f1, s16 x0 y0 x1 y1, s16 dx dy, u32 style, u32 text (0 = none)
    style: s16 r g b (top, x 64), s16 dr dg db (per row, x 64)
    text:  lines {s16 x y, u32 font, u32 palette, u32 string}, ends with font 0
    font:  u32 height, u32 [95] (width << 24 | address of the picture), 32..126
    palette: u32 step (0 or 12), then per letter row 3 colours 0x00BBGGRR (a third, two thirds, full)"""
    room = {}                                           # the lists need the biggest pieces: room for them first
    for key, its in sorted(clips.items(), key=lambda kv: -len(kv[1])):
        room[key] = sp.put(bytes(24 * len(its)), share=False)
    used = {}
    for its in clips.values():
        for it in its:
            for _, _, k, t, _ in it.lines:
                used.setdefault(k, set()).update(t)
    gl = {}
    for k in used:                                      # big letters first
        for ch in used[k]:
            w, d = fonts.glyph(k, ch)
            gl[k, ch] = (len(d), w, d)
    addr = {key: (w << 24) | sp.put(d, 4) for key, (n, w, d) in sorted(gl.items(), key=lambda x: (-x[1][0], x[0]))}
    fa = {}
    for k in sorted(used):
        tab = [addr.get((k, chr(c)), addr.get((k, " "), 0)) for c in range(32, 127)]
        fa[k] = sp.put(struct.pack("<96I", fonts.height(k), *tab))

    def colour(c):
        return c[0] | c[1] << 8 | c[2] << 16

    def palette(k, face, bg):
        top, bot = FACES[face]
        h = cap(fonts, k)
        n = fonts.height(k) if top != bot else 1
        rows = b""
        for y in range(n):
            f = mix(top, bot, min(1, y / max(1, h - 1)))
            rows += struct.pack("<3I", colour(mix(bg, f, 1 / 3)), colour(mix(bg, f, 2 / 3)), colour(f))
        return sp.put(struct.pack("<I", 12 if n > 1 else 0) + rows)

    def style(name, h):
        a, b = STYLES[name]
        return sp.put(struct.pack("<6h", *[v * 64 for v in a], *[int((b[i] - a[i]) * 64 / max(1, h)) for i in range(3)]))

    lists = []
    for key, its in sorted(clips.items()):
        its = sorted(its, key=lambda i: i.f0)
        blob = b""
        for it in its:
            x0, y0, x1, y1 = it.box
            full = y1 if not it.dy else y1 + it.dy * (it.f1 - it.f0) // 16
            txt = 0
            if it.lines:
                bg = mix(*STYLES[it.style], 0.5)
                recs = b""
                for x, y, k, t, face in it.lines:
                    recs += struct.pack("<hhIII", x, y, fa[k], palette(k, face, bg), sp.put(t.encode("ascii") + b"\0"))
                txt = sp.put(recs + bytes(16))
            blob += struct.pack("<HH4hhhII", it.f0, it.f1, x0, y0, x1, y1, it.dx, it.dy, style(it.style, full - y0), txt)
        sp.mem[room[key]] = blob
        lists.append((key[0] * 10000 + key[1], len(its), room[key]))
    tab = sp.put(b"".join(struct.pack("<HHI", *x) for x in lists), share=False)
    return tab, len(lists)


# ------------------------------------------------------------------------------------------------ the code
# OVHOOK registers: s0 item, s1 items left, s2 row, s3 line buffer, s4 picture (uncached), s5 x0, s6 x1,
# s7 text line, fp 1 = 16-bit picture. Stack: 128.. saved registers (128-bit), LB line buffer.
ASM = """
GETHOOK:
    la t0, SEQ
    sll t1, s2, 2
    addu t0, t0, t1
    lui t4, 1
GH1:
    lw t1, 36(t0)
    lw t2, 48(t0)
    addu t1, t1, t2
    blez t1, GH2
    addiu t4, t4, -1
    bne t4, zero, GH1
    nop
    lw t1, 0xdc(s1)
    addiu t2, zero, 2
    beq t1, t2, GH2
    nop
    jr ra
    sw zero, 0(a1)
GH2:
    j GET_FN
    nop
UP2HOOK:
    addiu sp, sp, -16
    sd ra, 0(sp)
    jal UP_FN
    nop
    jal MARK
    nop
    ld ra, 0(sp)
    jr ra
    addiu sp, sp, 16
MARK:
    la t0, SEQ
    sll t1, s2, 2
    addu t0, t0, t1
    lw t2, 24(t0)
    bne t2, zero, MK1
    lw t1, 36(t0)
    jr ra
    nop
MK1:
    addiu t1, t1, 1
    sw t1, 36(t0)
    addiu a0, t0, 48
    j UP_FN
    addiu a1, zero, 0x42
STARTHOOK:
    la t0, PLAYERS
    la t1, SEQ
    addiu t2, zero, 3
SH1:
    lw t3, 0(t0)
    beq t3, zero, SH2
    nop
    lw t3, 4(t3)
    bne t3, a0, SH2
    nop
    sw zero, 0(t1)
    sw zero, 24(t1)
    lw t3, 48(t1)
    subu t3, zero, t3
    sw t3, 36(t1)
SH2:
    addiu t2, t2, -1
    addiu t0, t0, 4
    bne t2, zero, SH1
    addiu t1, t1, 4
    j START_FN
    nop
OPENHOOK:
    lw t9, 0x24(a0)
    blez t9, OH9
    nop
    la t0, PLAYERS
    la t1, SEQ
    la t2, RING
    addiu t4, zero, 3
OH1:
    lw t3, 0(t0)
    beq t3, zero, OH2
    nop
    lw t3, 4(t3)
    beq t3, zero, OH2
    nop
    lw t3, 0x48(t3)
    beq t3, a0, OH3
    nop
OH2:
    addiu t4, t4, -1
    addiu t0, t0, 4
    addiu t1, t1, 4
    bne t4, zero, OH1
    addiu t2, t2, 16
    j OPEN_FN
    nop
OH3:
    lw t5, 0x20(a0)
    sll t5, t5, 5
    addu t5, t5, a0
    lw t5, 0x3c(t5)
    ori t6, zero, 0xFFFF
    beq t5, zero, OH7
    nop
    lbu t7, 4(t5)
    ori t7, t7, 0x20
    addiu t8, zero, 0x6D
    beq t7, t8, OH4
    addiu t5, t5, 8
    addiu t8, zero, 0x67
    bne t7, t8, OH7
    nop
    addiu t5, t5, 3
OH4:
    addiu t9, zero, 4
    move t6, zero
OH5:
    lbu t7, 0(t5)
    addiu t7, t7, -48
    sltiu t3, t7, 10
    beq t3, zero, OH6
    sll t3, t6, 3
    addu t3, t3, t6
    addu t6, t3, t6
    addu t6, t6, t7
    addiu t9, t9, -1
    bne t9, zero, OH5
    addiu t5, t5, 1
    addiu t3, zero, 0x6D
    beq t8, t3, OH7
    nop
    addiu t6, t6, 10000
    b OH7
    nop
OH6:
    ori t6, zero, 0xFFFF
OH7:
    lw t3, 0(t1)
    andi t7, t3, 7
    sll t7, t7, 1
    addu t7, t7, t2
    sh t6, 0(t7)
    addiu t3, t3, 1
    sw t3, 0(t1)
OH9:
    j OPEN_FN
    nop
OVHOOK:
    addiu sp, sp, NFRAME
    sq ra, 0(sp)
    sq a0, 16(sp)
    sq a1, 32(sp)
    sq s0, 48(sp)
    sq s1, 64(sp)
    sq s2, 80(sp)
    sq s3, 96(sp)
    sq s4, 112(sp)
    sq s5, 128(sp)
    sq s6, 144(sp)
    sq s7, 160(sp)
    sq fp, 176(sp)
    move s4, s3
    la t0, SEQ
    sll t1, s2, 2
    addu t0, t0, t1
    sw t0, 208(sp)
    sw zero, 24(t0)
    lw t0, 0xdc(s1)
    addiu t1, zero, 2
    bne t0, t1, OV1
    move fp, zero
    addiu fp, zero, 1
    lw s4, 0xd4(s1)
OV1:
    beq s4, zero, OVX
    nop
    lw t0, 0x50(s1)
    srl t0, t0, 4
    sw t0, 192(sp)
    lw t1, 0x74(s1)
    sw t1, 196(sp)
    lw t2, 0x70(s1)
    andi t2, t2, 7
    sll t2, t2, 1
    sll t3, s2, 4
    addu t2, t2, t3
    la t3, RING
    addu t2, t2, t3
    lhu t2, 0(t2)
    lw t3, 0x4c(s1)
    addiu t4, zero, 432
    slti t5, t2, 10000
    bne t5, zero, OV2
    nop
    addiu t4, zero, 640
OV2:
    bne t3, t4, OVX
    nop
    la t0, CLIPS
    li t1, NCLIPS
OV3:
    lhu t3, 0(t0)
    beq t3, t2, OV4
    nop
    addiu t1, t1, -1
    bne t1, zero, OV3
    addiu t0, t0, 8
    b OVX
    nop
OV4:
    lhu s1, 2(t0)
    lw s0, 4(t0)
    lw t0, 208(sp)
    addiu t1, zero, 1
    sw t1, 24(t0)
    addiu s3, sp, LB
    lw t0, 64(sp)
    lw t0, 0xdc(t0)
    beq t0, zero, TILES
    nop
    sw zero, 200(sp)
OVI:
    beq s1, zero, OVX
    nop
    lw t0, 196(sp)
    lhu t1, 0(s0)
    lhu t2, 2(s0)
    slt t3, t0, t1
    bne t3, zero, OVN
    slt t3, t2, t0
    bne t3, zero, OVN
    nop
    lw t4, 200(sp)
    bne t4, zero, OVI2
    nop
    jal FLUSHCACHE
    move a0, zero
    beq fp, zero, OVI1
    nop
    lui t5, 0x1001
    lui t7, 1
OVW:
    lw t6, -0x5000(t5)
    andi t6, t6, 0x100
    beq t6, zero, OVI1
    addiu t7, t7, -1
    bne t7, zero, OVW
    nop
OVI1:
    addiu t4, zero, 1
    sw t4, 200(sp)
    sll s4, s4, 4
    srl s4, s4, 4
    lui t5, 0x2000
    or s4, s4, t5
OVI2:
    lw t0, 196(sp)
    lhu t1, 0(s0)
    subu t0, t0, t1
    lh s5, 4(s0)
    lh t1, 12(s0)
    mult t0, t1
    mflo t1
    sra t1, t1, 4
    addu s5, s5, t1
    lh s6, 8(s0)
    lh t2, 10(s0)
    lh t1, 14(s0)
    mult t0, t1
    mflo t1
    sra t1, t1, 4
    addu t2, t2, t1
    sw t2, 204(sp)
    lh s2, 6(s0)
    slt t3, s5, s6
    beq t3, zero, OVN
    nop
ROW:
    lw t2, 204(sp)
    slt t3, s2, t2
    beq t3, zero, OVN
    nop
    jal RENDER
    nop
COPY:
    srl t0, s2, 4
    andi t1, s2, 15
    addiu t2, zero, 10
    subu t2, t2, fp
    addiu t3, zero, 6
    subu t3, t3, fp
    sllv t0, t0, t2
    sllv t1, t1, t3
    addu a0, t0, t1
    addu a0, a0, s4
    lw a1, 192(sp)
    sllv a1, a1, t2
    srl t0, s5, 4
    mult t0, a1
    mflo t1
    addu a0, a0, t1
    sll t2, t0, 4
BLOCK:
    slt t3, t2, s6
    beq t3, zero, RNEXT
    sll t4, t2, 2
    addu t4, t4, s3
    slt t3, t2, s5
    bne t3, zero, PART
    addiu t5, t2, 16
    slt t3, s6, t5
    bne t3, zero, PART
    nop
    lq t6, 0(t4)
    lq t7, 16(t4)
    lq t8, 32(t4)
    lq t9, 48(t4)
    bne fp, zero, B16
    nop
    sq t6, 0(a0)
    sq t7, 16(a0)
    sq t8, 32(a0)
    b BNEXT
    sq t9, 48(a0)
B16:
    .word 0x71EE75C8
    .word 0x7338C5C8
    sq t6, 0(a0)
    b BNEXT
    sq t8, 16(a0)
PART:
    move t5, a0
    addiu t6, zero, 16
    move t7, t2
PA1:
    slt t3, t7, s5
    bne t3, zero, PA3
    slt t3, t7, s6
    beq t3, zero, PA3
    lw t8, 0(t4)
    bne fp, zero, PA2
    nop
    b PA3
    sw t8, 0(t5)
PA2:
    sh t8, 0(t5)
PA3:
    addiu t4, t4, 4
    addiu t7, t7, 1
    addiu t5, t5, 4
    beq fp, zero, PA4
    addiu t6, t6, -1
    addiu t5, t5, -2
PA4:
    bne t6, zero, PA1
    nop
BNEXT:
    addu a0, a0, a1
    b BLOCK
    addiu t2, t2, 16
RNEXT:
    b ROW
    addiu s2, s2, 1
OVN:
    addiu s1, s1, -1
    b OVI
    addiu s0, s0, 24
RENDER:
    sd ra, 416(sp)
    sw zero, 424(sp)
    lw t0, 16(s0)
    lh t1, 6(s0)
    subu t9, s2, t1
    lh t2, 6(t0)
    mult t9, t2
    mflo t2
    lh t3, 0(t0)
    addu t3, t3, t2
    sra t3, t3, 6
    lh t2, 8(t0)
    mult t9, t2
    mflo t2
    lh t4, 2(t0)
    addu t4, t4, t2
    sra t4, t4, 6
    lh t2, 10(t0)
    mult t9, t2
    mflo t2
    lh t5, 4(t0)
    addu t5, t5, t2
    sra t5, t5, 6
    sll t4, t4, 8
    sll t5, t5, 16
    or a0, t3, t4
    jal PIX
    or a0, a0, t5
    sll t0, s5, 2
    addu t0, t0, s3
    sll t1, s6, 2
    addu t1, t1, s3
    addiu t2, zero, -16
    and t0, t0, t2
    .word 0x70421488
    .word 0x70421389
FILL:
    sq v0, 0(t0)
    addiu t0, t0, 16
    slt t2, t0, t1
    bne t2, zero, FILL
    nop
    lw s7, 20(s0)
    beq s7, zero, RD9
    nop
LINE:
    lw t0, 4(s7)
    beq t0, zero, RD9
    nop
    lh t1, 2(s7)
    subu t9, s2, t1
    bltz t9, LNEXT
    lw t2, 0(t0)
    slt t3, t9, t2
    beq t3, zero, LNEXT
    nop
    addiu t4, zero, 1
    sw t4, 424(sp)
    lw t4, 8(s7)
    lw t5, 0(t4)
    mult t5, t9
    mflo t5
    addu t8, t4, t5
    jal PIX
    lw a0, 4(t8)
    sw v0, 212(sp)
    jal PIX
    lw a0, 8(t8)
    sw v0, 216(sp)
    jal PIX
    lw a0, 12(t8)
    sw v0, 220(sp)
    lh a0, 0(s7)
    lw a1, 12(s7)
    addiu a2, t0, 4
    addiu a3, sp, 208
CHAR:
    lbu t1, 0(a1)
    beq t1, zero, LNEXT
    addiu a1, a1, 1
    addiu t1, t1, -32
    sll t1, t1, 2
    addu t1, t1, a2
    lw t1, 0(t1)
    srl t2, t1, 24
    sll t1, t1, 8
    srl t1, t1, 8
    addiu t3, t2, 3
    srl t3, t3, 2
    mult t3, t9
    mflo t3
    addu t1, t1, t3
    addu t2, t2, a0
    slt t3, t2, s5
    bne t3, zero, CNEXT
    slt t3, a0, s6
    beq t3, zero, LNEXT
    addiu t4, zero, 4
    lbu t5, 0(t1)
    sll t6, a0, 2
    addu t6, t6, s3
PX:
    andi t7, t5, 3
    beq t7, zero, PXN
    sll t7, t7, 2
    slt t3, a0, s5
    bne t3, zero, PXN
    slt t3, a0, s6
    beq t3, zero, PXN
    addu t7, t7, a3
    lw t7, 0(t7)
    sw t7, 0(t6)
PXN:
    addiu a0, a0, 1
    beq a0, t2, CHAR
    addiu t6, t6, 4
    addiu t4, t4, -1
    bne t4, zero, PX
    srl t5, t5, 2
    addiu t1, t1, 1
    addiu t4, zero, 4
    b PX
    lbu t5, 0(t1)
CNEXT:
    b CHAR
    move a0, t2
LNEXT:
    b LINE
    addiu s7, s7, 16
RD9:
    ld ra, 416(sp)
    jr ra
    lw v0, 424(sp)
TILES:
    move t0, s0
    move t1, s1
    addiu t2, zero, 1
TS1:
    beq t1, zero, TS3
    lw t3, 196(sp)
    lhu t4, 0(t0)
    addiu t5, t3, 1
    slt t5, t5, t4
    bne t5, zero, TS2
    lhu t4, 2(t0)
    slt t5, t4, t3
    bne t5, zero, TS2
    sll t5, t2, 5
    subu t5, t5, t2
    addu t2, t5, t0
TS2:
    addiu t1, t1, -1
    b TS1
    addiu t0, t0, 24
TS3:
    addiu t3, zero, 1
    beq t2, t3, OVX
    nop
    la t5, TSIG
    lw t3, 0(t5)
    beq t3, t2, PATCH
    nop
    sw t2, 0(t5)
    jal FLUSHCACHE
    move a0, zero
    la t0, TMAP
    addiu t1, zero, 540
TC1:
    sw zero, 0(t0)
    addiu t1, t1, -1
    bne t1, zero, TC1
    addiu t0, t0, 4
    la t0, POOL
    sw t0, 428(sp)
    lw t1, 0(t0)
    sw t1, 432(sp)
TI:
    beq s1, zero, PATCH
    lw t3, 196(sp)
    lhu t4, 0(s0)
    addiu t5, t3, 1
    slt t5, t5, t4
    bne t5, zero, TIN
    lhu t4, 2(s0)
    slt t5, t4, t3
    bne t5, zero, TIN
    lw t9, 20(s0)
    addiu t1, s1, -1
    addiu t0, s0, 24
TD1:
    beq t1, zero, TD3
    lhu t4, 0(t0)
    addiu t5, t3, 1
    slt t5, t5, t4
    bne t5, zero, TD2
    lhu t4, 2(t0)
    slt t5, t4, t3
    bne t5, zero, TD2
    lw t4, 20(t0)
    beq t4, t9, TIN
    nop
TD2:
    addiu t1, t1, -1
    b TD1
    addiu t0, t0, 24
TD3:
    lh s5, 4(s0)
    lh s6, 8(s0)
    lh s4, 6(s0)
    jal ALLOC
    addiu a0, zero, 1024
    beq v0, zero, TIN
    sw v0, 224(sp)
    lw t0, 16(s0)
    lh t3, 0(t0)
    lh t4, 2(t0)
    lh t5, 4(t0)
    sra t3, t3, 6
    sra t4, t4, 6
    sra t5, t5, 6
    sll t4, t4, 8
    sll t5, t5, 16
    or a0, t3, t4
    or a0, a0, t5
    lui t1, 0x8000
    or v0, a0, t1
    sw v0, 228(sp)
    .word 0x70421488
    .word 0x70421389
    lw t0, 224(sp)
    lui t1, 0x2000
    or t0, t0, t1
    addiu t1, zero, 64
TB1:
    sq v0, 0(t0)
    addiu t1, t1, -1
    bne t1, zero, TB1
    addiu t0, t0, 16
TR:
    lh t0, 10(s0)
    slt t0, s4, t0
    beq t0, zero, TIN
    nop
    sq zero, 240(sp)
    sq zero, 256(sp)
    sq zero, 272(sp)
    sq zero, 288(sp)
    move s2, s4
TA1:
    jal RENDER
    nop
    beq v0, zero, TA6
    lw t9, 228(sp)
    move t0, s5
TA2:
    sll t1, t0, 2
    addu t1, t1, s3
    addiu t2, zero, 16
TA3:
    lw t3, 0(t1)
    bne t3, t9, TA4
    addiu t2, t2, -1
    bne t2, zero, TA3
    addiu t1, t1, 4
    b TA5
    nop
TA4:
    srl t1, t0, 3
    addu t1, t1, sp
    lhu t2, 240(t1)
    andi t3, s2, 15
    addiu t4, zero, 1
    sllv t4, t4, t3
    or t2, t2, t4
    sh t2, 240(t1)
TA5:
    addiu t0, t0, 16
    slt t1, t0, s6
    bne t1, zero, TA2
    nop
TA6:
    addiu s2, s2, 1
    andi t0, s2, 15
    bne t0, zero, TA1
    nop
    move s7, s5
TB2:
    srl t0, s7, 3
    addu t0, t0, sp
    lhu a1, 240(t0)
    lw t9, 224(sp)
    beq a1, zero, TB8
    move t0, zero
    move t1, zero
    move t2, zero
    addiu t3, zero, 2
    move t4, a1
TB3:
    andi t5, t4, 1
    addu t1, t1, t5
    beq t0, zero, TB4
    xor t6, t5, t2
    addu t3, t3, t6
TB4:
    move t2, t5
    addiu t0, t0, 1
    slti t6, t0, 16
    bne t6, zero, TB3
    srl t4, t4, 1
    sll a2, t1, 6
    jal ALLOC
    sll a0, t3, 4
    beq v0, zero, TB8
    lw t9, 224(sp)
    sw v0, 436(sp)
    jal ALLOC
    move a0, a2
    beq v0, zero, TB8
    lw t9, 224(sp)
    srl t0, s7, 2
    addu t0, t0, sp
    sw v0, 304(t0)
    lw t0, 436(sp)
    lui t1, 0x2000
    or t0, t0, t1
    move t1, v0
    move t2, zero
TB5:
    andi t3, a1, 1
    move t4, zero
TB6:
    addiu t2, t2, 1
    addiu t4, t4, 4
    srl a1, a1, 1
    slti t5, t2, 16
    beq t5, zero, TB7
    andi t6, a1, 1
    beq t6, t3, TB6
    nop
TB7:
    lui t5, 0x3000
    or t5, t5, t4
    sw t5, 0(t0)
    sw zero, 8(t0)
    sw zero, 12(t0)
    beq t3, zero, TB9
    sw t9, 4(t0)
    sw t1, 4(t0)
    sll t5, t4, 4
    addu t1, t1, t5
TB9:
    slti t5, t2, 16
    bne t5, zero, TB5
    addiu t0, t0, 16
    lui t5, 0x6000
    sw t5, 0(t0)
    sw zero, 4(t0)
    sw zero, 8(t0)
    sw zero, 12(t0)
    lw t9, 436(sp)
    b TB10
    ori t9, t9, 1
TB8:
    srl t0, s7, 3
    addu t0, t0, sp
    sh zero, 240(t0)
TB10:
    srl t0, s7, 4
    sll t1, t0, 4
    sll t0, t0, 2
    addu t0, t0, t1
    srl t1, s4, 4
    addu t0, t0, t1
    sll t0, t0, 2
    la t1, TMAP
    addu t0, t0, t1
    sw t9, 0(t0)
    addiu s7, s7, 16
    slt t0, s7, s6
    bne t0, zero, TB2
    nop
    move s2, s4
TE1:
    jal RENDER
    nop
    beq v0, zero, TE4
    move t0, s5
TE2:
    srl t1, t0, 3
    addu t1, t1, sp
    lhu t2, 240(t1)
    andi t3, s2, 15
    srlv t2, t2, t3
    andi t2, t2, 1
    beq t2, zero, TE3
    srl t1, t0, 2
    addu t1, t1, sp
    lw t2, 304(t1)
    addiu t3, t2, 64
    sw t3, 304(t1)
    lui t3, 0x2000
    or t2, t2, t3
    sll t1, t0, 2
    addu t1, t1, s3
    lq t4, 0(t1)
    lq t5, 16(t1)
    lq t6, 32(t1)
    lq t7, 48(t1)
    sq t4, 0(t2)
    sq t5, 16(t2)
    sq t6, 32(t2)
    sq t7, 48(t2)
TE3:
    addiu t0, t0, 16
    slt t1, t0, s6
    bne t1, zero, TE2
    nop
TE4:
    addiu s2, s2, 1
    andi t0, s2, 15
    bne t0, zero, TE1
    nop
    b TR
    addiu s4, s4, 16
TIN:
    addiu s1, s1, -1
    b TI
    addiu s0, s0, 24
PATCH:
    lw t0, 64(sp)
    lw t0, 0(t0)
    sll t0, t0, 4
    srl t0, t0, 4
    lui t1, 0x2000
    or t0, t0, t1
    la t1, TMAP
    addiu t2, zero, 540
    lui t5, 0x5000
    lui t6, 0x3000
    ori t6, t6, 0x40
PT1:
    lw t3, 0(t1)
    beq t3, zero, PT3
    andi t4, t3, 1
    bne t4, zero, PT2
    move t7, t5
    move t7, t6
PT2:
    subu t3, t3, t4
    sw t7, 0x90(t0)
    sw t3, 0x94(t0)
PT3:
    addiu t2, t2, -1
    addiu t1, t1, 4
    bne t2, zero, PT1
    addiu t0, t0, 0x60
    b OVX
    nop
ALLOC:
    lw t0, 428(sp)
    lw t1, 4(t0)
    beq t1, zero, AL2
    move v0, zero
    lw v0, 432(sp)
    addu t2, v0, a0
    sltu t3, t1, t2
    beq t3, zero, AL2
    nop
    addiu t0, t0, 8
    sw t0, 428(sp)
    lw t1, 0(t0)
    b ALLOC
    sw t1, 432(sp)
AL2:
    jr ra
    sw t2, 432(sp)
PIX:
    lui v0, 0x8000
    beq fp, zero, PIX1
    or v0, v0, a0
    srl v0, a0, 3
    andi v0, v0, 0x1F
    srl v1, a0, 6
    andi v1, v1, 0x3E0
    or v0, v0, v1
    srl v1, a0, 9
    andi v1, v1, 0x7C00
    or v0, v0, v1
PIX1:
    jr ra
    nop
OVX:
    .word 0x0000000F
    lq ra, 0(sp)
    lq a0, 16(sp)
    lq a1, 32(sp)
    lq s0, 48(sp)
    lq s1, 64(sp)
    lq s2, 80(sp)
    lq s3, 96(sp)
    lq s4, 112(sp)
    lq s5, 128(sp)
    lq s6, 144(sp)
    lq s7, 160(sp)
    lq fp, 176(sp)
    jal UP_FN
    nop
    jal MARK
    nop
    lq ra, 0(sp)
    jr ra
    addiu sp, sp, FRAME
"""
LB = 448
FRAME = LB + 640 * 4 + 32


def check_pool(fonts, clips, extents, log=None):
    """go through every set of boxes player 0 can show together and allocate its tiles as the code does; the room
    must always suffice"""
    import numpy as np
    worst = (1 << 30, None)
    for (kind, num), its in clips.items():
        if kind:
            continue
        its = sorted(its, key=lambda i: i.f0)
        seen = set()
        for f in sorted({max(0, i.f0 - 1) for i in its} | {i.f1 + 1 for i in its}):
            act = [k for k, i in enumerate(its) if i.f0 - 1 <= f <= i.f1]
            act = tuple(k for k in act if not any(j > k and its[j].lines == its[k].lines for j in act))
            if act in seen:
                continue
            seen.add(act)
            st = [0, extents[0][0]]

            def alloc(n):
                while st[1] + n > extents[st[0]][1]:
                    st[0] += 1
                    if st[0] == len(extents):
                        raise ValueError("MVCH%04d picture %d: no room for its tiles" % (num, f))
                    st[1] = extents[st[0]][0]
                st[1] += n

            for k in act:
                x0, y0, x1, y1 = its[k].box
                if (x0 | y0 | x1 | y1) & 15 or its[k].dx or its[k].dy:
                    raise ValueError("MVCH%04d: box not on tiles" % num)
                alloc(1024)
                on = np.zeros((320, 432), bool)
                for x, y, fk, t, _ in its[k].lines:
                    for ch in t:
                        w, d = fonts.glyph(fk, ch)
                        bpr = (w + 3) // 4
                        for r in range(len(d) // bpr):
                            for c in range(w):
                                if d[r * bpr + c // 4] >> (2 * (c & 3)) & 3 and x0 <= x + c < x1 and y0 <= y + r < y1:
                                    on[y + r, x + c] = True
                        x += w
                for ty in range(y0, y1, 16):
                    for tx in range(x0, x1, 16):
                        m = on[ty:ty + 16, tx:tx + 16].any(1)
                        if m.any():
                            alloc((2 + int((m[1:] != m[:-1]).sum())) * 16)
                            alloc(int(m.sum()) * 64)
            left = extents[st[0]][1] - st[1] + sum(b - a for a, b in extents[st[0] + 1:])
            worst = min(worst, (left, num))
    return worst


_built = None


def built():
    """(space with everything placed, labels, clip table, clips, plan) or None when there is nothing to draw."""
    global _built
    if _built is None and os.path.exists(os.path.join(ROOT, "script", "overlay.json")):
        fonts, sp = Fonts(), Space()
        clips = plan(fonts)
        # the code first (it needs one piece), with room kept; tables after it
        import mipsasm
        dummy = {k: 0 for k in ("SEQ", "RING", "CLIPS", "TSIG", "TMAP", "POOL")}
        ext = dict(dummy, PLAYERS=PLAYERS, START_FN=START_FN, OPEN_FN=OPEN_FN, UP_FN=UP_FN, FLUSHCACHE=FLUSHCACHE,
                   GET_FN=GET_FN,
                   NCLIPS=1, LB=LB, FRAME=FRAME, NFRAME=-FRAME)
        n = len(mipsasm.assemble(ASM, 0x100000, ext, ee=True)[0])
        at = sp.put(bytes(n), 16, share=False)
        seq, ring = sp.put(bytes(60), 4, share=False), sp.put(b"\xff" * 48, 4, share=False)
        tsig, tmap = sp.put(bytes(4), 4, share=False), sp.put(bytes(2160), 4, share=False)
        pool = sp.put(bytes(8 * 64), 4, share=False)
        tab, nclips = pack(fonts, clips, sp)
        ext.update(TSIG=tsig, TMAP=tmap, POOL=pool)
        extents = sp.pool()[:63]
        sp.mem[pool] = b"".join(struct.pack("<2I", *e) for e in extents).ljust(8 * 64, b"\0")
        check_pool(fonts, clips, extents)
        data, labels = mipsasm.assemble(ASM, at, dict(ext, SEQ=seq, RING=ring, CLIPS=tab, NCLIPS=nclips), ee=True)
        sp.mem[at] = data
        _built = (sp, dict(labels, SEQ=seq, RING=ring, CODE=at, CODELEN=n, TSIG=tsig, TMAP=tmap, POOL=pool), tab, nclips, clips)
    return _built


def apply(d, va2off, log=print):
    """patch the program bytes d in place; returns the number of clips."""
    b = built()
    if not b:
        return 0
    sp, lab, tab, nclips, _ = b
    for call, fn, name in [(OPEN_CALL, OPEN_FN, "OPENHOOK"), (START_CALL, START_FN, "STARTHOOK"), (UP_CALL, UP_FN, "OVHOOK"),
                           (GET_CALL, GET_FN, "GETHOOK"), (UP2_CALL, UP_FN, "UP2HOOK")]:
        o = va2off(call)
        op = 0x08000000 if call == OPEN_CALL else 0x0C000000                      # j or jal
        assert struct.unpack_from("<I", d, o)[0] == op | fn >> 2, "call at %x changed" % call
        struct.pack_into("<I", d, o, op | lab[name] >> 2)
    used = 0
    for a, data in sp.pieces().items():
        d[va2off(a):va2off(a) + len(data)] = data
    used = sum(len(x) for x in sp.mem.values())
    log("program: English over %d movies, %d bytes (code %d)" % (nclips, used, lab["CODELEN"]))
    return nclips


# ------------------------------------------------------------------------------------------------ simulator
class Sim:
    """draws from the packed bytes, step by step as the code does."""

    def __init__(self):
        self.sp, self.lab, self.tab, self.n, self.clips = built()
        self.fonts = Fonts()
        self.m = bytearray(0x300000)
        for a, dd in self.sp.pieces().items():
            self.m[a:a + len(dd)] = dd

    def u(self, fmt, a):
        return struct.unpack_from("<" + fmt, self.m, a)

    def draw(self, num, fno, im, b16=False):
        """im: H x W x 3 uint8 array, changed in place; True when something was drawn."""
        for k in range(self.n):
            c, cnt, at = self.u("HHI", self.tab + 8 * k)
            if c == num:
                break
        else:
            return False
        hit = False
        q = (lambda c: tuple((c >> s & 255) >> 3 << 3 for s in (0, 8, 16))) if b16 else (lambda c: tuple(c >> s & 255 for s in (0, 8, 16)))
        for i in range(cnt):
            f0, f1, x0, y0, x1, y1, dx, dy, st, tx = self.u("HH6hII", at + 24 * i)
            if not f0 <= fno <= f1:
                continue
            x0 += dx * (fno - f0) >> 4
            y1 += dy * (fno - f0) >> 4
            if x0 >= x1:
                continue
            hit = True
            r, g, b, dr, dg, db = self.u("6h", st)
            for y in range(y0, y1):
                t = y - y0
                c = (r + dr * t >> 6) | (g + dg * t >> 6) << 8 | (b + db * t >> 6) << 16
                im[y, x0:x1] = q(c)
                a = tx
                while a:
                    lx, ly, fo, pa, s = self.u("hhIII", a)
                    if not fo:
                        break
                    a += 16
                    gy = y - ly
                    if not 0 <= gy < self.u("I", fo)[0]:
                        continue
                    row = pa + 4 + self.u("I", pa)[0] * gy
                    pal = [None] + [q(v) for v in self.u("3I", row)]
                    pen = lx
                    while self.m[s]:
                        g_ = self.u("I", fo + 4 + 4 * (self.m[s] - 32))[0]
                        w, p = g_ >> 24, (g_ & 0xFFFFFF) + ((g_ >> 24) + 3 >> 2) * gy
                        for k in range(w):
                            v = self.m[p + (k >> 2)] >> (2 * (k & 3)) & 3
                            if v and x0 <= pen + k < x1:
                                im[y, pen + k] = pal[v]
                        pen += w
                        s += 1
        return hit


def main(argv):
    sp, lab, tab, nclips, clips = built()
    if argv and argv[0] == "sheet":
        import tempfile
        from PIL import Image
        import moviefix
        sim = Sim()
        tiles = []
        for clip in argv[1].split(","):
            kind = 1 if clip.startswith("GALLERY") else 0
            with tempfile.TemporaryDirectory() as t:
                fr = moviefix.decode(moviefix.original(clip), t)
            fs = sorted({(i.f0 + min(i.f1, len(fr) - 1)) // 2 for i in clips[kind, int(clip[-4:])]})
            for f in fs:
                im = fr[f].copy()
                sim.draw(kind * 10000 + int(clip[-4:]), f, im, bool(kind))
                tiles.append(Image.fromarray(im).resize((432, 320)))
        cols = 4
        o = Image.new("RGB", (432 * cols, 320 * ((len(tiles) + cols - 1) // cols)))
        for k, t in enumerate(tiles):
            o.paste(t, (k % cols * 432, k // cols * 320))
        o.save(argv[2])
        print(len(tiles), "pictures ->", argv[2])
    else:
        used = sum(len(x) for x in sp.mem.values())
        print("%d clips, %d boxes; %d bytes in %d pieces (free %d); code %d bytes at %x" % (
            nclips, sum(len(v) for v in clips.values()), used, len(sp.pieces()), sum(b - a for a, b in sp.free),
            lab["CODELEN"], lab["CODE"]))
        print({k: hex(v) for k, v in lab.items() if k in ("OVHOOK", "OPENHOOK", "STARTHOOK", "SEQ", "RING")})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
