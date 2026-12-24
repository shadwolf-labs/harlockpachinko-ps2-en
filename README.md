# CR Fever Captain Harlock (PlayStation 2) — English Translation

An English fan translation of *CR Fever Captain Harlock* (original title *Hisshou Pachinko*Pachi-Slot Kouryaku
Series Vol. 9: CR Fever Captain Harlock*, 必勝パチンコ★パチスロ攻略シリーズ Vol.9 CRフィーバー キャプテンハーロック,
D3 Publisher 2007, SLPS-25746) for the Sony PlayStation 2, by **shadwolf-labs**. A pachinko simulator of
Sankyo's *CR Fever Captain Harlock* machine (Leiji Matsumoto's *Space Pirate Captain Harlock*): free play,
study modes, data screens and a gallery of the machine's movies and voices.

**Also known as:** Space Pirate Captain Harlock pachinko. **Platform:** PlayStation 2 (PS2).

**Current version: 1.1** (24 December 2026). Download it from [Releases](../../releases/latest).

## Screenshots

![Title screen](screenshots/title.png)
![Play screen](screenshots/play.png)
![In-play menu](screenshots/menu.png)
![Gallery: a character card](screenshots/gallery_card.png)
![Gallery: Sound Demo with subtitles](screenshots/sound_demo.png)

## Translated

- The title screen, its logo, and "Translation by shadwolf-labs"
- All menus, help lines and button bars: options, play settings, machine select, mode select, the in-play menu,
  the gallery
- Data screens: payout, balance, spins, reaches, notices, jackpot log, nails, parlor rules, reach study
- Memory-card and system messages, rewritten as whole English sentences; the health warning and the
  RenderWare notice at boot
- The machine screen: speech captions, name plates, status labels, Arcadia Mode words, the theme-song lyrics
- The movies: the burned-in dialogue subtitles, the character and ship profile cards, and the big banners
  (KAKUHEN START!, CHANCE TIME, ARCADIA MODE ...). The movie files themselves are untouched: the game draws the
  English over them while they play
- The gallery's Sound Demo: its voice lines played with nothing on screen; they now have English subtitles

Character names use the usual English anime spellings (Harlock, Tochiro, Emeraldas, Yattaran, Mime ...).
Pachinko terms (kakuhen, jitan, reach ...) are kept where English-speaking players use them.

## Patching

The patch applies to the Redump image of the game (a DVD image, `.iso`, [redump.org disc 98454](http://redump.org/disc/98454/)):

| Your copy (Redump) | Patch |
|---|---|
| `Hisshou Pachinko Pachi-Slot Kouryoku Series Vol. 9 - CR Fever Captain Harlock (Japan).iso` | `CR.Fever.Captain.Harlock.English.v1.1.xdelta` |

Apply it with [Delta Patcher](https://github.com/marco-calautti/DeltaPatcher) or another xdelta patcher. The
patch refuses a file that is not the right image.

Checksums of the `.iso` before patching (Redump):

| Size | CRC32 | MD5 | SHA-1 |
|---|---|---|---|
| 4,088,856,576 | B4E83F15 | 537753c85b13e54c8786523731c43609 | 205ee0f0458133e41b5ccdba605b4b8b876ed282 |

After patching (same size):

| CRC32 | MD5 | SHA-1 |
|---|---|---|
| 9D10C977 | 4859f3758fcd9d7e444ab7b6e18ed6b2 | 3d70baf70b79050f4cc0b6be0d7d74183d1bd970 |

The patched game is meant to run on a real PlayStation 2 (burned DVD or the usual loaders); so far it was
tested in PCSX2 only. Only the contents of the game's files change: the disc layout and size stay those of the original.

## Known limitations

- Japanese inside the artwork of the movies stays (sake-bottle labels, newspapers and signs in the city
  scenes, the anime's logo in one clip), as does the machine's own plate on the 3D cabinet.
- The Sound Demo subtitles use the game's own small built-in font.

Reports are welcome in [Issues](../../issues).

## Building from source

The tools in [`tools/`](tools/) rebuild the translation from your own copy of the game (Python 3, Pillow,
numpy; ffmpeg for the movies). No game data is included in this repository. Put the Redump `.iso` in the
project folder under the name given in [`tools/game.py`](tools/game.py) and extract the disc and its MEDIA.BIN
into `work/` as described in [`NOTES.md`](NOTES.md); `python -X utf8 tools/build.py` builds `test_j.iso`, and
`python -X utf8 tools/release.py v1.1` makes the patch in `work/release/`.

## Credits

Translation and hacking: shadwolf-labs.
Fonts: DejaVu (see `tools/from_ps1/fonts/LICENSE_DEJAVU`).
*CR Fever Captain Harlock* © Leiji Matsumoto, Toei Animation, © SANKYO, © D3 PUBLISHER. This is an unofficial
fan project, not affiliated with the rights holders. Please own the original game.

## Version history

- **1.1** (2026-12-24): the movies stay original; their English is now drawn over them by the game instead of being
  part of re-encoded movies. The patch shrinks from 386 MB to 1.1 MB. Apply it to the original image, not to a
  disc patched with 1.0.
- **1.0** (2026-12-08): first release (patch withdrawn, replaced by 1.1).
