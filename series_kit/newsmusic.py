"""Synthesized "breaking news" style beds (urgent ostinato, timpani hits, brass chords,
ticking, news chime, stinger). All original, generated from code, no samples.
usage: python3 newsmusic.py OUTDIR  -> writes news_01.mp3 .. news_05.mp3 (10.5 s each)"""
import sys, os, subprocess, wave
import numpy as np
from scipy.signal import butter, lfilter

SR = 44100
DUR = 10.5


def _f(x, kind, c):
    b, a = butter(2, np.array(c) / (SR / 2), kind)
    return lfilter(b, a, x)


def lp(x, c): return _f(x, "low", c)
def hp(x, c): return _f(x, "high", c)
def bp(x, lo, hi): return _f(x, "band", [lo, hi])


def midi(m): return 440 * 2 ** ((m - 69) / 12)


def tt(d): return np.arange(int(d * SR)) / SR


def add(buf, sig, t, g=1.0, pan=0.0):
    i = int(t * SR)
    if i >= buf.shape[0] or i < 0:
        return
    n = min(len(sig), buf.shape[0] - i)
    l, r = np.sqrt(0.5 * (1 - pan)), np.sqrt(0.5 * (1 + pan))
    buf[i:i + n, 0] += sig[:n] * g * l
    buf[i:i + n, 1] += sig[:n] * g * r


def saw(f, t, ph=0.0): return 2 * ((f * t + ph) % 1) - 1


# --- instruments ---
def pluck(f, d, bright=2500):
    t = tt(d)
    x = sum(saw(f * k, t, np.random.rand()) for k in (0.997, 1.0, 1.004)) / 3
    x += 0.4 * np.sign(np.sin(2 * np.pi * f / 2 * t))
    env = np.exp(-t * 18) * np.clip(t / 0.003, 0, 1)
    return lp(x * env, bright)


