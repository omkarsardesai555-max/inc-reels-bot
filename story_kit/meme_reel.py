"""Danve-style meme reels: meme layout (white caption band + real photo), roast tone,
laughing sound instead of news music.

Formats (reel.json "format"):
  tana  (~6.5 s): white band on top with the setup line (what they said, casual),
                  real photo below. At 2.0 s the face zooms in, shakes, and the roast line
                  slams in big over the photo, with emojis; the laugh starts there.
  uturn (~8.5 s): meme two panel. Top "<year> चे <name> <emoji>" + old line (B&W),
                  bottom panel slides in at 2.0 s with the new line; roast on red at 5.8 s.

reel.json keys:
  tana : format, setup, roast, emoji (e.g. "😂😂"), src (tiny source line), photos [p]
  uturn: format, then_tag, then, now_tag, now, roast, emoji, src, photos [p_then, p_now]
  Emojis go only in tag / emoji fields (drawn with the colour emoji font), not inside text.
usage: python3 meme_reel.py reel.json out.mp4 out.jpg [--sfx laugh.mp3] [--sfx-at S] [--no-audio]
Audio: no background music. --sfx (a laugh) starts at the roast moment (default: 2.0 s for tana,
5.8 s for uturn). Without --sfx the reel is silent (add a laugh sound in the Instagram app).
"""
import sys, os, json, math, subprocess, argparse
from PIL import Image, ImageDraw, ImageOps, ImageEnhance, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import photo_reel as pr

W, H, FPS = 1080, 1920, 30
WHITE, BLACK, YEL, RED = (255, 255, 255), (0, 0, 0), (255, 214, 0), (210, 0, 0)
F = pr.F
EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"


