# .SID to .SAX converter: first test (2026-12-12)

The prototype in `tools/sid2sax-prototype/` converted SID-Quarx (songs 1-5) and Attack of the PETSCII
Robots (songs 1-7) to 12 mono .SAX files. Chris's verdict: they don't sound good yet. This page is what we
learned, so the real converter starts ahead.

## Pipeline
1. `sidrun.c` - minimal 6510 emulator (documented + common undocumented opcodes). Runs init, then play once
   per frame; writes 28 bytes a frame: 25 final SID registers, gate-dropped-inside-the-frame bits,
   instructions per call. `gcc -O2 -o sidrun sidrun.c; ./sidrun file.sid song frames out.bin`
2. `analyze.py` - finds the loop (intro S frames + period P) by hashing register frames.
   Jingles: long silence before the loop -> end at the last note plus its release (max 3 s).
3. `sid2mus.py` - per voice, per frame: modes R (rest), S (note start), C (continues), T (gate kept on to
   fake a release with changing pitch). Pitch = nearest note + DTN. Vibrato -> VDP/VRT when a window
   oscillates within 7%. Pulse width follows with P-W/P-S within a tolerance; filter cut-off within a
   tolerance. TEM 128 / UTL 1 so any length is a few tied notes. Lazy ADSR (only what matters per mode).
4. `compress.py` - DEF/CAL/END phrases on repeated byte runs (byte-identical replay, checked). 16 phrase
   numbers shared out between voices by size; nesting kept to 3.
5. `mus_engine.py` - Python port of the Android `SidplayerEngine.kt` subset used, to check playback.
6. `render.py` / `verify.py` - reSIDfp (pip `pyresidfp`) renders original vs converted; a pitch-sensitive
   spectral score (other song ~0.49, one semitone off ~0.79, one frame late ~0.95). Scores came out
   0.86-0.94, but **the score is not the ear**: Chris says they sound bad.
7. `make_sax.py` - packs the .SAX files with tags.

## What we learned
- **PAL music:** resampling 50 -> 60 Hz breaks repeats (no compression). Running Sidplayer at ~50 Hz with
  **JIF 51** keeps timing exact and repeats intact. This makes LN ticks 1/50 s (spec question, see CLAUDE.md).
  PAL pitches were rescaled to Sidplayer's NTSC tuning (x 985248/1022727).
- **Releases with pitch changes** (common: drum frame then a bass note in the release, arpeggio chords in the
  release) can't be done in Sidplayer: a rest freezes the pitch, and a tied note can't drop the gate.
  - One new pitch for the whole release: move it onto the last gated frame, then rest (good).
  - Otherwise: keep the gate on with ATK 15 (holds an unfinished attack) and DCY = release rate, SUS 0
    (a real release once past the attack). An unfinished attack holds ~15% of the release time, then rests.
  - Lowering ATK mid-attack hits the SID's ADSR delay bug (the jump comes ~2 frames late) - don't.
- **Test bit / hard restart** isn't in Sidplayer. Starting the note one frame early (with the next frame's
  waveform and pitch) scored best, but it is still a loss. Likely the biggest sound problem.
- **Sizes:** faithful frame-level output is big (15-62 KB for 1-3.5 minute songs even with phrases); only
  short songs fit the C64's 12K buffer. 16 phrase numbers run out fast; per-frame pulse and filter detail
  breaks repeats. An editable mode (real rows, instruments) should be far smaller.
- **Robots songs** play notes every 7-9 frames (rows); Quarx every 8. Tempo/row detection is doable.

## Next ideas (not started)
- Editable mode: detect rows and tempo, quantize to note lengths, recognize instruments (repeating
  wave/ADSR/pulse/filter programs) and emit them as short command sets (phrases).
- Better hard restart handling; try reSIDfp-based A/B listening tests per change.
- Use the converter's output as a stress test for every SIDAmp edition.
