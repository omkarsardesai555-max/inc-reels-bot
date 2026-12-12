"""python -m src.main plan         daily: research, render, host, schedule
   python -m src.main publish_due  hourly (Instagram direct mode only): publish reels whose slot has come"""
import json
import os
import sys
from datetime import datetime, timedelta

from . import config as C
from . import news, publish
from .render import render_reel

MONTHS = ["जानेवारी", "फेब्रुवारी", "मार्च", "एप्रिल", "मे", "जून", "जुलै", "ऑगस्ट",
          "सप्टेंबर", "ऑक्टोबर", "नोव्हेंबर", "डिसेंबर"]
DEV = str.maketrans("0123456789", "०१२३४५६७८९")


def marathi_date(d):
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}".translate(DEV)


def load(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def save(p, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def next_slots(n, now):
    out = []
    for day in range(3):
        d = (now + timedelta(days=day)).date()
        for s in C.SLOTS:
            h, m = map(int, s.split(":"))
            t = datetime(d.year, d.month, d.day, h, m, tzinfo=C.TZ)
            if t > now + timedelta(minutes=25):
                out.append(t)
    return out[:n]


def plan():
    now = datetime.now(C.TZ)
    queue = load(C.DATA / "queue.json", [])
    history = load(C.DATA / "history.json", [])
    day_key = now.strftime("%Y%m%d")
    if any(q["day"] == day_key for q in queue) and not os.getenv("FORCE"):
        print("Already planned today, set FORCE=1 to redo.")
        return
    n = C.REELS_PER_DAY
    fixture = os.getenv("NEWS_FIXTURE")
    posts = json.loads(open(fixture, encoding="utf-8").read()) if fixture else \
        news.get_posts(n, history, marathi_date(now))
    if not posts:
        raise SystemExit("No verified posts today. Nothing published.")
    print(f"{len(posts)} verified posts (wanted {n})")

    C.OUT.mkdir(exist_ok=True)
    slots = next_slots(len(posts), now)
    base_seed = now.toordinal() * 7
    files = []
    for i, p in enumerate(posts):
        fn = C.OUT / f"reel_{day_key}_{i + 1:02d}.mp4"
        render_reel(p, (base_seed + i) % 1000, fn)
        files.append(fn)
        print("rendered", fn.name)

    urls = {}
    if not C.DRY_RUN:
        tag = f"reels-{day_key}"
        urls = publish.host(files, tag)
        publish.cleanup_releases()

    for i, p in enumerate(posts):
        item = {"day": day_key, "file": files[i].name, "when": slots[i].isoformat(),
                "headline": p["headline"], "source_url": p.get("source_url", ""),
                "caption": news.full_caption(p), "status": "dryrun"}
        if not C.DRY_RUN:
            item["video_url"] = urls[files[i].name]
            item["status"] = "planned"
            if C.PUBLISHER == "metricool":
                try:
                    publish.schedule_metricool(item["video_url"], item["caption"], slots[i])
                    item["status"] = "scheduled"
                except Exception as e:  # keep going, record the error
                    item["status"], item["error"] = "failed", str(e)
                    print("schedule failed:", e)
        queue.append(item)
        history.append(p.get("topic") or p["headline"][:40])
    save(C.DATA / "queue.json", queue[-200:])
    save(C.DATA / "history.json", history[-200:])
    print("done:", {s: sum(1 for q in queue if q["day"] == day_key and q["status"] == s)
                    for s in ("dryrun", "planned", "scheduled", "failed")})


def publish_due():
    if C.DRY_RUN or C.PUBLISHER != "instagram":
        print("Not in instagram live mode, nothing to do.")
        return
    now = datetime.now(C.TZ)
    queue = load(C.DATA / "queue.json", [])
    for q in queue:
        if q["status"] == "planned" and datetime.fromisoformat(q["when"]) <= now:
            try:
                publish.publish_instagram(q["video_url"], q["caption"])
                q["status"] = "published"
                print("published", q["file"])
            except Exception as e:
                q["status"], q["error"] = "failed", str(e)
                print("failed", q["file"], e)
    save(C.DATA / "queue.json", queue)


if __name__ == "__main__":
    {"plan": plan, "publish_due": publish_due}[sys.argv[1]]()
