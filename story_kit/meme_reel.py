"""Danve-style meme reels: short, one real photo, one sarcastic line.

Two formats (reel.json "format"):
  tana  (~6 s): person's real photo, their on-record words on top (readable from frame 0),
                the sarcastic line slams in at 2.2 s, held to the end.
  uturn (~8.5 s): split screen. Top "तेव्हा" (B&W photo + old statement, date),
                bottom "आता" (colour photo + what happened / said later) slides in at 2.0 s,
                then the punch on red at 6.0 s.

reel.json:
  tana : {"format":"tana","label":"नवनाथ बन (भाजप), 1 जानेवारी:","quote":"...","tana":"... *hl* ...","photos":[p]}
  uturn: {"format":"uturn","then_label":"तेव्हा · 13 सप्टेंबर 2021","then":"...","now_label":"आता · जुलै 2023",
          "now":"...","punch":"...","photos":[then_photo, now_photo]}
usage: python3 meme_reel.py reel.json out.mp4 out.jpg [--no-music]
"""
import sys, os, json, subprocess, argparse
from PIL import Image, ImageDraw, ImageOps, ImageEnhance

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import photo_reel as pr
import simple_reel as sr

W, H, FPS = 1080, 1920, 30
WHITE, BLACK, YEL, RED = (255, 255, 255), (0, 0, 0), (255, 214, 0), (200, 0, 0)
F = pr.F


def text_layer(txt, size, y, maxw=960, rows=5, minsize=52, col=WHITE, hl=YEL, stroke=7):
    size = pr.fit(txt, "mxb", size, maxw, rows, minsize)
    rs, h = pr.stroke_rows(txt, "mxb", size, W / 2, y, maxw, col=col, hl=hl, stroke=stroke, lh=1.16)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for r in rs: lay.alpha_composite(r)
    return lay, h


def measure(txt, size, maxw=960, rows=5, minsize=52):
    size = pr.fit(txt, "mxb", size, maxw, rows, minsize)
    n = len(pr.wrap(txt, F("mxb", size), maxw))
    return n * size * 1.16


def chip(d, text, cx, y, fill, size=46):
    f = F("mxb", size); tw = f.getlength(text)
    d.rounded_rectangle((cx - tw / 2 - 28, y, cx + tw / 2 + 28, y + size + 30), radius=14, fill=fill)
    d.text((cx, y + size + 8), text, font=f, fill=BLACK if fill == YEL else WHITE, anchor="ms")
    return size + 30


def tana(s, photos):
    p, fc = photos[0]
    src = ImageEnhance.Contrast(pr.load(p)).enhance(1.08)
    lg = pr.logo(84, dark=True)
    # top: label + quote on a dark gradient
    top = sr.shade("top", 245)
    qh = measure(s["quote"], 76, rows=4)
    lab = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lab)
    ch = chip(d, s["label"], W / 2, 170, RED)
    q, _ = text_layer(s["quote"], 76, 170 + ch + 24, rows=4)
    # bottom: the tana line
    bot = sr.shade("bottom", 250)
    th = measure(s["tana"], 120, rows=3, minsize=70)
    t, _ = text_layer(s["tana"], 120, H - 300 - th, rows=3, minsize=70, stroke=9)
    dur = 6.0

    def frame(tt):
        im = pr.cover(src, W, H, (fc[0], fc[1] - 0.02), 1.18 - 0.08 * pr.eo(tt / dur)).convert("RGBA")
        im.alpha_composite(top); im.alpha_composite(lab); im.alpha_composite(q)
        if tt >= 2.2:
            k = (tt - 2.2) / 0.3
            im.alpha_composite(bot)
            dx, dy = pr.shake(tt, 2.25, 18, 0.35)
            o = pr.transform(t, min(1, k * 3), dx=dx, dy=dy, scale=1.5 - 0.5 * pr.eob(k))
            if o is not None: im.alpha_composite(o)
        im.alpha_composite(lg, (40, 46))
        return im
    return frame, dur, 2.8


def uturn(s, photos):
    (p1, f1), (p2, f2) = photos[0], photos[-1]
    half = H // 2
    a = ImageEnhance.Contrast(ImageOps.grayscale(pr.load(p1)).convert("RGB")).enhance(1.3)
    b = ImageEnhance.Contrast(pr.load(p2)).enhance(1.08)
    A = pr.cover(a, W, half, f1, 1.1).convert("RGBA")
    B = pr.cover(b, W, half, f2, 1.1).convert("RGBA")
    # dark wash bottom of each half for text
    def wash():
        g = pr.alpha_grad(W, half, 60, 235, 1.2) if hasattr(pr, "alpha_grad") else None
        im = Image.new("RGBA", (W, half), (0, 0, 0, 0))
        if g is not None:
            im = Image.new("RGBA", (W, half), (0, 0, 0, 255)); im.putalpha(g if g.mode == "L" else g.convert("L"))
        else:
            im = Image.new("RGBA", (W, half), (0, 0, 0, 150))
        return im
    A.alpha_composite(wash()); B.alpha_composite(wash())
    def half_text(img, label, txt, fill):
        lay = Image.new("RGBA", (W, half), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
        th = measure(txt, 70, rows=4, minsize=48)
        y0 = half - 60 - th
        ch = chip(d, label, W / 2, int(y0 - 100), fill)
        big = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        t, _ = text_layer(txt, 70, y0, rows=4, minsize=48)
        lay.alpha_composite(t.crop((0, 0, W, half)))
        img = img.copy(); img.alpha_composite(lay); return img
    A = half_text(A, s["then_label"], s["then"], (90, 90, 90))
    B = half_text(B, s["now_label"], s["now"], RED)
    lg = pr.logo(76, dark=True)
    punch = sr.punch_card({"punch": s["punch"]}, (p2, f2), YEL)
    t_now, t_punch, dur = 2.0, 6.0, 8.3

    def frame(tt):
        if tt >= t_punch:
            im = punch(tt - t_punch)
            if tt - t_punch < 0.2:
                prev = frame_split(t_punch - 0.01)
                im = pr._wipe(prev, im, (tt - t_punch) / 0.2, RED)
            return im
        return frame_split(tt)

    def frame_split(tt):
        im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        im.alpha_composite(A, (0, 0))
        if tt >= t_now:
            k = pr.eo((tt - t_now) / 0.35)
            im.alpha_composite(B, (0, int(half + (1 - k) * half)))
            d = ImageDraw.Draw(im)
            d.rectangle((0, half - 6, W, half + 6), fill=YEL)
        else:
            d = ImageDraw.Draw(im)
            d.rectangle((0, half - 6, W, half + 6), fill=YEL)
            f = F("mxb", 130)
            d.text((W / 2, half + half / 2 + 45), "आता?", font=f, fill=YEL, anchor="ms", stroke_width=8, stroke_fill=BLACK)
        im.alpha_composite(lg, (40, 46))
        return im
    return frame, dur, 3.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("json"); ap.add_argument("mp4"); ap.add_argument("jpg")
    ap.add_argument("--no-music", action="store_true"); ap.add_argument("--music", default=None)
    a = ap.parse_args()
    s = json.load(open(a.json, encoding="utf-8"))
    photos = [(os.path.join(pr.ROOT, p) if not os.path.isabs(p) else p) for p in s["photos"]]
    photos = [(p, pr.focus_of(p)) for p in photos]
    frame, dur, cover_t = {"tana": tana, "uturn": uturn}[s["format"]](s, photos)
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
