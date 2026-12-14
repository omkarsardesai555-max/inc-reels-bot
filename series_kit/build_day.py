"""usage: python3 series_kit/build_day.py YYYYMMDD [id,id,...]
Renders 13 posts (09:00..21:00 IST) from unused points, writes media/series/DATE/HH.jpg (cover) + HH.mp4
(animated, rotating series_kit/music/news_*.mp3),
marks points used, prints manifest JSON."""
import sys, json, os, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_post import make
from animate import build
K = os.path.dirname(os.path.abspath(__file__))
date = sys.argv[1]
pts = json.load(open(f"{K}/points.json"))
byid = {p["id"]: p for p in pts}
if len(sys.argv) > 2:
    order = [byid[int(i)] for i in sys.argv[2].split(",")]
else:
    order = [p for p in pts if not p["used"]][:13]
if len(order) < 13:
    raise SystemExit(f"NOT ENOUGH POINTS: {len(order)}")
music = sorted(glob.glob(f"{K}/music/news_*.mp3"))
out = f"media/series/{date}"
os.makedirs(out, exist_ok=True)
man = []
for i, (h, p) in enumerate(zip(range(9, 22), order)):
    jpg, mp4 = f"{out}/{h:02d}.jpg", f"{out}/{h:02d}.mp4"
    make(p["text"], jpg)
    build(p["text"], mp4, music=music[i % len(music)])
    p["used"] = date
    man.append({"hour": h, "id": p["id"], "text": p["text"], "jpg": jpg, "mp4": mp4})
json.dump(pts, open(f"{K}/points.json", "w"), ensure_ascii=False, indent=1)
json.dump(man, open(f"{out}/manifest.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(man, ensure_ascii=False))
