"""Memory-card and system messages (TXD00001 #3, texture id 0xE6D) as whole English lines.

The Japanese messages are put together from fragments of that picture by small layout records of 6 numbers
(screen x, y, u, v, w, h): in layout scripts in the program's data (read by FUN_00264d20, list in
tools/msgscript.py) and as constants in the code (FUN_00269410's four settings questions and a "破棄" button
label). Japanese word order cannot be kept in English, so this tool clears the picture, draws each English line
(script/messages.json) once into it, and repoints the records: the first record of a line draws the whole line,
centred on where the Japanese line was; the line's other records are pointed at an empty corner. Records the
game fills in while running (memory card slot digit, "KB" digits, from another picture) are kept and placed
inside the line with {n}.

  python -X utf8 tools/msgfix.py          -> script/pictures/msg_gen.json + script/msg_patches.json
  python -X utf8 tools/msgfix.py preview  -> also work/msgprev/*.png (each message as laid out on screen)

script/messages.json: {"388600": [{"recs": [0, 1, 2], "en": "Select a MEMORY CARD slot."}, ...], "code:case0": ...}
  recs: the message's drawable records (control records not counted), in order; "{n}" in en places kept record
  n inside the line; "align": "left" keeps the first record's x; "lines": [...] instead of en for a block of
  several lines drawn by one record.
"""
import json
import os
import struct
import sys

from PIL import Image, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import msgscript  # noqa: E402
import picedit  # noqa: E402
from game import BOOT, LOAD, ROOT, local_path  # noqa: E402

SPEC = os.path.join(ROOT, "script", "messages.json")
OUT = os.path.join(ROOT, "script", "pictures", "msg_gen.json")
PATCH = os.path.join(ROOT, "script", "msg_patches.json")
TXD, TEX, TID = "TXD00001.DAT", 3, 0xE6D
EMPTY = (509, 253, 1, 1)            # a transparent spot (kept clear)
KEEP = [(464, 18, 22, 17)]          # slot digits "1" "2": the game sets u = 464 / 473 itself (left as drawn)
JOIN = 6                            # overlap of the padding of two pieces drawn one after the other
SIZE, LINE_H, SPACE = 12, 17, 6
FG, OL = [255, 255, 255], [160, 30, 80]       # replaced by the picture's own colours below

# code-drawn records: per call the instruction addresses loading sx, sy, u, v, w, h (found by the 0xE6D load
# before each call to FUN_0025a9b0 / FUN_00261820; see NOTES.md)
CODE_CALLS = [0x2694D0, 0x26950C, 0x269548, 0x269584, 0x2695C0, 0x269604, 0x269640, 0x26967C, 0x2696C0, 0x2696FC,
              0x269738, 0x269774, 0x2697B8, 0x2697F4, 0x269830, 0x26986C, 0x282DB4, 0x283048]
CODE_MSGS = {"code:case0": CODE_CALLS[0:5], "code:case1": CODE_CALLS[5:8], "code:case2": CODE_CALLS[8:12],
             "code:case3": CODE_CALLS[12:16], "code:button": CODE_CALLS[16:18]}


def word(d, a):
    return struct.unpack_from("<I", d, a - LOAD + 0x80)[0]


def code_fields(d, a):
    """instruction addresses of the immediates sx, sy, u, v, w, h for the call whose 0xE6D load is at a."""
    s = a
    while word(d, s - 4) >> 26 != 3:
        s -= 4
    e = a
    while word(d, e) >> 26 != 3:
        e += 4
    regs = {}
    for x in range(s + 4, e + 8, 4):      # after the previous call's delay slot, up to this call's
        v = word(d, x)
        if v >> 26 == 9 and (v >> 21) & 31 == 0 and 6 <= (v >> 16) & 31 <= 11:
            if (v >> 16) & 31 in regs:
                raise ValueError("register loaded twice near %X" % a)
            regs[(v >> 16) & 31] = x
    return [regs[r] for r in range(6, 12)]


