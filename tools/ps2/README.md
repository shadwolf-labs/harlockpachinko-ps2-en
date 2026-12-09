# PS2 tools (game-independent)

Reusable for any PS2 port: nothing here knows about Headhunter. Run with
`python -I` (the scripts find their sibling modules themselves).

| File | What it does |
|---|---|
| `ps2disc.py` | Opens a PS2 disc image read-only (ISO, or BIN/CUE with raw 2352-byte sectors), walks the ISO9660 file system, reads files; reads `SYSTEM.CNF`; computes the PCSX2 CRC of a program |
| `ps2elf.py` | Describes PS2 programs (ELF): sections, symbol/debug info, IOP module names, source file names left in the text |
| `disc_inventory.py` | Lists every file on a disc, identifies the release by its game files using `data/releases/*.json`, checks every file's size and SHA-1, writes `files.csv`, `summary.txt` and `checks.txt` |

Known releases: `data/releases/<id>.json` holds file names, sizes and SHA-1
fingerprints only (never game data). Make one from a disc that is known to
be good with:

```
python -I tools/ps2/disc_inventory.py IMAGE --write-release data/releases/ID.json --id ID --title "TITLE" [--reference-only]
```
