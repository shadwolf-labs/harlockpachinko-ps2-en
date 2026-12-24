# Technical notes - Harlock (SLPS-25746)

Not a Sankyo/ICS or BEC game: D3 Publisher's "Hisshou Pachinko*Pachi-Slot Kouryaku Series" engine (2007),
RenderWare graphics + CRI middleware (ROFS/CVM archive, Sofdec movies, ADX sound). Nothing of the Yamato games'
formats applies; their PS2 tools (tools/ps2, capture, run.py) and methods do.

## Disc (checked 2026-12-07)
- `Hisshou Pachinko Pachi-Slot Kouryoku Series Vol. 9 - CR Fever Captain Harlock (Japan) [SLPS-25746]
  [CRC32-b4e83f15].iso`: a DVD-5, plain 2048-byte sectors, 4,088,856,576 bytes. Exact match with Redump disc
  98454 (http://redump.org/disc/98454/): CRC32 B4E83F15, MD5 537753c85b13e54c8786523731c43609, SHA-1
  205ee0f0458133e41b5ccdba605b4b8b876ed282. Version 1.01. The release patch is made against this .iso.
- SYSTEM.CNF: BOOT2 = cdrom0:\SLPS_257.46;1, VER 1.01, NTSC. Files: SLPS_257.46 (program, 3.9 MB), IRX.PGP,
  IRX/IOPRP300.IMG, MODELS/MDATA.PGP (8.3 MB, RenderWare models, "G:\3DConvert\..." names), BIN/MEDIA.BIN
  (2.7 GB CVM archive: everything else).
- PCSX2 opens the .iso directly; boots to warning screen, D3 / CRIWARE logos, RenderWare notice, opening movie
  with "PUSH START button" (captures/boot/sheet.png).

## Program (SLPS_257.46)
- Loads at $100000 (file offset 0x80), one segment 0x3C3600 bytes (+bss to $531380). gp = $4CB070 (set by
  the start-up code at $10021C). No symbols. Ghidra project out/ghidra/harlock.gpr, text export
  out/ghidra/export (tools/re/ghidra_analyze.bat, ghidra_export.bat).
- CRI libraries (Sep 2005): ADX, ADXF, Sofdec (SFD), CVFS, ROFS 1.77, RSU 1.10. RenderWare (Criterion).
- Japanese in the program: only debug messages, and the save title 必勝パチ★スロ攻略シリーズ９フィーバー
  キャプテンハーロック ($2A7D50 in the file). All visible game text is pictures (below).

## MEDIA.BIN (CRI CVM) - tools/cvm.py
- 0x1800-byte header (CVMH at sector 0, ZONE at 1, sector 2), then an ISO9660 image from CVM sector 3 ("CRI
  ROFS" volume). File data is plain; the **directory sectors are scrambled** (CRI RSU).
- Scramble: XOR per 8-byte block. Key = 8 bytes from the mount password (RSU $1FB410: a sum over the string's
  characters, x 0x100001, bytes interleaved, each pair hashed). The game mounts media.bin with password
  "amu_pamu_mamu" (string at $3A62D0, FUN_002015d0) -> key 5c334be547a54555 (checked in EE memory: the ROFS
  volume struct at $1939060, key at +0x24). Hash ($1FAEE8): 3 running values seeded from $39D0B0/$39D2B0/
  $39D4B0, s = tbl[(s * tbl[$39CFB0 + 2*signed byte]) C-remainder 1024] (tables from $39CEB0, shorts).
  Per sector S (ISO sector number, i.e. CVM sector - 3), v = key[5]; per block: hash(BE32((v*S)*0x100001)) ->
  h0,h1,h2; choice = h0 % 9 (C), 4 bytes = BE16 h1, BE16 h2; one of 9 mixing functions ($37DDA0 table;
  lbu/xor/addu/sb only) makes 8 XOR bytes from key and those 4; v = (choice + block offset) * product of the 8.
  The tool reads tables, functions and password from the program. Same call scrambles and unscrambles.
- 1,432 files, all in the root: 422 .ADX (sound/voices), 996 .SFD (959 MVCH*.SFD machine-screen clips, 36
  GALLERY*.SFD, D3LOGO.SFD), TXD00000-00010.DAT (pictures), SE.ACX, BPDX.ICO / CH.ICO (memory-card icons).
  work/cvm_files.tsv (path, CVM sector, size); extracted (no SFD) to work/media.

## Pictures (TXD*.DAT) - tools/txd.py, tools/ps2/gs.py
- Ready-made DMA chains uploading textures: per texture a header (DMA tags + BITBLTBUF for the picture, then
  its palette), then the upload blocks (GIF A+D TRXPOS/TRXREG/TRXDIR + IMAGE) in that order.
- Pictures are uploaded disguised: PSMCT16 w x h = really PSMT4 2w x 2h (16 colours, palette 16-bit CT16S
  8x3 upload, first 16 used); PSMCT32 w x h = PSMT8 2w x 2h (256 colours, CT32 16x16 palette, CSM1 order).
  gs.py models GS memory (tables = PCSX2's GSTables.cpp) to read them back. Palette upload addresses are
  relative (can overlap the picture): read in upload order. Checked: all of TXD00001 decodes cleanly
  (work/txd/sheet01.png).
- TXD00000: 862 textures (play screen / machine?), 01: system (font, options, memory-card word pieces, Yes/No,
  pad buttons, play panel), 04: data screens (word-piece atlases: 出玉データ, 大当り履歴, 釘調整, 営業形態...),
  05: lyrics of the theme song as pictures (green lines) + ROUND digits, others to look at.
  Menus and messages are assembled from word pieces: translation means redrawing pieces in place (sizes
  fixed by the code's rectangles; to find).

## Word pieces (menus, data screens) - tools/pieces.py, wordgen.py, wordfill.py
- Texture ids: $E6A + n = TXD00001 #n, then TXD00002 (5), TXD00003 (11), TXD00004 (25) in order.
  FUN_0024d2d0(id) -> texture handle. FUN_00259880(index, id) -> piece record id*8 + table base (s16 x, y, w, h)
  for each atlas (bases $385E00-$388800, list in tools/pieces.py LOOKUP/OTHER). Pieces sit 1 px apart.
- Phrases are drawn piece after piece, each advancing by the piece's table width (FUN_0027cad0 / FUN_0027ca50,
  phrase lists of piece indices ending in -1, e.g. $38BBF0), and centred by their total. So wordgen.py draws
  English left-aligned and writes the English width into the table (script/words_widths.json, applied by
  tools/patches.py): phrases close up and stay centred. Widths only ever shrink.
- Some pictures are drawn with direct coordinates instead (no table): TXD04 #19 (data-collection end message,
  FUN_00263980: records "id,_,u,v,w,h,sx,sy,w,h" in a draw list), #20 (info window, layout tables of 6 s16
  "sx, sy, u, v, w, h" at $38A0F0 etc.), TXD04 #11 開始しますか? and one 玉借り on #12 (tools/uncovered.py finds
  them; tools/frags.py lists direct draws by texture id).
