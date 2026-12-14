"""Animated version of the series reel: heading slams in, body words pop in one by one,
saffron underline sweep, synced punchy synthesized track.
usage: python3 animate.py "point text" out.mp4 [seed | music.mp3]"""
import sys, os, subprocess, math, random
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.signal import butter, lfilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from make_post import HEAD, BLUE, INK, F_HEAD, F_BODY, W, MAXW, wrap

FPS, DUR = 30, 10.0
H = 2170
SAFFRON = (255, 128, 0)
BPM = 120
BEAT = 60 / BPM

# timeline (s)
T_H1, T_H2 = 0.15, 0.65
T_BODY = 1.5
WORD_GAP = BEAT / 2  # one word per 8th note


def ease_out_back(x, s=1.9):
    x = min(max(x, 0), 1) - 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def ease_out(x):
    x = min(max(x, 0), 1)
    return 1 - (1 - x) ** 3


def text_sprite(text, font, fill):
    d = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    l, t, r, b = d.textbbox((0, 0), text, font=font, anchor="ls")
    pad = 20
    im = Image.new("RGBA", (r - l + 2 * pad, b - t + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((pad - l, pad - t), text, font=font, fill=fill, anchor="ls")
    # offset from baseline-left origin to sprite top-left
    return im, (l - pad, t - pad)


def paste(base, spr, off, x, y, alpha=1.0, scale=1.0):
    im = spr
    ox, oy = off
    if scale != 1.0:
        w, h = im.size
        im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BICUBIC)
        # scale around sprite centre
        cx, cy = x + ox + w / 2, y + oy + h / 2
        px, py = cx - im.size[0] / 2, cy - im.size[1] / 2
    else:
        px, py = x + ox, y + oy
    if alpha < 1.0:
        a = im.getchannel("A").point(lambda v: int(v * alpha))
        im = im.copy()
        im.putalpha(a)
    base.alpha_composite(im, (int(round(px)), int(round(py))))


def layout(text):
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    fh = ImageFont.truetype(F_HEAD, 128, layout_engine=ImageFont.Layout.RAQM)
    heads = []
    for i, ln in enumerate(HEAD.split("\n")):
        tw = d.textlength(ln, font=fh)
        spr, off = text_sprite(ln, fh, BLUE)
        heads.append((spr, off, (W - tw) / 2, 590 + 190 * i))
    for size in (74, 70, 66, 62, 58, 54):
        fb = ImageFont.truetype(F_BODY, size, layout_engine=ImageFont.Layout.RAQM)
        lines = wrap(d, text, fb, MAXW)
        lh = int(size * 1.42)
        if 1000 + lh * (len(lines) - 1) <= 1440:
            break
    else:
        raise SystemExit("TEXT OVERFLOW")
    words, y = [], 1000
    sp = d.textlength(" ", font=fb)
    line_ext = []
    for ln in lines:
        tw = d.textlength(ln, font=fb)
        x = (W - tw) / 2
        line_ext.append((x, x + tw, y))
        for w in ln.split(" "):
            spr, off = text_sprite(w, fb, INK)
            words.append((spr, off, x, y))
            x += d.textlength(w, font=fb) + sp
        y += lh
    return heads, words, line_ext, size


def render_frames(text):
    bg = Image.open(os.path.join(HERE, "template.png")).convert("RGBA")
    heads, words, line_ext, size = layout(text)
    t_words_end = T_BODY + WORD_GAP * len(words)
    t_line = t_words_end + 0.35
    cues = {"slam": [T_H1 + 0.12, T_H2 + 0.12], "words": [T_BODY + i * WORD_GAP for i in range(len(words))],
            "words_end": t_words_end, "line": t_line}
    frames = []
    for f in range(int(FPS * DUR)):
        t = f / FPS
        im = bg.copy()
        # heading slam: scale 1.7 -> 1 with overshoot, plus tiny shake on impact
        for i, (spr, off, x, y) in enumerate(heads):
            t0 = (T_H1, T_H2)[i]
            p = (t - t0) / 0.28
            if p <= 0:
                continue
            sc = 1.7 - 0.7 * ease_out_back(p)
            a = min(1.0, p * 2.5)
            shake = 0
            if 0.9 < p < 1.6:
                shake = math.sin(p * 60) * 6 * (1.6 - p)
            # gentle breathing after everything is in
            if t > t_line + 0.6:
                sc *= 1 + 0.012 * math.sin((t - t_line) * 2 * math.pi / (BEAT * 2))
            paste(im, spr, off, x + shake, y, a, sc)
        # body words: rise + fade + slight pop
        for i, (spr, off, x, y) in enumerate(words):
            t0 = T_BODY + i * WORD_GAP
            p = (t - t0) / 0.22
            if p <= 0:
                continue
            e = ease_out(p)
            paste(im, spr, off, x, y + 40 * (1 - e), min(1.0, p * 1.6), 1.15 - 0.15 * ease_out_back(p, 2.5))
        # saffron underline sweep under the last body line
        p = (t - t_line) / 0.35
        if p > 0:
            x0, x1, y = line_ext[-1]
            xe = x0 + (x1 - x0) * ease_out(p)
            d = ImageDraw.Draw(im)
            yy = y + int(size * 0.38)
            d.rounded_rectangle((x0, yy, max(x0 + 2, xe), yy + 12), radius=6, fill=SAFFRON + (255,))
        frames.append(im.convert("RGB").tobytes())
    return frames, cues


# ---------------- audio ----------------
SR = 44100


def bp(x, lo, hi):
    b, a = butter(2, [lo / (SR / 2), hi / (SR / 2)], "band")
    return lfilter(b, a, x)


def hp(x, c):
    b, a = butter(2, c / (SR / 2), "high")
    return lfilter(b, a, x)


def lp(x, c):
    b, a = butter(2, c / (SR / 2), "low")
    return lfilter(b, a, x)


def add(buf, sig, t, g=1.0):
    i = int(t * SR)
    if i >= len(buf):
        return
    n = min(len(sig), len(buf) - i)
    buf[i:i + n] += sig[:n] * g


def kick(dur=0.35, f0=150, f1=45):
    t = np.arange(int(dur * SR)) / SR
    f = f1 + (f0 - f1) * np.exp(-t * 28)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * np.exp(-t * 9)


def boom():
    t = np.arange(int(1.6 * SR)) / SR
    f = 35 + 90 * np.exp(-t * 14)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.6)
    n = lp(np.random.randn(len(t)), 1800) * np.exp(-t * 18) * 0.6
    return np.tanh((body + n) * 1.8)


