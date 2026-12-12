"""Original instrumental music for a 10 second reel. Different seed gives a different
key, chord progression, tempo and pluck pattern, so the 10 daily reels do not sound alike.
No samples, no copyrighted material: everything is synthesized."""
import numpy as np
from scipy import signal
from scipy.io import wavfile

SR = 44100
DUR = 10.0
IMPACT_T = 5.0  # moment the stat cards pop in

# (root midi, quality) progressions
PROGRESSIONS = [
    [(57, "m"), (53, "M"), (60, "M"), (55, "M")],   # Am F C G
    [(52, "m"), (60, "M"), (55, "M"), (50, "M")],   # Em C G D
    [(62, "m"), (58, "M"), (53, "M"), (60, "M")],   # Dm Bb F C
    [(57, "m"), (55, "M"), (53, "M"), (52, "M")],   # Am G F E
    [(59, "m"), (55, "M"), (50, "M"), (57, "M")],   # Bm G D A
    [(55, "m"), (51, "M"), (58, "M"), (53, "M")],   # Gm Eb Bb F
]
PLUCK_PATTERNS = [[1, 2, 3, 2, 1, 3, 2, 3], [1, 3, 2, 3, 1, 2, 3, 2], [2, 3, 1, 3, 2, 3, 1, 2]]
BPMS = [92, 100, 108, 116]


