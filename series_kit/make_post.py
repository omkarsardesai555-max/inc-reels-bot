"""INC Kolhapur series post: "काँग्रेस ला लाख वाईट म्हणा पण..."
usage: python3 make_post.py "point text" out.jpg [out.mp4 music.mp3]
Makes the 1220x2170 image; with an mp4 path also makes a 10 s still reel (1080x1920)."""
import sys, os, subprocess
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
HEAD = "काँग्रेस ला लाख\nवाईट म्हणा पण..."
BLUE = (20, 10, 150)
INK = (17, 17, 17)
F_HEAD = os.path.join(HERE, "Poppins-800.ttf")
F_BODY = os.path.join(HERE, "Poppins-500.ttf")
W = 1220
MAXW = 1020


def wrap(d, text, font, maxw):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for w in para.split():
            t = (cur + " " + w).strip()
            if d.textlength(t, font=font) <= maxw:
                cur = t
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
    return lines


def centered(d, lines, font, y, lh, fill):
    for ln in lines:
        tw = d.textlength(ln, font=font)
        d.text(((W - tw) / 2, y), ln, font=font, fill=fill, anchor="ls")
        y += lh
    return y


def make(text, out):
    im = Image.open(os.path.join(HERE, "template.png")).convert("RGB")
    d = ImageDraw.Draw(im)
    fh = ImageFont.truetype(F_HEAD, 128, layout_engine=ImageFont.Layout.RAQM)
    centered(d, HEAD.split("\n"), fh, 590, 190, BLUE)
    # body: shrink until it fits between y 900 and 1480
    for size in (74, 70, 66, 62, 58, 54):
        fb = ImageFont.truetype(F_BODY, size, layout_engine=ImageFont.Layout.RAQM)
        lines = wrap(d, text, fb, MAXW)
        lh = int(size * 1.42)
        if 1000 + lh * (len(lines) - 1) <= 1440:
            break
    else:
        raise SystemExit("TEXT OVERFLOW")
    centered(d, lines, fb, 1000, lh, INK)
    im.save(out, quality=95)
    return out


def reel(img, mp4, music, dur=10):
    tmp = mp4 + ".tmp.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-framerate", "30", "-i", img, "-i", music,
        "-filter_complex",
        f"[0:v]scale=1080:1920:flags=lanczos,format=yuv420p,loop=-1:1,trim=duration={dur},setpts=N/30/TB[v];"
        f"[1:a]atrim=0:{dur},afade=t=in:d=0.5,afade=t=out:st={dur-1.2}:d=1.2,loudnorm=I=-14:TP=-1.5[a]",
        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
        "-r", "30", "-c:a", "aac", "-b:a", "192k", "-t", str(dur), "-movflags", "+faststart", tmp,
    ], check=True)
    os.replace(tmp, mp4)


if __name__ == "__main__":
    make(sys.argv[1], sys.argv[2])
    if len(sys.argv) > 4:
        reel(sys.argv[2], sys.argv[3], sys.argv[4])
    print("ok")
