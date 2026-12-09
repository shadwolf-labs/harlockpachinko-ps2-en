# Harlock PS2 translation - project guide

English fan translation of the Japanese PS2 game *Hisshou Pachinko*Pachi-Slot Kouryaku Series Vol. 9: CR Fever
Captain Harlock* (D3 Publisher 2007, SLPS-25746, a DVD), a pachinko simulator of the Sankyo *CR Fever Captain
Harlock* machine (Leiji Matsumoto's Space Pirate Captain Harlock). Translation only, not a port: it stays a PS2
game, released as an xdelta patch. Done exactly the way the Yamato PS2 games were
(..\Yamato PS2\Game 4 is the model: a pachinko game; read its CLAUDE.md, NOTES.md and
docs/ for every rule and method; never edit that folder or games 1-3). **Different engine from all of them**
(RenderWare + CRI middleware: CVM archive, Sofdec movies, ADX sound): their PS2 tools carry over, their format
tools don't.

## The user
- Not a programmer. Plain English, explain any jargon. Short reports; say clearly what you need from them.
- Decisions: the options, what each means for the game, and a recommendation with reasons.
- When they must do something: one step at a time, wait for them to confirm.
- Never claim something works without proof (screenshots, test runs, memory checks); say what is a guess.
- Ask before anything that can't be undone (deleting, pushing to GitHub, publishing).

## Ground rules
- Never modify, move or rename the .iso. Work on copies; every test disc is a new file (reuse test_j.iso).
- Only translation-related changes. Must work on a real PS2 (burned DVD and usual loaders): no
  emulator-only tricks; respect PS2 memory, timing and disc-reading limits.
- Wording: names and terms from docs/GLOSSARY.md (Harlock names: the usual English anime names; pachinko
  terms: game 4's glossary). Subtitle all speech, not songs; no theme-song title card. Don't move subtitles;
  black box behind ours if they overlap the game's captions.
- "Translation by shadwolf-labs" on the title screen. Reviews: at most two scenes per viewing, a group's pending
  fixes reviewed together, jumps/states for each scene, feedback in REVIEW_LOG.md.
- PCSX2 automation stays invisible: hidden desktop "harlock_capture", screenshots of the emulator window only,
  never take focus. Use only the private copy in captures\pcsx2 (PINE port 28130). Never touch
  D:\pcsx2-v2.0.2-windows-x64-Qt, the user's PCSX2 settings in Documents, the Yamato or Gatchaman projects'
  PCSX2 copies (one may be running: leave it alone), nor the Headhunter, Gatchaman, Yamato or PS1 folders
  (copy, don't edit).
- Git: user shadwolf-labs, 344594856+shadwolf-labs@users.noreply.github.com. Commit after each working step.
  Never commit game data or anything extracted from it (work/, extracted/, captures/, out/, test discs, xlsx).
- Release: xdelta patch against the Redump image (the .iso), repo
  https://github.com/shadwolf-labs/harlockpachinko-ps2-en (given by the user), v1.0. Push only when they say so.

## Every task
- At the end of every task, update docs/progress.md (finished, learned, didn't work, next step) without being asked.
- Working unattended: don't stop to ask. Take the option most consistent with docs/PLAN.md, the user's
  decisions (the Yamato games' carry over unless they say otherwise) and docs/DECISIONS.md, log it in
  docs/DECISIONS.md with how to reverse it, note anything only the user can decide in docs/progress.md,
  and move on (work around a blocker or switch to another task rather than halting).

## Folder layout
- `NOTES.md` technical findings (formats, addresses). Read first. `docs/PLAN.md` milestones + open decisions;
  `docs/progress.md`; `docs/DECISIONS.md`; `docs/GLOSSARY.md`; `REVIEW_LOG.md`.
- `tools/` our tools (Python 3). `tools/game.py` names this game's disc. `tools/ps2/` game-independent PS2
  tools, `tools/capture/` hidden desktop, `tools/re/` Ghidra scripts, `tools/from_ps1/` PS1 tools kept for
  reference/reuse. `tools/run.py` scripted invisible PCSX2 runs; `tools/sjscan.py` Shift-JIS text.
- Not in git: `work/` (disc files, scans, memory dumps), `captures/` (PCSX2 copy, screenshots, states), `out/`
  (Ghidra), test discs. Ghidra/Java: the Yamato game 1 copy (..\Yamato PS2\Game 1\devtools).
- Python: `python -X utf8 -I tools/X.py`; tools that need Pillow or numpy run without `-I`.
