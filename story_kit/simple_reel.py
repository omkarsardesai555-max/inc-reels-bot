"""Simple, punchy reel: one idea per screen, big text, one photo per screen.

  1. HOOK     (0-2.0 s)   claimant's face + headline
  2. CONTEXT  (2.0-5.0)   "काय प्रकरण?" + one sentence
  3. CLAIM    (5.0-8.0)   "<claim_by> म्हणाले:" + their words
  4. FACT     (8.0-11.5)  "पण सत्य:" + fact, verdict stamp slams
  5. PUNCH    (11.5-13.3) one angry line

usage: python3 simple_reel.py reel.json out.mp4 out.jpg [--style auto|N] [--no-music]
reel.json: time, headline, context, claim_by, claim, fact, verdict, punch, photos [raut/main, claimant]
Variety between posts comes from STYLES (photo treatment, accent colour, text position, font),
picked by --style auto (least recently used across media/scam and media/manual manifests, key "style").
Prints STYLE=<n>.
"""
import sys, os, json, glob, math, subprocess, argparse
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance, ImageOps, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import photo_reel as pr

W, H, FPS = 1080, 1920, 30
WHITE, BLACK = (255, 255, 255), (0, 0, 0)
SCENES = [("hook", 2.0), ("context", 3.0), ("claim", 3.0), ("fact", 3.5), ("punch", 1.8)]

# photo treatment, accent, text position, headline font
STYLES = [
    {"treat": "red",   "acc": (255, 214, 0),  "pos": "bottom", "font": "mxb"},
    {"treat": "bw",    "acc": (255, 120, 0),  "pos": "center", "font": "pxb"},
    {"treat": "color", "acc": (255, 214, 0),  "pos": "top",    "font": "mxb"},
    {"treat": "duo",   "acc": (255, 255, 255), "pos": "bottom", "font": "pxb"},
    {"treat": "bw",    "acc": (255, 214, 0),  "pos": "bottom", "font": "mxb"},
    {"treat": "red",   "acc": (255, 255, 255), "pos": "center", "font": "pxb"},
    {"treat": "color", "acc": (255, 120, 0),  "pos": "bottom", "font": "mxb"},
    {"treat": "duo",   "acc": (255, 214, 0),  "pos": "top",    "font": "mxb"},
]
F = pr.F


def treat(img, kind):
    if kind == "bw":
        g = ImageOps.grayscale(img).convert("RGB")
        return ImageEnhance.Contrast(g).enhance(1.3)
    if kind == "red":
        return pr.red_grade(img)
    if kind == "duo":
        g = np.asarray(ImageOps.grayscale(img)).astype(float)[..., None] / 255
        lo, hi = np.array([25, 10, 40]), np.array([255, 140, 30])
        return Image.fromarray((lo * (1 - g) + hi * g).astype(np.uint8))
    return ImageEnhance.Contrast(ImageEnhance.Color(img).enhance(1.15)).enhance(1.1)


def shade(pos, strength=235):
    """Dark gradient where the text sits, so text is always readable."""
    y = np.linspace(0, 1, H)
    if pos == "bottom": a = np.clip((y - 0.35) / 0.45, 0, 1)
    elif pos == "top": a = np.clip((0.65 - y) / 0.45, 0, 1)
    else: a = np.clip(1 - np.abs(y - 0.55) / 0.45, 0, 1) * 0.9 + 0.1
    a = (a ** 1.1 * strength).astype(np.uint8)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 255)); im.putalpha(Image.fromarray(np.repeat(a[:, None], W, 1), "L"))
    return im


