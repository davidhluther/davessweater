#!/usr/bin/env python3
"""
capture_nye_fireworks_forecast.py — the sky forecast capture for the New
Year's Eve fireworks report (/reports/fireworks-new-years-eve-2026).

Same Open-Meteo hourly fields and file shape as capture_fireworks_forecast.py
(its fetch helper is reused), with one difference: the shows are at midnight,
so the "night" of December 31 keeps 5 PM through 11 PM on the 31st AND the
first two hours of January 1. Each hour dict carries its real local time.

Writes data/nye_fireworks_forecast.json (one file, overwritten daily; the site
fails closed on staleness via fetched_at). Stdlib only.

Self-gating: outside December 26-31 (America/New_York) it exits 0 without
writing, so daily_capture.yml can call it unconditionally year-round.
--force overrides the gate for testing.

Venue ids + coordinates mirror src/lib/nyeFireworks.ts — keep in sync.
"""

import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from capture_fireworks_forecast import HOURLY_FIELDS, fetch_venue  # noqa: F401

NY = ZoneInfo("America/New_York")
BASE_DIR = Path(__file__).resolve().parent.parent
OUT_PATH = BASE_DIR / "data" / "nye_fireworks_forecast.json"

# Keep in sync with src/lib/nyeFireworks.ts (ids must match).
VENUES = {
    "sugar-mountain": (36.1302, -81.8591),  # Sugar Mountain Resort base lodge
    "beech-mountain": (36.1961, -81.8778),  # Beech Mountain Resort village
    "app-ski-mtn": (36.1740, -81.6619),     # Appalachian Ski Mtn.
}

FIELD_KEYS = {
    "cloud_low": "cloud_cover_low", "cloud_mid": "cloud_cover_mid", "cloud_high": "cloud_cover_high",
    "precip_prob": "precipitation_probability", "precip_in": "precipitation",
    "temp_f": "temperature_2m", "dewpoint_f": "dew_point_2m",
    "wind_mph": "wind_speed_10m", "wind_dir_deg": "wind_direction_10m",
    "visibility_m": "visibility",
}

# Season gate, month/day so it re-arms every year with zero maintenance.
SEASON_START = (12, 26)
SEASON_END = (12, 31)

EVENING_FROM_HOUR = 17   # 5 PM on the 31st
AFTER_MIDNIGHT_HOURS = 2  # 12 AM and 1 AM on the 1st


def in_season(today: date) -> bool:
    return SEASON_START <= (today.month, today.day) <= SEASON_END


def nye_hours(payload: dict, nye: date) -> list:
    """Hours from 5 PM on `nye` through 1 AM the next morning, in order."""
    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    next_day = nye + timedelta(days=1)
    out = []
    for i, t in enumerate(times):
        day, clock = t.split("T")
        hour = int(clock[:2])
        keep = (day == nye.isoformat() and hour >= EVENING_FROM_HOUR) or (
            day == next_day.isoformat() and hour < AFTER_MIDNIGHT_HOURS
        )
        if not keep:
            continue
        row = {"time": t}
        for key, field in FIELD_KEYS.items():
            arr = hourly.get(field) or []
            row[key] = arr[i] if i < len(arr) else None
        out.append(row)
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="fetch even outside the season window")
    args = parser.parse_args()

    now = datetime.now(NY)
    today = now.date()
    if not args.force and not in_season(today):
        print(f"Out of season ({today}); skipping New Year's Eve fireworks forecast capture.")
        return 0

    nye = date(today.year, 12, 31)
    out: dict = {
        "schema_version": 1,
        "fetched_at": now.isoformat(timespec="seconds"),
        "provider": "open-meteo",
        "venues": {},
    }
    failures = []
    for venue_id, (lat, lon) in VENUES.items():
        try:
            payload = fetch_venue(lat, lon, nye, nye + timedelta(days=1))
            hours = nye_hours(payload, nye)
            if not hours:
                raise RuntimeError("no hours returned for the show night")
            out["venues"][venue_id] = {"lat": lat, "lon": lon, "nights": {nye.isoformat(): hours}}
            print(f"  {venue_id}: ok ({len(hours)} hours)")
        except RuntimeError as e:
            failures.append(venue_id)
            print(f"  {venue_id}: FAILED — {e}", file=sys.stderr)

    if not out["venues"]:
        print("All venues failed; not writing.", file=sys.stderr)
        return 1

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(out, indent=1) + "\n")
    print(f"Wrote {OUT_PATH} ({len(out['venues'])} venues"
          + (f", {len(failures)} failed: {', '.join(failures)}" if failures else "") + ")")
    # A partial capture still writes, but the step fails so the miss is visible.
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
