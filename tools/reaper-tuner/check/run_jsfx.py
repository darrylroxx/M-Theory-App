# The tuner effect's own script, run on the same test signals as the prototype.
import sys, os, math, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import eel2py
from signals import tone, pluck, midi_hz

JSFX = os.path.join(HERE, '..', 'M-Theory Tuner.jsfx')


def cents(f, ref):
    return 1200 * math.log2(f / ref)


class HostRun:
    """The same, through a real JSFX engine: TUNER_HOST names a host program built on ysfx (which compiles the
    script with REAPER's own EEL2 compiler from WDL). See host/tunerhost.cpp."""
    def __init__(self, sig, sr, right=None, sliders=None, block=256):
        import subprocess, tempfile
        sig = np.asarray(sig, float)
        right = sig if right is None else np.asarray(right, float)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'in.f64')
            np.stack([sig, right], axis=1).astype('<f8').tofile(path)
            cmds = [f'load {JSFX}']
            for k, v in (sliders or {}).items():
                cmds.append(f'slider {int(k.replace("slider", ""))} {v}')
            cmds += [f'srate {sr}', f'process {path} 2', 'quit']
            res = subprocess.run([os.environ['TUNER_HOST']], input='\n'.join(cmds) + '\n', capture_output=True,
                                 text=True, timeout=3600)
            if 'COMPILED 1' not in res.stdout:
                raise RuntimeError('the engine did not compile the effect:\n' + res.stdout[-3000:] + res.stderr[-3000:])
            self.shown = []
            for line in res.stdout.splitlines():
                if line.startswith('A '):
                    p = line.split()   # A seconds shown [more]
                    self.shown.append((float(p[1]), float(p[2])))
                elif line.startswith('LOG'):
                    print(line)
            o = np.fromfile(path + '.out', dtype='<f8').reshape(-1, 2)
            self.out = (o[:, 0], o[:, 1])
        self.sr = sr


class Run:
    """The effect, fed a signal; .shown = [(seconds, Hz shown or 0)] after each analysis."""
    def __new__(cls, *a, **kw):
        if os.environ.get('TUNER_HOST'):
            return HostRun(*a, **kw)
        return super().__new__(cls)

    def __init__(self, sig, sr, right=None, sliders=None, block=256):
        fx = eel2py.Effect(JSFX, srate=sr)
        for k, v in (sliders or {}).items():
            fx[k] = v
        fx.run('init')
        fx.run('slider')
        self.fx, self.sr = fx, sr
        self.shown = []
        seen = [fx['ana_count']]

        def after(n):
            if fx['ana_count'] != seen[0]:
                seen[0] = fx['ana_count']
                self.shown.append((n / sr, fx['disp']))
        fx.after_block = after
        self.out = fx.process(sig, right, block=block)


def report(name, sig, sr, truth, **kw):
    r = Run(sig, sr, **kw)
    shown = [(t, f) for t, f in r.shown if t > 1.0 and f > 0]
    if not shown:
        print(f'{name:34s} NO READING', flush=True)
        return None
    errs = [cents(f, truth) for _, f in shown]
    octave = sum(1 for _, f in r.shown if f > 0 and abs(cents(f, truth)) > 600)
    worst = max(abs(e) for e in errs)
    settle = None
    for i, (t, f) in enumerate(r.shown):
        if f > 0 and all(g > 0 and abs(cents(g, truth)) <= 1.0 for _, g in r.shown[i:]):
            settle = t
            break
    st = f'{settle:4.2f}s' if settle is not None else ' never'
    print(f'{name:34s} shown worst {worst:5.2f} c  mean {np.mean(errs):+5.2f} c  within 1 c from {st}  octave {octave}', flush=True)
    return float(np.mean(errs)), worst, octave


GUITAR = [40, 45, 50, 55, 59, 64]
BASS5 = [23, 28, 33, 38, 43]
EXTRA = [35, 26, 48, 76, 88]


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'quick'
    rows = []
    t0 = time.time()
    if mode == 'speed':
        report('tone 48k E2', tone(midi_hz(40), 48000, 1.5, 0.3, 0.001), 48000, midi_hz(40))
        print(f'{time.time() - t0:.1f} s for 1.5 s of sound')
        return
    if mode in ('tones', 'all'):
        for sr in (44100, 48000, 96000):
            for m in [23, 28, 40, 45, 55, 64, 88]:
                f = midi_hz(m) * 2 ** (7.3 / 1200)
                rows.append(report(f'tone {sr} m{m} +7.3c', tone(f, sr, 1.5, 0.3, 0.001), sr, f))
    if mode in ('pluck', 'all'):
        sr = 48000
        for m in GUITAR + [35]:
            x, f1 = pluck(midi_hz(m), sr, 2.5, B=1e-4)
            rows.append(report(f'guitar m{m} B1e-4', x, sr, f1))
        for m in BASS5 + [26]:
            x, f1 = pluck(midi_hz(m), sr, 3.0, B=3e-4, decay=2.0, pick=0.2)
            rows.append(report(f'bass m{m} B3e-4', x, sr, f1))
            x, f1 = pluck(midi_hz(m), sr, 3.0, B=3e-4, decay=2.0, pick=0.2, fund_db=-14)
            rows.append(report(f'bass m{m} weak fund -14dB', x, sr, f1))
        for m in (23, 28, 43):
            x, f1 = pluck(midi_hz(m), sr, 3.0, B=3e-4, decay=2.0, pick=0.2, noise=0.01, hum=0.02)
            rows.append(report(f'bass m{m} noise+hum', x, sr, f1))
    rows = [r for r in rows if r]
    if rows:
        print(f'\n{len(rows)} cases: worst shown error after 1 s {max(r[1] for r in rows):.2f} c; '
              f'worst mean {max(abs(r[0]) for r in rows):.2f} c; octave slips {sum(r[2] for r in rows)}; '
              f'{time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
