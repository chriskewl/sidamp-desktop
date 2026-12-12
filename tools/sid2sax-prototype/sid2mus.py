"""SID register log -> Compute! Sidplayer .MUS (first-pass transcriber for SIDAmp Desktop).

Each voice becomes a chain of notes at jiffy (1/60 s) resolution. Exact frequencies come from the
nearest equal-tempered note plus DTN; pulse width, waveform, ADSR, ring/sync and filter follow the
original register by register. Timing: TEM 128 / UTL 1, so any length is a short run of tied notes.
"""
import numpy as np
from math import floor

NTSC = 1022727.0
PAL = 985248.0
B7 = [34334, 36376, 38539, 40830, 43258, 45830, 48556, 51443, 54502, 57743, 61176, 64814]
B6 = [floor(440.0 * 2 ** ((72 + i - 57) / 12.0) * (1 << 24) / NTSC) for i in range(12)]
FREQ = [B7[n % 12] if n // 12 == 7 else B6[n % 12] >> (6 - n // 12) for n in range(96)]
# note index -> (letter 1-7, accidental code): naturals and sharps only
SEMI_NAME = [(1, 2), (1, 1), (2, 2), (2, 1), (3, 2), (4, 2), (4, 1), (5, 2), (5, 1), (6, 2), (6, 1), (7, 2)]
WAVE_IDX = {8: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7}  # SID wave nibble -> Sidplayer WAV index

TEM, UTL = 128, 1


def piece_table():
    """All (length, a-byte duration bits) available with TEM 128 / UTL 1."""
    out = {}
    for code in range(1, 8):
        base = UTL if code == 1 else TEM >> (code - 2)
        for dot, trip in ((0, 0), (1, 0), (0, 1), (1, 1)):
            if dot and trip:
                j = base + base // 2 + base // 4
            elif dot:
                j = base + base // 2
            elif trip:
                j = base * 2 // 3
            else:
                j = base
            if j == 0:
                continue
            bits = (trip << 7) | (dot << 5) | (code << 2)
            if j not in out:
                out[j] = bits
    return out


PIECES = piece_table()
_dp = {0: []}


def split_len(n):
    """Fewest notes whose lengths add up to n jiffies."""
    big = max(PIECES)
    parts = []
    while n > 600:
        parts.append(big); n -= big
    if n not in _dp:
        best = [None] * (n + 1); best[0] = []
        for i in range(1, n + 1):
            for L in PIECES:
                if L <= i and best[i - L] is not None and (best[i] is None or len(best[i - L]) + 1 < len(best[i])):
                    best[i] = best[i - L] + [L]
        for i in range(n + 1):
            _dp.setdefault(i, best[i])
    return parts + sorted(_dp[n], reverse=True)


# ---- event encoders (inverse of MusDisassembler.decodeEvent) ----
def ev_note(semi, length_bits, tie):
    octave, s = divmod(semi, 12)
    letter, acc = SEMI_NAME[s]
    return bytes([length_bits | (0x40 if tie else 0), (acc << 6) | ((7 - octave) << 3) | letter])

def ev_rest(length_bits):
    return bytes([length_bits, 0x10])          # rest: note 0 (octave bits arbitrary)

def c01(b): return bytes([0x01, b])
def ev_atk(v): return c01(((v >> 1) << 4) | ((v & 1) << 3) | 0x04)
def ev_sus(v): return c01(0x80 | ((v >> 1) << 4) | ((v & 1) << 3) | 0x04)
def ev_dcy(v): return c01((v << 4) | 0x0)
def ev_rls(v): return c01((v << 4) | 0x8)
def ev_res(v): return c01((v << 4) | 0xA)
def ev_vol(v): return c01((v << 4) | 0xE)
def ev_wav(i): return c01((i << 5) | 0x07)
def ev_fm(i): return c01((i << 5) | 0x17)
def ev_flag(hn, on): return c01((hn << 4) | (0xB if on else 0x3))  # 1 FLT 2 RNG 3 SNC 4 F-X 5 3-O
def ev_pw(v): return bytes([((v >> 8) << 4) | 0x2, v & 0xFF])
def ev_c6(hn, v): return bytes([(hn << 4) | 0x6, v & 0xFF])     # 0 TEM 1 UTL 2 PNT
def ev_fc(n): return bytes([((n >> 8) << 5) | 0x0E, n & 0xFF])
def ev_dtn(d):
    raw = d + 2048 if d < 0 else d
    return bytes([((raw >> 8) << 5) | (0x10 if d < 0 else 0) | 0x0A, raw & 0xFF])
HLT = c01(0x4F)


def nearest_note(f, cur_dtn):
    """Note index and detune for an exact frequency; keeps the current detune when it fits."""
    for n in range(96):
        if FREQ[n] + cur_dtn == f:
            return n, cur_dtn
    n = min(range(96), key=lambda k: abs(FREQ[k] - f))
    d = f - FREQ[n]
    if not -2048 <= d <= 2047:
        d = max(-2048, min(2047, d))
    return n, d


def to_jiffies(frames, hz):
    """Resample a per-frame log to 60 Hz jiffies."""
    if hz == 60:
        return frames
    n = int(len(frames) * 60 / hz)
    idx = (np.arange(n) * hz // 60).astype(int)
    return frames[idx]


REL_MS = [6, 24, 48, 72, 114, 168, 204, 240, 300, 750, 1500, 2400, 3000, 9000, 15000, 24000]
ATT_MS = [2, 8, 16, 24, 38, 56, 68, 80, 100, 250, 500, 800, 1000, 3000, 5000, 8000]
FRAME_MS = 1000 / 60


def voice_plan(J, v, rescale):
    """Per-jiffy desired Sidplayer state for one voice: list of dicts."""
    o = 7 * v
    n = len(J)
    freq = (J[:, o].astype(int) | (J[:, o + 1].astype(int) << 8))
    if rescale != 1.0:
        freq = np.minimum(65535, np.round(freq * rescale)).astype(int)
    pw = J[:, o + 2].astype(int) | ((J[:, o + 3].astype(int) & 15) << 8)
    ctrl = J[:, o + 4].astype(int)
    ad = J[:, o + 5].astype(int)
    sr = J[:, o + 6].astype(int)
    filt = (J[:, 0x17].astype(int) >> v) & 1

    gate = (ctrl & 1).copy()
    wave = (ctrl >> 4).copy()
    test = (ctrl >> 3) & 1
    # test bit + gate: start the note here with the waveform and pitch of the next real frame
    for j in range(n):
        if test[j] and gate[j]:
            k = j
            while k < n and test[k] and k - j < 8:
                k += 1
            if k < n:
                wave[j] = wave[k]; freq[j] = freq[k]
    # a waveform of 0 keeps the previous one; noise combined with others plays as noise
    last_w = 4
    for j in range(n):
        if wave[j] == 0:
            wave[j] = last_w
        elif wave[j] & 8:
            wave[j] = 8
        last_w = wave[j]

    mode = ['R'] * n          # R rest, S note start, C note continues, T trick (gate kept on, decay to 0)
    j = 0
    while j < n:
        if gate[j]:
            k = j
            while k < n and gate[k]:
                k += 1
            mode[j] = 'S'
            for t in range(j + 1, k):
                mode[t] = 'C'
            j = k
        else:
            k = j
            while k < n and not gate[k]:
                k += 1
            prev_on = j > 0 and gate[j - 1]
            changes = prev_on and any(freq[t] != freq[j - 1] for t in range(j, max(j + 1, k - 2)))
            if changes and all(freq[t] == freq[j] for t in range(j, max(j + 1, k - 2))):
                # one new pitch for the whole release: give it to the last gated jiffy, then rest
                freq[j - 1] = freq[j]
            elif changes:
                end = k - 1 if k < n else k     # leave one rest jiffy before the next note
                for t in range(j, end):
                    mode[t] = 'T'
            j = k
    # level the original envelope had when each gated release began
    t_first, t_level, g = {}, {}, 0
    for j in range(n):
        if mode[j] in ('S', 'C'):
            g = g + 1 if mode[j] == 'C' else 1
        elif mode[j] == 'T' and (j == 0 or mode[j - 1] != 'T'):
            k = j - 1
            while k > 0 and mode[k] == 'C':
                k -= 1
            t_level[j] = 255 * min(1.0, g * FRAME_MS / ATT_MS[ad[k] >> 4])
    # a release that starts before the attack finished: hold the level briefly, then a plain rest
    for j0, lvl in t_level.items():
        if lvl >= 250:
            continue
        hold = max(1, round(0.15 * REL_MS[sr[j0] & 15] / FRAME_MS))
        t = j0 + hold
        while t < n and mode[t] == 'T':
            mode[t] = 'R'; t += 1
    plan = []
    for j in range(n):
        a_, d_, s_, r_ = ad[j] >> 4, ad[j] & 15, sr[j] >> 4, sr[j] & 15
        if mode[j] == 'T':
            # gate stays on: a slow attack holds an unfinished attack's level; past the attack,
            # a decay to 0 at the release rate is the release
            a_, d_, s_ = 15, r_, 0
        plan.append(dict(mode=mode[j], freq=int(freq[j]), pw=int(pw[j]), wave=int(wave[j]),
                         atk=int(a_), dcy=int(d_), sus=int(s_), rls=int(r_),
                         rng=int((ctrl[j] >> 2) & 1), snc=int((ctrl[j] >> 1) & 1), flt=int(filt[j])))
    return plan


def global_plan(J):
    out = []
    for j in range(len(J)):
        out.append(dict(fc=((int(J[j, 0x15]) & 7) << 8) | int(J[j, 0x16]), res=int(J[j, 0x17]) >> 4,
                        fx=(int(J[j, 0x17]) >> 3) & 1, fmode=(int(J[j, 0x18]) >> 4) & 7,
                        v3off=int(J[j, 0x18]) >> 7, vol=int(J[j, 0x18]) & 15))
    return out


VOICE_KEYS = ('wave', 'atk', 'dcy', 'sus', 'rls', 'rng', 'snc', 'flt')
RELEVANT = {'R': ('wave', 'rls', 'rng', 'snc', 'flt'),
            'S': VOICE_KEYS, 'C': VOICE_KEYS, 'T': VOICE_KEYS}
PW_TOL = 40          # pulse width error allowed (of 4096)
FC_TOL = 24          # filter cut-off error allowed (of 2048)


def ev_vdp(v): return ev_c6(7, v)
def ev_vrt(v): return ev_c6(8, v)
def ev_ps(v): return ev_c6(5, v & 0xFF)


def extremes(vals):
    """Indexes where a sequence turns around (plateaus count once)."""
    turns, last_dir = [], 0
    for i in range(1, len(vals)):
        d = (vals[i] > vals[i - 1]) - (vals[i] < vals[i - 1])
        if d and last_dir and d != last_dir:
            turns.append(i - 1)
        if d:
            last_dir = d
    return turns


def pitch_events(P, start, end):
    """Split one gated chain [start, end) into events: (j0, base_freq, vdp, vrt)."""
    f = [P[t]['freq'] for t in range(start, end)]
    out, i, n = [], 0, len(f)
    while i < n:
        lo = hi = f[i]; k = i + 1
        while k < n:
            nlo, nhi = min(lo, f[k]), max(hi, f[k])
            if nhi - nlo > 0.07 * max(1, (nhi + nlo) / 2):
                break
            lo, hi, k = nlo, nhi, k + 1
        win = f[i:k]
        turns = extremes(win)
        if k - i >= 8 and len(turns) >= 2 and hi > lo:
            # a steady lead-in stays steady
            lead = 0
            while lead < len(win) and win[lead] == win[0]:
                lead += 1
            if lead >= 4:
                out.append((start + i, win[0], 0, 1))
                i += lead
                continue
            gaps = [b - a for a, b in zip(turns, turns[1:])] or [turns[0] + 1]
            half = sum(gaps) / len(gaps)
            vrt = max(1, round(half / 2))
            vdp = max(1, min(255, round((hi - lo) / 2 / vrt)))
            out.append((start + i, (hi + lo + 1) // 2, vdp, vrt))
            i = k
        else:
            # exact pitch, one event per change
            out.append((start + i, f[i], 0, 1))
            m = i + 1
            while m < k:
                if f[m] != f[m - 1]:
                    out.append((start + m, f[m], 0, 1))
                m += 1
            i = k
    return out


def fit_slope(T, j, n):
    """Pulse sweep per jiffy that follows T from j for as long as possible."""
    best_s, best_len = 0, 0
    cands = set([0])
    for k in (1, 2, 3, 4, 6, 8):
        if j + k < n:
            cands.add(round((T[j + k] - T[j]) / k))
    for s in cands:
        if not -128 <= s <= 127:
            continue
        L = 0
        while j + L + 1 < n and abs(T[j] + s * (L + 1) - T[j + L + 1]) <= PW_TOL:
            L += 1
        if L > best_len:
            best_s, best_len = s, L
    return best_s


def ev_jif(J):
    return bytes([((J & 3) << 6) | 0x3E, (J >> 2) & 0xFF])


def transcribe(J, rescale=1.0, jif=0):
    """J: per-jiffy register array (n, 25+). Returns three voice byte strings."""
    n = len(J)
    plans = [voice_plan(J, v, rescale) for v in range(3)]
    gp = global_plan(J)

    # pitch events for every gated chain
    pev = [dict() for _ in range(3)]
    for v in range(3):
        P, j = plans[v], 0
        while j < n:
            if P[j]['mode'] == 'R':
                j += 1; continue
            k = j + 1
            while k < n and P[k]['mode'] in ('C', 'T'):
                k += 1
            for e in pitch_events(P, j, k):
                pev[v][e[0]] = e
            j = k

    outs = [bytearray(ev_c6(0, TEM) + ev_c6(1, UTL) + ev_c6(2, 0)) for _ in range(3)]
    st = [dict(wave=4, atk=2, dcy=0, sus=15, rls=5, rng=0, snc=0, flt=0, dtn=0, vdp=0, vrt=1,
               pw=2048, pwbase=2048, ps=0) for _ in range(3)]
    seg = [None] * 3           # open segment: (j0, mode, semi)
    cur_ev = [None] * 3
    g_emit = dict(gp[0])       # global state as the engine has it
    g0 = gp[0]
    if jif:
        outs[0] = bytearray(ev_jif(jif)) + outs[0]
    outs[0] += ev_fc(g0['fc']) + ev_res(g0['res']) + ev_fm(g0['fmode']) + ev_vol(g0['vol'])
    outs[0] += ev_flag(4, g0['fx']) + ev_flag(5, g0['v3off'])
    PWT = [[p['pw'] for p in plans[v]] for v in range(3)]

    def close(v, j, next_mode):
        j0, mode, semi = seg[v]
        lens = split_len(j - j0)
        tie_out = next_mode in ('C', 'T')
        for idx, L in enumerate(lens):
            if mode == 'R':
                outs[v] += ev_rest(PIECES[L])
            else:
                outs[v] += ev_note(semi, PIECES[L], tie=(idx < len(lens) - 1) or tie_out)

    for j in range(n):
        bnd = [False] * 3
        cmds = [bytearray() for _ in range(3)]
        for v in range(3):
            P, s = plans[v], st[v]
            p = P[j]
            mode = p['mode']
            b = j == 0 or mode == 'S' or (mode == 'R') != (P[j - 1]['mode'] == 'R') or j in pev[v]
            for key in RELEVANT[mode]:
                if p[key] != s[key]:
                    b = True
            bnd[v] = b
        # pulse width: predict, correct when it drifts
        for v in range(3):
            P, s = plans[v], st[v]
            p = P[j]
            relevant = bool(p['wave'] & 4)
            if bnd[v]:
                pred = s['pwbase'] if (p['mode'] == 'S' and s['ps']) else s['pw']
            else:
                pred = (s['pw'] + s['ps']) if (s['ps'] and p['mode'] != 'R') else s['pw']
            if relevant and abs((pred & 0xFFF) - PWT[v][j]) > PW_TOL:
                bnd[v] = True
                slope = fit_slope(PWT[v], j, n)
                cmds[v] += ev_pw(PWT[v][j])
                s['pw'] = s['pwbase'] = PWT[v][j]
                if slope != s['ps']:
                    cmds[v] += ev_ps(slope); s['ps'] = slope
            elif bnd[v]:
                s['pw'] = pred
            else:
                s['pw'] = pred & 0xFFFF
        # globals
        g = gp[j]
        gc = bytearray()
        routed = (int(J[j, 0x17]) & 7) != 0
        if routed and abs(((g['fc'] & 0xFF) << 3 | g['fc'] >> 8) - ((g_emit['fc'] & 0xFF) << 3 | g_emit['fc'] >> 8)) > FC_TOL:
            gc += ev_fc(g['fc']); g_emit['fc'] = g['fc']
        for key, enc in (('res', ev_res), ('fmode', ev_fm), ('vol', ev_vol)):
            if g[key] != g_emit[key]:
                gc += enc(g[key]); g_emit[key] = g[key]
        if g['fx'] != g_emit['fx']: gc += ev_flag(4, g['fx']); g_emit['fx'] = g['fx']
        if g['v3off'] != g_emit['v3off']: gc += ev_flag(5, g['v3off']); g_emit['v3off'] = g['v3off']
        if gc:
            owner = next((v for v in range(3) if bnd[v]), 0)
            bnd[owner] = True
            cmds[owner] = gc + cmds[owner]
        # emit
        for v in range(3):
            if not bnd[v]:
                continue
            P, s = plans[v], st[v]
            p = P[j]
            if seg[v] is not None:
                close(v, j, p['mode'])
            out = outs[v]
            out += cmds[v]
            for key, enc in (('wave', lambda x: ev_wav(WAVE_IDX[x])), ('atk', ev_atk), ('dcy', ev_dcy),
                             ('sus', ev_sus), ('rls', ev_rls), ('rng', lambda x: ev_flag(2, x)),
                             ('snc', lambda x: ev_flag(3, x)), ('flt', lambda x: ev_flag(1, x))):
                if key in RELEVANT[p['mode']] and p[key] != s[key]:
                    out += enc(p[key]); s[key] = p[key]
            semi = 0
            if p['mode'] != 'R':
                if j in pev[v]:
                    cur_ev[v] = pev[v][j]
                _, base, vdp, vrt = cur_ev[v]
                if vrt != s['vrt'] and vdp:
                    out += ev_vrt(vrt); s['vrt'] = vrt
                if vdp != s['vdp']:
                    out += ev_vdp(vdp); s['vdp'] = vdp
                semi, d = nearest_note(base, s['dtn'])
                if d != s['dtn']:
                    out += ev_dtn(d); s['dtn'] = d
            seg[v] = (j, p['mode'], semi)
    for v in range(3):
        close(v, n, 'R')
        outs[v] += HLT
    return [bytes(o) for o in outs]


def credits_block(lines):
    text = '\r'.join(l.upper()[:32] for l in lines) + '\r'
    return text.encode('ascii') + b'\x00'


def build_mus(voices, credits):
    hdr = bytes([0, 0]) + b''.join(len(v).to_bytes(2, 'little') for v in voices)
    return hdr + b''.join(voices) + credits
