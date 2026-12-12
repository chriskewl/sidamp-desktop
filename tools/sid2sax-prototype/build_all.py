import sys, json, time
sys.path.insert(0, '.')
import sid2mus
from convert import *
from compress import compress

def alloc_ids(sizes, total=16):
    """Share the 16 phrase numbers between voices by size (at least one each when used)."""
    big = sum(sizes) or 1
    k = [max(1, round(total * s / big)) if s > 200 else 0 for s in sizes]
    while sum(k) > total: k[k.index(max(k))] -= 1
    while sum(k) < total: k[sizes.index(max(sizes))] += 1
    ids, nxt = [], 0
    for c in k:
        ids.append(list(range(nxt, nxt + c))); nxt += c
    return ids

def convert_song(name, hz, pw_tol, fc_tol):
    sid2mus.PW_TOL, sid2mus.FC_TOL = pw_tol, fc_tol
    d, S, P = song_frames('logs/%s.bin' % name)
    end = song_window(d, S, P, hz)
    J = d[:end]
    rs = PAL / NTSC if hz == 50 else 1.0
    jif = 51 if hz == 50 else 0
    sid2mus.FRAME_MS = 1000 / hz
    voices = sid2mus.transcribe(J, rs, jif)
    ids = alloc_ids([len(v) for v in voices])
    cv = [compress(v, ids[i]) for i, v in enumerate(voices)]
    return J, rs, voices, cv, end

if __name__ == '__main__':
    songs = [('quarx%d' % i, 50) for i in range(1, 6)] + [('robots%d' % i, 60) for i in range(1, 8)]
    for pw, fc in [(80, 40)]:
        for nm, hz in songs:
            t = time.time()
            J, rs, voices, cv, end = convert_song(nm, hz, pw, fc)
            print(nm, '%.1fs' % (end / hz), 'raw', sum(map(len, voices)), 'packed', sum(map(len, cv)), [len(x) for x in cv], '%.0fs' % (time.time() - t), flush=True)