def text_block(label, txt, font, size, acc, label_col, maxw=960, minsize=56):
    """label chip + big outlined text. Returns (RGBA layer cropped to content, height)."""
    size = pr.fit(txt, font, size, maxw, 5, minsize)
    rows, h = pr.stroke_rows(txt, font, size, W / 2, 0, maxw, col=WHITE, hl=acc, stroke=6, lh=1.16)
    lab_h = 0
    im = Image.new("RGBA", (W, int(h + 140)), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    if label:
        f = F("mxb", 50); tw = f.getlength(label)
        d.rounded_rectangle((W / 2 - tw / 2 - 30, 0, W / 2 + tw / 2 + 30, 82), radius=16, fill=label_col)
        d.text((W / 2, 60), label, font=f, fill=WHITE if label_col != (255, 214, 0) else BLACK, anchor="ms")
        lab_h = 110
    for r in rows:
        bb = r.getbbox()
        if bb: im.alpha_composite(r.crop((0, 0, W, int(h + 10))), (0, lab_h))
    return im, lab_h + h


def place_y(pos, h):
    return {"bottom": H - 330 - h, "top": 260, "center": (H - h) / 2 + 40}[pos]


def scene_factory(s, st, photos):
    main = photos[0]; claimant = photos[1] if len(photos) > 1 else photos[0]
    lg = pr.logo(84, dark=True)

    def bg(photo, kind, zoom0, zoom1, blur=0, extra_dark=0):
        src = treat(pr.load(photo[0]), kind)
        if blur: src = src.filter(ImageFilter.GaussianBlur(blur))
        def f(t, dur):
            im = pr.cover(src, W, H, (photo[1][0], photo[1][1] + (-0.10 if pos == 'top' else 0.05)), zoom0 + (zoom1 - zoom0) * pr.eo(t / dur)).convert("RGBA")
            if extra_dark: im.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, extra_dark)))
            return im
        return f

    acc = st["acc"]; pos = st["pos"]; font = st["font"]
    sc = {}
    # 1 hook: headline over claimant face, readable on frame 0
    b1 = bg(claimant, st["treat"], 1.22, 1.08); sh1 = shade(pos)
    t1, h1 = text_block(None, s["headline"], font, 120, acc, None)
    y1 = place_y(pos, h1)
    def hook(t):
        im = b1(t, 2.0); im.alpha_composite(sh1)
        o = pr.transform(t1, 1.0, scale=1.06 - 0.06 * pr.eo(t / 0.3))
        im.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, 0)))
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); lay.alpha_composite(t1, (0, int(y1)))
        o = pr.transform(lay, 1.0, scale=1.06 - 0.06 * pr.eo(t / 0.3))
        if o is not None: im.alpha_composite(o)
        im.alpha_composite(lg, (40, 46)); return im
    sc["hook"] = hook
    # 2 context: blurred dark photo, centred sentence
    b2 = bg(main, "bw", 1.15, 1.1, blur=14, extra_dark=120)
    t2, h2 = text_block("काय प्रकरण?", s["context"], "mxb", 80, acc, (200, 0, 0))
    def context(t):
        im = b2(t, 3.0)
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); lay.alpha_composite(t2, (0, int((H - h2) / 2)))
        o = pr.transform(lay, min(1, t / 0.2), dy=50 * (1 - pr.eo(t / 0.3)))
        if o is not None: im.alpha_composite(o)
        im.alpha_composite(lg, (40, 46)); return im
    sc["context"] = context
    # 3 claim: claimant's face, what they said
    b3 = bg(claimant, st["treat"], 1.05, 1.15); sh3 = shade(pos)
    lab = (s["claim_by"].strip() + " म्हणाले:") if s.get("claim_by") else "दावा:"
    t3, h3 = text_block(lab, s["claim"], "mxb", 84, acc, (200, 0, 0))
    y3 = place_y(pos, h3)
    def claim(t):
        im = b3(t, 3.0); im.alpha_composite(sh3)
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); lay.alpha_composite(t3, (0, int(y3)))
        o = pr.transform(lay, min(1, t / 0.2), dx=-70 * (1 - pr.eo(t / 0.3)))
        if o is not None: im.alpha_composite(o)
        im.alpha_composite(lg, (40, 46)); return im
    sc["claim"] = claim
    # 4 fact: main photo, the truth, stamp slams at 0.9 s
    b4 = bg(main, "bw", 1.12, 1.05, blur=14, extra_dark=150)   # neutral, so the stamp never sits on anyone's face
    t4, h4 = text_block(s.get("fact_label", "पण सत्य:"), s["fact"], "mxb", 84, acc, (0, 130, 50))
    y4 = place_y(pos, h4)
    stp = pr.stamp(s["verdict"], 110, angle=-8)
    y4 = (H - h4 - stp.height - 30) / 2
    sy = y4 + h4 + 30
    def fact(t):
        im = b4(t, 3.5)
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); lay.alpha_composite(t4, (0, int(y4)))
        o = pr.transform(lay, min(1, t / 0.2), dx=70 * (1 - pr.eo(t / 0.3)))
        if o is not None: im.alpha_composite(o)
        if t >= 0.9:
            q = (t - 0.9) / 0.25
            sl = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sl.alpha_composite(stp, (int(W / 2 - stp.width / 2), int(sy)))
            o = pr.transform(sl, min(1, q * 3), scale=(2.0 - 1.0 * pr.eo(q)) if q < 1 else 1.0)
            if o is not None: im.alpha_composite(o)
            dx, dy = pr.shake(t, 1.1, 16, 0.3)
            if dx or dy:
                shk = Image.new("RGBA", (W, H), (0, 0, 0, 255)); shk.alpha_composite(im, (dx, dy)); im = shk
        im.alpha_composite(lg, (40, 46)); return im
    sc["fact"] = fact
    # 5 punch
    sc["punch"] = punch_card(s, claimant, acc) if s.get("punch") else None
    return sc


