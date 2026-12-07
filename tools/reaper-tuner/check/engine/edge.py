# Edge cases, in the real engine: silence, noise, hum, clipping, DC, a chord, vibrato, quick re-plucks, notes out
# of range, the sample counter wrapping, a sample-rate change, block sizes, NaN and infinite samples.
import numpy as np
from common import host, cents, st, shown
from signals import tone, pluck, midi_hz

def summary(name, rows, truth=None, after=1.0):
    sh = shown(rows)
    vals = [f for t, f in sh if t > after and f > 0]
    if truth is None:
        print(f'{name:44s} readings shown: {len(vals)} of {len(sh)}' + (f' (e.g. {vals[0]:.2f} Hz)' if vals else ''))
        return
    if not vals:
        print(f'{name:44s} NO READING'); return
    c = [cents(f, truth) for f in vals]
    print(f'{name:44s} worst {max(abs(x) for x in c):6.2f} c, mean {np.mean(c):+6.2f} c, octave {sum(abs(x) > 600 for x in c)}, nan {sum(not np.isfinite(f) for t, f in sh)}')

sr = 48000
def st(x): return (x, x)
def main():
    rng = np.random.default_rng(5)
    x, f1 = pluck(midi_hz(40), sr, 3.0, B=1e-4)
    xb, fb = pluck(midi_hz(28), sr, 3.0, B=3e-4, decay=2.0, pick=0.2)

    r, _ = host(['srate 48000', st(np.zeros(sr * 10))]); summary('silence 10 s', r[0])
    r, _ = host(['srate 48000', st(0.03 * rng.standard_normal(sr * 5))]); summary('white noise only (-30 dB)', r[0])
    r, _ = host(['srate 48000', st(0.05 * np.sin(2 * np.pi * 60 * np.arange(sr * 3) / sr))]); summary('60 Hz hum only', r[0])
    r, _ = host(['srate 48000', st(np.clip(x * 6, -1, 1))]); summary('guitar E2, hard clipped', r[0], f1)
    r, _ = host(['srate 48000', st(x + 0.5)]); summary('guitar E2 + DC offset 0.5', r[0], f1)
    r, _ = host(['srate 48000', st(np.clip(xb * 6, -1, 1) + 0.3)]); summary('bass E1, clipped + DC', r[0], fb)
    ch = pluck(midi_hz(40), sr, 3.0)[0] + pluck(midi_hz(45), sr, 3.0, seed=4)[0] + pluck(midi_hz(50), sr, 3.0, seed=6)[0]
    r, _ = host(['srate 48000', st(ch)]); summary('chord E2+A2+D3 (shows something?)', r[0])
    xv, fv = pluck(midi_hz(45), sr, 3.0, vibrato_cents=10)
    r, _ = host(['srate 48000', st(xv)]); summary('A2 with 10 c vibrato (mean should be ~0)', r[0], fv)
    rp = np.zeros(sr * 4)
    for k in range(12):
        p, fr = pluck(midi_hz(45), sr, 0.4, seed=k + 10); rp[int(k * 0.3 * sr):int(k * 0.3 * sr) + len(p)] += p
    r, _ = host(['srate 48000', st(rp)]); summary('A2 re-plucked every 0.3 s', r[0], fr, after=0.5)
    r, _ = host(['srate 48000', st(tone(2000, sr, 2, 0.3))]); summary('2000 Hz tone (above range)', r[0])
    r, _ = host(['srate 48000', st(tone(20, sr, 3, 0.3))]); summary('20 Hz tone (below range)', r[0])
    # a very long session: jump the sample counter to just before it wraps
    r, _ = host(['srate 48000', st(np.zeros(sr)), 'setvar wpos 1074790000', 'setvar onset_pos 1074790000', 'setvar since 0',
                 st(x), 'getvar wpos']); summary('guitar E2 across the counter wrap', r[1], f1); print('   ', _)
    # sample-rate change mid-session
    x441, f441 = pluck(midi_hz(28), 44100, 3.0, B=3e-4, decay=2.0, pick=0.2)
    r, _ = host(['srate 48000', st(xb), 'srate 44100', st(x441)]); summary('bass E1 at 48k', r[0], fb); summary('then the rate changes to 44.1k', r[1], f441)
    for b in (32, 2048, 4096):
        r, _ = host([f'block {b}', 'srate 48000', st(xb)]); summary(f'bass E1, block size {b}', r[0], fb)
    # a NaN sample, then a normal pluck
    bad = np.zeros(sr); bad[100] = np.nan
    r, _ = host(['srate 48000', st(bad), st(x), 'getvar hy', 'getvar z1a', 'getvar disp']); summary('one NaN sample, then guitar E2', r[1], f1); print('   ', _)
    bad = np.zeros(sr); bad[100] = np.inf
    r, _ = host(['srate 48000', st(bad), st(x)]); summary('one infinite sample, then guitar E2', r[1], f1)
    # the transport starting/stopping doesn't rerun @init (ext_noinit): nothing to test without a host transport

if __name__ == "__main__":
    main()
