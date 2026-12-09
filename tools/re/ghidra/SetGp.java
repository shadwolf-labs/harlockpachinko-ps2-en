// Tells Ghidra the value of the MIPS $gp register for the whole program, so
// gp-relative reads and writes show real addresses instead of "gp0xffff...".
// Headhunter USA (SLUS_204.16): $gp = 0x58E5F0, set once at start-up
// (0x100028-0x100050: lui a0,0x59; addiu a0,a0,-0x1a10; daddu gp,a0,zero).
// Run as a pre-script before analysis:  -preScript SetGp.java 0x58E5F0
// @category PS2
import ghidra.app.script.GhidraScript;
import ghidra.program.model.lang.Register;
import ghidra.program.model.mem.MemoryBlock;
import java.math.BigInteger;

public class SetGp extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        BigInteger gp = new BigInteger(args.length > 0 ? args[0].replace("0x", "") : "58E5F0", 16);
        Register reg = currentProgram.getRegister("gp");
        for (MemoryBlock b : currentProgram.getMemory().getBlocks()) {
            if (b.isExecute() && b.isInitialized()) {
                currentProgram.getProgramContext().setValue(reg, b.getStart(), b.getEnd(), gp);
                println("gp = 0x" + gp.toString(16) + " over " + b.getName() + " " + b.getStart() + "-" + b.getEnd());
            }
        }
    }
}
