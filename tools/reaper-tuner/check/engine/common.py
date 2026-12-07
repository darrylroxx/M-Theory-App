# Runs the tuner in a real JSFX engine: tunerhost (tunerhost.cpp, built on ysfx, which compiles the script with
# the EEL2 compiler from WDL, the same one REAPER uses). Set TUNER_HOST to the built program, or put it here.
import os, sys, math, subprocess, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
JSFX = os.path.abspath(os.path.join(HERE, '..', '..', 'M-Theory Tuner.jsfx'))
HOST = os.environ.get('TUNER_HOST', os.path.join(HERE, 'tunerhost'))
SAMPLES = os.environ.get('TUNER_SAMPLES', os.path.join(HERE, '..', 'samples'))
NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']


def cents(f, ref):
    return 1200 * math.log2(f / ref)


def note_name(f):
    n = int(round(69 + 12 * math.log2(f / 440)))
    return f'{NAMES[n % 12]}{n // 12 - 1}'


def st(x):
    return (x, x)


def host(steps, jsfx=None):
    """steps: command strings, or (left, right) signals to process. Returns ([rows per signal], other lines).
    A row is (seconds, Hz shown or 0, hop level dB, latest reading Hz, extras dict)."""
    if not os.path.exists(HOST):
        sys.exit(f'no engine: build tunerhost.cpp (see the README) and set TUNER_HOST to it ({HOST} not found)')
    with tempfile.TemporaryDirectory() as d:
        cmds, n = [f'load {jsfx or JSFX}'], 0
        for s in steps:
            if isinstance(s, str):
                cmds.append(s)
            else:
                path = os.path.join(d, f'in{n}.f64'); n += 1
                np.stack([s[0], s[1]], axis=1).astype('<f8').tofile(path)
                cmds.append(f'process {path} 2')
        cmds.append('quit')
        res = subprocess.run([HOST], input='\n'.join(cmds) + '\n', capture_output=True, text=True, timeout=1200)
    if 'COMPILED 1' not in res.stdout:
        sys.exit('the engine did not compile the effect:\n' + res.stdout[-3000:] + res.stderr[-3000:])
    runs, cur, other = [], [], []
    for line in res.stdout.splitlines():
        if line.startswith('A '):
            p = line.split()
            extra = dict(q.split('=') for q in p[6:])
            cur.append((float(p[1]), float(p[2]), float(p[3]), float(p[4]), extra))
        elif line.startswith('PROCESSED'):
            runs.append(cur); cur = []
        elif line.startswith(('LOG', 'VAR', 'NOVAR', 'MENU')):
            other.append(line)
    return runs, other


def shown(rows):
    return [(r[0], r[1]) for r in rows]


def recordings():
    """(name, MIDI note, signal) for each recording in SAMPLES (48 kHz mono float32, named like bass-electric_E1.f32)."""
    out = []
    if not os.path.isdir(SAMPLES):
        return out
    for name in sorted(os.listdir(SAMPLES)):
        if name.endswith('.f32'):
            note = name.split('_')[1][:-4]
            n = NAMES.index(note[:-1]) + 12 * (int(note[-1]) + 1)
            out.append((name[:-4], n, np.fromfile(os.path.join(SAMPLES, name), dtype=np.float32).astype(float)))
    return out
