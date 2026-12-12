"""Hosting and publishing. Hosting uses GitHub Releases of this (public) repo, so no extra account is needed.
Publishing is either Metricool's scheduler API or the Instagram Graph API directly."""
import os
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from . import config as C


def host(paths, tag):
    """Upload mp4 files as release assets, return {filename: public_url}."""
    repo = os.environ["GITHUB_REPOSITORY"]
    subprocess.run(["gh", "release", "create", tag, "--title", tag, "--notes", "daily reels"],
                   check=False, capture_output=True)
    subprocess.run(["gh", "release", "upload", tag, *[str(p) for p in paths], "--clobber"], check=True)
    return {Path(p).name: f"https://github.com/{repo}/releases/download/{tag}/{Path(p).name}" for p in paths}


def cleanup_releases(keep_days=5):
    """Delete release assets older than keep_days so storage does not grow forever."""
    out = subprocess.run(["gh", "release", "list", "--limit", "100", "--json", "tagName,createdAt"],
                         capture_output=True, text=True)
    if out.returncode != 0:
        return
    import json
    cutoff = datetime.now(timezone.utc) - timedelta(days=keep_days)
    for r in json.loads(out.stdout or "[]"):
        created = datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00"))
        if created < cutoff and r["tagName"].startswith("reels-"):
            subprocess.run(["gh", "release", "delete", r["tagName"], "--cleanup-tag", "-y"], check=False)


def schedule_metricool(video_url, caption, when):
    """Create a scheduled Instagram Reel in Metricool. `when` is an aware datetime in IST."""
    if not C.METRICOOL_TOKEN:
        raise RuntimeError("METRICOOL_TOKEN missing")
    body = {
        "publicationDate": {"dateTime": when.strftime("%Y-%m-%dT%H:%M:%S"), "timezone": "Asia/Calcutta"},
        "text": caption,
        "providers": [{"network": "instagram"}],
        "media": [video_url],
        "autoPublish": True,
        "draft": False,
        "instagramData": {"type": "REEL", "showReelOnFeed": True, "autoPublish": True},
    }
    r = requests.post("https://app.metricool.com/api/v2/scheduler/posts",
                      params={"blogId": C.METRICOOL_BLOG_ID, "userId": C.METRICOOL_USER_ID},
                      headers={"X-Mc-Auth": C.METRICOOL_TOKEN, "Content-Type": "application/json"},
                      json=body, timeout=60)
    if not r.ok:
        raise RuntimeError(f"Metricool {r.status_code}: {r.text[:500]}")
    return r.json()


def publish_instagram(video_url, caption):
    """Publish a Reel immediately through the Instagram Graph API."""
    if not C.IG_ACCESS_TOKEN:
        raise RuntimeError("IG_ACCESS_TOKEN missing")
    base = "https://graph.facebook.com/v21.0"
    r = requests.post(f"{base}/{C.IG_USER_ID}/media", timeout=60, data={
        "media_type": "REELS", "video_url": video_url, "caption": caption,
        "share_to_feed": "true", "access_token": C.IG_ACCESS_TOKEN})
    if not r.ok:
        raise RuntimeError(f"IG create {r.status_code}: {r.text[:500]}")
    cid = r.json()["id"]
    for _ in range(40):  # up to ~10 minutes
        s = requests.get(f"{base}/{cid}", params={"fields": "status_code,status",
                                                   "access_token": C.IG_ACCESS_TOKEN}, timeout=60).json()
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"IG processing failed: {s}")
        time.sleep(15)
    else:
        raise RuntimeError("IG processing timed out")
    r = requests.post(f"{base}/{C.IG_USER_ID}/media_publish", timeout=60,
                      data={"creation_id": cid, "access_token": C.IG_ACCESS_TOKEN})
    if not r.ok:
        raise RuntimeError(f"IG publish {r.status_code}: {r.text[:500]}")
    return r.json()
