"""Frames of every Sofdec movie in MEDIA.BIN as contact sheets, to look for Japanese text in the video.
Reads each SFD straight from the .iso (no copies on disk) and pipes it to ffmpeg.

  python -X utf8 -I tools/sfdframes.py OUTDIR [FPS] [NAMEFILTER]   -> OUTDIR/NAME.png (8 frames per row, 2 rows, 160 px)
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "ps2"))
import cvm  # noqa: E402
from game import ORIGINAL  # noqa: E402


def main(argv):
    out = argv[0]
    fps = argv[1] if len(argv) > 1 else "3"
    filt = argv[2].upper() if len(argv) > 2 else ""
    os.makedirs(out, exist_ok=True)
    c = cvm.Cvm(ORIGINAL)
    for p, lba, size, isdir, _, _ in c.walk():
        if isdir or not p.upper().endswith(".SFD") or filt not in p.upper():
            continue
        name = p.strip("/").rsplit(".", 1)[0]
        dest = os.path.join(out, name + "_%03d.png")
        if os.path.exists(os.path.join(out, name + "_000.png")):
            continue
        data = c.read_file(lba, size)
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "mpeg", "-i", "pipe:0", "-vf",
                        "fps=%s,scale=160:-2,tile=8x2"
                        % fps, dest], input=data, check=False)
        print(name, size, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