def messages(d):
    """{name: [record]}; record = dict(tex, vals [sx,sy,u,v,w,h], where: ("data", addr) | ("code", [6 addrs]))."""
    out = {}
    for a in msgscript.SCRIPTS:
        recs, o, tex = [], a, TID
        while True:
            r = list(struct.unpack_from("<6h", d, o - LOAD + 0x80))
            if r[0] == -4:
                break
            if r[0] == -5:
                tex = r[1] & 0xFFFF
            elif r[0] >= 0:
                recs.append({"tex": tex, "vals": r, "where": ("data", o)})
            o += 12
        out["%X" % a] = recs
    for name, calls in CODE_MSGS.items():
        recs = []
        for a in calls:
            f = code_fields(d, a)
            recs.append({"tex": TID, "vals": [word(d, x) & 0xFFFF for x in f], "where": ("code", f)})
        out[name] = recs
    return out


def font():
    return ImageFont.truetype(picedit.FONTS["bold"], SIZE)


def text_w(t):
    l, _t, r, _b = font().getbbox(t)
    return r - l + 5


def layout(spec, msgs):
    """-> (pieces {text: (w, h)}, placements [(name, rec index, ('line', text, sx) | ('keep', sx) | 'empty')])."""
    pieces, place = {}, []
    for name, lines in spec.items():
        if name.startswith("_"):
            continue
        recs = msgs[name]
        used = set()
        for ln in lines:
            idx = ln["recs"]
            used.update(idx)
            x0 = min(recs[i]["vals"][0] for i in idx)
            x1 = max(recs[i]["vals"][0] + recs[i]["vals"][4] for i in idx)
            if "lines" in ln:
                w = max(text_w(t) for t in ln["lines"])
                h = LINE_H * len(ln["lines"]) + 1
                key = "\n".join(ln["lines"])
                pieces[key] = (w, h)
                sx = (x0 + x1) // 2 - w // 2
                place.append((name, idx[0], ("line", key, sx)))
                for i in idx[1:]:
                    place.append((name, i, "empty"))
                continue
            # split en at {n}: text parts and kept records
            parts, rest = [], ln["en"]
            while "{" in rest:
                a, b = rest.split("{", 1)
                n, rest = b.split("}", 1)
                if a:
                    parts.append(("t", a))
                parts.append(("k", int(n)))
            if rest:
                parts.append(("t", rest))
            # "|" splits text into pieces shared with other lines ("Saving| failed."); a space at a split is a gap
            split = []
            for p in parts:
                if p[0] == "t" and "|" in p[1]:
                    split += [("t", q) for q in p[1].split("|") if q]
                else:
                    split.append(p)
            parts = []
            for p in split:
                if p[0] == "t" and p[1] != p[1].strip():
                    if p[1][0] == " ":
                        parts.append(("g", SPACE))
                    parts.append(("t", p[1].strip()))
                    if p[1][-1] == " ":
                        parts.append(("g", SPACE))
                else:
                    parts.append(p)
            total = sum(text_w(p[1]) - JOIN if p[0] == "t" else p[1] if p[0] == "g" else recs[p[1]]["vals"][4]
                        for p in parts) + 4
            sx = recs[idx[0]]["vals"][0] if ln.get("align") == "left" else (x0 + x1) // 2 - total // 2
            free = [i for i in idx if not any(p == ("k", i) for p in parts)]
            x = sx
            for p in parts:
                if p[0] == "t":
                    i = free.pop(0)
                    t = p[1]
                    pieces[t] = (text_w(t), LINE_H)
                    place.append((name, i, ("line", t, x)))
                    x += text_w(t) - JOIN
                elif p[0] == "g":
                    x += p[1]
                else:
                    place.append((name, p[1], ("keep", x)))
                    x += recs[p[1]]["vals"][4]
            for i in free:
                place.append((name, i, "empty"))
        for i, r in enumerate(recs):
            if i not in used and r["tex"] == TID:
                place.append((name, i, "empty"))
    return pieces, place


