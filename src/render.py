"""Renders one 1080x1920, 10 second reel (video + music) from a post dict."""
import re
import subprocess
from PIL import Image, ImageDraw, ImageFont, features

from .config import ASSETS, HANDLE
from .audio import make_music

W, H, FPS, DUR = 1080, 1920, 30, 10
NF = FPS * DUR
NAVY = (11, 27, 58)
SAFFRON = (255, 106, 0)
GREEN = (19, 136, 8)
GREY = (70, 80, 100)
FONTS = ASSETS / "fonts"
LM = 80
MAXW = W - 2 * LM
DEV = str.maketrans("0123456789", "०१२३४५६७८९")
ASCII = str.maketrans("०१२३४५६७८९", "0123456789")


def font(name, size):
    return ImageFont.truetype(str(FONTS / name), size, layout_engine=ImageFont.Layout.RAQM)


def _measure():
    return ImageDraw.Draw(Image.new("L", (1, 1)))


def tw(text, f):
    return _measure().textlength(text, font=f)


def wrap(text, f, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if tw(t, f) <= maxw:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def layer(w, h):
    return Image.new("RGBA", (max(1, int(w)), max(1, int(h))), (0, 0, 0, 0))


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def back(x):
    x = max(0.0, min(1.0, x))
    c1 = 1.4
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


def prog(t, a, d):
    return (t - a) / d


def first_number(big):
    m = re.search(r"[0-9०-९]+", big)
    if not m:
        return None
    raw = m.group(0)
    val = int(raw.translate(ASCII))
    if val < 10:
        return None
    return m.start(), m.end(), val, raw != raw.translate(ASCII)


def fit_headline(text):
    """Return (font, lines) so the headline fits in at most 2 lines (3 at the smallest size)."""
    for size, maxl in ((100, 2), (92, 2), (84, 2), (76, 3), (68, 3)):
        f = font("Mukta-ExtraBold.ttf", size)
        lines = wrap(text, f, MAXW)
        if len(lines) <= maxl:
            return f, size, lines
    return f, size, lines[:3]


def fit_body(text):
    for size in (42, 40, 38, 36, 34):
        f = font("Mukta-Medium.ttf", size)
        lines = wrap(text, f, MAXW)
        if len(lines) <= 4:
            return f, size, lines
    return f, size, lines[:4]


def render_reel(post, seed, out_path):
    if not features.check("raqm"):
        raise RuntimeError("Pillow without libraqm: Marathi conjuncts would render wrongly. "
                           "Install libraqm0 and libfribidi0.")
    bg = Image.open(ASSETS / "template.png").convert("RGB").resize((W, H), Image.LANCZOS).convert("RGBA")

    # accent colours alternate by seed for a little variety
    A, B = (SAFFRON, GREEN) if seed % 2 == 0 else (GREEN, SAFFRON)
    slide_dir = [(-80, 0), (80, 0), (0, 60)][seed % 3]

    # ---- layout
    tag = post.get("tag") or "ताजी बातमी"
    pf = font("Mukta-Bold.ttf", 40)
    pw = int(tw(tag, pf)) + 68
    pill = layer(pw, 76)
    d = ImageDraw.Draw(pill)
    d.rounded_rectangle((0, 0, pw - 1, 75), radius=38, fill=SAFFRON)
    d.text((pw // 2, 38), tag, font=pf, fill="white", anchor="mm")

    hfont, hsize, hlines = fit_headline(post["headline"])
    lh = int(hsize * 1.34)
    head = []
    for ln in hlines:
        l = layer(W - LM, lh + 20)
        ImageDraw.Draw(l).text((0, 10), ln, font=hfont, fill=NAVY)
        head.append(l)

    y = 430
    y_tag = y
    y += 110
    y_head = y
    y += lh * len(hlines) + 34
    y_bar = y
    y += 62
    bfont, bsize, blines = fit_body(post["body"])
    bl = layer(MAXW, len(blines) * int(bsize * 1.57) + 10)
    d = ImageDraw.Draw(bl)
    for i, ln in enumerate(blines):
        d.text((0, i * int(bsize * 1.57)), ln, font=bfont, fill=GREY)
    y_body = y
    y += bl.height + 40

    bar = layer(300, 10)
    d = ImageDraw.Draw(bar)
    d.rectangle((0, 0, 149, 9), fill=A)
    d.rectangle((150, 0, 299, 9), fill=B)

    stats = (post.get("stats") or [])[:2]
    ch = 220
    y_card = y
    if stats:
        y += ch + 36
    y_src = y
    srcline = f"स्रोत: {post['source']}  |  {post['date']}"
    sf = font("Mukta-Regular.ttf", 30)
    while tw(srcline, sf) > MAXW and sf.size > 22:
        sf = font("Mukta-Regular.ttf", sf.size - 2)
    src = layer(MAXW, 50)
    ImageDraw.Draw(src).text((0, 0), srcline, font=sf, fill=(105, 110, 125))
    y_handle = min(max(y_src + 56, 1500), 1560)

    hf2 = font("Mukta-Bold.ttf", 42)
    hl = layer(W, 100)
    d = ImageDraw.Draw(hl)
    d.rectangle((W // 2 - 190, 10, W // 2 - 50, 14), fill=A)
    d.rectangle((W // 2 + 50, 10, W // 2 + 190, 14), fill=B)
    d.text((W // 2, 62), HANDLE, font=font("Mukta-Bold.ttf", 42), fill=NAVY, anchor="mm")

    cw = (MAXW - 34) // 2 if len(stats) == 2 else MAXW
    bigf = font("Mukta-ExtraBold.ttf", 74)
    labf = font("Mukta-Medium.ttf", 34)
    colors = [A, B]

    def card(big, lab, col):
        l = layer(cw + 8, ch + 8)
        d = ImageDraw.Draw(l)
        d.rounded_rectangle((4, 4, cw + 3, ch + 3), radius=26, fill=(255, 255, 255, 255),
                            outline=(222, 222, 222, 255), width=2)
        d.rounded_rectangle((4, 30, 14, ch - 22), radius=5, fill=col)
        bf = bigf
        while tw(big, bf) > cw - 70 and bf.size > 40:
            bf = font("Mukta-ExtraBold.ttf", bf.size - 4)
        lf = labf
        while tw(lab, lf) > cw - 70 and lf.size > 22:
            lf = font("Mukta-Medium.ttf", lf.size - 2)
        d.text((44, 92), big, font=bf, fill=NAVY, anchor="lm")
        d.text((44, 166), lab, font=lf, fill=GREY, anchor="lm")
        return l

    counters = [first_number(s["big"]) for s in stats]

    def put(base, lay, x, yy, alpha):
        if alpha <= 0:
            return
        if alpha < 1:
            a = lay.getchannel("A").point(lambda v: int(v * alpha))
            lay = lay.copy()
            lay.putalpha(a)
        base.paste(lay, (int(x), int(yy)), lay)

    # ---- music
    wav = str(out_path) + ".wav"
    make_music(seed, wav)

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav,
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
           "-profile:v", "high", "-c:a", "aac", "-b:a", "192k", "-shortest",
           "-movflags", "+faststart", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    last_key, last_bytes = None, None
    for fi in range(NF):
        t = fi / FPS
        ps = {
            "tag": ease(prog(t, 0.35, 0.6)),
            "h": [ease(prog(t, 0.9 + 0.6 * i, 0.7)) for i in range(len(head))],
            "bar": ease(prog(t, 2.4, 0.6)),
            "body": ease(prog(t, 3.0, 0.9)),
            "c": [prog(t, 5.0 + 0.25 * i, 0.55) for i in range(len(stats))],
            "src": ease(prog(t, 7.2, 0.7)),
            "hd": ease(prog(t, 7.8, 0.7)),
        }
        cnts = []
        for i, c in enumerate(counters):
            cnts.append(None if c is None else int(round(c[2] * ease(prog(t, 5.0 + 0.25 * i, 1.6)))))
        key = (round(ps["tag"], 3), tuple(round(v, 3) for v in ps["h"]), round(ps["bar"], 3),
               round(ps["body"], 3), tuple(round(max(0, min(1, v)), 3) for v in ps["c"]), tuple(cnts),
               round(ps["src"], 3), round(ps["hd"], 3))
        if key == last_key:
            proc.stdin.write(last_bytes)
            continue
        base = bg.copy()
        p = ps["tag"]
        put(base, pill, LM + slide_dir[0] * (1 - p), y_tag + slide_dir[1] * (1 - p), p)
        for i, l in enumerate(head):
            p = ps["h"][i]
            put(base, l, LM, y_head + i * lh + (1 - p) * 50, p)
        if ps["bar"] > 0:
            b2 = bar.crop((0, 0, max(1, int(300 * ps["bar"])), 10))
            base.paste(b2, (LM, y_bar), b2)
        put(base, bl, LM, y_body + (1 - ps["body"]) * 30, ps["body"])
        for i, s in enumerate(stats):
            p = ps["c"][i]
            if p <= 0:
                continue
            big = s["big"]
            c = counters[i]
            if c is not None:
                num = str(cnts[i])
                if c[3]:
                    num = num.translate(DEV)
                big = big[:c[0]] + num + big[c[1]:]
            cl = card(big, s["label"], colors[i])
            sc = max(0.01, 0.7 + 0.3 * back(p))
            cs = cl.resize((max(1, int(cl.width * sc)), max(1, int(cl.height * sc))), Image.LANCZOS)
            x = LM + i * (cw + 34)
            put(base, cs, x + (cl.width - cs.width) / 2, y_card + (cl.height - cs.height) / 2, min(1, p * 2))
        put(base, src, LM, y_src, ps["src"])
        put(base, hl, 0, y_handle + (1 - ps["hd"]) * 20, ps["hd"])
        last_bytes = base.convert("RGB").tobytes()
        last_key = key
        proc.stdin.write(last_bytes)
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed")
    import os
    os.remove(wav)
    return out_path
