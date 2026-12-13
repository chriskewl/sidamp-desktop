# SIDAmp Desktop - notes for Claude

This repo (`sidamp-desktop`) is SIDAmp for Windows, Mac and Linux, by Chris Kewl (chriskewl.com): the
all-in-one desktop edition. It is a full player first, with the tools built in. Later, any tool may also
ship on its own (a small app or a command-line `saxtool`) for people who don't want a player.

The other editions live in their own repos and their own Claude chats:
- `sidamp-cbm` - the Commodore edition (C64, C64U, later C128), 6502 assembly. **The reference:** when this
  app and a real C64 running SIDAmp disagree, the C64 is right. Its `docs/` hold the specs (see below).
- `sidamp-android` - the Android app (Kotlin). Its engine is this app's starting point.

Use American spelling everywhere, on-screen text included. "Desktop", not "PC" (people read PC as Windows).
Chris approves big work before it starts; suggest, don't build unasked. He is not rushing this app.
In chat, Chris calls Claude "Mr. Meeseeks".

## Decided (December 2026)

- **Its own version line.** Desktop is not tied to the C64 roadmap's "v1.1"; it gets its own 1.0.
  Before 1.0: release candidates named **1.0R1, 1.0R2, ...** (tags `v1.0R1`, no dash; title "SIDAmp Desktop
  v1.0 R1"), as many as it takes, then the final 1.0. Each R is a tagged GitHub pre-release with the test
  songs attached and "Release Candidate N" changelog notes, like Android.
- **Platforms:** Windows, Mac and Linux. Chris can't test Mac: Mac builds come from GitHub's Mac runners and
  are labeled untested until someone runs one on a real Mac.
- **Tech: native, not a web page in a window.** Kotlin + Compose Multiplatform (Desktop, JVM): it draws its
  own UI with Skia, ships with a bundled Java runtime (~60-80 MB installer). Chris is fine with this: "as
  little friction as possible but still fun".
- **Engine: start from sidamp-android's Kotlin engine** (`app/src/main/java/org/sidamp/player/engine/`:
  `SidplayerEngine.kt`, `MultiSidMixer.kt`, `SidChip.kt`, `MusDisassembler.kt`; and `format/SaxParser.kt`,
  `PetsciiDecoder.kt`). All pure Kotlin with no Android imports except the picture renderer. A plain copy is
  fine for now; a shared module between both apps can come later. Elements of both the CBM and Android
  editions may be used (CBM: UI rules, colors, keys, SIDAMP Studio tools).
  - `SidChip.kt` is a hand-written 6581/8580 model, not reSID. A swappable chip (keep it, or reSIDfp via
    JSIDPlay2's Java port or a native library) is an option; reSID/reSIDfp are GPL v2+, fine for GPL v3.
- **Code layout from day one:** `core` (engine, SID chip, .SAX read/write, PETSCII), `tools` (pack, convert,
  export, picture converter, title-card dates; depends only on core), `app` (player UI and skins).
- **License:** GPL v3.

## Look: two modes, one menu switch (remembered)

- **Classic mode:** loads Winamp 2 classic skins (`.wsz` = renamed ZIP of BMPs: main.bmp 275x116, cbuttons,
  titlebar, posbar, volume, balance, shufrep, playpaus, monoster, text.bmp/numbers.bmp fonts, eqmain,
  pledit.bmp + pledit.txt, viscolor.txt, region.txt), pixel-exact, double-size, snapping windows. Ships with
  **our own default skin** (SIDAmp yellow bolt, C64 touches). Never ship Winamp's base skin, name or logo;
  "supports Winamp 2 skins" is fine. A SIDAmp panel adds lyrics, title cards, pictures and SID voice meters,
  in the loaded skin's colors.
- **Modern mode:** our own resizable layout (big picture/art, lyrics, playlist/library, 8-SID mixer, tools).
  Themes: **Base16** color schemes (load as-is), our own small JSON theme file (colors, font such as the C64
  font, optional images), optional colors taken from the classic skin or from the song's picture.
- **Not doing:** Winamp Modern skins (`.wal`, XML + MAKI scripts). Chris agrees they're "teh suck".

## The .SAX format

**Source of truth: `sidamp-cbm/docs/SAX-FORMAT.md`** (re-read it before touching .SAX code; it changes).
As of 2026-12-12:
- Header `SAX`, format 1, min reader 1, header size 6; sections = 2 letters + 2-byte length + value, ending
  with `EN`. Little-endian. Skip unknown sections; refuse an unknown section whose first letter has bit 7
  set; never drop unknown sections when rewriting. A PT section holds at most 65,535 bytes.
- `PT` parts 1-8 = .MUS, .STR, .SA3-.SA8, byte for byte (load address included; ignore it - samples use
  $0000). `WD` = .WDS. `FL` bits 0-2 parts-1, bits 3-4 video (info only; **the desktop tool writes
  unknown**), bit 5 has lyrics.
- `MX`: one byte per part, 0 default, 1 left, 2 right, 3 center. **Desktop honors MX.** Default placement:
  odd parts left, even parts right.
- `PI` (stock pictures): type byte, **crop byte** (0 middle, 1 left, 2 right; Koala/Doodle square is 200x200
  on screen), then the file: type 1 Koala 10,003 bytes, type 2 Doodle 9,218. `PU` (C64U full-screen):
  type 128 (standard palette) / 129 (+48-byte palette: 16 x R,G,B, color 0 first), crop byte, 384x256 at
  4 bits a pixel = 49,152 bytes, rows top to bottom, 192 bytes a row, left pixel in the high nibble.
  Section order WD, PI, PU, EN. No JPG/PNG sections (album art for covers is copyrighted).
- Picture to show: an online cover only if the user allows lookups (opt-in), else a crop of PU, else of PI.
  Adding or changing pictures is a desktop-tool job; everything else copies PI/PU unchanged.
- Tags TK TI AR AL YR RD GN BP CO LY AN SY WR plus **SD** (SID date, YYYY-MM or YYYY, ID3 TXXX "SID
  DATE"); plain ASCII both a PC and a C64 can show, up to 64 bytes. YR = the original song's year.
- `LN` song length, `ME` music end, in player ticks. **No ME means the music ends at LN** (on purpose).
- Commodore names are at most 16 characters (extension included): warn when saving a longer .SAX name.
- The spec still says "PC tool (1.1)" in places: that is this app.

### Dates (SD/RD), as the desktop tool reads them from title cards
ISO 8601 with dashes. From a title card: month names/abbreviations/misspellings/numbers count; a full date
keeps month and year; Halloween = 10, Christmas = 12; .MUS card wins over .WDS; a typed SD is never
overwritten. **Two-digit years: 20xx if that year has already happened, else 19xx** ("'58" = 1958). Warn
(but still fill) when SD comes out before 1980 - likely the original song's year (VIC-20 songs start ~1980).

## Timing rules (as the C64 plays it)
- Player called **60 times a second on PAL and NTSC** (own CIA timer: base 16,421 cycles PAL, 17,045 NTSC).
  `JIF` shifts it by 64-cycle steps, read from part 1 only. LN/ME are ticks; seconds = ticks/60 **only when
  JIF is 0** - open question for the spec: with JIF (e.g. JIF 51 = ~50 Hz) divide by the real tick rate.
  The Android app already does this.
- Each part has its own TEM/UTL, shared by its three voices.

## Test files (ask Chris; third-party ones are not in this repo)
- `testdata/SIDAMPANTHEM.SAX` (newest, 2026-12-13: stereo, lyrics, redrawn DJ Wags Koala, crop 0; track 1) and
  `testdata/JOHNNYBGOODE.SAX` (stereo, lyrics, no PI, no ME; track 2). Chris: third-party songs are fine to
  keep here unless someone objects; if a complaint comes, drop that song.
- `sidamp-cbm/samples/`: ROLLCALL8.SAX (8 parts, MX 3-4 center), an older SIDAMPANTHEM.SAX (crop 1), JOHNNYBGOODE.SAX (stereo, lyrics, no PI, no ME; track 2).
- The nine .SAX test songs and the CGSC folders (DC Star / DC Star and Cpr / DC Starr): long names,
  PETSCII-art title cards (center a card as one block, never line by line).
- Multi-song .SID tests, by Noelle Aman, **used with permission**: `SID-Quarx for C64` (2025, 6 songs, PAL
  50 Hz, song 6 is silent "music off") and `Attack of the PETSCII Robots` (2021, 7 songs, NTSC 60 Hz; songs
  6-7 are short jingles, voice 3 left for sound effects).
- Always compare against the C64 (VICE or the C64U) and the Android app: same lengths, same placement.

## .SID-to-.SAX converter
HVSC .SID files are 6510 code (each tune brings its own player); .MUS/.STR is Craig Chamberlain's Sidplayer
data (the CGSC's home format). So the converter is a **transcriber**: run the .SID, log SID registers per
frame, rewrite as Sidplayer notes and commands. One .SID makes one .SAX per song (TK "n/total", AL = .SID
name, AR/CO = author, SD from the released string).

**Goal (Chris):** this is the crucial step for people making their own karaoke and master mixes, so the
output must be music people can edit in SIDAMP Studio, not just a copy. Plan two modes:
- **Faithful:** closest sound, for listening.
- **Editable:** find tempo and rows, real note lengths, vibrato/slides as commands, recognized instruments
  as reusable command sets, tidy parts that drop into stereo / 8-part mixes.

**First test (2026-12-12), in `tools/sid2sax-prototype/`** - Chris's verdict: "these first renditions suck";
no rush, lots to do. See `docs/converter-notes.md` for what was learned (it also found a buffer-overflow bug
in SIDAmp CBM: oversized parts must be refused, not loaded).

## Ideas logged, not decided
- Online metadata/cover lookup (gnudb, MusicBrainz) - opt-in only; Android promises no internet.
- A Winamp / WACUP input plugin (`in_sidamp.dll`) playing .MUS/.SAX: needs a C engine (Winamp is 32-bit;
  Kotlin/Native likely lacks 32-bit Windows). Would also serve foobar2000/Audacious. After desktop 1.0.
- Tools as separate products later (e.g. a command-line `saxtool` for batch-converting a CGSC folder).

## Releases
Chris asks for "a cut". Zip any .exe before handing it over. In release zips, put a .txt in any folder that
would otherwise be empty. GPL v3.