def emoji_img(s, px):
    """Render an emoji string with the colour emoji font, scaled to px height."""
    if not s: return None
    try:
        f = ImageFont.truetype(EMOJI_FONT, 109)
    except Exception:
        return None
    w = int(f.getlength(s)) + 20
    im = Image.new("RGBA", (w, 140), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((10, 0), s, font=f, embedded_color=True)
    bb = im.getbbox()
    if not bb: return None
    im = im.crop(bb)
    return im.resize((max(1, int(im.width * px / im.height)), px), Image.LANCZOS)


def draw_stickers(im, stickers, tt):
    """stickers: [{"e": "🪱", "at": 2.3, "x": 0.8, "y": 0.55, "px": 300, "rot": 12}] big emoji reactions that pop and wobble."""
    for st in stickers or []:
        if tt < st["at"]: continue
        k = (tt - st["at"]) / 0.25
        px = int(st.get("px", 280) * (1.5 - 0.5 * pr.eob(min(1, k))))
        e = emoji_img(st["e"], max(10, px))
        if e is None: continue
        wob = st.get("rot", 10) * math.sin((tt - st["at"]) * 9)
        e = e.rotate(wob, expand=True, resample=Image.BICUBIC)
        im.alpha_composite(e, (int(W * st["x"] - e.width / 2), int(H * st["y"] - e.height / 2)))


def rows_layer(txt, size, y, maxw=960, maxrows=4, minsize=50, col=WHITE, hl=YEL, stroke=8):
    size = pr.fit(txt, "mxb", size, maxw, maxrows, minsize)
    rs, y2 = pr.stroke_rows(txt, "mxb", size, W / 2, y, maxw, col=col, hl=hl, stroke=stroke, lh=1.14)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for r in rs: lay.alpha_composite(r)
    return lay, y2 - y


def text_h(txt, size, maxw=960, maxrows=4, minsize=50):
    size = pr.fit(txt, "mxb", size, maxw, maxrows, minsize)
    return len(pr.wrap(txt, F("mxb", size), maxw)) * size * 1.14


def small(d, txt, y, col=(120, 120, 120), size=30):
    d.text((W / 2, y), txt, font=F("mxb", size), fill=col, anchor="ms")


def tana(s, photos):
    p, fc = photos[0]
    src = ImageEnhance.Contrast(pr.load(p)).enhance(1.1)
    band_h = int(max(380, text_h(s["setup"], 74, 980) + 170))
    band = Image.new("RGBA", (W, band_h), WHITE + (255,))
    t, th = rows_layer(s["setup"], 74, 0, 980, col=BLACK, hl=RED, stroke=0)
    band.alpha_composite(t.crop((0, 0, W, band_h)), (0, int((band_h - th) / 2) + 10))
    lg = pr.logo(70, dark=False)
    band.alpha_composite(lg, (W - lg.width - 30, band_h - lg.height - 14)) if lg else None
    ph = H - band_h
    rh = text_h(s["roast"], 124, 980, 3, 72)
    shade = Image.new("RGBA", (W, ph), (0, 0, 0, 0))
    shade.putalpha(pr.alpha_grad(W, ph, 0, 235, 2.2))
    ry = H - 230 - rh
    roast, _ = rows_layer(s["roast"], 124, ry, 980, 3, 72, stroke=10)
    emo = emoji_img(s.get("emoji", "😂😂"), 130)
    srcl = Image.new("RGBA", (W, H), (0, 0, 0, 0)); small(ImageDraw.Draw(srcl), s.get("src", ""), H - 50, (200, 200, 200), 28)
    T, dur = 2.0, 6.5

    def frame(tt):
        z = 1.08 if tt < T else 1.08 + 0.32 * pr.eob(min(1, (tt - T) / 0.25))
        foc = (fc[0], fc[1])
        im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        photo = pr.cover(src, W, ph, foc, z).convert("RGBA")
        if tt >= T: photo.alpha_composite(shade)
        dx, dy = pr.shake(tt, T, 22, 0.4)
        im.alpha_composite(photo, (dx, band_h + dy))
        im.alpha_composite(band, (0, 0))
        if tt >= T:
            k = (tt - T) / 0.25
            o = pr.transform(roast, min(1, k * 3), scale=1.6 - 0.6 * pr.eob(k))
            if o is not None: im.alpha_composite(o)
            if emo is not None and tt >= T + 0.25:
                e = emo.rotate(8 * ((int(tt * 6) % 2) * 2 - 1), expand=True, resample=Image.BICUBIC)
                im.alpha_composite(e, (int(W / 2 - e.width / 2), int(ry - e.height - 20)))
        draw_stickers(im, s.get("stickers"), tt)
        im.alpha_composite(srcl)
        return im
    return frame, dur, T + 0.6, T


def uturn(s, photos):
    (p1, f1), (p2, f2) = photos[0], photos[-1]
    half = H // 2
    a = ImageEnhance.Contrast(ImageOps.grayscale(pr.load(p1)).convert("RGB")).enhance(1.3)
    b = ImageEnhance.Contrast(pr.load(p2)).enhance(1.1)

    def panel(img, foc, tag, txt, tagcol):
        P = pr.cover(img, W, half, foc, 1.12).convert("RGBA")
        sh = Image.new("RGBA", (W, half), (0, 0, 0, 0)); sh.putalpha(pr.alpha_grad(W, half, 40, 225, 1.4)); P.alpha_composite(sh)
        d = ImageDraw.Draw(P)
        # tag: meme style, big, top left on a solid block
        f = F("mxb", 66); tagtxt = tag.split("|")[0].strip(); e = tag.split("|")[1].strip() if "|" in tag else ""
        tw = f.getlength(tagtxt)
        d.rectangle((0, 24, tw + 60 + (90 if e else 0), 124), fill=tagcol)
        d.text((30, 100), tagtxt, font=f, fill=BLACK if tagcol == YEL else WHITE, anchor="ls")
        ei = emoji_img(e, 70)
        if ei is not None: P.alpha_composite(ei, (int(tw + 50), 40))
        th = text_h(txt, 80, 980, 3, 52)
        t, _ = rows_layer(txt, 80, half - 50 - th, 980, 3, 52)
        P.alpha_composite(t.crop((0, 0, W, half)))
        return P
    A = panel(a, f1, s["then_tag"], s["then"], (70, 70, 70))
    B = panel(b, f2, s["now_tag"], s["now"], YEL)
    q = emoji_img("🤔", 160)
    lg = pr.logo(66, dark=True)
    # roast card
    back = pr.red_grade(pr.cover(pr.load(p2), W, H, f2, 1.3)).convert("RGBA")
    back.alpha_composite(Image.new("RGBA", (W, H), (120, 0, 0, 190)))
    rh = text_h(s["roast"], 128, 960, 4, 72)
    roast, _ = rows_layer(s["roast"], 128, (H - rh) / 2 + 60, 960, 4, 72, stroke=10)
    emo = emoji_img(s.get("emoji", "😂😂"), 150)
    srcl = Image.new("RGBA", (W, H), (0, 0, 0, 0)); small(ImageDraw.Draw(srcl), s.get("src", ""), H - 40, (215, 215, 215), 26)
    TN, TR, dur = 2.0, 5.8, 8.5

    def split(tt):
        im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        im.alpha_composite(A, (0, 0))
        if tt >= TN:
            k = pr.eo((tt - TN) / 0.3)
            im.alpha_composite(B, (int((1 - k) * W), half))
        elif q is not None:
            e = q.rotate(10 * ((int(tt * 4) % 2) * 2 - 1), expand=True)
            im.alpha_composite(e, (int(W / 2 - e.width / 2), int(half + half / 2 - e.height / 2)))
        ImageDraw.Draw(im).rectangle((0, half - 5, W, half + 5), fill=WHITE)
        im.alpha_composite(lg, (W - lg.width - 30, 30))
        if tt < TN: im.alpha_composite(srcl)
        draw_stickers(im, s.get("stickers"), tt)
        return im

    def frame(tt):
        if tt < TR: return split(tt)
        lt = tt - TR
        im = back.copy()
        dx, dy = pr.shake(lt, 0.02, 20, 0.4)
        o = pr.transform(roast, min(1, lt / 0.08), dx=dx, dy=dy, scale=1.5 - 0.5 * pr.eob(lt / 0.3))
        if o is not None: im.alpha_composite(o)
        if emo is not None and lt > 0.25:
            e = emo.rotate(8 * ((int(lt * 6) % 2) * 2 - 1), expand=True)
            im.alpha_composite(e, (int(W / 2 - e.width / 2), int((H - rh) / 2 - e.height - 10)))
        draw_stickers(im, s.get("roast_stickers"), lt)
        im.alpha_composite(lg, (W - lg.width - 30, 30))
        im.alpha_composite(srcl)
        return im
    return frame, dur, TN + 1.0, TR


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("json"); ap.add_argument("mp4"); ap.add_argument("jpg")
    ap.add_argument("--sfx", default=None); ap.add_argument("--sfx-at", type=float, default=None)
    ap.add_argument("--no-audio", action="store_true")
    a = ap.parse_args()
    s = json.load(open(a.json, encoding="utf-8"))
    photos = [(os.path.join(pr.ROOT, p) if not os.path.isabs(p) else p) for p in s["photos"]]
    photos = [(p, pr.focus_of(p)) for p in photos]
    frame, dur, cover_t, roast_t = {"tana": tana, "uturn": uturn}[s["format"]](s, photos)
    tmp = a.mp4 + ".tmp.mp4"
    base = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    if a.sfx and not a.no_audio:
        at = int(1000 * (a.sfx_at if a.sfx_at is not None else roast_t))
        cmd = base + ["-i", a.sfx, "-filter_complex",
                      f"[0:v]format=yuv420p[v];[1:a]adelay={at}|{at},apad,atrim=0:{dur},afade=t=out:st={dur - 0.4}:d=0.4[a]",
                      "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
                      "-c:a", "aac", "-b:a", "192k", "-t", str(dur), "-movflags", "+faststart", tmp]
    else:
        # silent stereo track so Instagram treats it as a normal video
        cmd = base + ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-map", "0:v", "-map", "1:a",
                      "-vf", "format=yuv420p", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
                      "-c:a", "aac", "-t", str(dur), "-movflags", "+faststart", tmp]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cover = None
    for i in range(int(FPS * dur)):
        t = i / FPS
        fr = frame(t).convert("RGB"); p.stdin.write(fr.tobytes())
        if cover is None and t >= cover_t: cover = fr
    p.stdin.close()
    if p.wait(): raise SystemExit("ffmpeg failed")
    os.replace(tmp, a.mp4)
    (cover or fr).save(a.jpg, quality=93)
    print("ok")


if __name__ == "__main__":
    main()
