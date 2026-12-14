"""Animated 10 s version of the 'तासाची ठळक बातमी' story (1080x1920 MP4) with a news music bed.
Same design as make_story.py; elements come in one after another.
usage: python3 animate_story.py story.json out.mp4 [music.mp3]
If music is omitted, series_kit/music/news_0N.mp3 is picked from the hour in the time label order."""
import sys, os, json, math, subprocess, glob
import numpy as np, cv2
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_story as ms

W, H, FPS, DUR = ms.W, ms.H, 30, 10.0


def background():
    tpl = cv2.imread(os.path.join(HERE, "template.png"))
    X0, Y0, X1, Y1 = 103, 266, 977, 1684
    reg = tpl[Y0:Y1, X0:X1].astype(np.int16)
    grey = (np.abs(reg[:, :, 0] - reg[:, :, 2]) < 14) & (reg.mean(2) > 195) & (reg.mean(2) < 240)
    m = cv2.GaussianBlur(grey.astype(np.float32), (0, 0), 1.2)[:, :, None]
    tpl[Y0:Y1, X0:X1] = (reg * (1 - m) + np.array([246, 249, 250]) * m).astype(np.uint8)
    return Image.fromarray(cv2.cvtColor(tpl, cv2.COLOR_BGR2RGB)).convert("RGBA")


def layer():
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def rows_layers(txt, w, size, x, y, col, hl, mw):
    """One transparent layer per wrapped row, using make_story's wrapping and colours."""
    f = ms.F(w, size); sp = f.getlength(" "); out = []
    for row in ms.wrap(txt, w, size, mw):
        im, d = layer(); xx = x
        for t, on in row:
            d.text((xx, y + size * 1.1), t, font=f, fill=(hl if on else col), anchor="ls"); xx += f.getlength(t) + sp
        out.append((im, y, y + size * 1.32)); y += size * 1.32
    return out, y


def build_layers(s, y, x=150, mw=670):
    L = {}
    L["label"], y = rows_layers(f"तासाची ठळक बातमी  |  *{s['time']}*", "sb", 34, x, y, ms.SAF, ms.GRN, mw)
    y += 30
    L["rule"] = (x, y); y += 50
    if s.get("kicker"):
        L["kicker"], y = rows_layers(s["kicker"], "m", 40, x, y, ms.GREY, ms.SAF, mw); y += 16
    else:
        L["kicker"] = []
    size = 96
    while size > 56 and len(ms.wrap(s["headline"], "xb", size, mw)) > 5:
        size -= 4
    L["head"], y = rows_layers(s["headline"], "xb", size, x, y, ms.DG, ms.SAF, mw); y += 40
    L["body"], y = rows_layers(s["body"], "m", 46, x, y, (70, 70, 70), ms.GRN, mw)
    return L, y


def eo(p): p = min(max(p, 0), 1); return 1 - (1 - p) ** 3


def eob(p, k=1.8): p = min(max(p, 0), 1) - 1; return 1 + (k + 1) * p ** 3 + k * p ** 2


def put(base, lay, alpha=1.0, dx=0, dy=0, scale=1.0, cx=None, cy=None):
    im = lay
    if scale != 1.0:
        bb = im.getbbox()
        if not bb: return
        crop = im.crop(bb)
        nw, nh = max(1, int(crop.size[0] * scale)), max(1, int(crop.size[1] * scale))
        crop = crop.resize((nw, nh), Image.BICUBIC)
        ccx, ccy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        im.alpha_composite(crop, (int(ccx - nw / 2), int(ccy - nh / 2)))
    if alpha < 1:
        a = im.getchannel("A").point(lambda v: int(v * alpha)); im = im.copy(); im.putalpha(a)
    if dx or dy:
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sh.alpha_composite(im, (int(dx), int(dy))); im = sh
    base.alpha_composite(im)


def frames(s):
    bg = background()
    _, end = build_layers(s, 0)
    y0 = int(300 + max(0, (1620 - 300 - end) / 2))
    L, end = build_layers(s, y0)
    if end > 1640:
        raise SystemExit("TEXT OVERFLOW: shorten body or headline")
    t = 0.15; sched = []
    for im, *_ in L["label"]: sched.append(("fade", im, t)); t += 0.1
    t_rule = t; t += 0.35
    for im, *_ in L["kicker"]: sched.append(("slide", im, t)); t += 0.15
    t += 0.15
    for im, *_ in L["head"]: sched.append(("slam", im, t)); t += 0.4
    t += 0.2
    for im, *_ in L["body"]: sched.append(("rise", im, t)); t += 0.35
    out = []
    rx, ry = L["rule"]
    for f in range(int(FPS * DUR)):
        tt = f / FPS
        im = bg.copy()
        for kind, lay, t0 in sched:
            p = (tt - t0) / (0.3 if kind != "slam" else 0.32)
            if p <= 0: continue
            if kind == "fade": put(im, lay, min(1, p))
            elif kind == "slide": put(im, lay, min(1, p * 1.5), dx=-60 * (1 - eo(p)))
            elif kind == "rise": put(im, lay, min(1, p * 1.5), dy=45 * (1 - eo(p)))
            elif kind == "slam":
                sc = 1.45 - 0.45 * eob(p)
                shake = math.sin(p * 55) * 5 * (1.6 - p) if 0.9 < p < 1.6 else 0
                put(im, lay, min(1, p * 2.5), dx=shake, scale=sc)
        p = (tt - t_rule) / 0.35
        if p > 0:
            ImageDraw.Draw(im).line((rx, ry, rx + 120 * eo(p), ry), fill=ms.SAF, width=6)
        out.append(im.convert("RGB").tobytes())
    return out


def pick_music(s):
    tracks = sorted(glob.glob(os.path.join(HERE, "..", "series_kit", "music", "news_*.mp3")))
    digits = "".join(ch for ch in s.get("time", "") if ch.isdigit())
    return tracks[(int(digits) if digits else 0) % len(tracks)]


def build(s, mp4, music=None):
    music = music or pick_music(s)
    fr = frames(s)
    tmp = mp4 + ".tmp.mp4"
    p = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", music,
        "-filter_complex", f"[0:v]format=yuv420p[v];[1:a]atrim=0:{DUR},afade=t=out:st={DUR - 0.6}:d=0.6[a]",
        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
        "-c:a", "aac", "-b:a", "192k", "-t", str(DUR), "-movflags", "+faststart", tmp], stdin=subprocess.PIPE)
    for b in fr: p.stdin.write(b)
    p.stdin.close()
    if p.wait(): raise SystemExit("ffmpeg failed")
    os.replace(tmp, mp4)


if __name__ == "__main__":
    s = json.load(open(sys.argv[1]))
    build(s, sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    print("ok")
