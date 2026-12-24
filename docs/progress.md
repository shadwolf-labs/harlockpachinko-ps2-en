# Progress (Harlock)

## 2026-12-24 - movies stay original, English drawn over them (released as v1.1)

**Finished** (user: concerned about re-encoded movies in the patch; look at subtitles over the movies instead)
- No movie is re-encoded or in the patch any more: all 126 formerly edited clips are byte-identical to the original
  on test_j.iso. The program draws the subtitles, profile cards and banners while the movies play
  (tools/overlay.py, DECISIONS 20).
- Patch 1.58 MB (was 386 MB): work/release/CR.Fever.Captain.Harlock.English.v1.1.xdelta. Applied by our reader to
  the Redump image it gives test_j.iso exactly (CRC32 9D10C977, MD5 4859f3758fcd9d7e444ab7b6e18ed6b2, SHA-1
  3d70baf70b79050f4cc0b6be0d7d74183d1bd970). Delta Patcher 3 (hidden desktop, copy of the
  .iso) gives the same MD5.
- Checked in PCSX2: 15 save states with our text on screen (subtitles, character and ship cards, banners, bands;
  machine screens 1 and 2, gallery, long gallery movie, random clips cut off midway): 0 wrong pixels in our boxes.
  Dropped pictures: 0, and same running time as the original disc (4400, 1006, 1524, GALLERY0008/9). Sound Demo
  subtitles, title, load screen, pause: fine.

**Learned**: NOTES "English over the movies". Test pitfall: the player structure is made ~1 s after Circle.

**Didn't work**
- Drawing into the first screen's picture: it has one buffer, refilled before the graphics chip has read it. Holding
  the buffer back gave 20 instead of 30 pictures a second. Now its tiles are swapped in the upload list instead.

