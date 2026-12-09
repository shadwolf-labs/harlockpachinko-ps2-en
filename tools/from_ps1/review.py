"""Review build (YM_REVIEW=1, test discs only): the opening movie is replaced by every subtitled movie in turn,
so they can be watched back to back in any emulator.

The main loop calls the movie player ($80146574) every frame; it plays a movie while gp+0xA0 is set, with the
file number and frame count at gp+0x234/+0x238. REVIEWHOOK replaces that call: when the opening (file 58) is
about to play it substitutes the first movie of the list, and each time a movie has ended it starts the next.
"""
import os

ENABLED = os.environ.get("YM_REVIEW") == "1"
SITE, TARGET = 0x80110FB4, 0x80146574          # 'jal movie player' in the main loop (original release)

# (name, file number in the program's file table, frames: the last frame number in the movie file; a larger
# count makes the player wait past the end and the movie plays again)
MOVIES = [("A8", 15, 210), ("C8_1", 24, 513), ("C22", 27, 372), ("E8", 31, 673), ("E19", 33, 357),
          ("F13", 37, 215), ("F5F", 34, 966), ("G10", 43, 512), ("G11_2", 45, 342), ("G11_3", 46, 1108),
          ("G11_4", 47, 1349), ("G15", 48, 1560), ("G16B", 50, 125), ("G18", 52, 155), ("G19", 53, 1499),
          ("G20", 54, 799), ("G23_1", 55, 1190)]

ASM = r"""
REVIEWHOOK:
    addiu sp, sp, -32
    sw ra, 28(sp)
    sw s0, 24(sp)
    la s0, RVIDX
    lw t1, 0(s0)
    lw t2, 0xa0(gp)
    lw t3, GPMOVIE(gp)
    bne t2, zero, RV_PLAYING
    nop
    beq t1, zero, RV_GO         # list not started yet
    sltiu t4, t1, RVN
    beq t4, zero, RV_GO         # list finished
    nop
    jal 0x8014c758              # as the game's movie command: is the CD ready?
    nop
    beq v0, zero, RV_GO         # not yet: try again next frame
    nop
    lui a0, 2                   # the six buffers the movie player uses (freed when a movie ends)
    ori a0, a0, 0x8000
    jal 0x80147a9c
    addiu a1, zero, 1
    sw v0, 0x21c(gp)
    lui a0, 2
    ori a0, a0, 0x8000
    jal 0x80147a9c
    addiu a1, zero, 1
    sw v0, 0x220(gp)
    lui a0, 2
    jal 0x80147a9c
    addiu a1, zero, 1
    sw v0, 0x214(gp)
    lui a0, 1
    ori a0, a0, 0x1000
    jal 0x80147a9c
    addiu a1, zero, 1
    sw v0, 0x218(gp)
    addiu a0, zero, 0x3000
    jal 0x80147a9c
    addiu a1, zero, 1
    sw v0, 0x224(gp)
    addiu a0, zero, 0x3000
    jal 0x80147a9c
    addiu a1, zero, 1
    sw v0, 0x228(gp)
    lw t1, 0(s0)
    nop
    sll t4, t1, 2
    la t5, RVLIST
    addu t5, t5, t4
    lhu t6, 0(t5)
    lhu t7, 2(t5)
    sw t6, GPMOVIE(gp)
    sw t7, GPFRAMES(gp)
    addiu t2, zero, 1
    sw t2, 0xa0(gp)
    addiu t1, t1, 1
    b RV_GO
    sw t1, 0(s0)
RV_PLAYING:
    bne t1, zero, RV_GO
    addiu t4, zero, 58
    bne t3, t4, RV_GO           # only the opening movie starts the list
    nop
    la t5, RVLIST
    lhu t6, 0(t5)
    lhu t7, 2(t5)
    sw t6, GPMOVIE(gp)
    sw t7, GPFRAMES(gp)
    addiu t1, zero, 1
    sw t1, 0(s0)
RV_GO:
    lw ra, 28(sp)
    lw s0, 24(sp)
    j 0x80146574
    addiu sp, sp, 32
    .align 2
RVIDX:
    .word 0
RVLIST:
"""


def asm(gpmovie):
    src = ASM.replace("GPFRAMES", str(gpmovie + 4)).replace("GPMOVIE", str(gpmovie)).replace("RVN", str(len(MOVIES)))
    return src + "".join("    .half %d, %d\n" % (f, n) for _, f, n in MOVIES)
