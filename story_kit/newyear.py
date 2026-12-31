"""Happy New Year 2027 greeting: clean white, aesthetic, 10 s animated 1080x1920 MP4 + JPG.
Animation: tricolour line draws, 2026 rolls to 2027, pastel confetti burst and drift, text rises in.
usage: python3 newyear.py out.mp4 out.jpg [music.mp3]"""
import sys, os, math, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import photo_reel as pr

W, H, FPS, DUR = 1080, 1920, 30, 10.0
F = pr.F
SAF, GRN, NAVY, GOLD = (244, 130, 32), (26, 150, 72), (24, 40, 92), (214, 170, 70)
INK, SOFT = (34, 34, 40), (110, 110, 120)
rng = np.random.default_rng(2027)
eo, eob = pr.eo, pr.eob

# warm white paper with a very soft vignette and two faint colour blooms
BG = Image.new("RGBA", (W, H), (255, 253, 249, 255))
bloom = Image.new("RGBA", (W, H), (0, 0, 0, 0)); bd = ImageDraw.Draw(bloom)
bd.ellipse((-350, -300, 650, 600), fill=SAF + (28,)); bd.ellipse((500, 1350, 1450, 2250), fill=GRN + (26,))
BG.alpha_composite(bloom.filter(ImageFilter.GaussianBlur(160)))


YSIZE = 330
FY = F("pxb", YSIZE)
PAD = 40


