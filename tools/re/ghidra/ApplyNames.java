// Applies names from TSV files (address<TAB>name<TAB>..., lines starting
// with '#' are comments) to the program: renames the function starting at
// that address, or else adds a label. Adapted from the BSG project.
// Run headless with -postScript ApplyNames.java NAMES.tsv [MORE.tsv ...]
// @category PS2
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.SourceType;
import java.nio.file.*;

public class ApplyNames extends GhidraScript {
    @Override
    public void run() throws Exception {
        int fn = 0, lbl = 0, created = 0;
        for (String file : getScriptArgs()) {
            for (String line : Files.readAllLines(Paths.get(file))) {
                if (line.isBlank() || line.startsWith("#")) continue;
                String[] p = line.split("\t");
                Address a = toAddr(Long.parseLong(p[0], 16));
                Function f = getFunctionAt(a);
                if (f == null && !p[1].startsWith("g_") && !p[1].startsWith("_")) {
                    disassemble(a);
                    f = createFunction(a, null);
                    if (f != null) created++;
                }
                if (f != null) { f.setName(p[1], SourceType.USER_DEFINED); fn++; }
                else { createLabel(a, p[1], true, SourceType.USER_DEFINED); lbl++; }
            }
        }
        println("named " + fn + " functions (" + created + " newly created), " + lbl + " labels");
    }
}
