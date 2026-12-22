"""Publish due posts of the "काँग्रेस ला लाख वाईट म्हणा पण..." series straight to Instagram (no Metricool).

Runs from .github/workflows/series_publish.yml (cron asks for every 10 min, but GitHub
usually starts it only every 40-60 min, so each run posts everything that is due). For today's date (IST) it reads
media/series/D/manifest.json and, for each entry, publishes:
  REEL  at HH:00 IST (caption = series line + point + hashtags, cover = HH.jpg)
  STORY at HH:30 IST (same mp4, no caption)
What has been posted is recorded in media/series/D/published.json so nothing is posted twice.

Secret needed: IG_ACCESS_TOKEN.
  - Token from "Instagram API with Instagram Login" (starts with IGAA...) -> graph.instagram.com, account "me"
  - Token from "Instagram API with Facebook Login" (starts with EAA...)   -> graph.facebook.com, IG_USER_ID
Run with --dry-run to only print what would be posted.
"""
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

ROOT = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("Asia/Kolkata")
REPO = os.getenv("GITHUB_REPOSITORY", "omkarsardesai555-max/inc-reels-bot")
SHA = os.getenv("GITHUB_SHA", "main")
TOKEN = os.getenv("IG_ACCESS_TOKEN", "").strip()
IG_USER_ID = os.getenv("IG_USER_ID", "17841445433519037")
API_VER = "v21.0"
# A post more than this late is skipped instead of posted. GitHub's scheduler often runs this
# job 40-60 min apart (sometimes more), so allow 2 hours before giving up on a slot.
MAX_LATE = timedelta(minutes=int(os.getenv("MAX_LATE_MIN", "120")))
SERIES = "काँग्रेस ला लाख वाईट म्हणा पण..."
TAGS = "#काँग्रेसलालाखवाईटम्हणापण #INCKolhapur #Congress #BJP #Maharashtra"

if TOKEN.startswith("IGAA") or os.getenv("IG_LOGIN") == "instagram":
    BASE, ACCOUNT = f"https://graph.instagram.com/{API_VER}", "me"
else:
    BASE, ACCOUNT = f"https://graph.facebook.com/{API_VER}", IG_USER_ID


def raw_url(rel):
    return f"https://raw.githubusercontent.com/{REPO}/{SHA}/{rel}"


def caption(entry):
    if entry.get("caption"):  # scam / news reels carry their own full caption
        return entry["caption"]
    extra = entry.get("hashtag", "")
    return f"{SERIES}\n{entry['text']}\n\n{TAGS}" + (f" {extra}" if extra else "")


def create_container(kind, entry):
    data = {"access_token": TOKEN, "upload_type": "resumable"}
    if kind == "REEL":
        data.update(media_type="REELS", caption=caption(entry), share_to_feed="true",
                    cover_url=raw_url(entry["jpg"]))
    else:
        data.update(media_type="STORIES")
    r = requests.post(f"{BASE}/{ACCOUNT}/media", data=data, timeout=60)
    if not r.ok:
        raise RuntimeError(f"create {kind} {r.status_code}: {r.text[:400]}")
    j = r.json()
    cid = j["id"]
    # upload the video bytes directly (no dependence on Instagram fetching a URL)
    path = ROOT / entry["mp4"]
    size = path.stat().st_size
    up = j.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{API_VER}/{cid}"
    r = requests.post(up, data=path.read_bytes(), timeout=300, headers={
        "Authorization": f"OAuth {TOKEN}", "offset": "0", "file_size": str(size)})
    if not r.ok:
        # fall back to Instagram fetching the public raw URL
        data.pop("upload_type")
        data["video_url"] = raw_url(entry["mp4"])
        r2 = requests.post(f"{BASE}/{ACCOUNT}/media", data=data, timeout=60)
        if not r2.ok:
            raise RuntimeError(f"upload {r.status_code}: {r.text[:300]} | url mode {r2.status_code}: {r2.text[:300]}")
        cid = r2.json()["id"]
    return cid


def wait_and_publish(cid):
    for _ in range(60):  # up to ~10 minutes
        s = requests.get(f"{BASE}/{cid}", params={"fields": "status_code,status", "access_token": TOKEN},
                         timeout=60).json()
        code = s.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"processing failed: {s}")
        time.sleep(10)
    else:
        raise RuntimeError("processing timed out")
    r = requests.post(f"{BASE}/{ACCOUNT}/media_publish", data={"creation_id": cid, "access_token": TOKEN},
                      timeout=60)
    if not r.ok:
        raise RuntimeError(f"publish {r.status_code}: {r.text[:400]}")
    return r.json().get("id")


def main():
    dry = "--dry-run" in sys.argv
    now = datetime.now(TZ)
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        now = datetime.strptime(sys.argv[1], "%Y%m%d%H%M").replace(tzinfo=TZ)
    day = now.strftime("%Y%m%d")
    # POST_DIR lets another workflow reuse this publisher (e.g. media/scam for the scam reels)
    folder = ROOT / os.getenv("POST_DIR", "media/series") / day
    man = folder / "manifest.json"
    if not man.exists():
        print("no manifest for", day)
        return 0
    entries = json.loads(man.read_text())
    state_path = folder / "published.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    if not TOKEN and not dry:
        print("IG_ACCESS_TOKEN secret missing")
        return 1
    failed = 0
    # Only the newest due slot of each kind is posted; older missed slots are skipped, so a
    # catch-up run (token fixed, GitHub cron late) never dumps several reels at once.
    newest = {}
    def kinds(e):  # "story": false -> reel only; "only": "story" -> story only, at "story_minute" (default 0)
        if e.get("only") == "story":
            return (("STORY", int(e.get("story_minute", 0))),)
        return (("REEL", 0), ("STORY", 30)) if e.get("story", True) else (("REEL", 0),)

    for e in entries:
        for kind, minute in kinds(e):
            due = now.replace(hour=e["hour"], minute=minute, second=0, microsecond=0)
            if due <= now:
                newest[kind] = e["hour"]
    for e in entries:
        for kind, minute in kinds(e):
            key = f"{e['hour']:02d}:{minute:02d} {kind}"
            due = now.replace(hour=e["hour"], minute=minute, second=0, microsecond=0)
            if key in state and state[key].get("status") in ("done", "skipped_late", "skipped_superseded"):
                continue
            if now < due:
                continue
            if now - due > MAX_LATE:
                state[key] = {"status": "skipped_late", "at": now.isoformat()}
                print("skip (too late)", key)
                continue
            if e["hour"] != newest.get(kind):
                state[key] = {"status": "skipped_superseded", "at": now.isoformat()}
                print("skip (newer slot due)", key)
                continue
            if dry:
                print("would post", key, e["mp4"])
                continue
            try:
                media_id = wait_and_publish(create_container(kind, e))
                state[key] = {"status": "done", "media_id": media_id, "at": datetime.now(TZ).isoformat()}
                print("posted", key, media_id)
            except Exception as ex:  # keep going with the next item, retry this one next run
                tries = state.get(key, {}).get("tries", 0) + 1
                state[key] = {"status": "error", "tries": tries, "error": str(ex)[:500]}
                print("FAILED", key, ex)
                failed += 1
    if not dry:
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=1))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
