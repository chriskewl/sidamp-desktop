// sidrun: minimal 6510 emulator for PSID files. Runs init, then play once per frame,
// and dumps per-frame SID state: 25 final register bytes + 1 byte of "gate dropped
// inside this frame" bits (voice 1-3 = bits 0-2). Usage: sidrun file.sid song frames out.bin
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

static uint8_t mem[65536];
static uint8_t sid[32];
static uint8_t gatedrop;
static uint16_t pc; static uint8_t a, x, y, sp, p;
static unsigned long ciawrites;
static uint32_t rnd = 12345;

enum { C = 1, Z = 2, I = 4, D = 8, B = 16, U = 32, V = 64, N = 128 };

static uint8_t rd(uint16_t ad) {
    if (ad >= 0xD400 && ad <= 0xD7FF) {
        int r = ad & 31;
        if (r == 0x1B) { rnd = rnd * 1103515245 + 12345; return (rnd >> 16) & 255; }
        if (r == 0x1C) return 0;
        return 0;
    }
    if (ad == 0xD012) { static uint8_t r; return r++; }
    if (ad == 0xD011) return 0x1B;
    if (ad >= 0xDC00 && ad <= 0xDDFF) return 0;
    return mem[ad];
}
static void wr(uint16_t ad, uint8_t v) {
    if (ad >= 0xD400 && ad <= 0xD7FF) {
        int r = ad & 31;
        if (r < 25) {
            if ((r == 4 || r == 11 || r == 18) && !(v & 1)) gatedrop |= 1 << (r / 7);
            sid[r] = v;
        }
        return;
    }
    if (ad >= 0xDC04 && ad <= 0xDC0F) ciawrites++;
    if (ad >= 0xD000 && ad <= 0xDFFF) return;
    mem[ad] = v;
}
static uint16_t rd16(uint16_t ad) { return rd(ad) | rd((uint16_t)(ad + 1)) << 8; }
static uint16_t rd16zp(uint8_t ad) { return mem[ad] | mem[(uint8_t)(ad + 1)] << 8; }
static void push(uint8_t v) { mem[0x100 + sp--] = v; }
static uint8_t pop(void) { return mem[0x100 + ++sp]; }
static void nz(uint8_t v) { p = (p & ~(N | Z)) | (v & N) | (v ? 0 : Z); }

static void adc(uint8_t m) {
    if (p & D) {
        int lo = (a & 15) + (m & 15) + (p & C), hi = (a >> 4) + (m >> 4);
        if (lo > 9) { lo += 6; hi++; }
        uint8_t bin = a + m + (p & C);
        p = (p & ~(Z | N | V | C)) | (bin ? 0 : Z);
        if (hi & 8) p |= N;
        if (~(a ^ m) & (a ^ (hi << 4)) & 0x80) p |= V;
        if (hi > 9) hi += 6;
        if (hi > 15) p |= C;
        a = (hi << 4) | (lo & 15);
        return;
    }
    unsigned s = a + m + (p & C);
    p = (p & ~(C | V)) | (s > 255 ? C : 0) | ((~(a ^ m) & (a ^ s) & 0x80) ? V : 0);
    a = s; nz(a);
}
static void sbc(uint8_t m) {
    if (p & D) {
        int c = p & C;
        int lo = (a & 15) - (m & 15) - (1 - c), hi = (a >> 4) - (m >> 4);
        if (lo < 0) { lo -= 6; hi--; }
        if (hi < 0) hi -= 6;
        unsigned s = a - m - (1 - c);
        p = (p & ~(C | V)) | (s < 256 ? C : 0) | (((a ^ m) & (a ^ s) & 0x80) ? V : 0);
        nz((uint8_t)s);
        a = (hi << 4) | (lo & 15);
        return;
    }
    unsigned s = a - m - (1 - (p & C));
    p = (p & ~(C | V)) | (s < 256 ? C : 0) | (((a ^ m) & (a ^ s) & 0x80) ? V : 0);
    a = s; nz(a);
}
static void cmp(uint8_t r, uint8_t m) { unsigned s = r - m; p = (p & ~C) | (r >= m ? C : 0); nz((uint8_t)s); }

