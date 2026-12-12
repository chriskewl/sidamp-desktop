import sys, numpy as np
sys.path.insert(0, '.')
from build_all import convert_song
from sid2mus import build_mus, credits_block, PAL, NTSC
from mus_engine import Engine
from render import render, save_mp3

def engine_regs(mus, n):
    e = Engine(mus)
    return np.array([e.step() for _ in range(n)], dtype=np.uint8)

def spec(x, win=4096, hop=2048):
    x = x.astype(np.float32) / 32768
    n = (len(x) - win) // hop
    fr = np.stack([x[i * hop:i * hop + win] * np.hanning(win) for i in range(n)])
    return np.abs(np.fft.rfft(fr, axis=1))[:, 5:800]

def similarity(a, b, per_window=False):
    """Pitch-sensitive spectral match: other song ~0.49, 1 semitone off ~0.79, 1 frame late ~0.95."""
    n = min(len(a), len(b)); A, B = spec(a[:n]), spec(b[:n])
    num = (A * B).sum(1); den = np.linalg.norm(A, axis=1) * np.linalg.norm(B, axis=1) + 1e-9
    la = np.linalg.norm(A, axis=1)
    loud = la > np.percentile(la, 20)
    s = num / den
    return s if per_window else float(s[loud].mean())

if __name__ == '__main__':
    for nm, hz in [(a, int(b)) for a, b in (s.split(':') for s in sys.argv[1:])]:
        J, rs, voices, cv, end = convert_song(nm, hz, 80, 40)
        mus = build_mus(cv, credits_block(['T']))
        G = engine_regs(mus, len(J))
        secs = min(len(J), 45 * hz)
        if hz == 50:
            orig = render(J[:secs, :25], 19656, 985248.0)
            conv = render(G[:secs], round(1022727.0 * 19656 / 985248), 1022727.0)
        else:
            orig = render(J[:secs, :25], 17095, 1022727.0)
            conv = render(G[:secs], 17095, 1022727.0)
        print(nm, 'spectral similarity %.3f' % similarity(orig, conv), flush=True)
        save_mp3(orig, 'out/%s_original.mp3' % nm); save_mp3(conv, 'out/%s_converted.mp3' % nm)
