#!/usr/bin/env python3
"""
Catalogue Headhunter's script engine commands (operation 7 "call command n"
of the .ASB script machine; table of 619 function pointers at 0x2D7FA8).

For each command it reads the decompiled handler (out/ghidra/export/
decomp.c) and counts the script-stack calls, which gives the command's
signature: how many whole numbers, addresses and decimals it takes off the
stack, and whether it pushes a result. It also lists the engine functions
each handler calls (named ones are the most telling).

Output: out/ghidra/script_commands.tsv (generated; derived from the game's
code, so kept in out/) and names for Ghidra (Script_Cmd_NNN) in
out/ghidra/script_command_names.tsv.

Usage: script_commands.py
"""
import collections
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
PROGRAM = os.path.join(REPO, "out", "extracted", "headhunter", "_disc", "SLUS_204.16")
EXPORT = os.path.join(REPO, "out", "ghidra", "export")
TABLE, LOAD, OFS = 0x2D7FA8, 0x100000, 0x1000

# Script-stack helpers (Stack.c), named in tools/re/names.tsv
POP_INT, POP_PTR, POP_FLOAT = "Script_PopInt", "Script_PopPtr", "Script_PopFloat"
PUSH_INT, PUSH_FLOAT = "Script_PushInt", "Script_PushFloat"
OLD = {"Stack_001df8d8": POP_INT, "Stack_001df928": POP_PTR, "Stack_001df978": POP_FLOAT,
       "Stack_001df9c8": PUSH_INT, "Stack_001dfa28": PUSH_FLOAT}


def command_table():
    with open(PROGRAM, "rb") as f:
        data = f.read()
    out, a = [], TABLE
    while True:
        v = struct.unpack_from("<I", data, a - LOAD + OFS)[0]
        if not LOAD <= v < 0x248000:
            break
        out.append(v)
        a += 4
    return out


def functions(decomp_path):
    text = open(decomp_path, encoding="utf-8", errors="replace").read()
    out = {}
    for chunk in re.split(r"^// ==== ", text, flags=re.M)[1:]:
        head, body = chunk.split("\n", 1)
        out[int(head.split()[0], 16)] = (head.split()[1], body)
    return out


def main():
    table = command_table()
    funcs = functions(os.path.join(EXPORT, "decomp.c"))
    with open(PROGRAM, "rb") as f:
        program = f.read()
    # Function list: address -> (name, size, callees). Handlers that are
    # only a jump to another function ("thunks": 8 bytes, one callee) are
    # skipped by the export; follow them to the function they jump to.
    flist, by_name = {}, {}
    for line in open(os.path.join(EXPORT, "functions.tsv"), encoding="utf-8").read().splitlines()[1:]:
        p = line.split("	")
        flist[int(p[0], 16)] = (p[1], int(p[2]), p[4].split() if len(p) > 4 else [])
        by_name[p[1]] = int(p[0], 16)
    rows = []
    for n, addr in enumerate(table):
        name, body = funcs.get(addr, ("?", ""))
        thunk_to = None
        # A plain MIPS jump ("j target") is not listed as a call by Ghidra:
        # decode it from the program, following chains of such jumps.
        hop = addr
        for _ in range(4):
            if body.strip() or hop not in flist or flist[hop][1] > 8 or flist[hop][2]:
                break
            ins = struct.unpack_from("<I", program, hop - LOAD + OFS)[0]
            if ins >> 26 != 2:  # opcode 2 = j
                break
            hop = (hop & 0xF0000000) | ((ins & 0x03FFFFFF) << 2)
            if hop in funcs:
                body, thunk_to = funcs[hop][1], funcs[hop][0]
        if not body.strip() and addr in flist and flist[addr][1] <= 8 and len(flist[addr][2]) == 1:
            thunk_to = flist[addr][2][0]
            target = by_name.get(thunk_to)
            if thunk_to in OLD.values() or thunk_to in OLD:
                body = f"{OLD.get(thunk_to, thunk_to)}();"  # e.g. just pops one value
            elif target in funcs:
                body = funcs[target][1]
        for old, new in OLD.items():
            body = body.replace(old, new)
        calls = collections.Counter(re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\(", body))
        # A handler returns at most one value: several push calls are
        # alternative branches (e.g. command 28: "if id == -1 push Jack else
        # push object(id)"). Verified: with this rule all 217 scripts pass
        # tools/headhunter/asb.py's stack check.
        pushes = 1 if calls[PUSH_INT] + calls[PUSH_FLOAT] else 0
        sig = (calls[POP_INT], calls[POP_PTR], calls[POP_FLOAT], pushes)
        others = [c for c in calls if c not in (POP_INT, POP_PTR, POP_FLOAT, PUSH_INT, PUSH_FLOAT)
                  and not c.startswith(("FUN_", "if", "while", "for", "switch", "return", "sizeof"))
                  and c != name.split()[0]]
        if thunk_to:
            others = [f"(jumps to {thunk_to})"] + others
        rows.append((n, addr, sig, others, max(1, body.count("\n")) if body.strip() else 0))
    os.makedirs(os.path.dirname(EXPORT), exist_ok=True)
    with open(os.path.join(REPO, "out", "ghidra", "script_commands.tsv"), "w", encoding="utf-8") as f:
        f.write("# command\taddress\tpop_int\tpop_ptr\tpop_float\tpushes\tlines\tnamed engine calls\n")
        for n, addr, sig, others, lines in rows:
            f.write(f"{n}\t{addr:08x}\t{sig[0]}\t{sig[1]}\t{sig[2]}\t{sig[3]}\t{lines}\t{' '.join(others)}\n")
    with open(os.path.join(REPO, "out", "ghidra", "script_command_names.tsv"), "w", encoding="utf-8") as f:
        f.write("# generated by tools/re/script_commands.py\n")
        seen = set()
        for n, addr, _sig, _o, _l in rows:
            if addr in seen:
                continue  # several commands can share one handler
            seen.add(addr)
            f.write(f"{addr:08x}\tScript_Cmd_{n:03d}\tVerified\tentry {n} of the command table at 0x2D7FA8\n")
    shared = len(rows) - len({r[1] for r in rows})
    print(f"{len(rows)} commands ({shared} share a handler with another command)")
    sigs = collections.Counter(r[2] for r in rows)
    print("most common signatures (ints, addresses, decimals, pushes):", sigs.most_common(8))
    return 0


if __name__ == "__main__":
    sys.exit(main())
