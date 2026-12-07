# Test signals for the tuner: pure tones, and plucked strings built from partials the way a real string makes them
# (stiff strings: partial k at k*f0*sqrt(1+B*k^2); higher partials die away faster; a pick position shapes the
# partial levels; a short noisy attack; hum and noise).
import numpy as np

A4 = 440.0


def midi_hz(m, a4=A4):
    return a4 * 2 ** ((m - 69) / 12)


def tone(f, sr, dur=1.5, amp=0.3, noise=0.0, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(sr * dur)) / sr
    x = amp * np.sin(2 * np.pi * f * t + 0.3)
    return x + noise * rng.standard_normal(len(t))


def pluck(f0, sr, dur=2.0, B=1e-4, partials=30, pick=0.13, fund_db=0.0, decay=1.2,
          noise=0.001, hum=0.0, amp=0.4, seed=1, vibrato_cents=0.0, lp=None):
    """A plucked string. f0 is the string's ideal frequency; its first partial sounds at f0*sqrt(1+B).
    fund_db lowers the first partial (a bass through a small speaker). Returns (signal, first-partial Hz)."""
    rng = np.random.default_rng(seed)
    n = int(sr * dur)
    t = np.arange(n) / sr
    x = np.zeros(n)
    vib = 1.0 + (2 ** (vibrato_cents / 1200) - 1) * np.sin(2 * np.pi * 5.0 * t) if vibrato_cents else 1.0
    for k in range(1, partials + 1):
        fk = k * f0 * np.sqrt(1 + B * k * k)
        if lp and fk > lp:
            break
        if fk > sr * 0.45:
            break
        a = abs(np.sin(np.pi * k * pick)) / k
        if k == 1:
            a *= 10 ** (fund_db / 20)
        tau = decay / (1 + 0.15 * k * k ** 0.5 * (fk / 1000 + 0.2))
        ph = rng.uniform(0, 2 * np.pi)
        if np.isscalar(vib):
            x += a * np.exp(-t / tau) * np.sin(2 * np.pi * fk * t + ph)
        else:
            phase = 2 * np.pi * fk * np.cumsum(vib) / sr
            x += a * np.exp(-t / tau) * np.sin(phase + ph)
    # the pick: a short burst of noise
    att = int(0.004 * sr)
    x[:att] += 0.3 * rng.standard_normal(att) * np.linspace(1, 0, att)
    x *= amp / max(1e-9, np.max(np.abs(x)))
    x += noise * rng.standard_normal(n)
    if hum:
        x += hum * np.sin(2 * np.pi * 60 * t)
    return x, f0 * np.sqrt(1 + B)
