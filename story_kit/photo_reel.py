"""Photo-led 10 s reel (1080x1920 MP4 + JPG cover) with rotating layouts.

usage:
  python3 photo_reel.py reel.json out.mp4 out.jpg [--layout NAME|auto] [--music file.mp3]

reel.json:
  {"time": "दुपारी 2", "kicker": "दावा विरुद्ध सत्य",
   "headline": "text with *highlight* words",
   "claim": "who said what, max ~14 words",      # shown with a red cross
   "fact":  "what the record shows, max ~16 words", # shown with a green tick
   "verdict": "निराधार",                           # 1 to 2 word stamp
   "photos": ["assets/people/sanjay-raut/raut_01.jpg", "assets/people/<bjp-leader>/x.jpg"]}
photos[0] is the main subject (Raut). photos[1] (the person who made the claim) is optional.
Face focus points live in assets/people/people.json ({"file": [fx, fy]}, 0..1); centre is used if missing.

--layout auto picks the layout used least recently across media/scam/*/manifest.json ("layout" key)
and prints LAYOUT=<name> and PALETTE=<n>; store both in the manifest entry.
"""
import sys, os, json, glob, math, subprocess, argparse
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps, ImageEnhance

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
W, H, FPS, DUR = 1080, 1920, 30, 10.0
LAYOUTS = ["split", "fullbleed", "polaroid", "tiles", "newspaper", "tv", "spotlight", "magazine", "band", "torn"]

FONTS = {
    "pr": os.path.join(HERE, "Poppins-400.ttf"), "pm": os.path.join(HERE, "Poppins-500.ttf"),
    "psb": os.path.join(HERE, "Poppins-600.ttf"), "pxb": os.path.join(HERE, "Poppins-800.ttf"),
    "mr": os.path.join(ROOT, "assets/fonts/Mukta-Regular.ttf"), "mm": os.path.join(ROOT, "assets/fonts/Mukta-Medium.ttf"),
    "mb": os.path.join(ROOT, "assets/fonts/Mukta-Bold.ttf"), "mxb": os.path.join(ROOT, "assets/fonts/Mukta-ExtraBold.ttf"),
}
_fc = {}


def F(name, size):
    k = (name, size)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(FONTS[name], size, layout_engine=ImageFont.Layout.RAQM)
    return _fc[k]


SAF = (232, 112, 10); GRN = (19, 136, 8); RED = (214, 40, 40); WHITE = (255, 255, 255)
INK = (24, 24, 28); NAVY = (14, 22, 40)
PALETTES = [  # accent, deep background, second accent
    {"acc": SAF, "deep": NAVY, "acc2": GRN},
    {"acc": (255, 153, 51), "deep": (10, 46, 30), "acc2": (255, 214, 102)},
    {"acc": (240, 90, 40), "deep": (32, 18, 50), "acc2": (90, 200, 120)},
    {"acc": (255, 179, 0), "deep": (20, 20, 20), "acc2": (46, 160, 67)},
]


# ---------------------------------------------------------------- helpers
def toks(s):
    out, on = [], False
    for t in s.split():
        if t.startswith("*"): on = True
        out.append((t.replace("*", ""), on))
        if t.endswith("*") or t.endswith("*,") or t.endswith("*?"): on = False
    return out


def wrap(s, font, maxw):
    f = font; rows, cur = [], []
    for t, on in toks(s):
        test = " ".join(x for x, _ in cur + [(t, on)])
        if cur and f.getlength(test) > maxw:
            rows.append(cur); cur = [(t, on)]
        else:
            cur.append((t, on))
    if cur: rows.append(cur)
    return rows


def fitw(txt, fname, size, maxw, minsize=24):
    """Largest size <= size at which a single line fits maxw."""
    while size > minsize and F(fname, size).getlength(txt) > maxw:
        size -= 2
    return size


def fit(s, fname, size, maxw, maxrows, minsize=40):
    while size > minsize and len(wrap(s, F(fname, size), maxw)) > maxrows:
        size -= 4
    return size


def layer():
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def text_rows(s, fname, size, x, y, col, hl, maxw, align="l", lh=1.25, hlbox=None, cx=None):
    """One RGBA layer per row. hlbox=(fill, pad) draws a box behind every row."""
    f = F(fname, size); sp = f.getlength(" "); out = []
    for row in wrap(s, f, maxw):
        im, d = layer()
        rw = sum(f.getlength(t) for t, _ in row) + sp * (len(row) - 1)
        xx = x if align == "l" else (cx - rw / 2)
        if hlbox:
            fill, pad = hlbox
            d.rounded_rectangle((xx - pad, y + size * 0.05, xx + rw + pad, y + size * lh + 2), radius=10, fill=fill)
        for t, on in row:
            d.text((xx, y + size * 1.0), t, font=f, fill=(hl if on else col), anchor="ls")
            xx += f.getlength(t) + sp
        out.append(im); y += size * lh
    return out, y


def focus_of(path):
    try:
        db = json.load(open(os.path.join(ROOT, "assets/people/people.json")))
    except Exception:
        db = {}
    rel = os.path.relpath(os.path.abspath(path), ROOT)
    return tuple(db.get(rel, db.get(os.path.basename(path), (0.5, 0.4))))


def load(path):
    return ImageOps.exif_transpose(Image.open(path)).convert("RGB")


def cover(img, w, h, focus=(0.5, 0.4), zoom=1.0):
    """Crop img to w:h around focus, zoom>1 tightens. Returns w x h RGB."""
    iw, ih = img.size
    s = max(w / iw, h / ih) * zoom
    cw, ch = w / s, h / s
    fx, fy = focus[0] * iw, focus[1] * ih
    cw, ch = min(cw, iw), min(ch, ih)
    x0 = max(0, min(max(fx - cw / 2, 0), iw - cw)); y0 = max(0, min(max(fy - ch / 2, 0), ih - ch))
    return img.resize((w, h), Image.LANCZOS, box=(x0, y0, x0 + cw, y0 + ch))


def grade(img, sat=1.1, con=1.08, bri=1.0):
    img = ImageEnhance.Color(img).enhance(sat)
    img = ImageEnhance.Contrast(img).enhance(con)
    return ImageEnhance.Brightness(img).enhance(bri)


def vgrad(w, h, top, bottom):
    a = np.linspace(0, 1, h)[:, None, None]
    c = np.array(top)[None, None, :] * (1 - a) + np.array(bottom)[None, None, :] * a
    return Image.fromarray(np.repeat(c, w, 1).astype(np.uint8))


def alpha_grad(w, h, a0, a1, power=1.0):
    a = (np.linspace(0, 1, h) ** power)[:, None] * (a1 - a0) + a0
    return Image.fromarray(np.repeat(a, w, 1).astype(np.uint8), "L")


