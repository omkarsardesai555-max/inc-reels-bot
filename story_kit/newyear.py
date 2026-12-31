"""Happy New Year 2027 greeting from INC. Kolhapur: 10 s animated 1080x1920 MP4 (fireworks, big 2027) + JPG.
usage: python3 newyear.py out.mp4 out.jpg [music.mp3]"""
import sys, os, math, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import photo_reel as pr

W, H, FPS, DUR = 1080, 1920, 30, 10.0
F = pr.F
SAF, GRN, WHITE, GOLD = (255, 153, 51), (19, 160, 60), (255, 255, 255), (255, 205, 90)
rng = np.random.default_rng(2027)

# night sky with a faint tricolour glow at the bottom
y = np.linspace(0, 1, H)[:, None, None]
sky = np.array([6, 10, 30]) * (1 - y) + np.array([24, 18, 60]) * y
SKY = Image.fromarray(np.repeat(sky, W, 1).astype(np.uint8)).convert("RGBA")
glow = Image.new("RGBA", (W, H), (0, 0, 0, 0)); g = ImageDraw.Draw(glow)
g.ellipse((-300, H - 420, W + 300, H + 380), fill=SAF + (70,))
g.ellipse((-200, H - 260, W + 200, H + 500), fill=GRN + (80,))
SKY.alpha_composite(glow.filter(ImageFilter.GaussianBlur(90)))
stars = ImageDraw.Draw(SKY)
for _ in range(160):
    sx, sy = rng.integers(0, W), rng.integers(0, int(H * 0.7)); r = rng.choice([1, 1, 2])
    stars.ellipse((sx - r, sy - r, sx + r, sy + r), fill=(255, 255, 255, int(rng.integers(90, 220))))

# fireworks: (start time, x, y, colour, particles)
BURSTS = []
for i, (t0, x, yy, col) in enumerate([(0.2, 270, 420, SAF), (0.7, 810, 360, WHITE), (1.3, 540, 300, GRN),
                                      (2.6, 200, 360, GOLD), (3.3, 880, 600, SAF), (4.4, 540, 470, WHITE),
                                      (5.5, 300, 640, GRN), (6.3, 780, 300, GOLD), (7.4, 520, 560, SAF),
                                      (8.2, 240, 280, WHITE), (8.8, 860, 460, GRN)]):
    n = 90
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False) + rng.random(n) * 0.1
    spd = 320 + rng.random(n) * 220
    BURSTS.append((t0, x, yy, col, ang, spd))


def fireworks(t):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    for t0, x, yy, col, ang, spd in BURSTS:
        dt = t - t0
        if dt < -0.5 or dt > 2.2: continue
        if dt < 0:  # rocket going up
            ry = yy + (-dt) * 900
            d.ellipse((x - 5, ry - 5, x + 5, ry + 5), fill=GOLD + (230,))
            d.line((x, ry, x, ry + 60), fill=GOLD + (120,), width=3)
            continue
        fade = max(0, 1 - dt / 2.2)
        for a, v in zip(ang, spd):
            dist = v * (1 - math.exp(-dt * 2.2))
            px = x + math.cos(a) * dist; py = yy + math.sin(a) * dist + 60 * dt * dt
            r = 8 * fade + 1.5
            d.ellipse((px - r, py - r, px + r, py + r), fill=col + (int(255 * fade),))
    glowl = lay.filter(ImageFilter.GaussianBlur(8))
    glowl.alpha_composite(lay)
    return glowl


def gold_text(txt, size):
    f = F("pxb", size)
    bb = f.getbbox(txt); w, h = bb[2] - bb[0] + 40, bb[3] - bb[1] + 40
    mask = Image.new("L", (w, h), 0); ImageDraw.Draw(mask).text((20 - bb[0], 20 - bb[1]), txt, font=f, fill=255)
    gy = np.linspace(0, 1, h)[:, None, None]
    grad = np.array([255, 236, 160]) * (1 - gy) + np.array([230, 150, 30]) * gy
    im = Image.fromarray(np.repeat(grad, w, 1).astype(np.uint8)).convert("RGBA"); im.putalpha(mask)
    sh = Image.new("RGBA", (w, h), (255, 170, 40, 0)); sh.putalpha(mask.filter(ImageFilter.GaussianBlur(18)))
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0)); out.alpha_composite(sh); out.alpha_composite(sh); out.alpha_composite(im)
    return out


