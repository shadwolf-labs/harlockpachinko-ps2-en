// Writes the disassembly (address, bytes, instruction, references) of an
// address range to a text file (output is derived from the game's code:
// keep it in an ignored folder).
// Run headless: -postScript DumpListing.java OUT.txt START END [START END ...]
// @category PS2
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import java.io.*;

public class DumpListing extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] a = getScriptArgs();
        try (PrintWriter w = new PrintWriter(new FileWriter(a[0]))) {
            for (int i = 1; i + 1 < a.length; i += 2) {
                Address start = toAddr(Long.parseLong(a[i], 16));
                Address end = toAddr(Long.parseLong(a[i + 1], 16));
                disassemble(start);
                w.println("==== " + start + " - " + end);
                InstructionIterator it = currentProgram.getListing().getInstructions(new AddressSet(start, end), true);
                while (it.hasNext()) {
                    Instruction ins = it.next();
                    StringBuilder refs = new StringBuilder();
                    for (Reference r : ins.getReferencesFrom()) {
                        Symbol s = getSymbolAt(r.getToAddress());
                        refs.append(" -> ").append(r.getToAddress());
                        if (s != null) refs.append(" ").append(s.getName());
                    }
                    Symbol here = getSymbolAt(ins.getAddress());
                    if (here != null) w.println(here.getName() + ":");
                    w.println("  " + ins.getAddress() + "  " + ins.toString() + refs);
                }
            }
        }
    }
}