def logo(height=96, dark=True, chip=None):
    """Brand rule (29 Dec): no patch behind the logo. On dark backgrounds the INC. KOLHAPUR text turns
    white; the Congress hand always sits in its white circle. chip is ignored (kept for old calls)."""
    lg = Image.open(os.path.join(ROOT, "assets/logo.png")).convert("RGBA")
    a = np.asarray(lg).copy()
    if dark:
        r, g, b, al = [a[:, :, i].astype(int) for i in range(4)]
        navy = (b > r + 25) & (b > g) & (al > 0)
        navy[:, :145] = False
        a[navy, 0:3] = 255
    k = height / lg.height
    base = Image.new("RGBA", lg.size, (0, 0, 0, 0))
    ImageDraw.Draw(base).ellipse((24, 25, 131, 131), fill=(255, 255, 255, 255))
    base.alpha_composite(Image.fromarray(a, "RGBA"))
    if dark:  # soft drop shadow (not a patch) so white text reads on photos
        sh = Image.new("RGBA", (base.width + 40, base.height + 40), (0, 0, 0, 0))
        blk = Image.new("RGBA", base.size, (0, 0, 0, 255)); blk.putalpha(base.getchannel("A").point(lambda v: v * 150 // 255))
        sh.alpha_composite(blk, (22, 24)); sh = sh.filter(ImageFilter.GaussianBlur(8))
        sh.alpha_composite(base, (20, 20)); base = sh
    return base.resize((int(base.width * k), int(base.height * k)), Image.LANCZOS)


def icon(kind, d, cx, cy, r):
    if kind == "x":
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=RED)
        k = r * 0.45; d.line((cx - k, cy - k, cx + k, cy + k), fill=WHITE, width=max(4, r // 4))
        d.line((cx - k, cy + k, cx + k, cy - k), fill=WHITE, width=max(4, r // 4))
    else:
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=GRN)
        d.line((cx - r * 0.45, cy + r * 0.02, cx - r * 0.1, cy + r * 0.38, cx + r * 0.5, cy - r * 0.35),
               fill=WHITE, width=max(4, r // 4), joint="curve")


def stamp(text, size=92, col=RED, angle=-12):
    """Solid red verdict stamp with white text and border: readable on any background."""
    f = F("mxb", size)
    tw = f.getlength(text); pw, ph = int(tw + 90), int(size * 1.7)
    im = Image.new("RGBA", (pw, ph), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((6, 6, pw - 6, ph - 6), radius=18, fill=(205, 0, 0, 245), outline=(255, 255, 255, 255), width=8)
    d.rounded_rectangle((20, 20, pw - 20, ph - 20), radius=12, outline=(255, 255, 255, 210), width=3)
    d.text((pw / 2, ph / 2 + size * 0.08), text, font=f, fill=(255, 255, 255, 255), anchor="mm")
    # worn ink texture
    rng = np.random.default_rng(7); a = np.asarray(im.getchannel("A")).astype(float)
    a *= (rng.random(a.shape) > 0.06); im.putalpha(Image.fromarray(a.astype(np.uint8)))
    return im.rotate(angle, expand=True, resample=Image.BICUBIC)


def stamp_on(s, claim_layer, t0, size=80, angle=-10, side="corner"):
    """Verdict stamp straddling the bottom-right corner of the CLAIM element, never on the defended person's face."""
    st = stamp(s["verdict"], size, angle=angle)
    bb = claim_layer.getbbox() or (0, 0, W, H // 2)
    x = min(W - st.width - 8, bb[2] - st.width + 30)
    y = max(150, bb[1] - st.height * 0.5)
    if side == "below":  # under a narrow column, where there is free space
        x = min(W - st.width - 8, bb[2] - st.width + 10); y = bb[3] - st.height * 0.3
    if side == "right":  # claim text was wrapped narrow to leave room on the right
        x = min(W - st.width - 8, bb[2] + 16); y = (bb[1] + bb[3]) / 2 - st.height / 2
    return (place(st, x, y), t0, "stamp")


def place(img, x, y):
    im, _ = layer(); im.alpha_composite(img, (int(x), int(y))); return im


def shadow(img, blur=22, off=(0, 16), alpha=150):
    a = img.getchannel("A").point(lambda v: v * alpha // 255)
    sh = Image.new("RGBA", (img.width + 4 * blur, img.height + 4 * blur), (0, 0, 0, 0))
    blk = Image.new("RGBA", img.size, (0, 0, 0, 255)); blk.putalpha(a)
    sh.alpha_composite(blk, (2 * blur, 2 * blur))
    return sh.filter(ImageFilter.GaussianBlur(blur)), (off[0] - 2 * blur, off[1] - 2 * blur)


def card(w, h, fill, radius=28, outline=None):
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=fill, outline=outline, width=4 if outline else 0)
    return im


def claim_fact_block(x, y, w, s, pal, dark=True, fname="mb", size=44, gap=26):
    """Two cards: red cross claim, green tick fact. Returns ([layers], y_end)."""
    out = []
    for kind, label, txt in (("x", s["_cl"], s["claim"]), ("v", s["_fl"], s["fact"])):
        f = F(fname, size); rows = wrap(txt, f, w - 170)
        ch = int(80 + len(rows) * size * 1.25 + 20)
        fill = (255, 255, 255, 235) if not dark else ((150, 0, 0, 240) if kind == "x" else (0, 105, 40, 240))
        im, d = layer()
        im.alpha_composite(card(w, ch, fill, outline=(RED if kind == "x" else GRN) + (255,)), (x, int(y)))
        icon(kind, d, x + 62, int(y) + 62, 34)
        tc = WHITE if dark else INK
        d.text((x + 120, int(y) + 58), label, font=F("mxb", fitw(label, "mxb", 40, w - 140)), fill=(RED if kind == "x" else GRN) if not dark else YEL, anchor="ls")
        yy = y + 74
        for row in rows:
            d.text((x + 120, yy + size), " ".join(t for t, _ in row), font=f, fill=tc, anchor="ls"); yy += size * 1.25
        out.append(im); y += ch + gap
    return out, y


# ---------------------------------------------------------------- layouts
# Each returns (bg_fn(t) -> RGBA frame, [(layer, t0, effect)], overflow_y_limit_ok)

def L_split(s, pal, photos):
    main = photos[0]; two = len(photos) > 1
    PH = 1010
    if two:
        a = grade(cover(load(photos[1][0]), 560, PH + 60, photos[1][1]), 0.8)
        b = grade(cover(load(main[0]), 560, PH + 60, main[1]))
    else:
        src = grade(load(main[0]))
    deep = pal["deep"]
    base = Image.new("RGBA", (W, H), deep + (255,))
    fade = Image.new("RGBA", (W, 420), deep + (255,)); fade.putalpha(alpha_grad(W, 420, 0, 255, 1.4))

    def bg(t):
        im = base.copy()
        z = 1.0 + 0.07 * (t / DUR)
        if two:
            pa = cover(a, 560, PH, (0.5, 0.45), z); pb = cover(b, 560, PH, (0.5, 0.45), z)
            im.paste(pa, (0, 0)); im.paste(pb, (520, 0))
            m = Image.new("L", (W, PH), 0); ImageDraw.Draw(m).polygon([(560, 0), (W, 0), (W, PH), (500, PH)], fill=255)
            im.paste(pb, (520, 0), m.crop((520, 0, W, PH)))
            ImageDraw.Draw(im).line((560, 0, 500, PH), fill=pal["acc"], width=10)
        else:
            im.paste(cover(src, W, PH, main[1], z), (0, 0))
        im.alpha_composite(fade, (0, PH - 420))
        return im

    E = []
    lg = logo(84, chip=(255, 255, 255, 235)); E.append((place(lg, 40, 48), 0.1, "fade"))
    if two:
        im, d = layer(); d.ellipse((470, 380, 610, 520), fill=pal["acc"]); d.text((540, 455), "VS", font=F("pxb", 54), fill=WHITE, anchor="mm")
        E.append((im, 0.5, "pop"))
    y = 900
    im, d = layer(); f = F("mb", 36); tw = f.getlength(s["kicker"])
    d.rounded_rectangle((70, y, 70 + tw + 50, y + 62), radius=31, fill=pal["acc"]); d.text((95, y + 44), s["kicker"], font=f, fill=WHITE, anchor="ls")
    E.append((im, 0.6, "slide")); y += 90
    size = fit(s["headline"], "mxb", 80, 940, 3, 56)
    rows, y = text_rows(s["headline"], "mxb", size, 70, y, WHITE, pal["acc"], 940, lh=1.18)
    for i, r in enumerate(rows): E.append((r, 1.0 + 0.3 * i, "slam"))
    y += 30
    cards, y = claim_fact_block(70, y, 940, s, pal, dark=True, size=46)
    E.append((cards[0], 2.4, "slide")); E.append((cards[1], 4.8, "slideR"))
    E.append(stamp_on(s, cards[0], 6.2))
    return bg, E, y


def L_polaroid(s, pal, photos):
    path, foc = photos[0]
    src = grade(load(path))
    back = grade(cover(src, W, H, foc, 1.0), 0.6, 1.0, 0.45).filter(ImageFilter.GaussianBlur(28)).convert("RGBA")
    tint = Image.new("RGBA", (W, H), pal["deep"] + (120,)); back.alpha_composite(tint)
    PW, PH = 840, 600
    def frame(t):
        z = 1.0 + 0.06 * (t / DUR)
        ph = cover(src, PW, PH, foc, z)
        pol = Image.new("RGBA", (PW + 60, PH + 170), (250, 248, 242, 255))
        pol.paste(ph, (30, 30))
        d = ImageDraw.Draw(pol); d.text((pol.width / 2, PH + 112), s["kicker"], font=F("mb", 46), fill=INK, anchor="mm")
        return pol.rotate(-4, expand=True, resample=Image.BICUBIC)
    sh0 = frame(0); shd, off = shadow(sh0, 26, (10, 24), 170)
    px, py = (W - sh0.width) // 2, 560

    def bg(t):
        im = back.copy(); im.alpha_composite(shd, (px + off[0], py + off[1])); im.alpha_composite(frame(t), (px, py)); return im

    E = []
    E.append((place(logo(80, chip=(255, 255, 255, 230)), 40, 50), 0.1, "fade"))
    im, d = layer(); d.text((W - 50, 108), s["time"], font=F("mb", 40), fill=WHITE, anchor="rs"); E.append((im, 0.2, "fade"))
    size = fit(s["headline"], "mxb", 70, 900, 3, 52)
    rows, _ = text_rows(s["headline"], "mxb", size, 0, 190, INK, RED, 900, align="c", cx=W / 2, lh=1.3, hlbox=((255, 255, 255, 240), 18))
    for i, r in enumerate(rows): E.append((r, 0.5 + 0.28 * i, "drop"))
    y = py + sh0.height + 10
    cards, y = claim_fact_block(70, y, 940, s, pal, dark=True, size=44, gap=18)
    E.append((cards[0], 2.4, "rise")); E.append((cards[1], 4.8, "rise"))
    E.append(stamp_on(s, cards[0], 6.2, angle=10))
    return bg, E, y


def L_newspaper(s, pal, photos):
    path, foc = photos[0]
    rng = np.random.default_rng(3)
    paper = np.full((H, W, 3), (241, 233, 214), float) + rng.normal(0, 5, (H, W, 1))
    paper = Image.fromarray(np.clip(paper, 0, 255).astype(np.uint8)).convert("RGBA")
    d = ImageDraw.Draw(paper)
    d.text((W / 2, 170), "INC कोल्हापूर  ·  फॅक्ट चेक", font=F("mxb", 68), fill=INK, anchor="mm")
    d.line((60, 220, W - 60, 220), fill=INK, width=6); d.line((60, 232, W - 60, 232), fill=INK, width=2)
    d.text((60, 272), s["time"], font=F("mm", 32), fill=(80, 70, 60), anchor="ls")
    d.text((W - 60, 272), s["kicker"], font=F("mm", 32), fill=(80, 70, 60), anchor="rs")
    d.line((60, 292, W - 60, 292), fill=INK, width=2)
    src = load(path)
    PW, PH = 960, 700
    def bg(t):
        im = paper.copy()
        z = 1.02 + 0.05 * (t / DUR)
        ph = cover(src, PW, PH, foc, z)
        ph = ImageEnhance.Color(ph).enhance(0.25); ph = ImageEnhance.Contrast(ph).enhance(1.15)
        ph = Image.blend(ph, Image.new("RGB", ph.size, (120, 100, 70)), 0.12)
        im.paste(ph, (60, 640)); ImageDraw.Draw(im).rectangle((60, 640, 60 + PW, 640 + PH), outline=INK, width=3)
        return im
    E = []
    size = fit(s["headline"], "mxb", 92, 960, 3, 56)
    while size > 52 and 318 + len(wrap(s["headline"], F("mxb", size), 960)) * size * 1.15 > 628:
        size -= 4
    rows, y = text_rows(s["headline"], "mxb", size, 60, 318, INK, RED, 960, lh=1.15)
    for i, r in enumerate(rows): E.append((r, 0.4 + 0.25 * i, "fade"))
    # photo is in bg at 640; headline must stay above it
    head_end = y
    y = 640 + PH + 40
    colw = 450
    for j, (kind, label, txt) in enumerate((("x", s["_cl"], s["claim"]), ("v", s["_fl"], s["fact"]))):
        x = 60 + j * (colw + 60)
        im, dd = layer(); icon(kind, dd, x + 26, y + 26, 26)
        dd.text((x + 66, y + 42), label, font=F("mxb", fitw(label, "mxb", 44, colw - 70)), fill=RED if kind == "x" else GRN, anchor="ls")
        rr, ye = text_rows(txt, "mm", 44, x, y + 74, INK, INK, colw, lh=1.28)
        for r in rr: im.alpha_composite(r)
        E.append((im, 2.4 + j * 2.4, "fade"))
        if j == 0: CL = im
        y_end = ye
    im, dd = layer(); dd.line((60 + colw + 30, y, 60 + colw + 30, y + 400), fill=INK, width=2); E.append((im, 2.5, "fade"))
    E.append(stamp_on(s, CL, 6.2, angle=-9, side="below"))
    E.append((place(logo(70, dark=False), 60, 1790), 0.2, "fade"))
    return bg, E, max(y_end, head_end if head_end < 636 else 9999)


def L_spotlight(s, pal, photos):
    path, foc = photos[0]; src = grade(load(path))
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.sqrt((xx - W / 2) ** 2 + (yy - 600) ** 2) / 1300
    c0, c1 = np.array(pal["acc"]), np.array(pal["deep"])
    g = c0[None, None] * (1 - np.clip(r, 0, 1))[..., None] ** 1.0 * 0.85 + c1[None, None] * np.clip(r + 0.15, 0, 1)[..., None]
    base = Image.fromarray(np.clip(g, 0, 255).astype(np.uint8)).convert("RGBA")
    D = 600; cx, cy = W // 2, 600
    mask = Image.new("L", (D, D), 0); ImageDraw.Draw(mask).ellipse((0, 0, D - 1, D - 1), fill=255)
    def bg(t):
        im = base.copy(); d = ImageDraw.Draw(im)
        z = 1.25 + 0.08 * (t / DUR)
        ph = cover(src, D, D, foc, z)
        d.ellipse((cx - D / 2 - 26, cy - D / 2 - 26, cx + D / 2 + 26, cy + D / 2 + 26), fill=WHITE)
        im.paste(ph, (cx - D // 2, cy - D // 2), mask)
        rot = t * 25
        for k in range(24):
            a0 = math.radians(rot + k * 15); a1 = a0 + math.radians(8)
            R = D / 2 + 52
            d.arc((cx - R, cy - R, cx + R, cy + R), math.degrees(a0), math.degrees(a1), fill=pal["acc2"], width=8)
        return im
    E = [(place(logo(80, chip=(255, 255, 255, 235)), (W - logo(80, chip=(1, 1, 1, 1)).width) // 2, 50), 0.1, "fade")]
    if len(photos) > 1:
        p2, f2 = photos[1]; d2 = 250
        ph2 = cover(grade(load(p2), 0.7), d2, d2, f2, 1.2).convert("RGBA")
        m2 = Image.new("L", (d2, d2), 0); ImageDraw.Draw(m2).ellipse((0, 0, d2 - 1, d2 - 1), fill=255); ph2.putalpha(m2)
        ring = Image.new("RGBA", (d2 + 20, d2 + 20), (0, 0, 0, 0)); ImageDraw.Draw(ring).ellipse((0, 0, d2 + 19, d2 + 19), fill=RED)
        ring.alpha_composite(ph2, (10, 10)); E.append((place(ring, 50, 700), 0.8, "pop"))
    y = 950
    im, d = layer(); d.text((W / 2, y + 40), s["kicker"] + "  ·  " + s["time"], font=F("mb", 38), fill=(255, 240, 220), anchor="ms"); E.append((im, 0.6, "fade"))
    y += 70
    size = fit(s["headline"], "mxb", 88, 960, 3, 56)
    rows, y = text_rows(s["headline"], "mxb", size, 0, y, WHITE, pal["acc2"] if pal["acc2"] != GRN else (255, 214, 102), 960, align="c", cx=W / 2, lh=1.18)
    for i, r in enumerate(rows): E.append((r, 1.0 + 0.3 * i, "slam"))
    y += 30
    # claim with animated strike-through
    f = F("mb", 44); crow = wrap(s["claim"], f, 600); CX = W / 2 - 130
    im, d = layer()
    d.text((CX, y + 38), s["_cl"], font=F("mxb", fitw(s["_cl"], "mxb", 38, 600)), fill=(255, 200, 120), anchor="ms"); y += 54
    yy0 = y
    for row in crow:
        txt = " ".join(t for t, _ in row); d.text((CX, y + 44), txt, font=f, fill=(255, 225, 215), anchor="ms"); y += 44 * 1.3
    E.append((im, 2.6, "fade")); CL = im
    strikes = []
    for i, row in enumerate(crow):
        txt = " ".join(t for t, _ in row); tw = f.getlength(txt)
        strikes.append((CX - tw / 2 - 10, yy0 + 44 * 1.3 * i + 30, tw + 20))
    E.append((strikes, 3.8, "strike"))
    y += 30
    f2 = F("mb", 44); frow = wrap(s["fact"], f2, 860)
    imL, dL = layer(); dL.text((W / 2, y + 38), s["_fl"], font=F("mxb", 40), fill=(200, 255, 200), anchor="ms"); E.append((imL, 4.6, "fade")); y += 56
    ph = int(len(frow) * 44 * 1.3 + 50)
    im, d = layer(); d.rounded_rectangle((70, y, W - 70, y + ph), radius=ph // 2 if len(frow) == 1 else 36, fill=(255, 255, 255, 245))
    yy = y + 25
    for row in frow:
        d.text((W / 2, yy + 44), " ".join(t for t, _ in row), font=f2, fill=GRN, anchor="ms"); yy += 44 * 1.3
    E.append((im, 4.8, "pop")); y += ph
    E.append(stamp_on(s, CL, 6.2, angle=-14, side="right"))
    return bg, E, y


def L_band(s, pal, photos):
    path, foc = photos[0]; src = load(path)
    base = Image.new("RGBA", (W, H), (12, 12, 14, 255))
    BY, BH = 640, 720
    def duo(img):
        g = np.asarray(ImageOps.grayscale(img)).astype(float) / 255
        g = np.clip((g - 0.08) * 1.25, 0, 1)[..., None]
        lo, hi = np.array(pal["deep"]) * 0.6, np.array(pal["acc"])
        return Image.fromarray((lo * (1 - g) + hi * g).astype(np.uint8))
    def bg(t):
        im = base.copy()
        z = 1.0 + 0.08 * (t / DUR)
        ph = duo(cover(src, W, BH, foc, z))
        wipe = min(1, max(0, (t - 0.3) / 0.7)); wipe = 1 - (1 - wipe) ** 3
        wv = int(W * wipe)
        if wv > 0: im.paste(ph.crop((0, 0, wv, BH)), (0, BY))
        d = ImageDraw.Draw(im)
        d.rectangle((0, BY - 10, wv, BY), fill=pal["acc2"]); d.rectangle((W - wv, BY + BH, W, BY + BH + 10), fill=pal["acc2"])
        return im
    E = [(place(logo(76, chip=(255, 255, 255, 235)), 50, 50), 0.1, "fade")]
    im, d = layer(); d.text((W - 50, 104), s["kicker"].upper(), font=F("mb", 38), fill=pal["acc"], anchor="rs"); E.append((im, 0.2, "fade"))
    size = fit(s["headline"], "mxb", 90, 960, 3, 56)
    rows, y = text_rows(s["headline"], "mxb", size, 60, 200, WHITE, INK, 960, lh=1.2)
    # highlight words get a saffron box: redraw highlighted rows with box behind words
    hl_layers, _ = hl_boxes(s["headline"], "mxb", size, 60, 200, 960, pal["acc"], 1.2)
    for i, (h, r) in enumerate(zip(hl_layers, rows)):
        h.alpha_composite(r); E.append((h, 0.6 + 0.28 * i, "slide"))
    # quote card overlapping band bottom
    f = F("mm", 46); qrows = wrap(s["claim"], f, 820)
    qh = int(110 + len(qrows) * 46 * 1.28)
    im, d = layer(); top = BY + BH - qh // 2
    d.rounded_rectangle((60, top, W - 60, top + qh), radius=24, fill=(250, 250, 250, 250))
    d.text((90, top + 100), "“", font=F("pxb", 140), fill=RED, anchor="ls")
    d.text((190, top + 52), s["_cl"], font=F("mxb", fitw(s["_cl"], "mxb", 36, 800)), fill=RED, anchor="ls")
    yy = top + 66
    for row in qrows:
        d.text((190, yy + 46), " ".join(t for t, _ in row), font=f, fill=INK, anchor="ls"); yy += 46 * 1.28
    E.append((im, 2.4, "rise")); CL = im
    y = top + qh + 40
    f2 = F("mb", 46); frows = wrap(s["fact"], f2, 820)
    fh = int(110 + len(frows) * 46 * 1.28)
    im, d = layer(); d.rectangle((0, y, W, y + fh), fill=GRN + (255,))
    d.text((60, y + 66), s["_fl"], font=F("mxb", 44), fill=(210, 255, 210), anchor="ls")
    yy = y + 80
    for row in frows:
        d.text((60, yy + 46), " ".join(t for t, _ in row), font=f2, fill=WHITE, anchor="ls"); yy += 46 * 1.28
    E.append((im, 4.8, "wipe")); y += fh
    E.append(stamp_on(s, CL, 6.2, angle=10))
    return bg, E, y


def hl_boxes(s, fname, size, x, y, maxw, fill, lh):
    """Layers with a box behind highlighted words only (drawn under the text rows)."""
    f = F(fname, size); sp = f.getlength(" "); out = []
    for row in wrap(s, f, maxw):
        im, d = layer(); xx = x; seg = None
        for t, on in row:
            w = f.getlength(t)
            if on:
                seg = [seg[0] if seg else xx - 12, xx + w + 12]
            elif seg:
                d.rounded_rectangle((seg[0], y + size * 0.12, seg[1], y + size * lh - 4), radius=8, fill=fill); seg = None
            xx += w + sp
        if seg: d.rounded_rectangle((seg[0], y + size * 0.12, seg[1], y + size * lh - 4), radius=8, fill=fill)
        out.append(im); y += size * lh
    return out, y


def L_fullbleed(s, pal, photos):
    path, foc = photos[0]; src = grade(load(path), 1.15, 1.12)
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shade.putalpha(alpha_grad(W, H, 0, 245, 2.2)); dk = Image.new("RGBA", (W, H), (8, 8, 10, 255)); dk.putalpha(shade.getchannel("A"))
    top = Image.new("RGBA", (W, 300), (0, 0, 0, 255)); top.putalpha(alpha_grad(W, 300, 170, 0, 1.0))
    def bg(t):
        im = cover(src, W, H, (foc[0], foc[1] + 0.05), 1.05 + 0.07 * (t / DUR)).convert("RGBA")
        im.alpha_composite(dk); im.alpha_composite(top, (0, 0)); return im
    E = [(place(logo(78, chip=(255, 255, 255, 235)), 44, 50), 0.1, "fade")]
    im, d = layer(); f = F("mb", 36); txt = s["kicker"] + "  |  " + s["time"]; tw = f.getlength(txt)
    d.rectangle((W - tw - 90, 60, W - 40, 122), fill=pal["acc"]); d.text((W - 65, 104), txt, font=f, fill=WHITE, anchor="rs")
    E.append((im, 0.3, "slideR"))
    size = fit(s["headline"], "mxb", 104, 960, 3, 60)
    hrows = len(wrap(s["headline"], F("mxb", size), 960))
    f2 = F("mm", 40)
    need = hrows * size * 1.12 + 30 + (len(wrap(s["claim"], f2, 640)) + len(wrap(s["fact"], f2, 880))) * 50 + 44 + 96
    y = H - 110 - need
    rows, y = text_rows(s["headline"], "mxb", size, 60, y, WHITE, pal["acc"], 960, lh=1.12)
    for i, r in enumerate(rows): E.append((r, 0.9 + 0.3 * i, "rise"))
    y += 30
    for j, (kind, txt) in enumerate((("x", s["claim"]), ("v", s["fact"]))):
        im, d = layer(); icon(kind, d, 90, int(y) + 22, 26)
        lab = s["_cl"] if kind == "x" else s["_fl"]
        d.text((140, y + 36), lab, font=F("mxb", fitw(lab, "mxb", 36, 860)), fill=(255, 190, 180) if kind == "x" else (170, 255, 180), anchor="ls"); y += 48
        rr, ye = text_rows(txt, "mm", 40, 140, y, (235, 235, 235) if kind == "x" else (200, 255, 205), WHITE, 640 if kind == "x" else 880, lh=1.25)
        for r in rr: im.alpha_composite(r)
        E.append((im, 2.4 + j * 2.4, "slide")); y = ye + 22
        if j == 0: CL = im
    E.append(stamp_on(s, CL, 6.2, side="right"))
    return bg, E, y


def L_magazine(s, pal, photos):
    path, foc = photos[0]; src = grade(load(path))
    base = Image.new("RGBA", (W, H), (248, 246, 240, 255)); d0 = ImageDraw.Draw(base)
    d0.rectangle((0, 0, 150, H), fill=pal["deep"])
    PX, PW, PH = 150, W - 150, 1000
    vt = Image.new("RGBA", (1500, 150), (0, 0, 0, 0)); dv = ImageDraw.Draw(vt)
    vtxt = s["kicker"] + "  •  " + s["time"]
    dv.text((40, 112), vtxt, font=F("mxb", fitw(vtxt, "mxb", 64, 1450)), fill=pal["acc"], anchor="ls")
    base.alpha_composite(vt.rotate(90, expand=True), (0, 260))
    def bg(t):
        im = base.copy()
        im.paste(cover(src, PW, PH, foc, 1.0 + 0.07 * (t / DUR)), (PX, 0))
        ImageDraw.Draw(im).rectangle((PX, PH, W, PH + 14), fill=pal["acc"])
        return im
    E = [(place(logo(74, chip=(255, 255, 255, 240)), W - logo(74, chip=(1, 1, 1, 1)).width - 40, 40), 0.1, "fade")]
    size = fit(s["headline"], "mxb", 88, 850, 3, 56)
    rows, y = text_rows(s["headline"], "mxb", size, 200, PH + 50, INK, pal["acc"] if pal["acc"] != (255, 179, 0) else RED, 850, lh=1.15)
    for i, r in enumerate(rows): E.append((r, 0.7 + 0.28 * i, "slide"))
    y += 24
    im, d = layer(); d.line((200, y, 360, y), fill=INK, width=5); E.append((im, 1.8, "fade")); y += 30
    for j, (kind, lab, txt) in enumerate((("x", s["_cl"], s["claim"]), ("v", s["_fl"], s["fact"]))):
        im, d = layer()
        d.text((200, y + 38), lab, font=F("mxb", fitw(lab, "mxb", 38, 840)), fill=RED if kind == "x" else GRN, anchor="ls")
        rr, ye = text_rows(txt, "mm", 40, 200, y + 50, INK, INK, 600 if kind == "x" else 840, lh=1.25)
        for r in rr: im.alpha_composite(r)
        E.append((im, 2.4 + j * 2.4, "rise")); y = ye + 22
        if j == 0: CL = im
    E.append(stamp_on(s, CL, 6.2, angle=8, side="right"))
    return bg, E, y


def L_tiles(s, pal, photos):
    path, foc = photos[0]; src = grade(load(path))
    base = Image.new("RGBA", (W, H), pal["deep"] + (255,))
    G = 20; TW = (W - 3 * G) // 2
    def bg(t):
        im = base.copy()
        z = 1.0 + 0.06 * (t / DUR)
        im.paste(cover(src, W - 2 * G, 760, foc, z), (G, 200))
        return im
    E = [(place(logo(76, chip=(255, 255, 255, 235)), G + 10, 60), 0.1, "fade")]
    im, d = layer(); d.text((W - 40, 112), s["time"], font=F("mb", 40), fill=WHITE, anchor="rs"); E.append((im, 0.2, "fade"))
    y = 200 + 760 + G
    size = fit(s["headline"], "mxb", 76, W - 2 * G - 80, 3, 52)
    hr = len(wrap(s["headline"], F("mxb", size), W - 2 * G - 80)); hh = int(hr * size * 1.18 + 60)
    im, d = layer(); d.rounded_rectangle((G, y, W - G, y + hh), radius=22, fill=WHITE)
    rr, _ = text_rows(s["headline"], "mxb", size, G + 40, y + 28, INK, RED, W - 2 * G - 80, lh=1.18)
    for r in rr: im.alpha_composite(r)
    E.append((im, 0.8, "pop")); y += hh + G
    th = 0
    tiles = []
    for kind, lab, txt, fill in (("x", s["_cl"], s["claim"], (150, 28, 28, 255)), ("v", s["_fl"], s["fact"], (16, 110, 40, 255))):
        rows = wrap(txt, F("mm", 38), TW - 60); tiles.append((kind, lab, rows, fill)); th = max(th, int(110 + len(rows) * 38 * 1.25 + 30))
    for j, (kind, lab, rows, fill) in enumerate(tiles):
        x = G + j * (TW + G); im, d = layer()
        d.rounded_rectangle((x, y, x + TW, y + th), radius=22, fill=fill); icon(kind, d, x + 54, y + 56, 28)
        d.text((x + 100, y + 72), lab, font=F("mxb", fitw(lab, "mxb", 42, TW - 120)), fill=WHITE, anchor="ls"); yy = y + 110
        for row in rows:
            d.text((x + 30, yy + 38), " ".join(t for t, _ in row), font=F("mm", 38), fill=WHITE, anchor="ls"); yy += 38 * 1.25
        E.append((im, 2.4 + j * 2.4, "pop"))
        if j == 0: CL = im
    y += th
    E.append(stamp_on(s, CL, 6.2, angle=-8, side="below"))
    return bg, E, y


def L_tv(s, pal, photos):
    path, foc = photos[0]; src = grade(load(path))
    base = vgrad(W, H, (30, 30, 36), (8, 8, 10)).convert("RGBA")
    SX, SY, SW, SH = 40, 380, W - 80, 760
    def bg(t):
        im = base.copy(); d = ImageDraw.Draw(im)
        d.rounded_rectangle((SX - 16, SY - 16, SX + SW + 16, SY + SH + 16), radius=30, fill=(50, 50, 56))
        im.paste(cover(src, SW, SH, foc, 1.0 + 0.08 * (t / DUR)), (SX, SY))
        # lower third
        d.rectangle((SX, SY + SH - 120, SX + SW, SY + SH - 50), fill=pal["acc"])
        d.text((SX + 30, SY + SH - 70), s["kicker"], font=F("mxb", 44), fill=WHITE, anchor="ls")
        d.rectangle((SX, SY + SH - 50, SX + SW, SY + SH), fill=(250, 250, 250))
        tick = "  •  ".join([s["_cl"] + ": " + s["claim"], s["_fl"] + " " + s["fact"]] * 3)
        f = F("mm", 32); off = (t * 160) % (f.getlength(s["_cl"] + ": " + s["claim"] + "  •  " + s["_fl"] + " " + s["fact"] + "  •  "))
        d.text((SX + 20 - off, SY + SH - 14), tick, font=f, fill=INK, anchor="ls")
        if int(t * 2) % 2 == 0: d.ellipse((SX + SW - 60, SY + 30, SX + SW - 30, SY + 60), fill=RED)
        return im
    E = [(place(logo(80, chip=(255, 255, 255, 235)), (W - logo(80, chip=(1, 1, 1, 1)).width) // 2, 50), 0.1, "fade")]
    im, d = layer(); d.text((W / 2, 300), "फॅक्ट चेक  •  " + s["time"], font=F("mb", 42), fill=pal["acc"], anchor="ms"); E.append((im, 0.3, "fade"))
    y = SY + SH + 60
    size = fit(s["headline"], "mxb", 86, 960, 3, 56)
    rows, y = text_rows(s["headline"], "mxb", size, 0, y, WHITE, pal["acc"], 960, align="c", cx=W / 2, lh=1.18)
    for i, r in enumerate(rows): E.append((r, 0.8 + 0.3 * i, "slam"))
    y += 30
    f = F("mb", 42); frow = wrap(s["fact"], f, 860); ph = int(len(frow) * 42 * 1.3 + 50)
    im, d = layer(); d.rounded_rectangle((70, y, W - 70, y + ph), radius=24, fill=GRN)
    yy = y + 25
    for row in frow:
        d.text((W / 2, yy + 42), " ".join(t for t, _ in row), font=f, fill=WHITE, anchor="ms"); yy += 42 * 1.3
    E.append((im, 4.8, "wipe")); y += ph
    st = stamp(s["verdict"], 74, angle=-12); E.append((place(st, SX + SW - st.width - 10, SY + SH - 120 - st.height * 0.45), 6.2, "stamp"))
    return bg, E, y


def L_torn(s, pal, photos):
    path, foc = photos[0]; src = grade(load(path))
    rng = np.random.default_rng(11)
    PH = 1050
    edge = [(0, PH)]
    x = 0
    while x < W:
        x += rng.integers(18, 40); edge.append((min(x, W), PH + int(rng.integers(-28, 28))))
    paper = Image.new("RGBA", (W, H), (0, 0, 0, 0)); dp = ImageDraw.Draw(paper)
    dp.polygon(edge + [(W, H), (0, H)], fill=(252, 250, 244, 255))
    shp = paper.filter(ImageFilter.GaussianBlur(10)); shp = Image.merge("RGBA", [*Image.new("RGB", (W, H), (0, 0, 0)).split(), shp.getchannel("A").point(lambda v: v * 120 // 255)])
    def bg(t):
        im = cover(src, W, PH + 60, foc, 1.0 + 0.07 * (t / DUR)).convert("RGBA")
        full = Image.new("RGBA", (W, H), pal["deep"] + (255,)); full.alpha_composite(im, (0, 0))
        full.alpha_composite(shp, (0, -12)); full.alpha_composite(paper); return full
    E = [(place(logo(76, chip=(255, 255, 255, 235)), 44, 50), 0.1, "fade")]
    im, d = layer(); f = F("mxb", 40); tw = f.getlength(s["kicker"])
    d.rectangle((60, PH - 120, 60 + tw + 50, PH - 52), fill=RED); d.text((85, PH - 70), s["kicker"], font=f, fill=WHITE, anchor="ls")
    E.append((im, 0.5, "slide"))
    size = fit(s["headline"], "mxb", 88, 960, 3, 56)
    rows, y = text_rows(s["headline"], "mxb", size, 60, PH + 60, INK, pal["acc"] if pal["acc"] != (255, 179, 0) else RED, 960, lh=1.15)
    for i, r in enumerate(rows): E.append((r, 0.9 + 0.28 * i, "drop"))
    y += 30
    for j, (kind, lab, txt) in enumerate((("x", s["_cl"], s["claim"]), ("v", s["_fl"], s["fact"]))):
        im, d = layer(); col = RED if kind == "x" else GRN
        d.rectangle((60, y, 72, y + 40 + len(wrap(txt, F("mm", 40), 900)) * 50), fill=col)
        d.text((95, y + 36), lab, font=F("mxb", 36), fill=col, anchor="ls")
        rr, ye = text_rows(txt, "mm", 40, 95, y + 44, INK, INK, 900, lh=1.25)
        for r in rr: im.alpha_composite(r)
        E.append((im, 2.4 + j * 2.4, "slide")); y = ye + 24
        if j == 0: CL = im
    E.append(stamp_on(s, CL, 6.2, angle=12))
    return bg, E, y


LAYOUT_FN = {"split": L_split, "polaroid": L_polaroid, "newspaper": L_newspaper, "spotlight": L_spotlight, "band": L_band,
             "fullbleed": L_fullbleed, "magazine": L_magazine, "tiles": L_tiles, "tv": L_tv, "torn": L_torn}


# ---------------------------------------------------------------- animation
def eo(p): p = min(max(p, 0), 1); return 1 - (1 - p) ** 3
def eob(p, k=1.7): p = min(max(p, 0), 1) - 1; return 1 + (k + 1) * p ** 3 + k * p ** 2


def transform(lay, alpha=1.0, dx=0, dy=0, scale=1.0):
    im = lay
    if scale != 1.0:
        bb = im.getbbox()
        if not bb: return None
        cr = im.crop(bb); nw, nh = max(1, int(cr.width * scale)), max(1, int(cr.height * scale))
        cr = cr.resize((nw, nh), Image.BICUBIC)
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        im.alpha_composite(cr, (int((bb[0] + bb[2]) / 2 - nw / 2), int((bb[1] + bb[3]) / 2 - nh / 2)))
    if alpha < 1:
        im = im.copy(); im.putalpha(im.getchannel("A").point(lambda v: int(v * alpha)))
    if dx or dy:
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sh.alpha_composite(im, (int(dx), int(dy))); im = sh
    return im


def render(bg, E, t):
    im = bg(t)
    for lay, t0, fx in E:
        p = (t - t0) / 0.35
        if p <= 0: continue
        if fx == "strike":
            d = ImageDraw.Draw(im)
            for i, (x, y, w) in enumerate(lay):
                q = eo((t - t0 - i * 0.25) / 0.4)
                if q > 0: d.line((x, y, x + w * q, y), fill=RED, width=9)
            continue
        if p >= 1.8 and fx != "stamp":
            im.alpha_composite(lay); continue
        o = None
        if fx == "fade": o = transform(lay, min(1, p))
        elif fx == "slide": o = transform(lay, min(1, p * 1.6), dx=-80 * (1 - eo(p)))
        elif fx == "slideR": o = transform(lay, min(1, p * 1.6), dx=80 * (1 - eo(p)))
        elif fx == "rise": o = transform(lay, min(1, p * 1.6), dy=60 * (1 - eo(p)))
        elif fx == "drop": o = transform(lay, min(1, p * 1.6), dy=-50 * (1 - eo(p)))
        elif fx == "pop": o = transform(lay, min(1, p * 2), scale=0.6 + 0.4 * eob(p))
        elif fx == "wipe":
            o = lay.copy(); m = Image.new("L", (W, H), 0); ImageDraw.Draw(m).rectangle((0, 0, int(W * eo(p)), H), fill=255)
            o.putalpha(Image.fromarray(np.minimum(np.asarray(o.getchannel("A")), np.asarray(m))))
        elif fx == "slam":
            sc = 1.4 - 0.4 * eob(p); sh = math.sin(p * 50) * 5 * (1.6 - p) if 0.9 < p < 1.6 else 0
            o = transform(lay, min(1, p * 2.5), dx=sh, scale=sc)
        elif fx == "stamp":
            pp = (t - t0) / 0.28
            sc = 2.2 - 1.2 * eo(pp) if pp < 1 else 1.0
            o = transform(lay, min(1, pp * 3), scale=sc)
        if o is not None: im.alpha_composite(o)
    return im


INTRO = 1.6       # full-screen hook
CTX = 3.2         # "काय प्रकरण?" scene
LAYOUT_T0 = 1.9   # layout-local time at which the layout appears (titles already in place)
LAYOUT_LEN = 6.6
END = 1.8         # angry punch-line end card
YEL = (255, 214, 0)


def stroke_rows(txt, fname, size, cx, y, maxw, col=WHITE, hl=YEL, stroke=7, lh=1.14, hlbox=None, align="c", x0=90):
    """Rows of heavy text with a black outline; *highlighted* words in hl colour (or on a hlbox block)."""
    f = F(fname, size); sp = f.getlength(" "); out = []
    for row in wrap(txt, f, maxw):
        im, d = layer()
        rw = sum(f.getlength(t) for t, _ in row) + sp * (len(row) - 1)
        xx = cx - rw / 2 if align == "c" else x0
        if hlbox:
            seg = None; x2 = xx
            for t, on in row:
                w = f.getlength(t)
                if on: seg = [seg[0] if seg else x2 - 14, x2 + w + 14]
                elif seg: d.rectangle((seg[0], y + size * 0.08, seg[1], y + size * lh), fill=hlbox); seg = None
                x2 += w + sp
            if seg: d.rectangle((seg[0], y + size * 0.08, seg[1], y + size * lh), fill=hlbox)
        for t, on in row:
            fill = (INK if hlbox else hl) if on else col
            d.text((xx, y + size), t, font=f, fill=fill, anchor="ls",
                   stroke_width=0 if (on and hlbox) else stroke, stroke_fill=(0, 0, 0))
            xx += f.getlength(t) + sp
        out.append(im); y += size * lh
    return out, y


def hazard(w, h, phase=0):
    im = Image.new("RGBA", (w, h), YEL + (255,)); d = ImageDraw.Draw(im)
    for x in range(-h * 2 + int(phase) % 80, w + h, 80):
        d.polygon([(x, h), (x + 40, h), (x + 40 + h, 0), (x + h, 0)], fill=(15, 15, 15, 255))
    return im


def shake(t, t0, amp=16, dur=0.35):
    if t < t0 or t > t0 + dur: return 0, 0
    k = 1 - (t - t0) / dur
    return int(math.sin(t * 90) * amp * k), int(math.cos(t * 70) * amp * 0.6 * k)


def red_grade(img):
    """Hard, angry colour grade (no change to the face itself): contrast up, red-black toning."""
    g = ImageEnhance.Contrast(ImageEnhance.Color(img).enhance(0.55)).enhance(1.35)
    tint = Image.new("RGB", g.size, (150, 10, 10))
    return Image.blend(g, ImageChops_multiply(g, tint), 0.45)


def ImageChops_multiply(a, b):
    from PIL import ImageChops
    return ImageChops.multiply(a, b)


def make_intro(s, pal, photos):
    """Hook opener: full-screen, red-graded face of whoever made the claim, huge outlined headline
    readable on frame 0, hazard-tape kicker, camera shake and punch-in."""
    path, foc = photos[1] if len(photos) > 1 else photos[0]
    src = red_grade(load(path))
    vig = Image.new("L", (W, H), 0)
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.sqrt(((xx - W / 2) / W) ** 2 + ((yy - H * 0.38) / H) ** 2)
    vig = Image.fromarray(np.clip((r - 0.25) * 600, 0, 230).astype(np.uint8), "L")
    vg = Image.new("RGBA", (W, H), (0, 0, 0, 255)); vg.putalpha(vig)
    bot = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    a = np.clip(np.linspace(-0.6, 1.0, H), 0, 1) ** 1.2 * 245
    bot.putalpha(Image.fromarray(np.repeat(a[:, None], W, 1).astype(np.uint8), "L"))
    bk = Image.new("RGBA", (W, H), (0, 0, 0, 255)); bk.putalpha(bot.getchannel("A"))
    size = fit(s["headline"], "mxb", 132, 980, 4, 76)
    nrows = len(wrap(s["headline"], F("mxb", size), 980))
    y0 = H - 300 - nrows * size * 1.14
    head, _ = stroke_rows(s["headline"], "mxb", size, W / 2, y0, 980, hlbox=YEL)
    hl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for rr in head: hl.alpha_composite(rr)
    tape = None
    if s.get("kicker"):
        f = F("mxb", 46); tw = int(f.getlength(s["kicker"])) + 80
        tape = Image.new("RGBA", (tw, 84), (200, 0, 0, 255)); dt = ImageDraw.Draw(tape)
        dt.text((tw / 2, 60), s["kicker"], font=f, fill=WHITE, anchor="ms")
        tape = tape.rotate(-3, expand=True, resample=Image.BICUBIC)
    lg = logo(80, dark=True)

    def frame(t):
        im = cover(src, W, H, (foc[0], foc[1] + 0.06), 1.22 - 0.10 * eo(t / INTRO)).convert("RGBA")
        im.alpha_composite(vg); im.alpha_composite(bk)
        dx, dy = shake(t, 0.0, 14, 0.45)
        sc = 1.10 - 0.10 * eo(t / 0.3)
        o = transform(hl, 1.0, dx=dx, dy=dy, scale=sc)
        if o is not None: im.alpha_composite(o)
        if tape is not None: im.alpha_composite(tape, (int(W / 2 - tape.width / 2), int(y0 - tape.height - 30)))
        im.alpha_composite(lg, (44, 50))
        return im
    return frame


def make_context(s, pal, photos):
    """Scene 2: what is this about? Big outlined text, yellow-blocked key words, hazard tape."""
    path, foc = photos[0]
    back = red_grade(cover(load(path), W, H, foc, 1.1)).filter(ImageFilter.GaussianBlur(10)).convert("RGBA")
    back.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, 165)))
    size = fit(s["context"], "mxb", 72, 900, 7, 48)
    n = len(wrap(s["context"], F("mxb", size), 900))
    y0 = (H - n * size * 1.22) / 2 + 60
    rows, _ = stroke_rows(s["context"], "mxb", size, W / 2, y0, 900, hlbox=YEL, stroke=5, lh=1.22, align="l", x0=90)
    head, d = layer(); f = F("mxb", 64); tw = f.getlength("काय प्रकरण?")
    d.rectangle((70, y0 - 150, 70 + tw + 60, y0 - 50), fill=(200, 0, 0))
    d.text((100, y0 - 72), "काय प्रकरण?", font=f, fill=WHITE, anchor="ls")
    lg = logo(80, dark=True)

    def frame(t):
        im = back.copy()
        im.alpha_composite(hazard(W, 46, t * 160), (0, 150)); im.alpha_composite(hazard(W, 46, -t * 160), (0, H - 230))
        im.alpha_composite(lg, (44, 50))
        o = transform(head, min(1, t / 0.15), dx=-80 * (1 - eo(t / 0.25)))
        if o is not None: im.alpha_composite(o)
        for i, r in enumerate(rows):
            q = (t - 0.12 - 0.10 * i) / 0.22
            if q <= 0: continue
            o = transform(r, min(1, q * 2), scale=1.25 - 0.25 * eob(q))
            if o is not None: im.alpha_composite(o)
        return im
    return frame


def make_end(s, pal, photos):
    """Final angry punch line (s["punch"]) on a red end card."""
    path, foc = photos[1] if len(photos) > 1 else photos[0]
    back = red_grade(cover(load(path), W, H, foc, 1.25)).convert("RGBA")
    back.alpha_composite(Image.new("RGBA", (W, H), (120, 0, 0, 190)))
    size = fit(s["punch"], "mxb", 128, 960, 4, 70)
    n = len(wrap(s["punch"], F("mxb", size), 960))
    y0 = (H - n * size * 1.16) / 2
    rows, _ = stroke_rows(s["punch"], "mxb", size, W / 2, y0, 960, col=WHITE, hl=YEL, stroke=8, lh=1.16)
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for r in rows: txt.alpha_composite(r)
    lg = logo(96, dark=True)

    def frame(t):
        im = back.copy()
        im.alpha_composite(hazard(W, 50, t * 200), (0, 140)); im.alpha_composite(hazard(W, 50, -t * 200), (0, H - 260))
        dx, dy = shake(t, 0.05, 22, 0.4)
        o = transform(txt, min(1, t / 0.08), dx=dx, dy=dy, scale=1.5 - 0.5 * eob(t / 0.3))
        if o is not None: im.alpha_composite(o)
        im.alpha_composite(lg, (int(W / 2 - lg.width / 2), H - 200))
        return im
    return frame


def with_intro(intro, bg, E):
    """Layout starts with its title elements already in place; claim, fact and stamp keep their timing."""
    E2 = [(lay, (-10 if (t0 < 2.0 and fx != "strike") else t0), fx) for lay, t0, fx in E]
    return intro, bg, E2


def _wipe(prev, frame, p, col=(200, 0, 0)):
    x = int(W * eo(p))
    out = prev.copy(); out.paste(frame.crop((0, 0, x, H)), (0, 0))
    ImageDraw.Draw(out).rectangle((x - 26, 0, x + 6, H), fill=col)
    return out


STAMP_T = 6.2


def render_full(intro, ctx, end, bg, E, t):
    """hook -> काय प्रकरण? -> layout (claim, fact, stamp with shake and flash) -> punch end card."""
    if t < INTRO:
        return intro(t)
    c_len = CTX if ctx else 0
    if ctx and t < INTRO + c_len:
        fr = ctx(t - INTRO); p = (t - INTRO) / 0.22
        return _wipe(intro(INTRO), fr, p) if p < 1 else fr
    start = INTRO + c_len
    lay_end = start + LAYOUT_LEN
    if end is not None and t >= lay_end:
        fr = end(t - lay_end); p = (t - lay_end) / 0.18
        return _wipe(render(bg, E, lay_end - start + LAYOUT_T0), fr, p, YEL) if p < 1 else fr
    tl = t - start + LAYOUT_T0
    frame = render(bg, E, tl)
    dx, dy = shake(tl, STAMP_T, 18, 0.35)
    if dx or dy:
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 255)); sh.alpha_composite(frame, (dx, dy)); frame = sh
    if STAMP_T <= tl < STAMP_T + 0.1:
        frame = Image.blend(frame, Image.new("RGBA", (W, H), (255, 255, 255, 255)), 0.35)
    p = (t - start) / 0.22
    if p < 1:
        prev = ctx(c_len) if ctx else intro(INTRO)
        return _wipe(prev, frame, p)
    return frame

def pick_music(s):
    tracks = sorted(glob.glob(os.path.join(ROOT, "series_kit", "music", "news_*.mp3")))
    digits = "".join(ch for ch in s.get("time", "") if ch.isdigit())
    return tracks[(int(digits) if digits else 0) % len(tracks)]


def auto_layout():
    used = []
    files = glob.glob(os.path.join(ROOT, "media/scam/*/manifest.json")) + glob.glob(os.path.join(ROOT, "media/manual/*/manifest.json"))
    files.sort(key=lambda f: (os.path.basename(os.path.dirname(f)), f))  # by date folder; both go on the same grid
    for p in files:
        try:
            for e in json.load(open(p)):
                if e.get("layout"): used.append(e["layout"])
        except Exception:
            pass
    last = {name: -1 for name in LAYOUTS}
    for i, name in enumerate(used):
        if name in last: last[name] = i
    name = min(LAYOUTS, key=lambda n: (last[n], LAYOUTS.index(n)))
    return name, len(used) % len(PALETTES)


def prep(s):
    s.setdefault("kicker", ""); s.setdefault("time", "")
    # story labels: "<who> म्हणाले:" then "पण सत्य काय?" so a first-time viewer gets the context
    s["_cl"] = (s["claim_by"].strip() + " म्हणाले:") if s.get("claim_by") else s.get("claim_label", "दावा")
    s["_fl"] = s.get("fact_label", "पण सत्य काय?")
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("json"); ap.add_argument("mp4"); ap.add_argument("jpg")
    ap.add_argument("--layout", default="auto"); ap.add_argument("--palette", type=int, default=None)
    ap.add_argument("--music", default=None)
    ap.add_argument("--no-music", action="store_true", help="silent video, for manual posting with Instagram's own music")
    a = ap.parse_args()
    s = json.load(open(a.json, encoding="utf-8"))
    for k in ("headline", "claim", "fact", "verdict", "photos"):
        if not s.get(k): raise SystemExit(f"missing field: {k}")
    prep(s)
    name, pal_i = auto_layout() if a.layout == "auto" else (a.layout, 0)
    if a.palette is not None: pal_i = a.palette
    pal = PALETTES[pal_i % len(PALETTES)]
    photos = [(os.path.join(ROOT, p) if not os.path.isabs(p) else p, None) for p in s["photos"]]
    photos = [(p, focus_of(p)) for p, _ in photos]
    bg, E, yend = LAYOUT_FN[name](s, pal, photos)
    intro, bg, E = with_intro(make_intro(s, pal, photos), bg, E)
    ctx = make_context(s, pal, photos) if s.get("context") else None
    end = make_end(s, pal, photos) if s.get("punch") else None
    global DUR
    DUR = round(INTRO + (CTX if ctx else 0) + LAYOUT_LEN + (END if end else 0), 2)
    cover_t = INTRO + (CTX if ctx else 0) + LAYOUT_LEN - 0.2   # grid cover = the layout, so the grid stays varied
    if yend > 1860: raise SystemExit(f"TEXT OVERFLOW ({name}, y={int(yend)}): shorten claim/fact/headline")
    tmp = a.mp4 + ".tmp.mp4"
    if a.no_music:
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
               "-r", str(FPS), "-i", "-", "-vf", "format=yuv420p", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
               "-t", str(DUR), "-movflags", "+faststart", tmp]
    else:
        music = a.music or pick_music(s)
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
               "-r", str(FPS), "-i", "-", "-stream_loop", "-1", "-i", music, "-filter_complex",
               f"[0:v]format=yuv420p[v];[1:a]atrim=0:{DUR},afade=t=out:st={DUR - 0.6}:d=0.6[a]",
               "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
               "-c:a", "aac", "-b:a", "192k", "-t", str(DUR), "-movflags", "+faststart", tmp]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    coverimg = None
    for f in range(int(FPS * DUR)):
        fr = render_full(intro, ctx, end, bg, E, f / FPS).convert("RGB"); p.stdin.write(fr.tobytes())
        if coverimg is None and f / FPS >= cover_t: coverimg = fr
    p.stdin.close()
    if p.wait(): raise SystemExit("ffmpeg failed")
    os.replace(tmp, a.mp4)
    (coverimg or fr).save(a.jpg, quality=93)
    print(f"LAYOUT={name}\nPALETTE={pal_i}\nok")


if __name__ == "__main__":
    main()