static int step(void) {
    uint8_t op = rd(pc++);
    uint16_t ad = 0; int mode;
    // addressing mode table: 0 imp,1 imm,2 zp,3 zpx,4 zpy,5 abs,6 absx,7 absy,8 indx,9 indy,10 rel,11 ind
    static const uint8_t am[256] = {
     0,8,0,8,2,2,2,2,0,1,0,1,5,5,5,5, 10,9,0,9,3,3,3,3,0,7,0,7,6,6,6,6,
     5,8,0,8,2,2,2,2,0,1,0,1,5,5,5,5, 10,9,0,9,3,3,3,3,0,7,0,7,6,6,6,6,
     0,8,0,8,2,2,2,2,0,1,0,1,5,5,5,5, 10,9,0,9,3,3,3,3,0,7,0,7,6,6,6,6,
     0,8,0,8,2,2,2,2,0,1,0,1,11,5,5,5, 10,9,0,9,3,3,3,3,0,7,0,7,6,6,6,6,
     1,8,1,8,2,2,2,2,0,1,0,1,5,5,5,5, 10,9,0,9,3,3,4,4,0,7,0,7,6,6,7,7,
     1,8,1,8,2,2,2,2,0,1,0,1,5,5,5,5, 10,9,0,9,3,3,4,4,0,7,0,7,6,6,7,7,
     1,8,1,8,2,2,2,2,0,1,0,1,5,5,5,5, 10,9,0,9,3,3,3,3,0,7,0,7,6,6,6,6,
     1,8,1,8,2,2,2,2,0,1,0,1,5,5,5,5, 10,9,0,9,3,3,3,3,0,7,0,7,6,6,6,6 };
    mode = am[op];
    switch (mode) {
    case 1: ad = pc++; break;
    case 2: ad = rd(pc++); break;
    case 3: ad = (uint8_t)(rd(pc++) + x); break;
    case 4: ad = (uint8_t)(rd(pc++) + y); break;
    case 5: ad = rd16(pc); pc += 2; break;
    case 6: ad = rd16(pc) + x; pc += 2; break;
    case 7: ad = rd16(pc) + y; pc += 2; break;
    case 8: ad = rd16zp((uint8_t)(rd(pc++) + x)); break;
    case 9: ad = rd16zp(rd(pc++)) + y; break;
    case 10: { int8_t o = rd(pc++); ad = pc + o; } break;
    case 11: { uint16_t t = rd16(pc); pc += 2; ad = rd(t) | rd((t & 0xFF00) | ((t + 1) & 0xFF)) << 8; } break;
    }
    uint8_t m, t;
    #define BR(cond) if (cond) pc = ad; break;
    switch (op) {
    // loads / stores
    case 0xA9: case 0xA5: case 0xB5: case 0xAD: case 0xBD: case 0xB9: case 0xA1: case 0xB1: a = rd(ad); nz(a); break;
    case 0xA2: case 0xA6: case 0xB6: case 0xAE: case 0xBE: x = rd(ad); nz(x); break;
    case 0xA0: case 0xA4: case 0xB4: case 0xAC: case 0xBC: y = rd(ad); nz(y); break;
    case 0x85: case 0x95: case 0x8D: case 0x9D: case 0x99: case 0x81: case 0x91: wr(ad, a); break;
    case 0x86: case 0x96: case 0x8E: wr(ad, x); break;
    case 0x84: case 0x94: case 0x8C: wr(ad, y); break;
    case 0xAA: x = a; nz(x); break; case 0xA8: y = a; nz(y); break;
    case 0x8A: a = x; nz(a); break; case 0x98: a = y; nz(a); break;
    case 0xBA: x = sp; nz(x); break; case 0x9A: sp = x; break;
    case 0x48: push(a); break; case 0x08: push(p | B | U); break;
    case 0x68: a = pop(); nz(a); break; case 0x28: p = pop() | U; break;
    // logic / arithmetic
    case 0x29: case 0x25: case 0x35: case 0x2D: case 0x3D: case 0x39: case 0x21: case 0x31: a &= rd(ad); nz(a); break;
    case 0x09: case 0x05: case 0x15: case 0x0D: case 0x1D: case 0x19: case 0x01: case 0x11: a |= rd(ad); nz(a); break;
    case 0x49: case 0x45: case 0x55: case 0x4D: case 0x5D: case 0x59: case 0x41: case 0x51: a ^= rd(ad); nz(a); break;
    case 0x69: case 0x65: case 0x75: case 0x6D: case 0x7D: case 0x79: case 0x61: case 0x71: adc(rd(ad)); break;
    case 0xE9: case 0xEB: case 0xE5: case 0xF5: case 0xED: case 0xFD: case 0xF9: case 0xE1: case 0xF1: sbc(rd(ad)); break;
    case 0xC9: case 0xC5: case 0xD5: case 0xCD: case 0xDD: case 0xD9: case 0xC1: case 0xD1: cmp(a, rd(ad)); break;
    case 0xE0: case 0xE4: case 0xEC: cmp(x, rd(ad)); break;
    case 0xC0: case 0xC4: case 0xCC: cmp(y, rd(ad)); break;
    case 0x24: case 0x2C: m = rd(ad); p = (p & ~(N | V | Z)) | (m & (N | V)) | ((a & m) ? 0 : Z); break;
    case 0xE6: case 0xF6: case 0xEE: case 0xFE: m = rd(ad) + 1; wr(ad, m); nz(m); break;
    case 0xC6: case 0xD6: case 0xCE: case 0xDE: m = rd(ad) - 1; wr(ad, m); nz(m); break;
    case 0xE8: x++; nz(x); break; case 0xC8: y++; nz(y); break;
    case 0xCA: x--; nz(x); break; case 0x88: y--; nz(y); break;
    // shifts
    case 0x0A: p = (p & ~C) | (a >> 7); a <<= 1; nz(a); break;
    case 0x4A: p = (p & ~C) | (a & 1); a >>= 1; nz(a); break;
    case 0x2A: t = p & C; p = (p & ~C) | (a >> 7); a = (a << 1) | t; nz(a); break;
    case 0x6A: t = p & C; p = (p & ~C) | (a & 1); a = (a >> 1) | (t << 7); nz(a); break;
    case 0x06: case 0x16: case 0x0E: case 0x1E: m = rd(ad); p = (p & ~C) | (m >> 7); m <<= 1; wr(ad, m); nz(m); break;
    case 0x46: case 0x56: case 0x4E: case 0x5E: m = rd(ad); p = (p & ~C) | (m & 1); m >>= 1; wr(ad, m); nz(m); break;
    case 0x26: case 0x36: case 0x2E: case 0x3E: m = rd(ad); t = p & C; p = (p & ~C) | (m >> 7); m = (m << 1) | t; wr(ad, m); nz(m); break;
    case 0x66: case 0x76: case 0x6E: case 0x7E: m = rd(ad); t = p & C; p = (p & ~C) | (m & 1); m = (m >> 1) | (t << 7); wr(ad, m); nz(m); break;
    // flow
    case 0x4C: case 0x6C: pc = ad; break;
    case 0x20: push((pc - 1) >> 8); push((pc - 1) & 255); pc = ad; break;
    case 0x60: pc = pop(); pc |= pop() << 8; pc++; break;
    case 0x40: p = pop() | U; pc = pop(); pc |= pop() << 8; break;
    case 0x00: return 0;
    case 0x10: BR(!(p & N)) case 0x30: BR(p & N) case 0x50: BR(!(p & V)) case 0x70: BR(p & V)
    case 0x90: BR(!(p & C)) case 0xB0: BR(p & C) case 0xD0: BR(!(p & Z)) case 0xF0: BR(p & Z)
    case 0x18: p &= ~C; break; case 0x38: p |= C; break; case 0x58: p &= ~I; break; case 0x78: p |= I; break;
    case 0xB8: p &= ~V; break; case 0xD8: p &= ~D; break; case 0xF8: p |= D; break;
    case 0xEA: case 0x1A: case 0x3A: case 0x5A: case 0x7A: case 0xDA: case 0xFA:
    case 0x80: case 0x82: case 0x89: case 0xC2: case 0xE2: case 0x04: case 0x44: case 0x64:
    case 0x14: case 0x34: case 0x54: case 0x74: case 0xD4: case 0xF4: case 0x0C:
    case 0x1C: case 0x3C: case 0x5C: case 0x7C: case 0xDC: case 0xFC: break;
    // common illegal opcodes
    case 0xA7: case 0xB7: case 0xAF: case 0xBF: case 0xA3: case 0xB3: a = x = rd(ad); nz(a); break; // LAX
    case 0x87: case 0x97: case 0x8F: case 0x83: wr(ad, a & x); break; // SAX
    case 0xC7: case 0xD7: case 0xCF: case 0xDF: case 0xDB: case 0xC3: case 0xD3: m = rd(ad) - 1; wr(ad, m); cmp(a, m); break; // DCP
    case 0xE7: case 0xF7: case 0xEF: case 0xFF: case 0xFB: case 0xE3: case 0xF3: m = rd(ad) + 1; wr(ad, m); sbc(m); break; // ISB
    case 0x07: case 0x17: case 0x0F: case 0x1F: case 0x1B: case 0x03: case 0x13: m = rd(ad); p = (p & ~C) | (m >> 7); m <<= 1; wr(ad, m); a |= m; nz(a); break; // SLO
    case 0x27: case 0x37: case 0x2F: case 0x3F: case 0x3B: case 0x23: case 0x33: m = rd(ad); t = p & C; p = (p & ~C) | (m >> 7); m = (m << 1) | t; wr(ad, m); a &= m; nz(a); break; // RLA
    case 0x47: case 0x57: case 0x4F: case 0x5F: case 0x5B: case 0x43: case 0x53: m = rd(ad); p = (p & ~C) | (m & 1); m >>= 1; wr(ad, m); a ^= m; nz(a); break; // SRE
    case 0x67: case 0x77: case 0x6F: case 0x7F: case 0x7B: case 0x63: case 0x73: m = rd(ad); t = p & C; p = (p & ~C) | (m & 1); m = (m >> 1) | (t << 7); wr(ad, m); adc(m); break; // RRA
    case 0x0B: case 0x2B: a &= rd(ad); nz(a); p = (p & ~C) | (a >> 7); break; // ANC
    case 0x4B: a &= rd(ad); p = (p & ~C) | (a & 1); a >>= 1; nz(a); break; // ALR
    case 0xCB: { unsigned s = (a & x) - rd(ad); p = (p & ~C) | (s < 256 ? C : 0); x = s; nz(x); } break; // SBX
    default: fprintf(stderr, "illegal opcode $%02X at $%04X\n", op, pc - 1); return -1;
    }
    return 1;
}