def punch_card(s, photo, acc):
    back = pr.red_grade(pr.cover(pr.load(photo[0]), W, H, photo[1], 1.25)).convert("RGBA")
    back.alpha_composite(Image.new("RGBA", (W, H), (120, 0, 0, 200)))
    size = pr.fit(s["punch"], "mxb", 128, 960, 4, 70)
    n = len(pr.wrap(s["punch"], F("mxb", size), 960))
    rows, _ = pr.stroke_rows(s["punch"], "mxb", size, W / 2, (H - n * size * 1.16) / 2, 960, col=WHITE, hl=acc if acc != WHITE else (255, 214, 0), stroke=8, lh=1.16)
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for r in rows: txt.alpha_composite(r)
    lg = pr.logo(96, dark=True)
    def frame(t):
        im = back.copy()
        dx, dy = pr.shake(t, 0.05, 18, 0.35)
        o = pr.transform(txt, min(1, t / 0.08), dx=dx, dy=dy, scale=1.4 - 0.4 * pr.eob(t / 0.3))
        if o is not None: im.alpha_composite(o)
        im.alpha_composite(lg, (int(W / 2 - lg.width / 2), H - 220)); return im
    return frame


def auto_style():
    used = []
    files = glob.glob(os.path.join(pr.ROOT, "media/scam/*/manifest.json")) + glob.glob(os.path.join(pr.ROOT, "media/manual/*/manifest.json"))
    files.sort(key=lambda f: (os.path.basename(os.path.dirname(f)), f))
    for p in files:
        try:
            for e in json.load(open(p)):
                if "style" in e: used.append(int(e["style"]))
        except Exception:
            pass
    last = {i: -1 for i in range(len(STYLES))}
    for i, v in enumerate(used):
        if v in last: last[v] = i
    return min(last, key=lambda i: (last[i], i))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("json"); ap.add_argument("mp4"); ap.add_argument("jpg")
    ap.add_argument("--style", default="auto"); ap.add_argument("--music", default=None)
    ap.add_argument("--no-music", action="store_true")
    a = ap.parse_args()
    s = json.load(open(a.json, encoding="utf-8"))
    for k in ("headline", "context", "claim", "fact", "verdict", "photos"):
        if not s.get(k): raise SystemExit(f"missing field: {k}")
    si = auto_style() if a.style == "auto" else int(a.style)
    st = STYLES[si % len(STYLES)]
    photos = [(os.path.join(pr.ROOT, p) if not os.path.isabs(p) else p) for p in s["photos"]]
    photos = [(p, pr.focus_of(p)) for p in photos]
    sc = scene_factory(s, st, photos)
    seq = [(n, d) for n, d in SCENES if sc.get(n)]
    dur = round(sum(d for _, d in seq), 2)
    tmp = a.mp4 + ".tmp.mp4"
    base = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    if a.no_music:
        cmd = base + ["-vf", "format=yuv420p", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-t", str(dur), "-movflags", "+faststart", tmp]
    else:
        music = a.music or pr.pick_music(s)
        cmd = base + ["-stream_loop", "-1", "-i", music, "-filter_complex",
                      f"[0:v]format=yuv420p[v];[1:a]atrim=0:{dur},afade=t=out:st={dur - 0.6}:d=0.6[a]",
                      "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
                      "-c:a", "aac", "-b:a", "192k", "-t", str(dur), "-movflags", "+faststart", tmp]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cover = None; prev_last = None
    for f in range(int(FPS * dur)):
        t = f / FPS; acc_t = 0
        for i, (n, d) in enumerate(seq):
            if t < acc_t + d or i == len(seq) - 1:
                lt = t - acc_t
                fr = sc[n](lt) if n != "punch" else sc[n](lt)
                if i > 0 and lt < 0.2:   # quick wipe from the previous scene
                    pn, pd = seq[i - 1]
                    fr = pr._wipe(sc[pn](pd), fr, lt / 0.2, (200, 0, 0))
                break
            acc_t += d
        fr = fr.convert("RGB"); p.stdin.write(fr.tobytes())
        if n == "hook" and cover is None and t >= 1.0: cover = fr   # grid cover = the hook
    p.stdin.close()
    if p.wait(): raise SystemExit("ffmpeg failed")
    os.replace(tmp, a.mp4)
    (cover or fr).save(a.jpg, quality=93)
    print(f"STYLE={si}\nok")


if __name__ == "__main__":
    main()
