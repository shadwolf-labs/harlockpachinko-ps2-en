# Decisions taken while working unattended (Harlock)

The Yamato games' decisions (..\Yamato PS2\Game 4\docs\DECISIONS.md and games 1-3) carry over unless listed
here. Each says how to reverse it.

1. **PCSX2 copy on PINE port 28130, hidden desktop "harlock_capture"**, program files copied from Yamato game
   4's copy (no saves, states or settings), same SCPH-70004 BIOS. Never clashes with Yamato 1-4 (28125-28128)
   or Gatchaman (28129). Reverse: PORT in tools/ps2/pcsx2_setup.py, NAME in tools/capture/hidden_desktop.py.
2. **Only the game-independent tools copied** from Yamato game 4 (tools/ps2, capture, re, from_ps1, run.py,
   sjscan, vag/vagbank, vcdiff, movie_audio, contact). Reverse: copy more from there.
3. **Ghidra/Java from Yamato game 1's devtools** (not copied). Reverse: paths in tools/re/*.bat.
4. **GS memory tables taken from PCSX2's source** (pcsx2/GS/GSTables.cpp) into tools/ps2/gs.py after my own
   8-bit/4-bit tables decoded pictures with scrambled rows. Reverse: none needed.
5. **Word pieces drawn left-aligned and their widths patched in the program** (so phrases close up and stay
   centred). Reverse: delete script/words_widths.json (pieces then keep the Japanese widths, with gaps).
6. **Tiny one-character slots abbreviated** (Wht/Ylw/Grn, Rt/Lt, Hld, Nm, Run, No, Arc...): a 16-18 px slot
   fits 3 letters. Reverse: edit script/words/*.json.
7. **Units 玉 / 回 / 転 (TXD01 #1) left blank**: "Balls Held 0", "Jackpot Count 0" read fine; no English unit
   fits 17 px. Reverse: give them text in script/words/menus1.json "TXD00001.DAT/1".
8. **Memory-card messages rewritten as whole English lines** with the program's layout records repointed
   (tools/msgfix.py), instead of word-for-word pieces. Reverse: delete script/messages.json and
   script/msg_patches.json.
9. **Icon kanji (TXD04 #24) as letters**: リ連 RC, チ連 CC, 蛇連 SC (reach / chance / serpent chain), 通 N, 遅 D
   (voice normal / delayed), 昇格 UP. Reverse: delete script/pictures/icons.json.
10. **ヘソ = "Start" (start pocket), 電チュー = "E-Tulip", ゴーラム = "Goram"**, 突確 = "Surprise" (surprise
    kakuhen). Reverse: script/words, script/pictures/screen_captions.json.
11. **Title logo in English** (2026-12-08, user: "the title screen is untranslated!"; earlier kept as logo art):
    "FEVER / CAPTAIN HARLOCK" drawn in the original's style (yellow faces, red block sides, black outline,
    Impact lettering) by tools/logogen.py into TXD00002 #1 (script/pictures/title.json). Reverse: remove that
    entry from title.json.
12. **Speech recognition order**: short clips (< 30 s, the voices) first; the 20 long ones (music) later.
    GPU when free, CPU otherwise. Reverse: run asr.sh with SET=long.
13. **Burned-in movie subtitles replaced in the video** (tools/moviefix.py, script/movies.json): the Japanese
    letters on the dark strip are refilled and English drawn in the same place, the clip re-encoded at the
    same size (MPEG-2, closed GOPs). Same font as our other subtitles (DejaVu Sans Bold). Copyright line
    "© 松本零士・東映アニメーション" in MVCH1002 left as is (names / legal notice). Reverse: delete
    script/movies.json.
14. **Profile cards (MVCH1500-1553) in English** (tools/cardfix.py, script/cards.json), including the ship
    data. Names: Tadashi Daiba, Kei Yuki, Masu Amishima, Doctor Zero, Mime, Chief Engineer Maji, First Mate
    Yattaran, Tochiro Oyama, Mayu Oyama, Captain Harlock, Queen Emeraldas. Daiba's father 台羽強 read as
    "Tsuyoshi Daiba" (a guess from the kanji), ブレーブス号 as "Braves". Reverse: delete script/cards.json.
15. **Japanese inside the artwork of the movies left as is**: sake-bottle labels (不滅… on Doctor Zero's /
    Tochiro's bottle, 77 clips), newspapers, neon and street signs in the city scenes; and the anime title
    logo 宇宙海賊キャプテンハーロック in MVCH1002 / GALLERY0004 (logo art, like decision 11). Found by the
    full review of the movie frames (work/sfdreview.md). Reverse: treat them like the banners (item 16).
16. **Big movie banners in English on a soft dark plate** (tools/bannerfix.py, script/banners.json):
    確率変動突入 "KAKUHEN START!", チャンスタイム100回 "CHANCE TIME 100 SPINS", アルカディアモード突入 /
    継続 "ARCADIA MODE START!" / "ARCADIA MODE CONTINUES" (MVCH1000, 1003-1006, GALLERY0003/5/6/7): the 3D
    kanji can't be removed cleanly from the moving art, so the box is blurred and darkened and 3D-style English
    lettering drawn on it, fading in with the original. ボタンで撃て bands (MVCH2100-2102, 4429): letters
    refilled with the band colour, "PRESS TO FIRE!". For the user to review. Reverse: delete
    script/banners.json.
17. **Sound Demo voices subtitled** (2026-12-08, user: subtitle voices other projects missed). The gallery's Sound
   Demo plays 95 voice entries with no text on screen. While one plays, its English line is drawn under the list
   in the game's own ASCII font with the game's own outlined-text routine (left over from its debug display),
   from a small program hook (tools/sdsubs.py: our code and lines sit in 8 KB of library code nothing uses;
   render states are saved and restored). Wording copies the movie subtitles and in-play captions where the
   same line is spoken. Left out: breathing/grunts/bird calls without words (089, 107, 109, 272); 173 "Harlock!"
   is a guess (unclear child's voice). Reverse: delete script/sounddemo.json (no hook is then made).

18. **Play profile for the user** (2026-12-08, user asked to play): captures/pcsx2/inis/PCSX2.ini.controller (sound
   on, controller via SDL plus the keyboard keys, stick dead zone 0.25, as Yamato game 4);
   PCSX2.ini.keyboard_only for automated runs. Copy the wanted file over PCSX2.ini (keyboard_only before any
   automated run). Reverse: copy PCSX2.ini.keyboard_only over PCSX2.ini.
19. **Published as a single fresh commit** on branch `main` (orphan branch, like Yamato game 4's decision 19):
   the older commits have the Windows user-folder path in an early CLAUDE.md. Local `master` keeps the full
   history; later releases are committed on `main`. Reverse: push master instead (would publish that path).
20. **Movies untouched, English drawn over them by the program** (2026-12-24, user's concern about re-encoded movies
   in the patch). Replaces the re-encoding in 13, 14 and 16 (their wording and JSON files are still used). On the
   machine screen the panels are plain colours in whole 16x16 blocks: a black bar over the bottom 32 rows (48 where the
   text needs it), blue card panels, dark red banner plates with thin gold lines, instead of the retouched
   artwork of v1.0. Reverse: check out commit a6e9ef9 (v1.0) of tools/build.py and patches.py; the old movie
   tools and work/movcache are kept.
