import sys, numpy as np
sys.path.insert(0, '.')
import sid2mus
from build_all import convert_song
from sid2mus import build_mus, credits_block
from mus_engine import Engine
from verify import engine_regs, similarity, render, save_mp3

ALLOWED = set(' ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789!"#$%&\'()*+,-./:;<=>?@[]')

def sec(t, v):
    return t.encode('ascii') + len(v).to_bytes(2, 'little') + v

def tag(t, s):
    assert all(c in ALLOWED for c in s) and len(s) <= 64, (t, s)
    return sec(t, s.encode('ascii'))

def pack(mus, tags, ln):
    out = b'SAX' + bytes([1, 1, 6])
    out += sec('FL', bytes([0x00]))                 # 1 part, video unknown, no lyrics
    for t, s in tags:
        out += tag(t, s)
    out += sec('LN', ln.to_bytes(3, 'little'))
    assert 1 + len(mus) <= 65535
    out += sec('PT', bytes([1]) + mus)
    out += sec('EN', b'')
    return out

SETS = {
    'quarx': dict(hz=50, songs=[1, 2, 3, 4, 5], total=5, file='SIDQUARX%d.SAX', album='SID-Quarx for C64',
                  artist='Noelle Amelie Aman', year='2025', title='SID-Quarx - Song %d',
                  card=['SID-QUARX FOR C64', 'SONG %d OF 5', 'BY NOELLE AMELIE AMAN', '(C) 2025 NAA & 8-BIT PRODUCTIONS',
                        'CONVERTED BY SIDAMP DESKTOP']),
    'robots': dict(hz=60, songs=[1, 2, 3, 4, 5, 6, 7], total=7, file='PETROBOTS%d.SAX', album='Attack of the PETSCII Robots',
                   artist='Noelle Aman', year='2021', title='Attack of the PETSCII Robots - Song %d',
                   card=['ATTACK OF THE PETSCII ROBOTS', 'SONG %d OF 7', 'BY NOELLE AMAN', '(C) 2021 8-BIT PRODUCTIONS',
                         'CONVERTED BY SIDAMP DESKTOP']),
}

if __name__ == '__main__':
    report = []
    for key, S in SETS.items():
        hz = S['hz']
        for n in S['songs']:
            nm = '%s%d' % (key, n)
            pw, fc = 80, 40
            while True:
                J, rs, voices, cv, end = convert_song(nm, hz, pw, fc)
                card = [l % n if '%d' in l else l for l in S['card']]
                mus = build_mus(cv, credits_block(card))
                if 1 + len(mus) <= 65535:
                    break
                pw, fc = pw * 2, fc * 2                 # loosen until it fits a .SAX part
            # phrase compression must not change playback
            raw = build_mus(voices, credits_block(card))
            assert (engine_regs(raw, len(J)) == engine_regs(mus, len(J))).all(), nm
            G = engine_regs(mus, len(J))
            secs = min(len(J), 45 * hz)
            if hz == 50:
                o = render(J[:secs, :25], 19656, 985248.0); c = render(G[:secs], round(1022727.0 * 19656 / 985248), 1022727.0)
            else:
                o = render(J[:secs, :25], 17095, 1022727.0); c = render(G[:secs], 17095, 1022727.0)
            score = similarity(o, c)
            tags = [('TK', '%d/%d' % (n, S['total'])), ('TI', S['title'] % n), ('AR', S['artist']), ('AL', S['album']),
                    ('YR', S['year']), ('SD', S['year']), ('RD', '2026-12-12'), ('CO', S['artist']), ('AN', 'Mr. Meeseeks'),
                    ('WR', 'SIDAMP DESKTOP 0.1')]
            sax = pack(mus, tags, len(J))
            fn = S['file'] % n
            open('out/sax/' + fn, 'wb').write(sax)
            if n in (1, 2) or (key == 'robots' and n == 6):
                save_mp3(o, 'out/ab/%s - original.mp3' % fn[:-4]); save_mp3(c, 'out/ab/%s - converted.mp3' % fn[:-4])
            line = '%-15s %6.1f s  %6d bytes  match %.3f  tol pw %d fc %d' % (fn, len(J) / hz, len(sax), score, pw, fc)
            print(line, flush=True); report.append(line)
    open('out/report.txt', 'w').write('\n'.join(report) + '\n')
