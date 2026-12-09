"""Subtitles for the gallery's Sound Demo voices (the game shows no text while they play).

While the Sound Demo plays a voice (its state $50BC80 = 1, sound channel 2 = "BIN:gallary_NNN_rs.adx"), the
English line for NNN (script/sounddemo.json) is drawn near the bottom of the screen in the game's own ASCII
font (system texture $E6A, TXD00001 #0, 10x20 cells) with the game's own outlined-text routine, which only its
debug display used (FUN_00208870; begin FUN_002081a0, flush FUN_00208230).

Hooks (the menus are drawn through the shared 2D sprite batcher, not the play screen's renderer):
- the batcher's flush FUN_002125b0 starts with j FLUSHHOOK: the original flush, then SUB, which counts the
  flushes of the frame and draws the line at the last one (the count the previous frame had), so it lies on
  top of everything the screen draws;
- the main loop's per-frame call (jal FUN_0018a700 at $14A400) goes through FRAMEHOOK, which keeps that
  count and starts a new one.
SUB saves the render states it changes (texture raster, depth test, depth write: RwRenderStateGet at $4CDCD4)
and sets them back afterwards, so the game's following sprites are drawn as before. The text routine needs a
context with a vertex buffer for 50 letters (19,200 bytes): it is built on the stack for the duration of the
call (the 64 KB main stack shows at most ~12 KB in use in memory dumps of title, Sound Demo and play).

Where our code and lines live: $139230-$13B240 (8,208 bytes), library functions nothing in the program calls
or points to (no jal, no address word, no lui/addiu or lui/ori pair). What we don't use of it is filled with
break instructions, so any unexpected use would stop the game at once instead of running stray code.

  python -X utf8 -I tools/sdsubs.py         -> sizes
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "ps2"))
import mipsasm  # noqa: E402
from game import ROOT  # noqa: E402

SPEC = os.path.join(ROOT, "script", "sounddemo.json")
ORG, END = 0x139230, 0x13B240
BATCH_FLUSH, SPRITES, SPR_FLUSH = 0x2125B0, 0x4D35A0, 0x18B280   # FUN_002125b0 = if (*SPRITES) FUN_0018b280
FRAME_CALL, FRAME_FN = 0x14A400, 0x18A700
BEGIN, TEXT, FLUSH = 0x2081A0, 0x208870, 0x208230
RS_SET, RS_GET = 0x4CDCD0, 0x4CDCD4        # RenderWare render-state set / get function pointers
STATE = 0x50BC80                           # Sound Demo: 1 while a voice/song plays
CHAN2 = 0x4EA9B8                           # sound channel 2 object; +0x10 busy, +0x650 file name
CELL_W, LINE_H = 10, 19
Y_TOP = 381                                # top of the first line (screen 640 x 448); a second line goes on the
                                           # empty middle of the bottom bar (only "Back" shows while a voice plays)
MAX_CHARS = 49                             # the text routine's buffer: 50 letters per flush
VBUF = 50 * 6 * 64
FRAME = (96 + VBUF + 15) & ~15

ASM = """
FRAMEHOOK:
    lui t9, %hi(FLUSHES)
    lw t8, %lo(FLUSHES)(t9)
    lui t9, %hi(LASTN)
    sw t8, %lo(LASTN)(t9)
    lui t9, %hi(FLUSHES)
    sw zero, %lo(FLUSHES)(t9)
    j FRAME_FN
    nop
FLUSHHOOK:
    addiu sp, sp, -16
    sd ra, 0(sp)
    lui v1, %hi(SPRITES)
    lw a0, %lo(SPRITES)(v1)
    beq a0, zero, NOSPR
    nop
    jal SPR_FLUSH
    nop
NOSPR:
    jal SUB
    nop
    ld ra, 0(sp)
    jr ra
    addiu sp, sp, 16
