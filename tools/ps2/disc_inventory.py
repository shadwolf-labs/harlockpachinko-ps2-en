#!/usr/bin/env python3
"""
PS2 disc inventory: lists every file on a PS2 disc image, recognises which
release it is from its game files (not from a whole-image hash, so any dump
format of the same release works), and checks the files.

The image is opened READ-ONLY and never changed. For each image it writes,
into its own folder under the output folder (default out/inventory, which
git ignores):

  files.csv     one row per file: path, size, sector, first bytes, type, SHA-1
  summary.txt   file system, boot settings, programs, file types
  checks.txt    every check with PASS / FAIL / NOTE

Known releases are described by JSON files in data/releases/ (file names,
sizes and SHA-1 fingerprints only; no game data). --write-release makes such
a file from a disc that is already known to be good (e.g. matched to Redump).

Usage:
  disc_inventory.py IMAGE [IMAGE ...] [--out DIR] [--releases DIR] [--no-hash]
  disc_inventory.py IMAGE --write-release FILE.json --id ID --title TEXT
"""
import argparse
import csv
import glob
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # needed with python -I
import ps2disc  # noqa: E402
import ps2elf  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_RELEASES = os.path.normpath(os.path.join(HERE, "..", "..", "data", "releases"))

# Well-known file signatures (first bytes). A match is a hint, not proof.
SIGNATURES = [
    (b"\x7fELF", "ELF program"),
    (b"\x00\x00\x01\xba", "MPEG program stream (video)"),
    (b"\x00\x00\x01\xb3", "MPEG video stream"),
    (b"AFS\x00", "AFS archive (CRI)"),
    (b"AHV\x00", "AHV (unknown; Amuze sound bank?)"),
    (b"RESET\x00", "IOP replacement image (IOPRP)"),
    (b"II*\x00", "TIFF image"),
    (b"MM\x00*", "TIFF image"),
    (b"VAGp", "VAG sound"),
    (b"TIM2", "TIM2 image"),
    (b"SShd", "PS2 sound bank (SShd)"),
    (b"IECS", "PS2 sound data (IECS)"),
    (b"RIFF", "RIFF (WAV/AVI)"),
    (b"\x89PNG", "PNG image"),
    (b"PK\x03\x04", "ZIP archive"),
    (b"\x1f\x8b", "gzip"),
]


def signature(magic):
    for sig, desc in SIGNATURES:
        if magic.startswith(sig):
            return desc
    return ""


def ascii_preview(b):
    return "".join(chr(c) if 32 <= c < 127 else "." for c in b)


def sha1_of(disc, entry):
    h = hashlib.sha1()
    for chunk in disc.iter_chunks(entry):
        h.update(chunk)
    return h.hexdigest()


def load_releases(folder):
    releases = []
    for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
        with open(path, encoding="utf-8") as f:
            r = json.load(f)
        r["_file"] = os.path.relpath(path)
        releases.append(r)
    return releases


class Report:
    def __init__(self):
        self.checks = []  # (status, text)

    def add(self, status, text):
        self.checks.append((status, text))

    @property
    def failed(self):
        return any(s == "FAIL" for s, _ in self.checks)


