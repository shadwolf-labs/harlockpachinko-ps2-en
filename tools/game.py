"""Which game this project is (Hisshou Pachinko*Pachi-Slot Kouryaku Series Vol. 9: CR Fever Captain Harlock,
D3 Publisher, a DVD): the one place that names the original disc."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ISO_NAME = ("Hisshou Pachinko Pachi-Slot Kouryoku Series Vol. 9 - CR Fever Captain Harlock (Japan) "
            "[SLPS-25746] [CRC32-b4e83f15].iso")    # Redump disc 98454 (CRC32 B4E83F15), DVD-5, 2048-byte sectors
ORIGINAL = os.path.join(ROOT, ISO_NAME)
BOOT = "SLPS_257.46"
LOAD = 0x100000          # program load address (see NOTES.md)
GP = 0x4CB070            # set by the start-up code at $10021C
MEDIA = "BIN/MEDIA.BIN"  # CRI CVM archive holding nearly all game data


def local_path(name, root=ROOT):
    """The extracted copy of a disc file in work/disc ("SLPS_257.46", "BIN/MEDIA.BIN" ...)."""
    return os.path.join(root, "work", "disc", *name.split("/"))