- Any program patch changes its checksum, so PCSX2 save states made before no longer load (it says the slot is
  empty): boot fresh each time (ff:on wait:30), save a state, test from it.

## Memory-card / system messages (TXD00001 #3, id $E6D) - tools/msgfix.py, msgscript.py
- Layout scripts read by FUN_00264d20: records of 6 s16 (sx, sy, u, v, w, h); -5 n = switch texture, -4 end,
  -1/-2/-3/-6 control (highlight, box). 26 scripts ($388600-$389040, list in msgscript.py).
- The game writes into some scripts at run time: the KB digits ($388C04... from FUN at decomp 241717, texture
  $E6B digits) and the memory card slot digit ($3888B8/$388DD8 u = 464 or 473, w = 8 or 12): those records are
  kept, and the slot digit glyphs stay at (464,18) and (473,18) in the picture.
- Code-drawn: FUN_00269410 cases 0-3 (settings questions) and a 破棄 button label (FUN_00282cc0): u, v, w, h,
  sx, sy are addiu immediates before each call (18 calls, addresses in msgfix.py CODE_CALLS).
- msgfix.py clears the picture, draws each English line once and repoints every record (1080 values).

## Movies (Sofdec SFD in MEDIA.BIN) - tools/moviefix.py, cardfix.py, subdetect.py, subevents.py
- MVCH*.SFD machine-screen clips: MPEG program stream, MPEG-2 video 432x320, 30 pictures/s, no sound (sound
  comes from ADX). GALLERY*.SFD are bigger (not 432x320).
- Subtitles are burned in: white letters on a dark half-transparent strip, rows ~284-318, centred. 58 clips
  carry them (script/movies.json); subtitles cut in and out without fades.
- Re-encoding: decode with ffmpeg, edit, encode MPEG-2 (closed GOPs, same frame rate / aspect code) and pour
  the stream into the original video packets' payloads (zero padding), so the file keeps its size and
  place on the disc; build.py writes the clip over the original inside MEDIA.BIN. MPEG-2 PES headers:
  payload starts at 9 + header length byte.