Y2027 = gold_text("2027", 360)
LOGO = pr.logo(110, dark=True)


def text_layer(txt, font, size, col, y, maxw=960, stroke=0):
    rows, end = pr.text_rows(txt, font, size, 0, y, col, GOLD, maxw, align="c", cx=W / 2, lh=1.22)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for r in rows: lay.alpha_composite(r)
    return lay, end


L_HAPPY, e1 = text_layer("Happy New Year", "pxb", 86, WHITE, 1080)
L_MR, e2 = text_layer("नववर्षाच्या *हार्दिक शुभेच्छा!*", "mxb", 104, WHITE, e1 + 20)
L_MSG, e3 = text_layer("सर्व कोल्हापूरकरांना आणि महाराष्ट्रातील जनतेला नवीन वर्ष सुख, समृद्धी आणि आरोग्याचे जावो.",
                       "mm", 54, (235, 235, 245), e2 + 40, maxw=920)
L_FROM, _ = text_layer("— INC. कोल्हापूर", "mb", 60, SAF, e3 + 50)
# tricolour line under the logo
L_LINE = Image.new("RGBA", (W, H), (0, 0, 0, 0)); dl = ImageDraw.Draw(L_LINE)
for i, c in enumerate((SAF, WHITE, GRN)):
    dl.rectangle((W / 2 - 180 + i * 120, 250, W / 2 - 60 + i * 120, 258), fill=c)


def frame(t):
    im = SKY.copy()
    im.alpha_composite(fireworks(t))
    im.alpha_composite(pr.transform(Image.new("RGBA", (W, H), (0, 0, 0, 0)), 1.0) or Image.new("RGBA", (W, H)))
    lg = Image.new("RGBA", (W, H), (0, 0, 0, 0)); lg.alpha_composite(LOGO, (int(W / 2 - LOGO.width / 2), 110))
    o = pr.transform(lg, min(1, t / 0.5)); im.alpha_composite(o)
    o = pr.transform(L_LINE, min(1, max(0, (t - 0.3) / 0.5))); im.alpha_composite(o) if o else None
    # 2027 pops in with a bounce, then breathes
    p = (t - 0.4) / 0.6
    if p > 0:
        sc = (0.4 + 0.6 * pr.eob(p)) if p < 1 else 1 + 0.015 * math.sin((t - 1) * 3)
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); lay.alpha_composite(Y2027, (int(W / 2 - Y2027.width / 2), 560))
        o = pr.transform(lay, min(1, p * 2), scale=sc)
        if o is not None: im.alpha_composite(o)
    for lay, t0, dy in ((L_HAPPY, 1.3, 40), (L_MR, 1.8, 50), (L_MSG, 2.6, 40), (L_FROM, 3.4, 30)):
        q = (t - t0) / 0.5
        if q > 0:
            o = pr.transform(lay, min(1, q * 1.6), dy=dy * (1 - pr.eo(q)))
            if o is not None: im.alpha_composite(o)
    return im


def main():
    out, jpg = sys.argv[1], sys.argv[2]
    music = sys.argv[3] if len(sys.argv) > 3 else os.path.join(pr.ROOT, "series_kit/music/inspire_01.mp3")
    tmp = out + ".tmp.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-stream_loop", "-1", "-i", music, "-filter_complex",
                          f"[0:v]format=yuv420p[v];[1:a]atrim=0:{DUR},afade=t=in:d=0.4,afade=t=out:st={DUR - 0.8}:d=0.8[a]",
                          "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
                          "-c:a", "aac", "-b:a", "192k", "-t", str(DUR), "-movflags", "+faststart", tmp], stdin=subprocess.PIPE)
    cover = None
    for f in range(int(FPS * DUR)):
        fr = frame(f / FPS).convert("RGB"); p.stdin.write(fr.tobytes())
        if f == int(FPS * 5.2): cover = fr
    p.stdin.close()
    if p.wait(): raise SystemExit("ffmpeg failed")
    os.replace(tmp, out); cover.save(jpg, quality=93)
    print("ok")


if __name__ == "__main__":
    main()
