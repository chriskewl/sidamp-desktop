import sys, numpy as np
from analyze import load, period
from sid2mus import transcribe, build_mus, credits_block, to_jiffies, PAL, NTSC
from mus_engine import Engine

def song_frames(path):
    d = load(path); S, P = period(d)
    return d, S, P

def compare(J, mus, rescale):
    e = Engine(mus); n = len(J)
    got = np.array([e.step() for _ in range(n)], dtype=np.int64)
    want = J[:, :25].astype(np.int64)
    res = {}
    for v in range(3):
        o = 7 * v
        fw = want[:, o] | want[:, o+1] << 8
        if rescale != 1.0: fw = np.minimum(65535, np.round(fw * rescale)).astype(np.int64)
        fg = got[:, o] | got[:, o+1] << 8
        gw, gg = want[:, o+4] & 1, got[:, o+4] & 1
        on = (gw == 1) & ((want[:, o+4] & 8) == 0)
        res[v] = dict(freq_on=float((fw[on] == fg[on]).mean()) if on.any() else 1.0,
                      gate=float((gw == gg).mean()),
                      wave=float(((want[:, o+4] >> 4) == (got[:, o+4] >> 4))[on].mean()) if on.any() else 1.0,
                      pw=float(((want[:, o+2] | (want[:, o+3]&15) << 8) == (got[:, o+2] | got[:, o+3] << 8))[on].mean()) if on.any() else 1.0)
    glob = float((want[:, 0x15:0x19] == got[:, 0x15:0x19]).all(axis=1).mean())
    return res, glob

if __name__ == '__main__':
    name, hz = sys.argv[1], int(sys.argv[2])
    d, S, P = song_frames('logs/%s.bin' % name)
    frames = d[:S + P]
    J = to_jiffies(frames, hz)
    rescale = PAL / NTSC if hz == 50 else 1.0
    voices = transcribe(J, rescale)
    mus = build_mus(voices, credits_block(['TEST']))
    print(name, 'jiffies', len(J), 'voice bytes', [len(v) for v in voices], 'total', len(mus))
    res, glob = compare(J, mus, rescale)
    for v in res: print('  voice', v + 1, {k: round(x, 4) for k, x in res[v].items()})
    print('  globals', round(glob, 4))

def song_window(d, S, P, hz):
    """Frames to convert: intro + one loop, or a jingle up to its last note plus release."""
    gates = (d[:, 4] & 1) | (d[:, 11] & 1) | (d[:, 18] & 1)
    trig = np.nonzero(gates[:S + P])[0]
    if not len(trig):
        return 0
    last_on = int(trig[-1])
    if S + P - last_on > 10 * hz:               # long silence before the loop: a jingle
        rel_ms = [6, 24, 48, 72, 114, 168, 204, 240, 300, 750, 1500, 2400, 3000, 9000, 15000, 24000]
        tail = max(rel_ms[d[last_on, 7 * v + 6] & 15] for v in range(3))
        return last_on + 1 + int(min(tail, 3000) / 1000 * hz)
    return S + P