def digit_img(d, c1=(255, 168, 60), c2=(214, 92, 20)):
    """Digit on a canvas whose origin is the pen position, so digits line up by font advance."""
    w = int(FY.getlength(d)) + 2 * PAD; h = int(YSIZE * 1.25) + 2 * PAD
    mask = Image.new("L", (w, h), 0); ImageDraw.Draw(mask).text((PAD, PAD + YSIZE), d, font=FY, fill=255, anchor="ls")
    gy = np.linspace(0, 1, h)[:, None, None]
    grad = np.array(c1) * (1 - gy) + np.array(c2) * gy
    im = Image.fromarray(np.repeat(grad, w, 1).astype(np.uint8)).convert("RGBA"); im.putalpha(mask)
    sh = Image.new("RGBA", (w, h), (120, 60, 10, 0)); sh.putalpha(mask.point(lambda v: v * 55 // 255))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0)); out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)), (0, 14))
    out.alpha_composite(im)
    return out


DIG = {d: digit_img(d) for d in "02467"}
TRACK = 12
TOTAL = FY.getlength("2027") + 3 * TRACK
X0 = W / 2 - TOTAL / 2 - PAD
POS = [X0 + FY.getlength("2027"[:i]) + i * TRACK for i in range(4)]
YR_Y = 640


def year_layer(t):
    """2026 -> 2027: last digit rolls up between 0.9 s and 1.5 s."""
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    a = min(1, max(0, (t - 0.35) / 0.4))
    if a <= 0: return lay
    for i, d in enumerate("202"):
        q = min(1, max(0, (t - 0.35 - i * 0.08) / 0.45))
        im = DIG[d]
        y = YR_Y + 60 * (1 - eo(q))
        tmp = Image.new("RGBA", (W, H), (0, 0, 0, 0)); tmp.alpha_composite(im, (int(POS[i]), int(y)))
        o = pr.transform(tmp, q); lay.alpha_composite(o)
    # last digit window
    cell_x = int(POS[3]); cell = Image.new("RGBA", (max(DIG['6'].width, DIG['7'].width), DIG['6'].height), (0, 0, 0, 0))
    r = min(1, max(0, (t - 0.9) / 0.6)); r = eob(r, 1.2) if r < 1 else 1
    h = DIG["6"].height
    q6 = min(1, max(0, (t - 0.59) / 0.45))
    if r < 1:
        tmp6 = DIG["6"].copy()
        if q6 < 1: tmp6.putalpha(tmp6.getchannel("A").point(lambda v: int(v * q6)))
        cell.alpha_composite(tmp6, (0, int(-r * h * 0.9)))
    cell.alpha_composite(DIG["7"], (0, int((1 - r) * h * 0.9)))
    # clip to the digit window
    m = Image.new("L", cell.size, 0); ImageDraw.Draw(m).rectangle((0, 20, cell.width, cell.height - 10), fill=255)
    cell.putalpha(Image.fromarray(np.minimum(np.asarray(cell.getchannel("A")), np.asarray(m))))
    lay.alpha_composite(cell, (cell_x, int(YR_Y + 60 * (1 - eo(q6)))))
    # gentle float after the roll
    if t > 1.6:
        dy = 6 * math.sin((t - 1.6) * 2.2)
        moved = Image.new("RGBA", (W, H), (0, 0, 0, 0)); moved.alpha_composite(lay, (0, int(dy))); lay = moved
    return lay


# confetti: burst from behind the year at 1.5 s, then slow drift; plus a light ambient fall
COLS = [SAF, GRN, GOLD, NAVY, (255, 190, 120), (140, 205, 160)]
N = 140
bx = W / 2 + rng.normal(0, 60, N); by = YR_Y + 220 + rng.normal(0, 30, N)
ang = rng.uniform(-math.pi, 0, N); spd = rng.uniform(500, 1300, N)
rot0 = rng.uniform(0, 360, N); rotv = rng.uniform(-400, 400, N)
shape = rng.integers(0, 3, N); size = rng.uniform(9, 20, N); col = rng.integers(0, len(COLS), N)
AN = 50
ax = rng.uniform(0, W, AN); ay0 = rng.uniform(-H, 0, AN); av = rng.uniform(80, 160, AN)
acol = rng.integers(0, len(COLS), AN); asz = rng.uniform(7, 14, AN); arot = rng.uniform(0, 360, AN)


def piece(d, x, y, s, rot, c, kind, alpha):
    if alpha <= 0: return
    if kind == 0:
        d.ellipse((x - s / 2, y - s / 2, x + s / 2, y + s / 2), fill=c + (alpha,)); return
    w, h = (s, s * 0.45) if kind == 1 else (s * 0.35, s * 1.1)
    r = math.radians(rot); cs, sn = math.cos(r), math.sin(r) * abs(math.cos(r * 0.7))
    pts = [(x + px * cs - py * sn, y + px * sn + py * cs) for px, py in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
    d.polygon(pts, fill=c + (alpha,))


def confetti(t):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    dt = t - 1.5
    if dt > 0:
        for i in range(N):
            k = 1 - math.exp(-dt * 3.0)
            x = bx[i] + math.cos(ang[i]) * spd[i] * k / 3.0 + 30 * math.sin(dt * 2 + i)
            y = by[i] + math.sin(ang[i]) * spd[i] * k / 3.0 + 70 * dt * dt
            a = int(255 * max(0, 1 - max(0, dt - 1.2) / 1.6))
            piece(d, x, y, size[i], rot0[i] + rotv[i] * dt, COLS[col[i]], shape[i] % 3, a)
    for i in range(AN):
        y = (ay0[i] + av[i] * t) % (H + 100) - 50
        x = ax[i] + 25 * math.sin(t * 1.3 + i)
        piece(d, x, y, asz[i], arot[i] + 90 * t, COLS[acol[i]], 1 + i % 2, int(110 * min(1, t / 1.2)))
    return lay


def text_layer(txt, font, size, col, y, hl=SAF, maxw=940, spacing=None):
    if spacing:  # letter-spaced latin line
        f = F(font, size); chars = list(txt)
        tw = sum(f.getlength(c) for c in chars) + spacing * (len(chars) - 1)
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay); x = W / 2 - tw / 2
        for c in chars:
            d.text((x, y + size), c, font=f, fill=col, anchor="ls"); x += f.getlength(c) + spacing
        return lay, y + size * 1.3
    rows, end = pr.text_rows(txt, font, size, 0, y, col, hl, maxw, align="c", cx=W / 2, lh=1.3)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for r in rows: lay.alpha_composite(r)
    return lay, end


L_HNY, e1 = text_layer("HAPPY NEW YEAR", "psb", 60, NAVY, 1130, spacing=14)
L_MR, e2 = text_layer("नववर्षाच्या *हार्दिक शुभेच्छा!*", "mxb", 96, INK, e1 + 30)
L_MSG, e3 = text_layer("नवीन वर्ष आपणा सर्वांना सुख, समृद्धी, आरोग्य आणि आनंदाचे जावो.", "mm", 50, SOFT, e2 + 36, maxw=860)
L_FROM, _ = text_layer("— INC. Kolhapur", "pm", 46, SAF, e3 + 70)
LOGO = pr.logo(118, dark=False)


def frame(t):
    im = BG.copy()
    im.alpha_composite(confetti(t))
    # logo
    lg = Image.new("RGBA", (W, H), (0, 0, 0, 0)); lg.alpha_composite(LOGO, (int(W / 2 - LOGO.width / 2), 200))
    im.alpha_composite(pr.transform(lg, min(1, t / 0.5)))
    # tricolour line draws out from the centre
    p = eo((t - 0.15) / 0.7)
    if p > 0:
        d = ImageDraw.Draw(im); half = 230 * p
        d.rectangle((W / 2 - half, 400, W / 2 - half / 3, 406), fill=SAF)
        d.rectangle((W / 2 - half / 3, 400, W / 2 + half / 3, 406), fill=(205, 205, 210))
        d.rectangle((W / 2 + half / 3, 400, W / 2 + half, 406), fill=GRN)
    im.alpha_composite(year_layer(t))
    for lay, t0, dy in ((L_HNY, 1.9, 30), (L_MR, 2.3, 40), (L_MSG, 3.0, 30), (L_FROM, 3.7, 20)):
        q = (t - t0) / 0.6
        if q > 0:
            o = pr.transform(lay, min(1, q * 1.4), dy=dy * (1 - eo(q)))
            if o is not None: im.alpha_composite(o)
    return im


def main():
    out, jpg = sys.argv[1], sys.argv[2]
    music = sys.argv[3] if len(sys.argv) > 3 else os.path.join(pr.ROOT, "series_kit/music/inspire_01.mp3")
    tmp = out + ".tmp.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-stream_loop", "-1", "-i", music, "-filter_complex",
                          f"[0:v]format=yuv420p[v];[1:a]atrim=0:{DUR},afade=t=in:d=0.4,afade=t=out:st={DUR - 0.8}:d=0.8[a]",
                          "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "17", "-preset", "veryfast",
                          "-c:a", "aac", "-b:a", "192k", "-t", str(DUR), "-movflags", "+faststart", tmp], stdin=subprocess.PIPE)
    cover = None
    for f in range(int(FPS * DUR)):
        fr = frame(f / FPS).convert("RGB"); p.stdin.write(fr.tobytes())
        if f == int(FPS * 5.0): cover = fr
    p.stdin.close()
    if p.wait(): raise SystemExit("ffmpeg failed")
    os.replace(tmp, out); cover.save(jpg, quality=93)
    print("ok")


if __name__ == "__main__":
    main()