SUB:
    addiu sp, sp, NFRAME
    sd ra, 0(sp)
    sd s0, 8(sp)
    sd s1, 16(sp)
    lui t0, %hi(FLUSHES)
    lw t1, %lo(FLUSHES)(t0)
    addiu t1, t1, 1
    sw t1, %lo(FLUSHES)(t0)
    lui t2, %hi(LASTN)
    lw t3, %lo(LASTN)(t2)
    bne t1, t3, DONE
    nop
    lui t0, %hi(STATE)
    lw t0, %lo(STATE)(t0)
    addiu t1, zero, 1
    bne t0, t1, DONE
    nop
    lui t0, %hi(CHAN2)
    lw t0, %lo(CHAN2)(t0)
    beq t0, zero, DONE
    nop
    lw t1, 16(t0)
    beq t1, zero, DONE
    nop
    lbu t1, 0x654(t0)
    addiu t2, zero, 0x67
    bne t1, t2, DONE
    nop
    lbu t1, 0x65F(t0)
    addiu t2, zero, 0x5F
    bne t1, t2, DONE
    nop
    lbu t1, 0x65C(t0)
    lbu t2, 0x65D(t0)
    lbu t3, 0x65E(t0)
    addiu t1, t1, -48
    addiu t2, t2, -48
    addiu t3, t3, -48
    sll t4, t1, 6
    sll t5, t1, 5
    addu t4, t4, t5
    sll t5, t1, 2
    addu t4, t4, t5
    sll t5, t2, 3
    addu t4, t4, t5
    sll t5, t2, 1
    addu t4, t4, t5
    addu t4, t4, t3
    la t5, TABLE
    ori t7, zero, 0xFFFF
LOOK:
    lhu t6, 0(t5)
    beq t6, t7, DONE
    nop
    beq t6, t4, FOUND
    nop
    b LOOK
    addiu t5, t5, 4
FOUND:
    lhu t6, 2(t5)
    la s0, RECS
    addu s0, s0, t6
    lui t0, %hi(RS_GET)
    lw t9, %lo(RS_GET)(t0)
    addiu a0, zero, 1
    jalr t9
    addiu a1, sp, 80
    lui t0, %hi(RS_GET)
    lw t9, %lo(RS_GET)(t0)
    addiu a0, zero, 6
    jalr t9
    addiu a1, sp, 84
    lui t0, %hi(RS_GET)
    lw t9, %lo(RS_GET)(t0)
    addiu a0, zero, 8
    jalr t9
    addiu a1, sp, 88
    addiu s1, sp, 32
    addiu t0, sp, 96
    sw t0, 0(s1)
    sw zero, 4(s1)
    addiu t0, zero, 256
    sw t0, 28(s1)
    addiu t0, zero, 128
    sw t0, 32(s1)
    la t0, METRICS
    sw t0, 40(s1)
    jal BEGIN
    move a0, s1
DRAW:
    lw a3, 8(s0)
    beq a3, zero, FIN
    nop
    lwc1 f12, 0(s0)
    lwc1 f13, 4(s0)
    la t0, ONE
    lwc1 f14, 0(t0)
    lwc1 f15, 0(t0)
    move a0, s1
    move a1, zero
    addiu a2, zero, -1
    addiu t0, zero, 1
    lui t1, 0xFF00
    jal TEXT
    nop
    b DRAW
    addiu s0, s0, 12
FIN:
    jal FLUSH
    move a0, s1
    lui t0, %hi(RS_SET)
    lw t9, %lo(RS_SET)(t0)
    addiu a0, zero, 1
    jalr t9
    lw a1, 80(sp)
    lui t0, %hi(RS_SET)
    lw t9, %lo(RS_SET)(t0)
    addiu a0, zero, 6
    jalr t9
    lw a1, 84(sp)
    lui t0, %hi(RS_SET)
    lw t9, %lo(RS_SET)(t0)
    addiu a0, zero, 8
    jalr t9
    lw a1, 88(sp)
DONE:
    ld ra, 0(sp)
    ld s0, 8(sp)
    ld s1, 16(sp)
    jr ra
    addiu sp, sp, FRAME
    .align 4
METRICS:
    .word 25, 10, 20, 0
ONE:
    .word 0x3F800000
