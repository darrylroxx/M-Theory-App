# String after string, strings ringing on, soft re-plucks, silence; and the real recordings. The effect's own script.
import sys, os, math
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from signals import pluck, midi_hz
from run_jsfx import Run, cents
NAMES = ['C','C#','D','D#','E','F','F#','G','G#','A','A#','B']
def nm(f):
    n = int(round(69 + 12 * math.log2(f / 440))); return f'{NAMES[n%12]}{n//12-1}'

def case(label, notes, dur, amps, ring, kw):
    sr = 48000; seg = int(dur * sr); total = np.zeros(seg * len(notes) + sr)
    for i, m in enumerate(notes):
        x, _ = pluck(midi_hz(m), sr, dur + (2.0 if ring else 0), seed=i + 3, amp=amps[i], **kw)
        if ring and i + 1 < len(notes):
            fade = np.ones(len(x)); fade[seg:seg + int(0.3 * sr)] = np.linspace(1, 0, int(0.3 * sr)); fade[seg + int(0.3 * sr):] = 0
            x = x * fade
        end = min(len(total), i * seg + len(x)); total[i * seg:end] += x[:end - i * seg]
    r = Run(total, sr)
    bad = 0
    print(label)
    for i, m in enumerate(notes):
        lo, hi = i * dur, (i + 1) * dur
        sh = [(t, f) for t, f in r.shown if lo < t <= hi]
        want = nm(midi_hz(m))
        first = next((t - lo for t, f in sh if f and nm(f) == want and all(nm(g) == want for u, g in sh if u >= t and g)), None)
        # until the new pluck has a reading, the previous note stays on screen (no flicker): not a wrong note
        prev = nm(midi_hz(notes[i - 1])) if i else None
        held = [t - lo for t, f in sh if f and nm(f) == prev and (first is None or t - lo < first)]
        wrong = sorted({nm(f) for t, f in sh if f and nm(f) != want and not (nm(f) == prev and t - lo in held)})
        settled = [cents(f, midi_hz(m) * math.sqrt(1 + kw.get('B', 1e-4))) for t, f in sh if t > lo + 0.8 and f]
        err = f'{max(abs(e) for e in settled):.2f}' if settled else '-'
        if first is None or wrong: bad += 1
        hold = f', {prev} kept until {max(held):.2f} s' if held else ''
        print(f'  {want:4s} right from {first if first is None else round(first, 2)} s{hold}, worst after 0.8 s {err} c, others shown: {wrong}')
    end = len(notes) * dur
    off = next((round(t - end, 2) for t, f in r.shown if t > end and f == 0), None)
    print(f'  silence: blank after {off} s', flush=True)
    return bad

def recordings():
    d = os.environ.get('TUNER_SAMPLES', os.path.join(HERE, 'samples'))
    for name in sorted(os.listdir(d)):
        if not name.endswith('.f32'): continue
        x = np.fromfile(os.path.join(d, name), dtype=np.float32).astype(float)
        note = name.split('_')[1][:-4]
        n = NAMES.index(note[:-1]) + 12 * (int(note[-1]) + 1)
        r = Run(x, 48000)
        vals = [f for t, f in r.shown if 0.6 < t < 4 and f > 0]
        c = [cents(f, midi_hz(n)) for f in vals]
        slips = sum(1 for v in c if abs(v) > 600)
        print(f'{name[:-4]:20s} shown 0.6-4 s: median {np.median(c):+6.2f} c, spread {np.percentile(c, 95) - np.percentile(c, 5):5.2f} c, octave slips {slips}, readings {len(c)}', flush=True)

if __name__ == '__main__':
    if sys.argv[1:] == ['rec']:
        recordings()
    else:
        bad = 0
        bad += case('guitar', [40, 45, 50, 55, 59, 64], 1.2, [0.4] * 6, False, dict(B=1e-4))
        bad += case('guitar, strings ring on', [40, 45, 50, 55, 59, 64], 1.2, [0.4] * 6, True, dict(B=1e-4))
        bad += case('bass 5-string', [23, 28, 33, 38, 43], 1.6, [0.4] * 5, False, dict(B=3e-4, decay=2.0, pick=0.2))
        bad += case('bass, strings ring on', [23, 28, 33, 38, 43], 1.6, [0.4] * 5, True, dict(B=3e-4, decay=2.0, pick=0.2))
        bad += case('soft re-plucks', [40, 52, 40, 45, 64], 1.2, [0.4, 0.15, 0.2, 0.12, 0.1], False, dict(B=1e-4))
        print('cases with a wrong note shown:', bad)
