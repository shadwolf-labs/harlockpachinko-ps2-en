// Decompiles the functions at the given addresses, each into its own file
// OUT_DIR/<address>.c (output is derived from the game's code: keep it in
// an ignored folder). Also writes, for each function, the functions it calls.
// Run headless: -postScript DecompileList.java OUT_DIR 001c27c0 001bde38 ...
// @category PS2
import ghidra.app.decompiler.*;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import java.io.*;

public class DecompileList extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        File out = new File(args[0]);
        out.mkdirs();
        DecompInterface di = new DecompInterface();
        di.openProgram(currentProgram);
        for (int i = 1; i < args.length; i++) {
            ghidra.program.model.address.Address a = toAddr(Long.parseLong(args[i].replace("0x", ""), 16));
            Function f = getFunctionAt(a);
            if (f == null) {  // reached only through a pointer table: make the function first
                disassemble(a);
                f = createFunction(a, null);
            }
            if (f == null) {
                println("no function at " + args[i]);
                continue;
            }
            DecompileResults r = di.decompileFunction(f, 120, monitor);
            try (PrintWriter w = new PrintWriter(new FileWriter(new File(out, args[i] + ".c")))) {
                w.println("// " + f.getName() + " at " + f.getEntryPoint());
                StringBuilder calls = new StringBuilder();
                for (Function g : f.getCalledFunctions(monitor)) calls.append(g.getName()).append(' ');
                w.println("// calls: " + calls);
                w.println(r.decompileCompleted() ? r.getDecompiledFunction().getC() : "// failed: " + r.getErrorMessage());
            }
        }
    }
}
