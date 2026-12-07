# Plucks in the real engine: how far off the reading is in the first moments after a pluck; a tuning session
# (the same string plucked again and again as it is brought up to pitch); a string plucked again while it still
# rings; an octave change on one string with no clear new pluck; the next string plucked while the last one
# still rings; and a pass over every string with none stopped.
import numpy as np
from common import host, cents, st, shown, note_name, recordings
from signals import pluck, midi_hz

sr = 48000
GUITAR = dict(B=1e-4)
BASS = dict(B=3e-4, decay=2.0, pick=0.2)
BINS = [(0, .1), (.1, .2), (.2, .3), (.3, .5), (.5, 1.0), (1.0, 99)]


def worst_by_time(sh, starts, truths):
    """the worst error in each time bin after each start (from the first reading after it)"""
    w = [None] * len(BINS)
    for j, (t0, f1) in enumerate(zip(starts, truths)):
        t1 = starts[j + 1] if j + 1 < len(starts) else 1e9
        first = next((t for t, f in sh if t0 <= t < t1 and f > 0), None)
        for t, f in sh:
            if first is not None and first <= t < t1 and f > 0:
                for b, (a, bb) in enumerate(BINS):
                    if a <= t - first < bb:
                        e = abs(cents(f, f1)); w[b] = e if w[b] is None else max(w[b], e)
    return ' '.join(f'{x:6.2f}' if x is not None else '     -' for x in w)


def header(title):
    print(title)
    print(' ' * 30 + ' '.join(f'{a:.1f}-{b:.1f}'.rjust(6) if b < 99 else '  1 s+' for a, b in BINS))


def first_moments():
    header('worst error (cents) by time since the first reading of a pluck')
    for m in (40, 45, 50, 55, 59, 64):
        x, f = pluck(midi_hz(m), sr, 2.5, **GUITAR)
        print(f'  guitar {note_name(f):22s}' + worst_by_time(shown(host(['srate 48000', st(x)])[0][0]), [0], [f]))
    for m in (23, 28, 33, 38, 43):
        x, f = pluck(midi_hz(m), sr, 3.0, **BASS)
        print(f'  bass {note_name(f):24s}' + worst_by_time(shown(host(['srate 48000', st(x)])[0][0]), [0], [f]))
    for name, n, x in recordings():
        sh = shown(host(['srate 48000', st(x)])[0][0])
        vals = [f for t, f in sh if 0.6 < t < 4 and f > 0]
        ref = midi_hz(n) * 2 ** (np.median([cents(f, midi_hz(n)) for f in vals]) / 1200)   # its own settled pitch
        print(f'  rec {name:25s}' + worst_by_time(sh, [0], [ref]))
    print('  (a real string goes on moving for a while after the pluck: the recordings are measured against where they settle)')


def tuning_session():
    header('a tuning session: the string stopped, retuned and plucked again every 1.2 s (-30, -14, -6, -2, 0 cents)')
    for lab, m, kw in (('bass E1', 28, BASS), ('guitar A2', 45, GUITAR), ('guitar E4', 64, GUITAR)):
        offs, gap = [-30, -14, -6, -2, 0], 1.2
        n = int(sr * (gap * len(offs) + 1)); y = np.zeros(n); starts, truths = [], []
        for k, c in enumerate(offs):
            x, f1 = pluck(midi_hz(m) * 2 ** (c / 1200), sr, n / sr - k * gap + 0.01, seed=30 + k, **kw)
            i = int(k * gap * sr)
            if k:
                fade = int(0.005 * sr); y[i:i + fade] *= np.linspace(1, 0, fade); y[i + fade:] = 0
            y[i:] += x[:n - i]; starts.append(k * gap); truths.append(f1)
        sh = shown(host(['srate 48000', st(y)])[0][0])
        print(f'  {lab:28s}' + worst_by_time(sh, starts[1:], truths[1:]))
    print('  (until the new pluck has a precise reading, the reading before it stays: that is the 16 c at first)')


def rings_on():
    header('the same string plucked again while it still rings (the new pluck at 0.5, 1 and 2 times its level)')
    for lab, m, kw in (('bass B0', 23, BASS), ('bass E1', 28, BASS), ('guitar E2', 40, GUITAR), ('guitar G3', 55, GUITAR)):
        for gain in (0.5, 1.0, 2.0):
            x, f1 = pluck(midi_hz(m), sr, 4.0, **kw); y = x.copy(); starts = []
            for k, t0 in enumerate((1.0, 2.0, 3.0)):
                p, _ = pluck(midi_hz(m), sr, 4.0 - t0 + 0.01, seed=20 + k, **kw)
                i = int(t0 * sr); p = p[:len(y) - i]
                y[i:] += p * gain * np.sqrt(np.mean(y[i - 2000:i] ** 2)) / np.sqrt(np.mean(p[:2000] ** 2)); starts.append(t0)
            sh = shown(host(['srate 48000', st(y)])[0][0])
            print(f'  {lab} x{gain:<3}'.ljust(30) + worst_by_time(sh, starts, [f1] * 3))


