"""Tiny two-pass MIPS assembler for our patches (copied from the PS1 Yamato project). No delay-slot magic: write
the delay slot yourself. PS2 (EE) code: assemble(..., ee=True) drops the R3000 load-delay check (the EE waits
for loads by itself); only 32-bit instructions are offered.

    from mipsasm import assemble
    code, labels = assemble(source_text, origin=0x8010A800, extern={"KROM": 0x80168A94})

Syntax: one instruction per line, `label:` lines, comments after # or ;. Registers by name ($ optional).
Numbers: 123, 0x7B, -4, or a label/extern name (also NAME+4); %hi(X) / %lo(X) for lui/addiu pairs.
Directives: .word a, b  .half a  .byte a, b  .align N  .space N  .ascii "text"
Float: lwc1 / swc1 $fN, off(base).
Pseudo: nop, move rd, rs, li rt, imm (always lui+ori, 2 words), la rt, label (lui+addiu, 2 words), b label.
"""
import re
import struct

REGS = {n: i for i, n in enumerate(
    "zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra".split())}
REGS["s8"] = 30
R3 = {"addu": 0x21, "subu": 0x23, "and": 0x24, "or": 0x25, "xor": 0x26, "nor": 0x27, "slt": 0x2A, "sltu": 0x2B,
      "sllv": 0x04, "srlv": 0x06, "srav": 0x07}
SH = {"sll": 0x00, "srl": 0x02, "sra": 0x03}
IMM = {"addiu": 0x09, "slti": 0x0A, "sltiu": 0x0B, "andi": 0x0C, "ori": 0x0D, "xori": 0x0E}
MEM = {"lb": 0x20, "lh": 0x21, "lw": 0x23, "lbu": 0x24, "lhu": 0x25, "sb": 0x28, "sh": 0x29, "sw": 0x2B}
FPU_MEM = {"lwc1": 0x31, "swc1": 0x39}               # float register loads/stores
EE_MEM = {"ld": 0x37, "sd": 0x3F, "lq": 0x1E, "sq": 0x1F}     # 64-bit and (EE only) 128-bit loads/stores
BR2 = {"beq": 0x04, "bne": 0x05}
BR1 = {"blez": (0x06, 0), "bgtz": (0x07, 0), "bltz": (0x01, 0), "bgez": (0x01, 1)}
MD = {"mult": 0x18, "multu": 0x19, "div": 0x1A, "divu": 0x1B}


def reg(s):
    s = s.strip().lstrip("$")
    if s.isdigit():
        return int(s)
    if re.match(r"^f\d+$", s):                       # floating-point register (lwc1 / swc1)
        return int(s[1:])
    return REGS[s]


