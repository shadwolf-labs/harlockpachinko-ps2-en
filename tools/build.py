"""Build the English test disc test_j.iso from the original .iso (never changed) and our edits.

Everything we change keeps its size, so the disc is patched in place: the first build copies the original
image to test_j.iso (4 GB), every later build rewrites each managed file there in full (edited or original
bytes), so an edit taken out is also undone on the disc.

Managed files: the TXD picture packs inside BIN/MEDIA.BIN (edits: script/pictures/*.json via picedit.py) and
the program SLPS_257.46 (patches: tools/patches.py). The movies stay the original's: the program draws the
English over them (tools/overlay.py).

  python -X utf8 tools/build.py [OUT.iso]          (default test_j.iso in the project folder)
"""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "ps2"))
import picedit  # noqa: E402
import msgfix  # noqa: E402
import wordgen  # noqa: E402
import ps2disc  # noqa: E402
from game import BOOT, MEDIA, ORIGINAL, ROOT  # noqa: E402

SECT = 2048


MOVIES = set()        # SFD clips with burned-in Japanese (filled by build())


def translated_movies():
    """the clips version 1.0 replaced with re-encoded ones: written back as the original's own bytes, so a disc
    built by an older version is put right too"""
    out = set()
    for name in ("movies.json", "cards.json", "banners.json", "longcards.json"):
        for clip in json.load(open(os.path.join(ROOT, "script", name), encoding="utf-8")):
            if not clip.startswith("_"):
                out.add(clip.upper() + ".SFD")
    return out


def locations():
    """{name: (byte offset in the disc image, size)} for the managed files."""
    out = {}
    with ps2disc.DiscImage(ORIGINAL) as disc:
        ents = {e.path.upper(): e for e in disc.walk()}
    media = ents["/" + MEDIA.upper()]
    prog = ents["/" + BOOT.upper()]
    out[BOOT] = (prog.lba * SECT, prog.size)
    for line in open(os.path.join(ROOT, "work", "cvm_files.tsv"), encoding="utf-8"):
        p, sec, size = line.rstrip("\n").split("\t")
        name = p.strip("/")
        if name.upper().startswith("TXD") or name.upper() in MOVIES:
            out[name] = (media.lba * SECT + int(sec) * SECT, int(size))
    return out


def build(out_path, log=print):
    size = os.path.getsize(ORIGINAL)
    if not os.path.exists(out_path) or os.path.getsize(out_path) != size:
        log("copying the original image to %s (4 GB) ..." % os.path.basename(out_path))
        shutil.copyfile(ORIGINAL, out_path)
    MOVIES.update(translated_movies())      # kept as they are on the original disc (tools/overlay.py draws over them)
    locs = locations()
    wordgen.generate()                 # script/words -> script/pictures/words_gen.json + widths
    msgfix.generate()                  # script/messages.json -> script/pictures/msg_gen.json + patches
    for w in wordgen.WARN:
        log("tight: " + w)
    new = picedit.apply_all(log)
    try:
        import patches
        prog = patches.apply(log)
        if prog is not None:
            new[BOOT] = prog
    except ImportError:
        pass
    with open(ORIGINAL, "rb") as src, open(out_path, "r+b") as dst:
        for name, (off, n) in sorted(locs.items()):
            if name in new:
                data = new[name]
                if len(data) != n:
                    raise ValueError("%s changed size (%d -> %d)" % (name, n, len(data)))
            else:
                src.seek(off)
                data = src.read(n)
            dst.seek(off)
            if dst.read(n) != data:
                dst.seek(off)
                dst.write(data)
                log("written: %s%s" % (name, "" if name in new else " (original)"))
    log("done: %s" % out_path)


def main(argv):
    out = argv[0] if argv else os.path.join(ROOT, "test_j.iso")
    build(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