def brass(freqs, d, cutoff=1400):
    t = tt(d)
    x = sum(saw(f * det, t, np.random.rand()) for f in freqs for det in (0.996, 1.0, 1.005))
    x /= len(freqs) * 3
    env = np.clip(t / 0.06, 0, 1) * np.clip((d - t) / 0.15, 0, 1)
    sweep = np.linspace(cutoff * 0.4, cutoff, len(t))
    out = np.zeros_like(x)
    seg = 8
    for k in range(seg):
        a, b = k * len(t) // seg, (k + 1) * len(t) // seg
        out[a:b] = lp(x[a:b], sweep[(a + b) // 2])
    return np.tanh(out * env * 1.6)


def timpani(f=55, d=1.4):
    t = tt(d)
    ff = f * (1 + 0.5 * np.exp(-t * 25))
    body = np.sin(2 * np.pi * np.cumsum(ff) / SR) * np.exp(-t * 3.2)
    body += 0.4 * np.sin(2 * np.pi * np.cumsum(ff * 1.5) / SR) * np.exp(-t * 5)
    n = lp(np.random.randn(len(t)), 1200) * np.exp(-t * 25) * 0.7
    return np.tanh((body + n) * 1.5)


def kick():
    t = tt(0.3)
    f = 45 + 110 * np.exp(-t * 30)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 10)


def snare():
    t = tt(0.22)
    return bp(np.random.randn(len(t)), 1200, 8000) * np.exp(-t * 20) + np.sin(2 * np.pi * 200 * t) * np.exp(-t * 35) * 0.5


def hat(o=False):
    t = tt(0.16 if o else 0.04)
    return hp(np.random.randn(len(t)), 8000) * np.exp(-t * (16 if o else 90)) * 0.5


def tick(f=2200):
    t = tt(0.025)
    return np.sin(2 * np.pi * f * t) * np.exp(-t * 220)


def bell(f, d=1.2):
    t = tt(d)
    mod = np.sin(2 * np.pi * f * 3.5 * t) * 2.2 * np.exp(-t * 4)
    return np.sin(2 * np.pi * f * t + mod) * np.exp(-t * 3) * np.clip(t / 0.002, 0, 1)


def riser(d):
    t = tt(d)
    n = np.random.randn(len(t))
    out = np.zeros_like(n)
    seg = 24
    for k in range(seg):
        a, b = k * len(n) // seg, (k + 1) * len(n) // seg
        c = 300 + 8000 * (k / seg) ** 2
        out[a:b] = bp(n[a:b], c, min(c * 1.8, 19000))
    return out * (t / d) ** 2


def stab(freqs):
    return brass(freqs, 0.25, 3000) + timpani(freqs[0] / 2, 0.8) * 0.6


# --- variants ---
# key root (midi), bpm, ostinato (scale degrees in semitones, 16 steps), chords (root offsets, minor/major),
# chime motif (semitones over root+24)
VARIANTS = [
    dict(root=45, bpm=128, ost=[0, 12, 7, 12, 0, 12, 7, 12, 0, 12, 8, 12, 0, 12, 7, 12],
         prog=[(0, "m"), (8, "M"), (5, "m"), (7, "M")], chime=[12, 7, 3, 0], seed=1),
    dict(root=50, bpm=136, ost=[0, 0, 12, 0, 7, 0, 12, 0, 3, 0, 12, 0, 7, 0, 10, 0],
         prog=[(0, "m"), (0, "m"), (3, "M"), (10, "M")], chime=[0, 7, 12, 10], seed=2),
    dict(root=43, bpm=120, ost=[0, 7, 12, 7, 0, 7, 12, 15, 0, 7, 12, 7, 0, 7, 14, 12],
         prog=[(0, "m"), (8, "M"), (3, "M"), (7, "M")], chime=[7, 12, 15, 12], seed=3),
    dict(root=48, bpm=140, ost=[0, 12, 0, 12, 3, 15, 3, 15, 5, 17, 5, 17, 7, 19, 7, 19],
         prog=[(0, "m"), (5, "m"), (8, "M"), (7, "M")], chime=[12, 15, 19, 24], seed=4),
    dict(root=46, bpm=116, ost=[0, 3, 7, 12, 7, 3, 0, 3, 0, 3, 7, 12, 8, 7, 3, 2],
         prog=[(0, "m"), (10, "M"), (8, "M"), (7, "M")], chime=[0, 12, 7, 3], seed=5),
]


def chord(root, q):
    return [midi(root), midi(root + (3 if q == "m" else 4)), midi(root + 7), midi(root + 12)]


def render(v):
    np.random.seed(v["seed"])
    n = int(DUR * SR)
    buf = np.zeros((n, 2))
    s16 = 60 / v["bpm"] / 4
    bar = s16 * 16
    R = v["root"]
    T_END = DUR - 1.7  # stinger time
    # intro: news chime + timpani hit + riser
    for i, iv in enumerate(v["chime"]):
        add(buf, bell(midi(R + 24 + iv)), 0.05 + i * s16 * 2, 0.35, pan=(-0.3 + 0.2 * i))
    add(buf, timpani(midi(R - 12)), 0.05, 0.9)
    start = 0.05 + len(v["chime"]) * s16 * 2
    add(buf, riser(start), 0, 0.2)
    # main groove
    step, t = 0, start
    while t < T_END - 1e-3:
        b = step // 16
        cr, q = v["prog"][b % len(v["prog"])]
        s = step % 16
        # ostinato (stereo alternating)
        add(buf, pluck(midi(R + 12 + cr + v["ost"][s]), s16 * 1.2), t, 0.32, pan=0.35 if s % 2 else -0.35)
        # bass on 8ths
        if s % 2 == 0:
            add(buf, pluck(midi(R - 12 + cr), s16 * 2, 500), t, 0.45)
        # brass chord at bar start, hits on beat 1 and the "and" of 3
        if s == 0:
            add(buf, brass(chord(R + cr, q), bar * 0.95), t, 0.28)
            add(buf, timpani(midi(R - 12 + cr)), t, 0.6)
        if s == 10:
            add(buf, timpani(midi(R - 12 + cr)), t, 0.35)
        # drums
        if s in (0, 6, 8, 11):
            add(buf, kick(), t, 0.7)
        if s in (4, 12):
            add(buf, snare(), t, 0.45)
        add(buf, hat(s % 4 == 2), t, 0.18, pan=0.2)
        # urgent ticking
        if s % 2 == 0:
            add(buf, tick(2400 if s % 8 == 0 else 1800), t, 0.15, pan=-0.5)
        t += s16
        step += 1
    # pre-stinger riser + snare roll
    add(buf, riser(1.2), T_END - 1.2, 0.35)
    r = T_END - 0.5
    k = 0
    while r < T_END:
        add(buf, snare(), r, 0.15 + 0.4 * k / 16)
        r += 0.5 / 16
        k += 1
    # stinger: big chord + timpani + chime
    cr0, q0 = v["prog"][0]
    add(buf, brass(chord(R, q0) + [midi(R - 12)], 1.5, 2500), T_END, 0.55)
    add(buf, timpani(midi(R - 12), 1.8), T_END, 1.0)
    add(buf, hat(True), T_END, 0.5)
    add(buf, bell(midi(R + 24 + v["chime"][-1]), 1.6), T_END, 0.3)
    # reverb-ish
    rev = np.zeros_like(buf)
    for d, g, ch in ((0.037, 0.3, 0), (0.051, 0.3, 1), (0.083, 0.22, 0), (0.109, 0.22, 1), (0.157, 0.15, 0), (0.193, 0.15, 1)):
        i = int(d * SR)
        rev[i:, ch] += buf[:-i, 1 - ch] * g
    buf += lp(rev.T, 5000).T * 0.8
    t = np.arange(n) / SR
    fade = np.clip((DUR - t) / 0.6, 0, 1)[:, None]
    buf = np.tanh(buf * 1.4) * fade
    buf /= np.max(np.abs(buf)) + 1e-9
    return (buf * 0.92 * 32767).astype("<i2")


def write(pcm, path):
    wav = path + ".wav"
    with wave.open(wav, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-af", "loudnorm=I=-12:TP=-1",
                    "-ar", "44100", "-b:a", "192k", path], check=True)
    os.remove(wav)


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    for i, v in enumerate(VARIANTS, 1):
        write(render(v), os.path.join(out, f"news_{i:02d}.mp3"))
        print("ok", i)
