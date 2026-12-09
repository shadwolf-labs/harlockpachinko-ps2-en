"""Where the outside programs live (shared with the Space Griffon project, not copied)."""
import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXT = os.environ.get("YM_EXT", os.path.join(ROOT, "..", "Space Griffon", "tools", "ext"))
REDUX = os.path.join(EXT, "pcsx-redux", "pcsx-redux.exe")
DUCKSTATION = os.path.join(EXT, "duckstation", "duckstation-qt-x64-ReleaseLTCG.exe")
BIOS_JP = os.path.join(EXT, "duckstation", "bios", "SCPH1000.BIN")   # Japanese BIOS v1.0
BIOS_US = os.path.join(EXT, "duckstation", "bios", "SCPH1001.BIN")
FFMPEG = os.path.join(EXT, "ffmpeg", "ffmpeg.exe")
FFPROBE = os.path.join(EXT, "ffmpeg", "ffprobe.exe")
GHIDRA = os.path.join(EXT, "ghidra_12.1.4_PUBLIC")
WHISPER = os.path.join(ROOT, "..", "SubtitleEdit-Windows-x64")
DISC = os.path.join(ROOT, "Uchuu Senkan Yamato - Haruka naru Hoshi Iscandar (Japan).cue")
BIN = DISC[:-4] + ".bin"

# Game version being built: rev0 = original release (default), rev1 = Rev 1 (YM_VER=rev1).
VER = os.environ.get("YM_VER", "rev0")
assert VER in ("rev0", "rev1"), VER
if VER == "rev1":
    DISC = os.path.join(ROOT, "work", "redump", "rev1", "Uchuu Senkan Yamato - Haruka naru Hoshi Iscandar (Japan) (Rev 1).cue")
    BIN = DISC[:-4] + ".bin"
DISCDIR = os.path.join(ROOT, "work", "disc" if VER == "rev0" else "disc_rev1")       # extracted disc files
CATALOG = os.path.join(ROOT, "work", "catalog.json" if VER == "rev0" else "catalog_rev1.json")