def _f(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def _triad(root, q):
    third = 3 if q == "m" else 4
    return [_f(root - 12), _f(root), _f(root + third), _f(root + 7)]


def _lp(x, fc, order=2):
    b, a = signal.butter(order, fc / (SR / 2), "low")
    return signal.lfilter(b, a, x)


def _hp(x, fc, order=2):
    b, a = signal.butter(order, fc / (SR / 2), "high")
    return signal.lfilter(b, a, x)


def make_music(seed, path):
    rng = np.random.default_rng(seed)
    prog = PROGRESSIONS[seed % len(PROGRESSIONS)]
    bpm = BPMS[(seed // 2) % len(BPMS)]
    pat = PLUCK_PATTERNS[seed % len(PLUCK_PATTERNS)]
    beat = 60.0 / bpm
    chord_len = beat * 4
    chords = [_triad(r, q) for r, q in prog]

    N = int(SR * DUR)
    t = np.arange(N) / SR
    L = np.zeros(N)
    R = np.zeros(N)

    def add(buf, sig, start, gain=1.0):
        i = int(start * SR)
        if i >= N or i < 0:
            return
        e = min(N, i + len(sig))
        buf[i:e] += sig[: e - i] * gain

    def chord_at(time):
        return chords[min(int(time // chord_len), len(chords) - 1) % len(chords)]

    # pad
    pad_l = np.zeros(N)
    pad_r = np.zeros(N)
    n_chords = int(DUR // chord_len) + 1
    for ci in range(n_chords):
        ch = chords[ci % len(chords)]
        d = chord_len + 0.7
        tt = np.arange(int(SR * d)) / SR
        env = np.clip(np.minimum(tt / 0.7, 1) * np.minimum((d - tt) / 0.9, 1), 0, 1)
        for f in ch:
            for det, pan in ((-0.6, 0), (0.0, 0.5), (0.7, 1)):
                ff = f * (1 + det / 100)
                w = (np.sin(2 * np.pi * ff * tt) + 0.35 * np.sin(2 * np.pi * 2 * ff * tt)
                     + 0.15 * np.sin(2 * np.pi * 3 * ff * tt)) * env * 0.05
                add(pad_l, w * (1 - 0.4 * pan), ci * chord_len)
                add(pad_r, w * (0.6 + 0.4 * pan), ci * chord_len)
    sw = 0.55 + 0.45 * np.minimum(t / 3, 1)
    L += _lp(pad_l, 2200) * sw
    R += _lp(pad_r, 2200) * sw

    # plucks
    step = beat / 2
    k = 0
    st = 0.9
    while st < DUR - 0.3:
        ch = chord_at(st)
        f = ch[pat[k % 8]] * 2
        d = 0.9
        tt = np.arange(int(SR * d)) / SR
        pl = (np.sin(2 * np.pi * f * tt) + 0.4 * np.sin(2 * np.pi * 2 * f * tt)
              + 0.2 * np.sin(2 * np.pi * 3.01 * f * tt)) * np.exp(-tt * 5.5)
        pl *= 0.085 * (1 + 0.12 * np.sin(k))
        pan = 0.5 + 0.35 * np.sin(k * 1.3)
        add(L, pl, st, 1 - 0.5 * pan + 0.25)
        add(R, pl, st, 0.5 + 0.5 * pan)
        k += 1
        st += step

    # kick grid aligned so a beat lands exactly on the impact
    d = 0.35
    tt = np.arange(int(SR * d)) / SR
    fr = 45 + 90 * np.exp(-tt * 28)
    kick = np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-tt * 9)
    b = IMPACT_T
    while b - beat >= 2.2:
        b -= beat
    while b < DUR - 0.6:
        g = 0.55 if b < IMPACT_T - 0.01 else 0.72
        add(L, kick, b, g)
        add(R, kick, b, g)
        b += beat

    # hats on off beats
    tt = np.arange(int(SR * 0.07)) / SR
    hat = _hp(rng.standard_normal(len(tt)), 7000) * np.exp(-tt * 70)
    b = IMPACT_T - beat / 2
    while b - beat >= 3.0:
        b -= beat
    while b < DUR - 0.6:
        add(L, hat, b, 0.10)
        add(R, hat, b, 0.10)
        b += beat

    # bass on chord roots
    for ci in range(n_chords):
        s0 = max(chord_len * ci, 2.4)
        s1 = min(chord_len * (ci + 1), DUR)
        if s0 >= s1:
            continue
        dd = s1 - s0
        tt = np.arange(int(SR * dd)) / SR
        ba = (np.sin(2 * np.pi * chords[ci % len(chords)][0] * tt)
              * np.minimum(tt / 0.05, 1) * np.minimum((dd - tt) / 0.12, 1) * 0.20)
        add(L, ba, s0)
        add(R, ba, s0)

    # riser into impact
    rd = 1.2
    tt = np.arange(int(SR * rd)) / SR
    ris = _hp(rng.standard_normal(len(tt)), 1500) * (tt / rd) ** 2.2 * 0.22
    add(L, ris, IMPACT_T - rd)
    add(R, ris, IMPACT_T - rd)
    # impact
    tt = np.arange(int(SR * 2.0)) / SR
    sub = np.sin(2 * np.pi * (38 + 60 * np.exp(-tt * 6)) * tt) * np.exp(-tt * 2.2) * 0.55
    crash = _lp(_hp(rng.standard_normal(len(tt)), 2500), 9000) * np.exp(-tt * 3.2) * 0.20
    add(L, sub + crash, IMPACT_T)
    add(R, sub + crash, IMPACT_T)
    # intro whoosh
    tt = np.arange(int(SR * 0.7)) / SR
    wh = _lp(rng.standard_normal(len(tt)), 3000) * np.sin(np.pi * tt / 0.7) ** 2 * 0.10
    add(L, wh, 0.95)
    add(R, wh, 0.95)
    # end bell
    tt = np.arange(int(SR * 1.0)) / SR
    bell = sum(np.sin(2 * np.pi * f * tt) * a for f, a in ((880, 1), (1320, 0.5), (1760, 0.3)))
    bell = bell * np.exp(-tt * 4.5) * 0.10
    add(L, bell, 8.9)
    add(R, bell, 8.9)

    # reverb
    def ir(sd):
        r = np.random.default_rng(sd)
        n = int(SR * 1.4)
        x = r.standard_normal(n) * np.exp(-np.arange(n) / SR * 3.2)
        return _lp(x, 5500)

    wl = signal.fftconvolve(L, ir(seed * 2 + 1))[:N]
    wr = signal.fftconvolve(R, ir(seed * 2 + 2))[:N]
    wl /= np.max(np.abs(wl)) + 1e-9
    wr /= np.max(np.abs(wr)) + 1e-9
    L = L + wl * 0.10 * np.max(np.abs(L))
    R = R + wr * 0.10 * np.max(np.abs(R))

    s = np.stack([L, R], 1)
    s = np.tanh(s * 1.4) / np.tanh(1.4)
    s *= (np.minimum(t / 0.05, 1) * np.minimum((DUR - t) / 0.9, 1))[:, None]
    s *= 0.89 / np.max(np.abs(s))
    wavfile.write(str(path), SR, (s * 32767).astype(np.int16))
    return path