FLUSHES:
    .word 0
LASTN:
    .word 0
"""


def f32(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def lines():
    if not os.path.exists(SPEC):
        return {}
    spec = json.load(open(SPEC, encoding="utf-8"))
    return {int(k): v for k, v in spec.items() if not k.startswith("_") and v}


def blob():
    """-> (bytes for ORG..END, number of lines). Layout: code, TABLE (num, offset of first record) ending
    0xFFFF, RECS (float x, float y, string address; ends with a 0 address), strings."""
    subs = lines()
    ext = dict(FRAME_FN=FRAME_FN, SPRITES=SPRITES, SPR_FLUSH=SPR_FLUSH, RS_SET=RS_SET, RS_GET=RS_GET, STATE=STATE, CHAN2=CHAN2, BEGIN=BEGIN, TEXT=TEXT, FLUSH=FLUSH, FRAME=FRAME, NFRAME=-FRAME)
    code, labels = mipsasm.assemble(ASM, ORG, dict(ext, TABLE=0, RECS=0), ee=True)
    table = ORG + ((len(code) + 15) & ~15)
    recs_at = table + 4 * (len(subs) + 1)
    recs_at = (recs_at + 15) & ~15
    recs, strings, tab = bytearray(), bytearray(), bytearray()
    nrec = sum(len(t.split("\n")) + 1 for t in subs.values())
    str_at = recs_at + 12 * nrec
    for num in sorted(subs):
        parts = subs[num].split("\n")
        for p in parts:
            if len(p) > MAX_CHARS or not all(32 <= ord(c) < 127 for c in p):
                raise ValueError("Sound Demo line %d: too long or not plain ASCII: %r" % (num, p))
        tab += struct.pack("<HH", num, len(recs))
        y0 = Y_TOP
        for k, p in enumerate(parts):
            x = 320 - len(p) * CELL_W / 2
            recs += struct.pack("<ffI", x, y0 + LINE_H * k, str_at + len(strings))
            strings += p.encode("ascii") + b"\0"
        recs += struct.pack("<ffI", 0, 0, 0)
    tab += struct.pack("<HH", 0xFFFF, 0)
    code, labels = mipsasm.assemble(ASM, ORG, dict(ext, TABLE=table, RECS=recs_at), ee=True)
    out = bytearray(struct.pack("<I", 0x0000000D) * ((END - ORG) // 4))      # break
    out[0:len(code)] = code
    out[table - ORG:table - ORG + len(tab)] = tab
    out[recs_at - ORG:recs_at - ORG + len(recs)] = recs
    out[str_at - ORG:str_at - ORG + len(strings)] = strings
    if str_at + len(strings) > END:
        raise ValueError("Sound Demo subtitles: %d bytes too many" % (str_at + len(strings) - END))
    return bytes(out), len(subs), str_at + len(strings) - ORG, labels


def apply(d, va2off, log=print):
    """patch the program bytes d (bytearray) in place; returns the number of lines."""
    data, n, used, labels = blob()
    if not n:
        return 0
    o = va2off(FRAME_CALL)
    have = struct.unpack_from("<I", d, o)[0]
    assert have == 0x0C000000 | (FRAME_FN >> 2), "frame call changed: %08x" % have
    o2 = va2off(BATCH_FLUSH)
    assert d[o2:o2 + 8] == bytes.fromhex("f0ffbd274d00033c"), "flush routine changed"
    d[va2off(ORG):va2off(ORG) + len(data)] = data
    struct.pack_into("<I", d, o, 0x0C000000 | (labels["FRAMEHOOK"] >> 2))
    struct.pack_into("<II", d, o2, 0x08000000 | (labels["FLUSHHOOK"] >> 2), 0)
    log("program: Sound Demo subtitles, %d lines, %d of %d bytes" % (n, used, END - ORG))
    return n


if __name__ == "__main__":
    data, n, used, labels = blob()
    print(n, "lines,", used, "of", END - ORG, "bytes;", {k: "%x" % v for k, v in labels.items() if k.isupper()})
