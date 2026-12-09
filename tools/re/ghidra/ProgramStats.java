// Prints a short summary of the analysed program: memory sections, how many
// functions Ghidra found, and how many of them already have names (from the
// add-on or our name lists) versus the default FUN_xxxxxxxx.
// Run headless: analyzeHeadless out\ghidra headhunter -process SLUS_204.16 -noanalysis
//   -scriptPath tools\re\ghidra -postScript ProgramStats.java -readOnly
// @category PS2
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import ghidra.program.model.mem.*;
import ghidra.program.model.symbol.*;

public class ProgramStats extends GhidraScript {
    @Override
    public void run() throws Exception {
        for (MemoryBlock b : currentProgram.getMemory().getBlocks())
            println(String.format("section %-10s %s-%s %8d bytes%s", b.getName(), b.getStart(), b.getEnd(),
                    b.getSize(), b.isExecute() ? " (code)" : ""));
        int total = 0, named = 0, thunks = 0;
        for (Function f : currentProgram.getFunctionManager().getFunctions(true)) {
            total++;
            if (f.isThunk()) thunks++;
            if (f.getSymbol().getSource() != SourceType.DEFAULT) named++;
        }
        println("functions: " + total + ", already named: " + named + ", thunks: " + thunks);
        int labels = 0;
        for (Symbol s : currentProgram.getSymbolTable().getAllSymbols(false))
            if (s.getSource() != SourceType.DEFAULT) labels++;
        println("named symbols overall: " + labels);
    }
}