**Not proven**: a real PS2 (PCSX2 doesn't imitate the data cache or exact memory speed); not every clip was
watched in the emulator; GALLERY0002 was run for 38 of its 140 s; saving to a memory card and jackpots in real
play were not tried with this program.

**Released** (user: "yes remove 1.0 and publish 1.1"): v1.1 on GitHub; the v1.0 patch file (386 MB, re-encoded movies)
taken off its release, whose page points to v1.1.

**Next**: feedback from the user / a real PS2; REVIEW_LOG.md and docs/PLAN.md milestones are out of date.

## 2026-12-08 (evening) - release v1.0

**Finished**
- User played the test disc; asked for an English title logo (done: tools/logogen.py, DECISIONS 11), then:
  "we're calling it good, release as 1.0".
- tools/release.py (streams the 3.9 GB image in 1 MiB windows): source checked against Redump 98454 (MD5/SHA-1);
  patch CR.Fever.Captain.Harlock.English.v1.0.xdelta, 386 MB (424 of 3,899 MiB changed: mostly re-encoded
  movies). Applied by our reader and by Delta Patcher 3 (driven on the hidden desktop, on a copy of the .iso):
  both give the translated disc exactly (4,088,856,576 bytes, CRC32 FB4A98F7, MD5
  23b0978b3454d2f6dcbf3e61e32c70a7, SHA-1 b15ea785935f6e50b1e581b82493e1e237471192). Disc header, volume
  descriptors and directories unchanged (first 300 sectors identical); same size.
- README.md and screenshots/ (PCSX2 captures); published as one fresh commit on branch main (DECISIONS 19).
  github.com/shadwolf-labs/harlockpachinko-ps2-en release v1.0 (patch + README.txt), downloaded back: identical.
- Cleanup (user asked): movie frame sheets/stacks, banner and card working files, previews, audio WAV/padded
  copies (transcripts kept), test screenshots, old save states (invalid for the current build), the local patch
  copy (on GitHub). About 4 GB freed. Kept: the .iso, test_j.iso (= the patched game), work/media, disc, txd,
  pieces, movcache (re-encoded movies, saves hours on a rebuild), audio transcripts, the PCSX2 copy and its
  memory cards. Work continues on branch main (local master = full history).

**Next** (after 1.0, only if the user wants a 1.1)
- The 3D cabinet's plate text (MODELS/MDATA.PGP), movie artwork (DECISIONS 15), in-play voice check
  (automated balls never fire), the 4 possible-speech clips (079, 256, 331, 334).

## 2026-12-08 (night, part 3) - voices

**Finished** (checked in PCSX2)
- Movies in the emulator: gallery Characters cards, the long gallery jackpot round (cards and their wipe-out),
  KAKUHEN START! banner. Gallery list "Arcadia (TV) / (Movie)" without doubled brackets.
- Speech recognition: 4 models (large-v3, large-v2, large-v3-turbo, medium) on the 187 distinct speech files,
  plus a check of the 165 "no text" files. Side by side: work/audio/compare.tsv (tools/asrcompare.py).
- The gallery's Sound Demo plays 95 voice entries with nothing on screen: now 91 have English subtitles under
  the list while they play (tools/sdsubs.py, script/sounddemo.json; the 4 left are breathing/grunts/bird calls).

**Learned**
- The game's leftover debug text routine and ASCII font work in the retail game; menus draw via a 2D sprite
  batcher, so the hook sits in its flush. Memory is fully used by RenderWare pools: our code lives in unused
  library code. See NOTES "Voices and the Sound Demo".

**Didn't work**
- Automated play: rented balls are never fired (Circle shows STOP, power set), so in-play voices could not be
  logged. In-play call-outs have the game's caption pictures (already English); not yet proven for every voice.
- Whisper --hotwords leaked into the text (first run discarded).

**Next**
- Find why balls don't fire in automated play, then log in-play voices (run.py voices:) to catch any spoken
  line with no caption (candidates: 080 "please take a short break", 193 "thanks for playing", 142/145/148/230
  Yattaran call-outs). The check of the 165 "no text" files found mostly Whisper hallucinations on music;
  possible real speech to confirm with the other models / by ear: 079, 256, 331, 334.
- User review: Sound Demo subtitle look (game's thin ASCII font, white with black outline); 173 "Harlock!" guess.

## 2026-12-08 (night, part 2) - Japanese in the movies

**Finished** (previews checked frame by frame; in-game check pending, see Next)
- All 996 movie clips scanned: burned-in subtitles found automatically (tools/subdetect.py, subevents.py), every
  frame sheet reviewed for any other Japanese (work/sfdreview.md).
- 58 clips with dialogue subtitles re-encoded with English in the same place (tools/moviefix.py,
  script/movies.json; 153 subtitles, the false hits marked null).
- 14 profile cards (11 characters, 3 ships) in English in all 3 places they play: the machine clips
  (MVCH1500-1553), the gallery "Characters" clips (GALLERY0008-0035), and the long gallery jackpot-round
  movie (GALLERY0002, streamed: tools/longfix.py). tools/cardfix.py.
- Big banners (KAKUHEN START!, CHANCE TIME 100 SPINS, ARCADIA MODE START!/CONTINUES) and the
  "ボタンで撃て" bands ("PRESS TO FIRE!"): tools/bannerfix.py.
- Re-encoded clips keep each original's own peak rate and decoder buffer (read from its header), the same
  size and the same picture count (checked), for real PS2s.

**Learned**
- The gallery plays its own 640x480 copies of the movies, not the machine clips.
- Whisper's --hotwords list leaked into the transcripts (whole hint list printed as a "line"); restarted all
  four models without it (work/audio/asr2).

**Didn't work**
- First card editor touched frames before the card appeared (drew English early); now limited to the
  settled card and 8 pictures either side.

**Next**
- Look at the edited movies in PCSX2 (gallery Characters, jackpot round, end screens; in play).
- Voices: compare the four models (asr2), place each voice, subtitle the ones without on-screen captions.
- For the user: the banner style (dark plate + English lettering) and the artwork left in Japanese
  (sake-bottle labels, signs, title logo in MVCH1002) - DECISIONS 15, 16.

## 2026-12-08 - overnight: almost all pictures in English

**Finished** (each seen in PCSX2 unless marked)
- Title screen series line, "Translation by shadwolf-labs", copyright line.
- All menus and data screens: options, load, play settings, model select, gallery (viewer, screen / sound demo
  lists), mode select, in-play menu (Data / Functions / Settings / Controls / System / Quit), Payout / Balance /
  Spin / Reach / Notice / Jackpot data, jackpot log, nails, parlor rules, info window, speed / other settings,
  controls (not yet looked at in the game), reach research lists. Word widths are patched in the program so
  phrases close up.
- Memory-card and system messages as whole English sentences (26 layout scripts + 4 code-drawn questions +
  a button): tools/msgfix.py. Load screen checked in the game.
- Yes/No buttons, status labels (Jitan, Kakuhen, Collecting, Fast, Slow), icon kanji, machine-screen speech
  captions (37) and name plates (15), Arcadia Mode words, "Only N more", Chance!? sign, mode labels.
- Song lyric pictures (36 lines, user decision 4) - not yet seen in the game.
- Health warning and RenderWare notice at boot.
- Speech recognition restarted on the graphics card (short clips first): large-v3 running.

**Learned**
- Phrases are laid out by table widths; messages by layout scripts and code constants (NOTES.md).
- Program patches invalidate PCSX2 save states (checksum): boot fresh for each test.

**Didn't work**
- Speech recognition on the processor: ~2 clips an hour with the long music tracks first.

**Next**
- In-game look at: controls screen (tiny particles), lyrics, Arcadia Mode, captions during play, reach study.
- Machine plate and copyright on the 3D machine (MODELS/MDATA.PGP, RenderWare): needs a write-back.
- Movie frames (work/sfdframes, 1,625 sheets): check for Japanese in the videos.
- Voices: compare the four Whisper models, find where each voice plays, subtitle the ones without captions.

**Only the user can decide**
- Lyric wording (my translation), "Goram" (ゴーラム) spelling, abbreviations in tiny slots.

## 2026-12-07 - project set up, disc opened, pictures decoded

**Finished**
- Disc checked: exact Redump match (disc 98454, DVD-5, CRC32 B4E83F15).
- Project set up like Yamato game 4: CLAUDE.md, NOTES.md, docs/, REVIEW_LOG.md, git; game-independent tools
  copied; own PCSX2 copy (port 28130, hidden desktop "harlock_capture"). The game boots invisibly to the
  opening movie (captures/boot/sheet.png).
- Program analysed in Ghidra (no symbols; CRI library names in its error strings).
- MEDIA.BIN (2.7 GB CRI CVM archive, holds nearly everything) opened: its directory is scrambled with CRI's RSU
  routine and a password the game passes ("amu_pamu_mamu"); worked out from the code, checked against the key
  in the running game's memory. tools/cvm.py lists/extracts all 1,432 files.
- Pictures: the TXD packs are raw graphics-chip uploads; tools/txd.py + tools/ps2/gs.py turn them into PNGs
  (1,013 textures, work/txd). Menus, options, data screens, memory-card messages, Yes/No buttons, the play
  panel and the theme-song lyrics are all pictures, mostly word-piece atlases.

**Learned**
- New engine (D3 Publisher, RenderWare + CRI): no program text to translate (only debug messages); the work is
  pictures (+ possibly voices and movies).
- Messages are assembled from word pieces at run time (e.g. memory-card messages): English word order may need
  the pieces' placement changed in the code, or whole messages drawn into one piece.

**Didn't work**
- My own 8/4-bit GS memory tables were slightly wrong (rows scrambled); replaced with PCSX2's.
- The web-fetch helper can't reach redump.org (it forces https); curl over plain http works (retry: the site
  often times out).

**Next**
- Look through every texture (contact sheets of TXD00000 and the others) and list the ones with Japanese.
- Picture re-encoding (PNG -> disguised upload) and a test-disc builder that writes TXD files back into
  MEDIA.BIN in place (same size or moved, directory re-scrambled) - then first English on screen.
- Find the warning screen / RenderWare notice pictures (not seen in the TXD packs yet: maybe MDATA.PGP or SFD).
- Speech recognition on the ADX voices and the gallery movies.

**Only the user can decide** (docs/PLAN.md "Still open")
- Public name (proposed "CR Fever Captain Harlock"), on-screen song lyrics (translate?), Harlock name spellings.
