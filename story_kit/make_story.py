"""INC. Kolhapur 'तासाची ठळक बातमी' story generator (1080x1920 JPG).
Usage: python3 make_story.py story.json out.jpg
story.json: {"time": "दुपारी 3", "kicker": "हिवाळी अधिवेशन, नागपूर",
             "headline": "text with *highlight* words", "body": "2 to 4 short sentences"}
Needs: pip install pillow opencv-python-headless numpy (Pillow with raqm for Marathi shaping).
"""
import sys, os, json, cv2, numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1080, 1920
FONT = {"r": "Poppins-400.ttf", "m": "Poppins-500.ttf", "sb": "Poppins-600.ttf", "xb": "Poppins-800.ttf"}
DG = (43, 43, 43); GREY = (95, 95, 95); SAF = (232, 112, 10); GRN = (19, 136, 8)
_fc = {}
def F(w, s):
    if (w, s) not in _fc: _fc[(w, s)] = ImageFont.truetype(os.path.join(HERE, FONT[w]), s, layout_engine=ImageFont.Layout.RAQM)
    return _fc[(w, s)]
def wrap(s, w, size, maxw):
    f = F(w, size); rows = []; cur = []
    for t in s.split(" "):
        test = " ".join(x.strip("*") for x in cur + [t])
        if cur and f.getlength(test) > maxw: rows.append(cur); cur = [t]
        else: cur.append(t)
    rows.append(cur); out = []; on = False
    for r in rows:
        toks = []
        for t in r:
            if t.startswith("*"): on = True
            toks.append((t.strip("*"), on))
            if t.endswith("*"): on = False
        out.append(toks)
    return out
def block(d, txt, w, size, x, y, col, hl, maxw):
    f = F(w, size); sp = f.getlength(" ")
    for row in wrap(txt, w, size, maxw):
        xx = x
        for t, on in row:
            d.text((xx, y + size * 1.1), t, font=f, fill=(hl if on else col), anchor="ls"); xx += f.getlength(t) + sp
        y += size * 1.32
    return y
def layout(d, s, y, x=150, mw=670):
    y = block(d, f"तासाची ठळक बातमी  |  *{s['time']}*", "sb", 34, x, y, SAF, GRN, mw) + 30
    d.line((x, y, x + 120, y), fill=SAF, width=6); y += 50
    if s.get("kicker"): y = block(d, s["kicker"], "m", 40, x, y, GREY, SAF, mw) + 16
    size = 96
    while size > 56 and len(wrap(s["headline"], "xb", size, mw)) > 5: size -= 4
    y = block(d, s["headline"], "xb", size, x, y, DG, SAF, mw) + 40
    return block(d, s["body"], "m", 46, x, y, (70, 70, 70), GRN, mw)
def make(s, out):
    tpl = cv2.imread(os.path.join(HERE, "template.png"))
    X0, Y0, X1, Y1 = 103, 266, 977, 1684
    reg = tpl[Y0:Y1, X0:X1].astype(np.int16)
    grey = (np.abs(reg[:, :, 0] - reg[:, :, 2]) < 14) & (reg.mean(2) > 195) & (reg.mean(2) < 240)
    m = cv2.GaussianBlur(grey.astype(np.float32), (0, 0), 1.2)[:, :, None]
    tpl[Y0:Y1, X0:X1] = (reg * (1 - m) + np.array([246, 249, 250]) * m).astype(np.uint8)
    im = Image.fromarray(cv2.cvtColor(tpl, cv2.COLOR_BGR2RGB))
    end = layout(ImageDraw.Draw(Image.new("RGB", (W, H))), s, 0)
    y0 = int(300 + max(0, (1620 - 300 - end) / 2))
    end = layout(ImageDraw.Draw(im), s, y0)
    if end > 1640: raise SystemExit("TEXT OVERFLOW: shorten body or headline")
    im.save(out, quality=93)
if __name__ == "__main__":
    make(json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2])