- Profile cards (MVCH1500-1555, odd/even pairs identical; sepia versions are already English): name bar
  (inner blue 57-247 x 168-190) and text box (24-296 x 199-262); ship cards: bar 60-254 x 234-256, data
  column x 250-418. The text box slides in for ~2 pictures before it settles.

## Other formats
- MODELS/MDATA.PGP: count + (size, offset, name) entries; CH_3D\3D.TXD is a RenderWare PS2 texture dictionary
  (168 textures, same disguised uploads; GIF packet NLOOP=3 TRXPOS/TRXREG/TRXDIR then IMAGE): tools/rwtxd.py.
  #048 kishu = machine plate (CRフィーバーキャプテンハーロック MF-TV), #159 CH_banmen_00 has a copyright line.
- SFD movies (MVCH*, GALLERY*, D3LOGO): MPEG-2 video only, no sound streams. All sound: 422 ADX + 40 ADX
  inside SE.ACX (BE count at 4, then BE offset/size pairs). work/sfdframes: frame sheets (tools/sfdframes.py).

## English over the movies (tools/overlay.py; explained in its header)
- Since v1.1 no movie is re-encoded (the section above describes the v1.0 way). tools/overlay_scan.py finds the
  picture ranges (script/overlay.json); overlay.py puts code, fonts, text and tile space (about 145 KB) into program
  code nothing can reach (tools/deadcode.py).
- Players: pointers $4EA998 (0, 1 = machine screen 432x320, 2 = gallery/title 640x480). Player 0 has one picture
  buffer: never draw into it; the address entries of the upload list (+0x90 + 0x60 per tile, column by column) are
  pointed at our tiles. Players 1 and 2 have their own converted picture: we draw into that.
- RenderWare's upload queue sends a list only at frame end (up to 33 ms later); entry type 0x42 counts a word down
  once everything before it is sent (our "is it through" marker).

## Voices and the Sound Demo (tools/sdsubs.py, run.py voices:)
- Sound channels: 6 objects, pointers at $4EA9B0. Channel +0x630 = clip number (-1 = named file), +0x10 busy,
  +0x650 file name ("BIN:054.adx", "BIN:gallary_138_rs.adx"). Play: FUN_001ff750 (formats "%.3d.adx" etc.).
  run.py step voices:S:NAME logs every clip started, with a screenshot.
- Sound Demo (gallery): list categories start at entries 0, 25, 46, 68, 89 (table $38BC08); clip per entry
  $38BC10 (s16; n = gallary_NNN_rs, -n = gallary_NNNh_rs); labels $38BD00 (20 bytes: piece numbers from
  TXD00003 #5, then digits as -2 = "1" ... -11 = "0", -1 ends). State $50BC80 = 1 while playing, $50BC70 =
  cursor. 95 voice entries (VOICE1-4) = work/audio/sounddemo.json.
- Rendering: menus draw through the 2D sprite batcher (set texture FUN_00212250, rects FUN_002122e0, flush
  FUN_002125b0 -> FUN_0018b280); the play screen through FUN_00203580 (ends with the debug overlay
  FUN_00207f90). Main loop: FUN_00190d40(0x12) -> FUN_0014a2a0 -> jal FUN_0018a700 at $14A400 (once a frame).
- Debug text kit (unused in the retail game, context $50BB78 stays 0): begin FUN_002081a0(ctx), outlined text
  FUN_00208870(f12 x, f13 y, f14/f15 scale, a0 ctx, a1 0, a2 colour ARGB, a3 string, t0 mode 0/1/2, t1 outline
  colour), flush FUN_00208230(ctx). ctx: [0] vertex buffer (50 letters x 6 x 64 bytes), [1] begun, [4]/[5]
  cursor/count, [7]/[8] texture size, [10] -> {columns 25, cell 10, 20, v 0}. Font = TXD00001 #0 ($E6A).
  RenderWare state set/get pointers $4CDCD0 / $4CDCD4 (1 raster, 6 z-test, 8 z-write); Im2D primitive $4CDCE0.
- Memory: crt0 clears bss $4C3600-$531380; heap from $531380 (sbrk word $2F8A54) is all handed to two RW pools
  at start (1.2 MB, then 0x1ED0000 - heap start - 0x10000), ending ~16 KB under the 64 KB stack at $1FF0000.
  No free RAM to borrow: our code uses $139230-$13B240, library code with no caller/pointer/address load.
- Play: Square (hold) rents balls, Circle starts/stops shooting, d-pad = power; automated runs did not get
  balls to fire (to look at).
