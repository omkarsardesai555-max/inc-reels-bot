import os
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
DATA = ROOT / "data"
OUT = ROOT / "out"
TZ = ZoneInfo("Asia/Kolkata")

# Claude model used for news research and Marathi copywriting
MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")

# How many reels per day
REELS_PER_DAY = int(os.getenv("REELS_PER_DAY", "10"))

# Publish slots in IST (HH:MM). Ten slots spread across the day.
SLOTS = ["08:30", "10:00", "11:30", "13:00", "14:30",
         "16:00", "17:30", "19:00", "20:30", "21:45"]

# "metricool" or "instagram"
PUBLISHER = os.getenv("PUBLISHER", "metricool")

# DRY_RUN=true: render reels and keep them as downloadable files, publish nothing.
DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"

# Metricool ids (from your Metricool account)
METRICOOL_TOKEN = os.getenv("METRICOOL_TOKEN", "")
METRICOOL_BLOG_ID = os.getenv("METRICOOL_BLOG_ID", "8792642")
METRICOOL_USER_ID = os.getenv("METRICOOL_USER_ID", "6976540")

# Instagram Graph API (only if PUBLISHER=instagram)
IG_USER_ID = os.getenv("IG_USER_ID", "17841445433519037")
IG_ACCESS_TOKEN = os.getenv("IG_ACCESS_TOKEN", "")

HANDLE = "@inc.kolhapur"
