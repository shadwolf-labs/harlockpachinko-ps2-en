#!/usr/bin/env python3
"""
Copy files off a PS2 disc image (read-only) into a folder, keeping their
paths. Game-independent. Keep the output under out/ (ignored by git).

Usage:
  disc_extract.py IMAGE OUTDIR [PATH ...]     (no PATH = every file)
  e.g. disc_extract.py game.iso out/extracted/headhunter/_disc SLUS_204.16 IRX/PADMAN.IRX
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ps2disc  # noqa: E402


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2:
        print(__doc__)
        return 2
    # Paths may be given with or without the leading "/" (Git Bash rewrites
    # a leading "/" into a Windows path, so "SLUS_204.16" is the safe form).
    image, outdir = argv[0], argv[1]
    wanted = {("/" + p.replace("\\", "/").lstrip("/")).upper() for p in argv[2:]}
    with ps2disc.DiscImage(image) as disc:
        files = [e for e in disc.walk() if not e.is_dir]
        chosen = [e for e in files if not wanted or e.path.upper() in wanted]
        missing = wanted - {e.path.upper() for e in chosen}
        for e in chosen:
            dest = os.path.join(outdir, *e.path.strip("/").split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                for chunk in disc.iter_chunks(e):
                    f.write(chunk)
            print(f"{e.path}  {e.size:,} bytes")
    for m in sorted(missing):
        print(f"NOT ON DISC: {m}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