static long lastcount;
static int call(uint16_t addr, uint8_t acc) {
    a = acc; x = y = 0; p = U | I; sp = 0xFD;
    push(0xFF); push(0xFE); // RTS lands on $FFFF
    pc = addr;
    for (long n = 0; n < 20000000; n++) {
        if (pc == 0xFFFF) { lastcount = n; return 0; }
        int r = step();
        if (r == 0) { lastcount = n; return 0; }   // BRK: treat as end of routine
        if (r < 0) return -1;
    }
    fprintf(stderr, "routine at $%04X did not return\n", addr);
    return -1;
}

int main(int argc, char **argv) {
    if (argc < 5) { fprintf(stderr, "usage: sidrun file.sid song frames out.bin\n"); return 1; }
    FILE *f = fopen(argv[1], "rb");
    static uint8_t buf[70000]; size_t len = fread(buf, 1, sizeof buf, f); fclose(f);
    int off = buf[6] << 8 | buf[7];
    uint16_t load = buf[8] << 8 | buf[9], init = buf[10] << 8 | buf[11], play = buf[12] << 8 | buf[13];
    uint8_t *data = buf + off; size_t dlen = len - off;
    if (!load) { load = data[0] | data[1] << 8; data += 2; dlen -= 2; }
    memcpy(mem + load, data, dlen);
    mem[1] = 0x37;
    int song = atoi(argv[2]); long frames = atol(argv[3]);
    if (call(init, song - 1) < 0) return 2;
    FILE *o = fopen(argv[4], "wb");
    for (long i = 0; i < frames; i++) {
        gatedrop = 0;
        if (call(play, 0) < 0) return 3;
        uint8_t rec[28]; memcpy(rec, sid, 25);
        uint8_t drop = 0;
        for (int v = 0; v < 3; v++) if ((gatedrop >> v & 1) && (sid[v * 7 + 4] & 1)) drop |= 1 << v;
        rec[25] = drop;
        long c = lastcount > 65535 ? 65535 : lastcount; rec[26] = c & 255; rec[27] = c >> 8;
        fwrite(rec, 1, 28, o);
    }
    fclose(o);
    if (ciawrites) fprintf(stderr, "note: %lu CIA timer writes\n", ciawrites);
    return 0;
}
