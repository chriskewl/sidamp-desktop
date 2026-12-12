"""Phrase compression for .MUS voices with DEF/CAL/END (byte-identical replay, so playback is unchanged)."""
import numpy as np

DEF = lambda i: bytes([0x01, (i << 4) | 0x6])
CAL = lambda i: bytes([0x01, (i << 4) | 0x2])
END = bytes([0x01, 0x2F])
LENGTHS = [3072, 2048, 1536, 1024, 768, 512, 384, 256, 192, 128, 96, 64, 48, 32, 24, 16, 12, 8, 6, 4, 3]
MAX_DEPTH = 3


def tokens_of(b):
    return [b[i:i + 2] for i in range(0, len(b), 2)]


def best_phrase(toks, blocked, depth_of):
    """Window (start, length, positions) that saves the most bytes."""
    n = len(toks)
    vals = np.array([t[0] << 8 | t[1] for t in toks], dtype=np.uint64)
    blk = np.array(blocked, dtype=np.int64)
    blk_pre = np.concatenate([[0], np.cumsum(blk)])
    B = np.uint64(1000003)
    H = np.zeros(n + 1, dtype=np.uint64)
    with np.errstate(over='ignore'):
        for i in range(n):
            H[i + 1] = H[i] * B + vals[i] + np.uint64(1)
    best = None
    for L in LENGTHS:
        if L * 2 > n:
            continue
        if best and (L * 2 - 2) * (n // L) < best[0]:
            continue
        with np.errstate(over='ignore'):
            BL = B ** np.uint64(L)
            idx = np.arange(0, n - L + 1)
            h = H[idx + L] - H[idx] * BL
        ok = (blk_pre[idx + L] - blk_pre[idx]) == 0
        order = np.argsort(h[ok], kind='stable')
        hs, starts = h[ok][order], idx[ok][order]
        brk = np.nonzero(np.diff(hs))[0] + 1
        for grp in np.split(starts, brk):
            if len(grp) < 2:
                continue
            first = int(grp[0])
            ref = toks[first:first + L]
            pos, last_end = [], -1
            for s in sorted(int(g) for g in grp):
                if s >= last_end and toks[s:s + L] == ref:
                    pos.append(s); last_end = s + L
            if len(pos) < 2:
                continue
            d = 1 + max([depth_of.get(t, 0) for t in ref] + [0])
            if d > MAX_DEPTH:
                continue
            save = (len(pos) - 1) * (2 * L - 2) - 4
            if save > 0 and (best is None or save > best[0]):
                best = (save, L, pos, d)
    return best


def compress(voice_bytes, ids):
    toks = tokens_of(voice_bytes[:-2])           # keep the final HLT outside phrases
    blocked = [False] * len(toks)
    depth_of = {}                                 # CAL token -> nesting depth of its phrase
    for pid in ids:
        b = best_phrase(toks, blocked, depth_of)
        if not b:
            break
        save, L, pos, d = b
        body = toks[pos[0]:pos[0] + L]
        new, new_blk, i, pset = [], [], 0, set(pos)
        while i < len(toks):
            if i in pset:
                if i == pos[0]:
                    seg = [DEF(pid)] + body + [END]
                    new += seg; new_blk += [True] * (L + 2)
                else:
                    new.append(CAL(pid)); new_blk.append(False)
                i += L
            else:
                new.append(toks[i]); new_blk.append(blocked[i]); i += 1
        toks, blocked = new, new_blk
        depth_of[CAL(pid)] = d
    return b''.join(toks) + voice_bytes[-2:]
