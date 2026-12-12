"""Line-for-line Python port of sidamp-android's SidplayerEngine.kt + MusDisassembler.kt, for checking."""
from sid2mus import FREQ

SEMI = [0, 0, 2, 4, 5, 7, 9, 11]
ACCD = [2, 1, 0, -1]
WAVES = [0x80, 0x10, 0x20, 0x30, 0x40, 0x50, 0x60, 0x70]
CMD01 = {0x0: 'DCY', 0x2: 'CAL', 0x6: 'DEF', 0x8: 'RLS', 0xA: 'RES', 0xE: 'VOL'}
CMD6 = ['TEM', 'UTL', 'PNT', 'HED', 'FLG', 'P-S', 'F-S', 'VDP', 'VRT', 'AUT', 'TPS', 'AUX', 'C6', 'D6', 'E6', 'F6']
FLAGS = {1: 'FLT', 2: 'RNG', 3: 'SNC', 4: 'F-X', 5: '3-O'}


def sgn(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


def decode(a, b):
    if a & 3 == 0:
        return ('N', (a >> 2) & 7, bool(a & 0x40), (b >> 6) & 3, 7 - ((b >> 3) & 7), b & 7, a)
    if a == 1:
        lo = b & 15
        if lo & 7 == 4:
            return ('SUS' if b & 0x80 else 'ATK', (((b >> 4) & 7) << 1) | ((b >> 3) & 1))
        if lo in CMD01:
            return (CMD01[lo], b >> 4)
        if lo == 7:
            return ('F-M', (b >> 5) & 7) if b & 0x10 else ('WAV', (b >> 5) & 7)
        if lo in (3, 0xB):
            if b >> 4 == 0:
                return ('BMP', 1 if lo == 3 else -1)
            return (FLAGS.get(b >> 4, '?'), 1 if lo == 0xB else 0)
        return {0x0F: ('TAL', 0), 0x2F: ('END', 0), 0x4F: ('HLT', 0)}.get(b, ('?', b))
    if a & 3 == 3:
        return ('POR', ((a >> 2) << 8) | b)
    lo = a & 15
    if lo == 2:
        return ('P-W', ((a >> 4) << 8) | b)
    if lo == 6:
        m = CMD6[(a >> 4) & 15]
        if m in ('P-S', 'F-S', 'AUT'):
            return (m, sgn(b, 8))
        return (m, b)
    if lo == 0xA:
        return ('DTN', (((a >> 5) << 8) | b) - (2048 if a & 0x10 else 0))
    if lo == 0xE and not a & 0x10:
        return ('F-C', ((a >> 5) << 8) | b)
    if lo == 0xE and a & 0x20:
        return ('JIF', sgn(b, 8) * 4 + (a >> 6))
    return ('?', b)


class Voice:
    def __init__(self, i, data):
        self.i, self.data, self.pc = i, data, 0
        self.dur = self.age = self.gate = 0
        self.tie = self.rest = self.halt = False
        self.wave, self.atk, self.dcy, self.sus, self.rls = 0x40, 2, 0, 15, 5
        self.pw, self.pnt, self.dtn, self.tps = 2048, 4, 0, 0
        self.freq = self.base = self.target = 0
        self.flt = self.rng = self.snc = 0
        self.vdp, self.vph, self.vdir, self.vlat, self.vrt, self.voff = 0, 0, 1, 0, 1, 0
        self.ps, self.pwbase = 0, 2048
        self.out = None
        self.calls = []
        self.root = data


class Engine:
    def __init__(self, mus):
        lens = [mus[2 + 2 * k] | mus[3 + 2 * k] << 8 for k in range(3)]
        p, self.voices = 8, []
        for k, L in enumerate(lens):
            self.voices.append(Voice(k, mus[p:p + L])); p += L
        self.tem, self.utl, self.vol, self.fc, self.res, self.fmode, self.fx, self.v3off = 144, 12, 8, 0, 0, 0, 1, 0
        self.regs = [0] * 25
        self.phrases = {}

    def dur(self, a):
        d = (a >> 2) & 7
        j = self.utl if d in (0, 1) else self.tem >> (d - 2)
        if a & 0xA0 == 0xA0: j = j + j // 2 + j // 4
        elif a & 0x20: j = j + j // 2
        elif a & 0x80: j = j * 2 // 3
        return 256 if j == 0 else j

    def fetch(self, v):
        for _ in range(512):
            if v.pc + 1 >= len(v.data):
                v.halt = True; v.gate = 0; return
            a, b = v.data[v.pc], v.data[v.pc + 1]; v.pc += 2
            e = decode(a, b)
            if e[0] == 'N':
                _, code, tie, acc, octv, note, raw = e
                if code == 0:
                    raise ValueError('absolute note not used by converter')
                tie_prev = v.tie
                v.tie = tie; v.dur = self.dur(raw); v.age = 0
                if note == 0:
                    v.rest = True; v.gate = 0
                else:
                    v.rest = False
                    n = octv * 12 + SEMI[note] + ACCD[acc] + v.tps
                    while n > 95: n -= 12
                    while n < 0: n += 12
                    f = (FREQ[n] + v.dtn) & 0xFFFF
                    v.target = v.base = f
                    if not tie_prev:
                        v.gate = 1
                        if v.ps: v.pw = v.pwbase
                return
            m, x = e
            if m == 'TEM': self.tem = x or 256
            elif m == 'UTL': self.utl = x or 256
            elif m == 'VOL': self.vol = x & 15
            elif m == 'ATK': v.atk = x
            elif m == 'DCY': v.dcy = x
            elif m == 'SUS': v.sus = x
            elif m == 'RLS': v.rls = x
            elif m == 'WAV': v.wave = WAVES[x]
            elif m == 'P-W': v.pw = v.pwbase = x
            elif m == 'P-S': v.ps = x
            elif m == 'VDP': v.vdp = x
            elif m == 'VRT': v.vrt = x or 256
            elif m == 'PNT': v.pnt = x
            elif m == 'DTN': v.dtn = x
            elif m == 'FLT': v.flt = x
            elif m == 'RNG': v.rng = x
            elif m == 'SNC': v.snc = x
            elif m == 'F-X': self.fx = x
            elif m == '3-O': self.v3off = x
            elif m == 'F-C': self.fc = x & 0x7FF
            elif m == 'RES': self.res = x
            elif m == 'F-M': self.fmode = x
            elif m == 'JIF': self.jif = x
            elif m == 'DEF':
                self.phrases[x] = (v.data, v.pc); v.calls.append(None)
            elif m == 'CAL':
                if x in self.phrases and len(v.calls) < 8:
                    v.calls.append((v.data, v.pc)); v.data, v.pc = self.phrases[x]
            elif m == 'END':
                if v.calls:
                    fr = v.calls.pop()
                    if fr is not None: v.data, v.pc = fr
            elif m == 'HLT':
                v.halt = True; v.gate = 0; return
            else:
                raise ValueError('unexpected command %s' % m)

    def step(self):
        for v in self.voices:
            if v.halt: continue
            if v.dur == 0: self.fetch(v)
            else: v.age += 1
            if v.halt: continue
            left = v.dur - v.age
            if not v.rest and not v.tie and v.pnt and left <= v.pnt and v.age >= 1:
                v.gate = 0
            on = v.gate and not v.rest
            if on:
                if v.age > 0 and v.vdp:
                    if v.vph == 0: v.vlat = v.vdp
                    v.vph += v.vdir
                    if (v.vdir > 0 and v.vph >= v.vrt) or (v.vdir < 0 and v.vph <= -v.vrt):
                        v.vdir = -v.vdir
                if v.vph == 0: v.vlat = v.vdp
                v.voff = v.vph * v.vlat if v.vdp else 0
            else:
                if not v.rest:
                    v.vph, v.vdir, v.vlat = 0, 1, v.vdp
                v.voff = 0
            if not v.rest: v.freq = (v.base + v.voff) & 0xFFFF
            if v.ps and v.age > 0 and not v.rest: v.pw = (v.pw + v.ps) & 0xFFFF
            v.out = (v.freq, v.pw, v.wave | v.gate | (v.rng << 2) | (v.snc << 1), (v.atk << 4) | v.dcy, (v.sus << 4) | v.rls)
            if v.age + 1 >= v.dur: v.dur = 0
        r = self.regs
        for i, v in enumerate(self.voices):
            o = 7 * i
            if v.halt:
                r[o + 4] &= 0xFE; continue
            f, pw, c, ad, sr = v.out
            r[o], r[o + 1], r[o + 2], r[o + 3], r[o + 4], r[o + 5], r[o + 6] = f & 255, f >> 8, pw & 255, (pw >> 8) & 15, c, ad, sr
        r[0x15], r[0x16] = (self.fc >> 8) & 7, self.fc & 255
        mask = sum(1 << i for i, v in enumerate(self.voices) if v.flt)
        r[0x17] = (self.res << 4) | mask | (self.fx << 3)
        r[0x18] = (self.fmode << 4) | (self.v3off << 7) | self.vol
        return list(r)
