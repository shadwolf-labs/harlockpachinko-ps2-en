# Plan (Harlock) - same kind of milestones as the Yamato games

Each milestone gives something to see in PCSX2. New engine (D3 Publisher: RenderWare + CRI), so new format
tools except the PS2 ones (disc, PCSX2 automation, Ghidra).

| # | Milestone | State |
|---|---|---|
| 0 | A good disc image (Redump match) | done 2026-12-07 (exact match, disc 98454) |
| 1 | Tools set up: disc read, private PCSX2 (port 28130), Ghidra, MEDIA.BIN unscrambled (CVM/RSU), pictures decoded | done 2026-12-07 (picture re-encoding to do) |
| 2 | First English on screen (proof) | to do |
| 3 | Test-disc builder: pictures re-encoded in place in MEDIA.BIN, scramble kept, ISO rebuilt | to do |
| 4 | Picture words: title + "Translation by shadwolf-labs", menus, options, data screens, memory card, play panel | to do |
| 5 | Warning and RenderWare notice screens (where are they drawn?) | to do |
| 6 | Speech: ADX voices (422), gallery movies (36 SFD), machine-screen clips (959 MVCH SFD) - speech recognition first | to do |
| 7 | Check every screen in PCSX2 | to do |
| 8 | User reviews (two screens/scenes per viewing), fixes | to do |
| 9 | xdelta patch v1.0 against the Redump .iso, GitHub release (ask first) | done 2026-12-08 (user: "release as 1.0") |

## Decisions made by the user
1. (2026-12-07) Translate this game the way the Yamato PS2 games (game 4 = model) were translated; repo
   https://github.com/shadwolf-labs/harlockpachinko-ps2-en.

2. (2026-12-07) Whole game, Yamato game 4's pachinko terms. Voices too: missed voice lines get translated
   (subtitles), not just the movies.
3. (2026-12-07) Public name **CR Fever Captain Harlock** (original title once).
4. (2026-12-07) The theme-song lyrics the game shows on screen (TXD00005) are translated.
5. (2026-12-07) Character names: the usual English anime spellings (Harlock, Tochiro, Emeraldas, Yattaran,
   Mime, Doctor Zero ...).
6. (2026-12-07) Work unattended overnight; watch RAM (few agents at once) and disk space (C: is nearly full:
   clean up our own old data).

## Still open
- Nothing yet.