def inventory(image, releases, do_hash=True, progress=print):
    """Read one image. Returns a dict with everything the reports need."""
    rep = Report()
    with ps2disc.DiscImage(image) as disc:
        vol = disc.volume_info()
        entries = disc.walk()
        files = [e for e in entries if not e.is_dir]
        by_path = {e.path.upper(): e for e in files}
        rep.add("PASS", f"ISO9660 file system read: {len(files)} files, "
                        f"{len(entries) - len(files)} folders ({disc.layout_name})")

        # --- structure: every file inside the image, no two files overlapping
        outside = [e.path for e in files
                   if e.lba + (e.size + ps2disc.SECTOR - 1) // ps2disc.SECTOR > disc.sector_count]
        rep.add("FAIL" if outside else "PASS",
                "every file lies inside the image" + (f": NOT {', '.join(outside)}" if outside else ""))
        spans = sorted((e.lba, e.lba + max(1, (e.size + 2047) // 2048), e.path) for e in files if e.size)
        overlaps = [(a[2], b[2]) for a, b in zip(spans, spans[1:]) if b[0] < a[1]]
        rep.add("FAIL" if overlaps else "PASS",
                "no two files overlap" + (f": {overlaps[:5]}" if overlaps else ""))

        # --- details of each file
        for i, e in enumerate(files):
            e.magic = disc.read(e, 0, 16)
            e.signature = signature(e.magic)
            e.sha1 = ""
            if do_hash:
                if e.size > 64 << 20:
                    progress(f"  fingerprinting {e.path} ({e.size / 2**20:,.0f} MB) ...")
                e.sha1 = sha1_of(disc, e)

        # --- boot settings and the main program
        cnf = {}
        boot = None
        if "/SYSTEM.CNF" in by_path:
            text = disc.read(by_path["/SYSTEM.CNF"]).decode("latin-1", "replace")
            cnf = ps2disc.parse_system_cnf(text)
            boot = by_path.get(cnf.get("BOOT_FILE", "").upper())
            rep.add("PASS", f"SYSTEM.CNF found: boots {cnf.get('BOOT_FILE') or '?'}, "
                            f"disc version {cnf.get('VER', '?')}, video {cnf.get('VMODE', '?')}")
        else:
            rep.add("FAIL", "SYSTEM.CNF not found: this is not a PS2 game disc")

        programs = {}
        for e in files:
            if e.magic.startswith(b"\x7fELF"):
                data = disc.read(e)
                programs[e.path] = {
                    "describe": ps2elf.describe(data),
                    "irx_name": ps2elf.irx_module_name(data),
                    "crc": ps2disc.pcsx2_crc(data) if e is boot else None,
                    "sources": ps2elf.source_file_names(data) if e is boot else [],
                }
        boot_crc = None
        if boot is None and cnf:
            rep.add("FAIL", f"the boot program {cnf.get('BOOT_FILE')} is missing from the disc")
        elif boot is not None:
            if boot.path in programs:
                boot_crc = programs[boot.path]["crc"]
                rep.add("PASS", f"boot program {boot.path} is a valid ELF program "
                                f"(PCSX2 CRC {boot_crc:08X})")
            else:
                rep.add("FAIL", f"boot program {boot.path} is not an ELF program")

        # --- which release is it? (by its game files, never the whole image)
        release = None
        for r in releases:
            if boot is None or r.get("boot_file", "").upper() != boot.path.upper():
                continue
            crc_ok = boot_crc is not None and int(r["boot_pcsx2_crc"], 16) == boot_crc
            sha_ok = (not do_hash) or r.get("boot_sha1") in (None, boot.sha1)
            if crc_ok and sha_ok:
                release = r
                break
        if release:
            what = "supported" if release.get("supported") else "recognised, NOT supported (reference only)"
            rep.add("PASS", f"release identified: {release['title']} [{release['id']}], {what}")
        else:
            rep.add("FAIL", "release not recognised: no known release has this boot program"
                            " (wrong game, unsupported version, or a damaged dump)")

        # --- every game file present and intact?
        if release and release.get("files") and do_hash:
            want = {f["path"].upper(): f for f in release["files"]}
            missing = [w["path"] for k, w in want.items() if k not in by_path]
            wrong = [w["path"] for k, w in want.items()
                     if k in by_path and (by_path[k].size != w["size"] or by_path[k].sha1 != w["sha1"])]
            extra = [e.path for k, e in by_path.items() if k not in want]
            rep.add("FAIL" if missing else "PASS",
                    f"all {len(want)} game files present" + (f": MISSING {', '.join(missing)}" if missing else ""))
            rep.add("FAIL" if wrong else "PASS",
                    "every game file matches its size and SHA-1 fingerprint"
                    + (f": DIFFERENT {', '.join(wrong)}" if wrong else ""))
            if extra:
                rep.add("NOTE", f"files not in the known list (ignored): {', '.join(extra)}")
        elif release and not do_hash:
            rep.add("NOTE", "file fingerprints not checked (--no-hash)")
        elif release:
            rep.add("NOTE", "this release has no file list yet; file contents not checked")

        return {
            "image": image, "data_path": disc.data_path,
            "image_size": disc.image_size, "layout": disc.layout_name,
            "volume": vol, "entries": entries, "files": files, "cnf": cnf,
            "boot": boot, "boot_crc": boot_crc, "programs": programs,
            "release": release, "report": rep,
        }


# ---------------------------------------------------------------- reports

def label_for(inv):
    if inv["release"]:
        return inv["release"]["id"]
    boot = inv["cnf"].get("BOOT_FILE", "unknown").strip("/")
    return f"{boot}_v{inv['cnf'].get('VER', '')}".replace(";", "")


def write_csv(inv, path):
    with open(path, "w", newline="", encoding="utf-8") as out:
        w = csv.writer(out)
        w.writerow(["path", "is_dir", "size", "sector", "first_bytes_hex", "first_bytes_text", "type", "sha1"])
        for e in sorted(inv["entries"], key=lambda e: e.path.upper()):
            if e.is_dir:
                w.writerow([e.path, 1, e.size, e.lba, "", "", "folder", ""])
            else:
                w.writerow([e.path, 0, e.size, e.lba, e.magic.hex(" "), ascii_preview(e.magic),
                            e.signature, e.sha1])


def summary_lines(inv):
    files = inv["files"]
    vol = inv["volume"]
    lines = [
        f"Image:        {inv['image']}",
        f"Image size:   {inv['image_size']:,} bytes ({inv['layout']})",
        f"Volume:       {vol['volume_id']!r} (system {vol['system_id']!r}, created {vol['created']})",
        f"Release:      " + (f"{inv['release']['title']} [{inv['release']['id']}]" if inv["release"] else "not recognised"),
        f"Files:        {len(files)} totalling {sum(e.size for e in files):,} bytes",
        "",
        "Boot settings (SYSTEM.CNF):",
    ]
    lines += [f"  {k} = {v}" for k, v in inv["cnf"].items()]
    lines += ["", "Files (size, type, first bytes):"]
    for e in sorted(files, key=lambda e: e.path.upper()):
        lines.append(f"  {e.path:<24} {e.size:>15,}  {e.signature or '(unknown)':<36} {ascii_preview(e.magic[:8])}")
    for path, p in sorted(inv["programs"].items()):
        title = f"Program {path}"
        if p["irx_name"]:
            title += f" (IOP module {p['irx_name']!r})"
        lines += ["", title + ":"] + p["describe"]
        if p["crc"] is not None:
            lines.append(f"  PCSX2 CRC: {p['crc']:08X}")
        if p["sources"]:
            lines.append(f"  {len(p['sources'])} source file names found in the program text:")
            lines += [f"    {s}" for s in p["sources"]]
    return lines


def check_lines(inv):
    lines = [f"Checks for {inv['image']}", ""]
    lines += [f"[{s}] {t}" for s, t in inv["report"].checks]
    lines += ["", "RESULT: " + ("PROBLEMS FOUND" if inv["report"].failed else "ALL CHECKS PASSED")]
    return lines


def write_release(inv, path, rid, title, supported):
    boot = inv["boot"]
    if boot is None or not boot.sha1:
        raise SystemExit("cannot write a release file: no boot program, or hashing was skipped")
    data = {
        "id": rid,
        "title": title,
        "supported": supported,
        "boot_file": boot.path,
        "disc_version": inv["cnf"].get("VER", ""),
        "video_mode": inv["cnf"].get("VMODE", ""),
        "boot_pcsx2_crc": f"{inv['boot_crc']:08X}",
        "boot_sha1": boot.sha1,
        "note": "File names, sizes and SHA-1 fingerprints only (no game data). "
                "Made by tools/ps2/disc_inventory.py --write-release.",
        "files": [{"path": e.path, "size": e.size, "sha1": e.sha1}
                  for e in sorted(inv["files"], key=lambda e: e.path.upper())],
    }
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=1)
        f.write("\n")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("images", nargs="+", help="disc images (.iso, .bin, .cue)")
    p.add_argument("--out", default=os.path.join("out", "inventory"), help="output folder")
    p.add_argument("--releases", default=DEFAULT_RELEASES, help="folder of known-release JSON files")
    p.add_argument("--no-hash", action="store_true", help="skip SHA-1 fingerprints (faster, fewer checks)")
    p.add_argument("--write-release", metavar="FILE", help="write a known-release file from this (good) disc")
    p.add_argument("--id", help="release id for --write-release, e.g. headhunter_ps2_usa_v103")
    p.add_argument("--title", help="release title for --write-release")
    p.add_argument("--reference-only", action="store_true",
                   help="with --write-release: mark the release as recognised but not supported")
    args = p.parse_args(argv)

    releases = load_releases(args.releases) if os.path.isdir(args.releases) else []
    any_failed = False
    for image in args.images:
        print(f"Reading {image} ...", flush=True)
        inv = inventory(image, releases, not args.no_hash)
        folder = os.path.join(args.out, label_for(inv))
        os.makedirs(folder, exist_ok=True)
        write_csv(inv, os.path.join(folder, "files.csv"))
        with open(os.path.join(folder, "summary.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(summary_lines(inv)) + "\n")
        checks = check_lines(inv)
        with open(os.path.join(folder, "checks.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(checks) + "\n")
        print("\n".join(checks[2:]))
        print(f"Results: {os.path.abspath(folder)}\n", flush=True)
        if args.write_release:
            if len(args.images) != 1 or not args.id or not args.title:
                raise SystemExit("--write-release needs exactly one image, --id and --title")
            write_release(inv, args.write_release, args.id, args.title, not args.reference_only)
            print(f"Release file written: {args.write_release}")
        any_failed |= inv["report"].failed
    return 1 if any_failed else 0


if __name__ == "__main__":
    sys.exit(main())
