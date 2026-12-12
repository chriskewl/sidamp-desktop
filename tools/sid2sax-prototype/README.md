# sid2sax prototype (2026-12-12)

First experiment, not the real tool. See `../../docs/converter-notes.md`.

    gcc -O2 -o sidrun sidrun.c
    mkdir -p in logs out/sax out/ab
    # put Quarx.sid and Robots.sid in in/, then log every song:
    for s in 1 2 3 4 5 6; do ./sidrun in/Quarx.sid $s 30000 logs/quarx$s.bin; done
    for s in 1 2 3 4 5 6 7; do ./sidrun in/Robots.sid $s 36000 logs/robots$s.bin; done
    pip install numpy pyresidfp        # pyresidfp and ffmpeg only for the A/B clips
    python3 make_sax.py                # writes out/sax/*.SAX, out/ab/*.mp3, prints scores