def snare():
    t = np.arange(int(0.25 * SR)) / SR
    n = bp(np.random.randn(len(t)), 900, 7000) * np.exp(-t * 22)
    tone = np.sin(2 * np.pi * 190 * t) * np.exp(-t * 30) * 0.5
    return n + tone


def hat(open_=False):
    t = np.arange(int((0.18 if open_ else 0.05) * SR)) / SR
    return hp(np.random.randn(len(t)), 7000) * np.exp(-t * (14 if open_ else 70)) * 0.5


def riser(dur):
    t = np.arange(int(dur * SR)) / SR
    n = np.random.randn(len(t))
    out = np.zeros_like(n)
    segs = 24
    for k in range(segs):
        a, b = k * len(n) // segs, (k + 1) * len(n) // segs
        c = 400 + 7000 * (k / segs) ** 2
        out[a:b] = bp(n[a:b], c, min(c * 1.8, 20000))
    return out * (t / dur) ** 2


def bass_note(freq, dur):
    t = np.arange(int(dur * SR)) / SR
    saw = 2 * ((freq * t) % 1) - 1
    return lp(np.tanh(saw * 2), 420) * np.exp(-t * 6)


def make_audio(cues, path, seed=0):
    np.random.seed(seed)
    n = int(DUR * SR)
    mus = np.zeros(n)
    t = np.arange(n) / SR
    # dark drone A1/A2 with slow swell
    env = np.clip(t / 1.2, 0, 1) * np.clip((DUR - t) / 1.5, 0, 1)
    drone = (np.sin(2 * np.pi * 55 * t) + 0.5 * np.sin(2 * np.pi * 110.4 * t) + 0.25 * np.sin(2 * np.pi * 164.8 * t))
    mus += drone * env * 0.18
    # slams
    for s in cues["slam"]:
        add(mus, boom(), s - 0.02, 0.9)
    add(mus, riser(cues["slam"][0]), 0.0, 0.25)
    # groove from body start until line hit
    start, stop = T_BODY, cues["line"]
    # A minor pulse: A A A A | F F G G
    notes = [55, 55, 55, 55, 43.65, 43.65, 49, 49]
    k = 0
    tt = start
    while tt < stop - 0.01:
        step = k % 8
        if step % 2 == 0:
            add(mus, kick(), tt, 0.9)
        if step % 4 == 2:
            add(mus, snare(), tt, 0.45)
        add(mus, hat(step % 4 == 3), tt, 0.25)
        add(mus, bass_note(notes[(k // 2) % 8], WORD_GAP), tt, 0.35)
        tt += WORD_GAP
        k += 1
    # riser into the underline hit, then big impact and tail
    rd = min(1.6, stop - start)
    add(mus, riser(rd), stop - rd, 0.35)
    add(mus, boom(), stop, 1.0)
    add(mus, hat(True), stop, 0.4)
    # half-time outro: heavy kick every beat, snare every 2 beats
    tt, k = stop + BEAT * 2, 0
    while tt < DUR - 0.6:
        add(mus, kick(0.4, 120, 40), tt, 0.8)
        if k % 2 == 1:
            add(mus, snare(), tt, 0.35)
        add(mus, bass_note(55, BEAT), tt, 0.3)
        tt += BEAT
        k += 1
    # final hit
    add(mus, boom(), DUR - 0.9, 0.7)
    # simple stereo widening + reverb-ish tail
    rev = np.zeros_like(mus)
    for d, g in ((0.031, 0.35), (0.047, 0.3), (0.071, 0.22), (0.113, 0.15)):
        i = int(d * SR)
        rev[i:] += mus[:-i] * g
    L = mus + lp(rev, 5000) * 0.6
    R = np.concatenate([np.zeros(int(0.012 * SR)), mus[:-int(0.012 * SR)]]) * 0.15 + mus * 0.85 + lp(rev, 5000) * 0.6
    st = np.stack([L, R], 1)
    fade = np.clip((DUR - t) / 0.4, 0, 1)[:, None]
    st = np.tanh(st * 1.3) * fade
    st /= np.max(np.abs(st)) + 1e-9
    pcm = (st * 0.9 * 32767).astype("<i2")
    import wave
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())


def saw(freq, t):
    return 2 * ((freq * t) % 1) - 1


def thump(dur=0.22, f=55):
    t = np.arange(int(dur * SR)) / SR
    ff = f + 40 * np.exp(-t * 30)
    return np.sin(2 * np.pi * np.cumsum(ff) / SR) * np.exp(-t * 16)


def tick():
    t = np.arange(int(0.03 * SR)) / SR
    return bp(np.random.randn(len(t)), 2500, 6000) * np.exp(-t * 200)


def make_suspense(cues, path, seed=0):
    """Free-running suspense bed: dissonant tremolo strings, sub drone, heartbeat that speeds up,
    clock ticks, rising tension into one big hit, eerie tail. Not locked to the text beats."""
    np.random.seed(seed)
    n = int(DUR * SR)
    t = np.arange(n) / SR
    tens = np.clip(t / 8.4, 0, 1) ** 1.6  # tension curve 0 -> 1 until the hit
    # sub drone, minor second beating (E1 + F1)
    drone = np.sin(2 * np.pi * 41.2 * t) + 0.8 * np.sin(2 * np.pi * 43.65 * t)
    mus = drone * (0.07 + 0.12 * tens)
    # string cluster E3 F3 Bb3 B3, detuned saws, filter opens, tremolo speeds up
    cl = np.zeros(n)
    for f in (164.8, 174.6, 233.1, 246.9):
        for det in (-0.4, 0.0, 0.45):
            cl += saw(f + det, t + np.random.rand())
    cl /= 12
    seg = 40
    out = np.zeros(n)
    for k in range(seg):
        a, b = k * n // seg, (k + 1) * n // seg
        c = 350 + 3200 * (np.clip(((a + b) / 2 / SR) / 8.4, 0, 1)) ** 2
        out[a:b] = lp(cl[a:b], c)
    trem_rate = 5 + 9 * tens
    trem = 0.55 + 0.45 * np.sin(2 * np.pi * np.cumsum(trem_rate) / SR)
    mus += out * trem * (0.08 + 0.5 * tens) * np.clip(t / 0.8, 0, 1)
    # eerie high tones from 3 s
    hi_env = np.clip((t - 3.0) / 2.5, 0, 1) * 0.08
    vib = 4 * np.sin(2 * np.pi * 5.2 * t)
    mus += (np.sin(2 * np.pi * np.cumsum(1318.5 + vib) / SR) + np.sin(2 * np.pi * 1396.9 * t)) * hi_env
    # opening hit with the heading
    add(mus, boom(), cues["slam"][0], 0.9)
    # heartbeat: lub-dub, 66 -> 120 bpm
    tt = 1.2
    while tt < 8.3:
        bpm = 66 + 54 * min(1, tt / 8.3) ** 1.5
        g = 0.35 + 0.45 * min(1, tt / 8.3)
        add(mus, thump(), tt, g)
        add(mus, thump(0.18, 50), tt + 0.16, g * 0.7)
        tt += 60 / bpm
    # clock ticks, steady 1 per second, independent of everything else
    tt = 2.0
    while tt < 8.4:
        add(mus, tick(), tt, 0.35)
        tt += 0.5
    # noise riser into the big hit, then cut and eerie tail
    T_HIT = 8.45
    add(mus, riser(2.6), T_HIT - 2.6, 0.45)
    cut = np.ones(n)
    i = int(T_HIT * SR)
    cut[i:] = 0.12  # bed collapses after the hit
    mus *= cut
    add(mus, boom(), T_HIT, 1.6)
    add(mus, hat(True), T_HIT, 0.5)
    # reverb-ish tail
    rev = np.zeros_like(mus)
    for d, g in ((0.043, 0.4), (0.067, 0.33), (0.101, 0.27), (0.149, 0.2), (0.211, 0.14)):
        k = int(d * SR)
        rev[k:] += mus[:-k] * g
    rev = lp(rev, 4000)
    off = int(0.015 * SR)
    L = mus + rev * 0.7
    R = np.concatenate([np.zeros(off), mus[:-off]]) * 0.2 + mus * 0.8 + rev * 0.75
    st = np.stack([L, R], 1)
    fade = (np.clip(t / 0.05, 0, 1) * np.clip((DUR - t) / 0.5, 0, 1))[:, None]
    st = np.tanh(st * 1.2) * fade
    st /= np.max(np.abs(st)) + 1e-9
    pcm = (st * 0.9 * 32767).astype("<i2")
    import wave
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())


def build(text, mp4, seed=0, music=None):
    """music: path to an audio file to use as the bed; None = synthesized suspense bed."""
    frames, cues = render_frames(text)
    wav = mp4 + ".wav"
    if music:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", music, "-t", str(DUR),
                        "-af", f"afade=t=out:st={DUR - 0.6}:d=0.6", "-ar", str(SR), "-ac", "2", wav], check=True)
    else:
        make_suspense(cues, wav, seed)
    tmp = mp4 + ".tmp.mp4"
    p = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", wav,
        "-filter_complex", "[0:v]scale=1080:1920:flags=lanczos,format=yuv420p[v];[1:a]alimiter=limit=0.89:level=false,volume=2dB[a]",
        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
        "-c:a", "aac", "-b:a", "192k", "-t", str(DUR), "-movflags", "+faststart", tmp,
    ], stdin=subprocess.PIPE)
    for fr in frames:
        p.stdin.write(fr)
    p.stdin.close()
    if p.wait():
        raise SystemExit("ffmpeg failed")
    os.replace(tmp, mp4)
    os.remove(wav)


if __name__ == "__main__":
    arg = sys.argv[3] if len(sys.argv) > 3 else "0"
    if arg.isdigit():
        build(sys.argv[1], sys.argv[2], int(arg))
    else:
        build(sys.argv[1], sys.argv[2], music=arg)
    print("ok")
