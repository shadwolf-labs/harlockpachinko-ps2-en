// Exports the analysed program as text for searching (output is derived from
// the game's code, so it goes to an ignored folder, never git):
//   decomp.c     every function decompiled to C-like code
//   functions.tsv address, name, size, callers, callees
//   strings.tsv  each defined string and the functions that use it
// Run headless with -postScript ExportAll.java OUT_DIR
// @category PS2
import ghidra.app.decompiler.*;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.data.StringDataInstance;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import java.io.*;
import java.util.*;

public class ExportAll extends GhidraScript {
    @Override
    public void run() throws Exception {
        File out = new File(getScriptArgs()[0]);
        out.mkdirs();
        FunctionManager fm = currentProgram.getFunctionManager();
        DecompInterface di = new DecompInterface();
        di.openProgram(currentProgram);
        try (PrintWriter c = new PrintWriter(new FileWriter(new File(out, "decomp.c")));
             PrintWriter t = new PrintWriter(new FileWriter(new File(out, "functions.tsv")))) {
            t.println("address\tname\tsize\tcallers\tcallees");
            for (Function f : fm.getFunctions(true)) {
                if (monitor.isCancelled()) break;
                StringBuilder callers = new StringBuilder(), callees = new StringBuilder();
                for (Function g : f.getCallingFunctions(monitor)) callers.append(g.getEntryPoint()).append(' ');
                for (Function g : f.getCalledFunctions(monitor)) callees.append(g.getName()).append(' ');
                t.println(f.getEntryPoint() + "\t" + f.getName() + "\t" + f.getBody().getNumAddresses()
                        + "\t" + callers.toString().trim() + "\t" + callees.toString().trim());
                if (f.isThunk() || f.isExternal()) continue;
                DecompileResults r = di.decompileFunction(f, 60, monitor);
                c.println("// ==== " + f.getEntryPoint() + " " + f.getName());
                c.println(r.decompileCompleted() ? r.getDecompiledFunction().getC() : "// decompile failed: " + r.getErrorMessage());
            }
        }
        try (PrintWriter s = new PrintWriter(new FileWriter(new File(out, "strings.tsv")))) {
            s.println("address\tstring\tused_by");
            for (Data d : currentProgram.getListing().getDefinedData(true)) {
                StringDataInstance sdi = StringDataInstance.getStringDataInstance(d);
                if (sdi == StringDataInstance.NULL_INSTANCE) continue;
                String v = sdi.getStringValue();
                if (v == null) continue;
                Set<String> users = new TreeSet<>();
                for (Reference ref : getReferencesTo(d.getAddress())) {
                    Function f = fm.getFunctionContaining(ref.getFromAddress());
                    if (f != null) users.add(f.getEntryPoint().toString());
                }
                s.println(d.getAddress() + "\t" + v.replace("\t", "\t").replace("\n", "\n").replace("\r", "\r")
                        + "\t" + String.join(" ", users));
            }
        }
        println("exported to " + out);
    }
}