def pack(pieces, W=512, H=256):
    """shelf packing -> {text: (u, v)}; keeps the bottom-right corner (EMPTY) clear."""
    pos, x, y, rowh = {}, 0, 0, 0
    for t, (w, h) in sorted(pieces.items(), key=lambda kv: (-kv[1][1], -kv[1][0])):
        while True:
            if x + w > W:
                x, y, rowh = 0, y + rowh + 1, 0
            hit = [k for k in KEEP if x < k[0] + k[2] + 1 and k[0] < x + w + 1 and y < k[1] + k[3] + 1 and k[1] < y + h + 1]
            if not hit:
                break
            x = hit[0][0] + hit[0][2] + 1
        if y + h > H or (y + h > EMPTY[1] - 2 and x + w > EMPTY[0] - 2):
            raise ValueError("messages do not fit in the picture (at %r)" % t)
        pos[t] = (x, y)
        x += w + 1
        rowh = max(rowh, h)
    return pos


def colours():
    import wordgen
    pic = picedit.Picture(TXD, TEX)
    return wordgen.colours(pic, [0, 108, 178, 17])


def generate():
    d = open(local_path(BOOT), "rb").read()
    msgs = messages(d)
    spec = json.load(open(SPEC, encoding="utf-8"))
    pieces, place = layout(spec, msgs)
    pos = pack(pieces)
    fg, ol = colours()
    kx, ky, kw, kh = KEEP[0]
    ops = [{"fill": b, "clear": True} for b in ([0, 0, 512, ky], [0, ky, kx, ky + kh], [kx + kw, ky, 512, ky + kh],
                                                 [0, ky + kh, 512, 256])]
    for t, (w, h) in pieces.items():
        u, v = pos[t]
        for k, line in enumerate(t.split("\n")):
            ops.append({"text": line, "box": [u, v + k * LINE_H, u + w, v + k * LINE_H + LINE_H], "size": SIZE,
                        "color": fg, "outline": ol, "ow": 1, "glow": ol + [110], "align": "center" if "\n" in t else "left",
                        "vref": "Ag()", "font": "bold"})
    json.dump([{"txd": TXD, "tex": TEX, "note": "messages (tools/msgfix.py)", "ops": ops}],
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    data, code, screens = {}, {}, {}
    for name, i, what in place:
        r = msgs[name][i]
        vals = list(r["vals"])
        if what == "empty":
            vals[2:6] = EMPTY
        elif what[0] == "keep":
            vals[0] = what[1]
        else:
            _l, t, sx = what
            u, v = pos[t]
            w, h = pieces[t]
            vals = [sx, vals[1], u, v, w, h]
        r["new"] = vals
        kind, where = r["where"]
        if kind == "data":
            for k in range(6):
                data["%X" % (where + 2 * k)] = vals[k]
        else:
            for k in range(6):
                code["%X" % where[k]] = vals[k]
    json.dump({"data": data, "code": code}, open(PATCH, "w"), indent=0)
    return msgs, pos, pieces


def preview(msgs):
    from PIL import ImageDraw
    import wordgen  # noqa: F401
    out = os.path.join(ROOT, "work", "msgprev")
    os.makedirs(out, exist_ok=True)
    spec = json.load(open(OUT, encoding="utf-8"))[0]
    pic = picedit.Picture(TXD, TEX)
    pic.apply(spec["ops"])
    atlas = pic.rgba()
    atlas.save(os.path.join(out, "atlas.png"))
    digits = picedit.Picture("TXD00001.DAT", 1).rgba()
    for name, recs in msgs.items():
        im = Image.new("RGBA", (640, 300), (30, 30, 60, 255))
        for r in recs:
            sx, sy, u, v, w, h = r.get("new", r["vals"])
            src = atlas if r["tex"] == TID else digits
            im.alpha_composite(src.crop((u, v, u + w, v + h)), (sx, sy - 120 if sy > 120 else sy))
        ImageDraw.Draw(im).text((4, 4), name, fill=(255, 255, 0, 255))
        im.resize((1280, 600), Image.NEAREST).convert("RGB").save(os.path.join(out, name.replace(":", "_") + ".png"))


def main(argv):
    msgs, pos, pieces = generate()
    print(len(pieces), "lines")
    if argv and argv[0] == "preview":
        preview(msgs)
    elif argv and argv[0] == "list":
        for name, recs in msgs.items():
            print(name)
            for i, r in enumerate(recs):
                print("  %2d %X %s" % (i, r["tex"], r["vals"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
