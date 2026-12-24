"""Disassemble the program: python -X utf8 tools/dis.py START END (hex)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS64, CS_MODE_LITTLE_ENDIAN
from game import BOOT, LOAD, local_path
d = open(local_path(BOOT), "rb").read(); a, b = int(sys.argv[1], 16), int(sys.argv[2], 16)
cs = Cs(CS_ARCH_MIPS, CS_MODE_MIPS64 | CS_MODE_LITTLE_ENDIAN)
while a < b:
    w = d[a - LOAD + 0x80:a - LOAD + 0x84]
    r = list(cs.disasm(w, a))
    print("%x %s %s" % (a, w[::-1].hex(), (r[0].mnemonic + " " + r[0].op_str) if r else "?")); a += 4