def octave_change():
    print('one string, up or down an octave with no clear new pluck (the new note fades in over 0.03 s or 0.3 s)')
    for a, b, kw in ((40, 52, GUITAR), (45, 57, GUITAR), (28, 40, BASS), (52, 40, GUITAR)):
        for xf in (0.03, 0.3):
            x, _ = pluck(midi_hz(a), sr, 3.0, **kw); y, fb = pluck(midi_hz(b), sr, 2.0, seed=7, **kw)
            y[:int(0.01 * sr)] = 0
            i = int(1.0 * sr); fade = int(xf * sr)
            x[i:i + fade] *= np.linspace(1, 0, fade); x[i + fade:] = 0
            y = y * np.sqrt(np.mean(x[i - 2000:i] ** 2)) / np.sqrt(np.mean(y[int(0.05 * sr):int(0.05 * sr) + 2000] ** 2))
            y[:fade] *= np.linspace(0, 1, fade)
            z = x.copy(); z[i:i + len(y)] += y[:len(z) - i]
            sh = [(t - 1.0, f) for t, f in shown(host(['srate 48000', st(z)])[0][0]) if 1.0 < t < 2.2]
            want = note_name(fb)
            first = next((t for t, f in sh if f and note_name(f) == want and all(note_name(g) == want for u, g in sh if u >= t and g)), None)
            print(f'  {note_name(midi_hz(a))} -> {want} ({xf} s): {want} shown from ' + (f'{first:.2f} s' if first is not None else 'NEVER'))


def next_string_ringing():
    """The next string plucked 1 s after the last, which is not stopped and still rings (decay 3 s: about 3 dB
    down by then; 1.2 s: about 7 dB). What is shown 0.5 to 2 s after the new pluck: right, or what else."""
    print('the next string plucked while the last one still rings (what is shown 0.5-2 s after the new pluck)')
    pairs = [(40, 45), (45, 50), (50, 55), (55, 59), (59, 64), (45, 40), (50, 45), (55, 50), (59, 55), (64, 59),
             (38, 45), (40, 59), (45, 64), (40, 52), (28, 33), (33, 38), (38, 43), (23, 28), (33, 28), (28, 23)]
    for decay, a2, lab in ((3.0, 0.4, 'as hard'), (3.0, 0.25, 'softer'), (1.2, 0.2, 'softer, shorter ring'),
                           (3.0, 0.15, 'half as loud as the ringing one')):
        bad = []
        for m1, m2 in pairs:
            B = 3e-4 if m1 < 35 else 1e-4
            x1, _ = pluck(midi_hz(m1), sr, 3.0, B=B, amp=0.4, seed=3, decay=decay)
            x2, f2 = pluck(midi_hz(m2), sr, 2.0, B=B, amp=a2, seed=4, decay=decay)
            y = x1.copy(); y[sr:] += x2[:2 * sr]
            late = [note_name(f) if f > 0 else '-' for t, f in shown(host(['srate 48000', st(y)])[0][0]) if 1.5 < t < 3.0]
            other = [n for n in late if n not in (note_name(f2), '-')]
            if other or note_name(f2) not in late:
                bad.append(f'{note_name(midi_hz(m1))}->{note_name(f2)} showed {max(set(late), key=late.count)}')
        print(f'  {lab:32s} right {len(pairs) - len(bad)} of {len(pairs)}' + (': ' + ', '.join(bad) if bad else ''))


def tuning_pass():
    """Every string plucked in turn, none stopped, all left ringing."""
    print('a pass over every string, none stopped (each plucked 2 s after the last; decay 3 s)')
    for lab, notes, kw in (('guitar, low to high', [40, 45, 50, 55, 59, 64], GUITAR),
                           ('guitar, high to low', [64, 59, 55, 50, 45, 40], GUITAR),
                           ('guitar, Drop D', [38, 45, 50, 55, 59, 64], GUITAR),
                           ('bass 5-string, low to high', [23, 28, 33, 38, 43], BASS),
                           ('bass, high to low', [43, 38, 33, 28], BASS)):
        gap = 2.0; n = int(sr * (gap * len(notes) + 1.5)); y = np.zeros(n); truths = []
        for k, m in enumerate(notes):
            x, f = pluck(midi_hz(m), sr, n / sr - k * gap, seed=10 + k, **dict(kw, decay=3.0))
            i = int(k * gap * sr); y[i:] += x[:n - i]; truths.append(f)
        sh = shown(host(['srate 48000', st(y)])[0][0])
        out = []
        for k, f in enumerate(truths):
            t0 = k * gap; t1 = t0 + gap if k + 1 < len(truths) else n / sr
            first = next((t - t0 for t, g in sh if t0 < t < t1 and g > 0 and note_name(g) == note_name(f)), None)
            late = [g for t, g in sh if t0 + 0.5 < t < t1 and g > 0]
            other = sorted({note_name(g) for g in late if note_name(g) != note_name(f)})
            err = max((abs(cents(g, f)) for g in late if note_name(g) == note_name(f)), default=None)
            out.append(f'{note_name(f)} ' + (f'{first:.2f} s' if first is not None else 'never') +
                       (f' {err:.1f} c' if err is not None else '') + (f' (also {",".join(other)})' if other else ''))
        print(f'  {lab:28s} ' + '; '.join(out))
    print('  (note: when shown first, and the worst error from 0.5 s on)')


if __name__ == '__main__':
    first_moments(); tuning_session(); rings_on(); octave_change(); next_string_ringing(); tuning_pass()