def assemble(src, origin, extern=None, ee=False):
    sym = dict(extern or {})
    lines = []
    for raw in src.splitlines():
        line = re.split(r"[#;]", raw, 1)[0].strip()
        while ":" in line and re.match(r"^[A-Za-z_.][\w.]*:", line):
            lab, line = line.split(":", 1)
            lines.append(("label", lab.strip()))
            line = line.strip()
        if line:
            op, _, rest = line.partition(" ")
            args = [a.strip() for a in re.findall(r'"[^"]*"|[^,]+', rest)] if rest.strip() else []
            lines.append((op.lower(), args))

    def size(op, args, pc):
        if op in ("li", "la"):
            return 8
        if op == ".word":
            return 4 * len(args)
        if op == ".half":
            return 2 * len(args)
        if op == ".byte":
            return len(args)
        if op == ".space":
            return value(args[0])
        if op == ".ascii":
            return len(args[0].strip('"'))
        if op == ".align":
            n = 1 << value(args[0])
            return (-pc) % n
        return 4

    def value(s):
        s = s.strip()
        m = re.match(r"%(hi|lo)\((.*)\)$", s)
        if m:
            v = value(m.group(2)) & 0xFFFFFFFF
            if m.group(1) == "lo":
                return v & 0xFFFF
            return ((v + 0x8000) >> 16) & 0xFFFF
        m = re.match(r"^(.*?)([+-])(\w+)$", s)
        if m and m.group(1) and not re.match(r"^-?(0x)?[0-9a-fA-F]+$", s):
            a = value(m.group(1))
            b = value(m.group(3))
            return a + b if m.group(2) == "+" else a - b
        if re.match(r"^-?0x[0-9a-fA-F]+$", s) or re.match(r"^-?\d+$", s):
            return int(s, 0)
        if s in sym:
            return sym[s]
        raise KeyError("unknown symbol " + s)

    pc = origin  # pass 1
    for op, args in lines:
        if op == "label":
            sym[args] = pc
        else:
            pc += size(op, args, pc)

    out = bytearray()
    pc = origin
    pending = [None]  # register loaded by the previous instruction (R3000 load delay slot)

    def uses(w):
        op, rs, rt = w >> 26, (w >> 21) & 31, (w >> 16) & 31
        if w == 0:
            return set()
        if op == 0:
            return {rs, rt}
        if op in (0x0F,):
            return set()
        if op in (0x04, 0x05) or op >= 0x28:  # branches compare rs/rt; stores read rs and rt
            return {rs, rt}
        return {rs}

    def emit(w):
        if not ee and pending[0] and pending[0] in uses(w & 0xFFFFFFFF):
            raise ValueError("load delay: instruction at %08x uses register %d loaded by the previous one"
                             % (origin + len(out), pending[0]))
        op = (w >> 26) & 63
        pending[0] = ((w >> 16) & 31) if op in (0x20, 0x21, 0x23, 0x24, 0x25) else None
        out.extend(struct.pack("<I", w & 0xFFFFFFFF))

    prev = [None]
    for op, args in lines:  # pass 2
        if op == "label":
            continue
        if op in ("li", "la") and prev[0] and (prev[0][0] == "b" or prev[0] in ("j", "jal", "jr", "jalr")):
            raise ValueError("%s in the delay slot of %s at %08x: it is two instructions" % (op, prev[0], origin + len(out)))
        prev[0] = op
        a = args
        if op == ".word":           # data: not checked as instructions
            for x in a:
                out.extend(struct.pack("<I", value(x) & 0xFFFFFFFF))
            pending[0] = None
        elif op == ".half":
            for x in a:
                out.extend(struct.pack("<H", value(x) & 0xFFFF))
        elif op == ".byte":
            out.extend(bytes(value(x) & 0xFF for x in a))
        elif op == ".space":
            out.extend(bytes(value(a[0])))
        elif op == ".ascii":
            out.extend(a[0].strip('"').encode("ascii"))
        elif op == ".align":
            out.extend(bytes(size(op, a, pc)))
        elif op == "nop":
            emit(0)
        elif op == "move":
            emit(reg(a[1]) << 21 | reg(a[0]) << 11 | 0x21)
        elif op == "li":
            v = value(a[1]) & 0xFFFFFFFF
            emit(0x0F << 26 | reg(a[0]) << 16 | v >> 16)
            emit(0x0D << 26 | reg(a[0]) << 21 | reg(a[0]) << 16 | (v & 0xFFFF))
        elif op == "la":
            v = value(a[1]) & 0xFFFFFFFF
            emit(0x0F << 26 | reg(a[0]) << 16 | ((v + 0x8000) >> 16) & 0xFFFF)
            emit(0x09 << 26 | reg(a[0]) << 21 | reg(a[0]) << 16 | (v & 0xFFFF))
        elif op in R3:
            emit(reg(a[1]) << 21 | reg(a[2]) << 16 | reg(a[0]) << 11 | R3[op]) if op not in ("sllv", "srlv", "srav") \
                else emit(reg(a[2]) << 21 | reg(a[1]) << 16 | reg(a[0]) << 11 | R3[op])
        elif op in SH:
            emit(reg(a[1]) << 16 | reg(a[0]) << 11 | (value(a[2]) & 31) << 6 | SH[op])
        elif op in IMM:
            emit(IMM[op] << 26 | reg(a[1]) << 21 | reg(a[0]) << 16 | (value(a[2]) & 0xFFFF))
        elif op == "lui":
            emit(0x0F << 26 | reg(a[0]) << 16 | (value(a[1]) & 0xFFFF))
        elif op in FPU_MEM:
            m = re.match(r"^(.*)\((.*)\)$", a[1])
            off = value(m.group(1)) if m.group(1).strip() else 0
            emit(FPU_MEM[op] << 26 | reg(m.group(2)) << 21 | reg(a[0]) << 16 | (off & 0xFFFF))
        elif op in MEM or (ee and op in EE_MEM):
            m = re.match(r"^(.*)\((.*)\)$", a[1])
            off = value(m.group(1)) if m.group(1).strip() else 0
            emit(dict(MEM, **EE_MEM)[op] << 26 | reg(m.group(2)) << 21 | reg(a[0]) << 16 | (off & 0xFFFF))
        elif op in BR2 or op == "b":
            if op == "b":
                op, a = "beq", ["zero", "zero", a[0]]
            d = (value(a[2]) - pc - 4) >> 2
            assert -0x8000 <= d < 0x8000, "branch too far"
            emit(BR2[op] << 26 | reg(a[0]) << 21 | reg(a[1]) << 16 | (d & 0xFFFF))
        elif op in BR1:
            code, rt = BR1[op]
            d = (value(a[1]) - pc - 4) >> 2
            emit(code << 26 | reg(a[0]) << 21 | rt << 16 | (d & 0xFFFF))
        elif op in ("j", "jal"):
            t = value(a[0])
            assert (t & 0xF0000000) == (pc & 0xF0000000)
            emit((2 if op == "j" else 3) << 26 | (t >> 2) & 0x3FFFFFF)
        elif op == "jr":
            emit(reg(a[0]) << 21 | 0x08)
        elif op == "jalr":
            emit(reg(a[0]) << 21 | 31 << 11 | 0x09)
        elif op in MD:
            emit(reg(a[0]) << 21 | reg(a[1]) << 16 | MD[op])
        elif op in ("mflo", "mfhi"):
            emit(reg(a[0]) << 11 | (0x12 if op == "mflo" else 0x10))
        else:
            raise ValueError("unknown instruction " + op)
        pc = origin + len(out)
    return bytes(out), sym
